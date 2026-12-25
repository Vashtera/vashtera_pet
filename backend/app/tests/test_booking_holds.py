"""Booking hold flow: POST /api/bookings (hold) -> /pay or /cancel, and expiry."""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import pytest
from cache.redis import RedisCacheBackend, get_cache
from core.config import settings
from httpx import AsyncClient
from main import app
from models import Booking, Payment
from repositories.bookings_repo import BookingRepo
from services.scheduler_service import expire_pending_booking
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from tests.helpers import (
    create_premise,
    get_balance,
    hold,
    register_and_login,
    set_premise_status,
    top_up,
)

D = date.today() + timedelta(days=10)


@dataclass
class Ctx:  # context
    landlord: dict[str, str]
    renter: dict[str, str]
    premise_id: str


async def _setup(client: AsyncClient, balance: int = 50000) -> Ctx:
    """A landlord with one premise (10 000 per night) and a funded renter."""
    landlord = await register_and_login(client, "landlord")
    renter = await register_and_login(client, "renter")
    premise_id = await create_premise(client, landlord, price=10000)
    await top_up(client, renter, balance)
    return Ctx(landlord, renter, premise_id)


async def _make_stale(db: AsyncSession, booking_id: str) -> None:
    """Move a hold's expires_at into the past, as if 15 minutes had passed.

    The status stays ``pending``: this is the "job has not run yet" case.
    """
    await db.execute(
        text(
            "UPDATE bookings SET expires_at = now() - interval '1 minute' WHERE id = :id"
        ),
        {"id": booking_id},
    )
    await db.commit()


async def _payments(db: AsyncSession) -> int:
    """Count all payments."""
    return await db.scalar(select(func.count()).select_from(Payment))


async def _status(db: AsyncSession, booking_id: str) -> str:
    """Return the current status of a booking."""
    return await db.scalar(select(Booking.status).where(Booking.id == booking_id))


@pytest.mark.anyio
async def test_hold_returns_server_price_and_countdown(client, db_session):
    """A hold blocks the dates, shows the server price and moves no money."""
    ctx = await _setup(client)

    resp = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert Decimal(body["total_price"]) == Decimal(20000)  # 2 nights x 10 000
    assert body["payment_id"] is None
    assert body["premise"]["id"] == ctx.premise_id
    assert 0 < body["seconds_left"] <= settings.booking_hold_minutes * 60
    assert await get_balance(client, ctx.renter) == Decimal(50000)
    assert await _payments(db_session) == 0


@pytest.mark.anyio
async def test_overlapping_hold_is_rejected(client, db_session):
    """A pending hold blocks the dates for other renters; back-to-back is fine."""
    ctx = await _setup(client)
    other = await register_and_login(client, "other")

    first = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    overlap = await hold(
        client, other, ctx.premise_id, D + timedelta(days=1), D + timedelta(days=3)
    )
    back_to_back = await hold(
        client, other, ctx.premise_id, D + timedelta(days=2), D + timedelta(days=4)
    )

    assert first.status_code == 201, first.text
    assert overlap.status_code == 409, overlap.text
    assert back_to_back.status_code == 201, back_to_back.text


@pytest.mark.anyio
async def test_expired_hold_does_not_block_new_hold(client, db_session):
    """Job lag: a pending hold past expires_at is expired by the next hold."""
    ctx = await _setup(client)
    other = await register_and_login(client, "other")
    first = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    await _make_stale(db_session, first.json()["id"])

    second = await hold(client, other, ctx.premise_id, D, D + timedelta(days=2))

    assert second.status_code == 201, second.text
    assert await _status(db_session, first.json()["id"]) == "expired"


@pytest.mark.anyio
async def test_pay_confirms_and_charges_stored_price(client, db_session):
    """Pay charges total_price, creates a frozen payment and confirms."""
    ctx = await _setup(client)
    booking = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()

    resp = await client.post(f"/api/bookings/{booking['id']}/pay", headers=ctx.renter)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "confirmed"
    assert resp.json()["payment_id"] is not None
    assert resp.json()["seconds_left"] == 0
    assert await get_balance(client, ctx.renter) == Decimal(30000)
    assert await db_session.scalar(select(Payment.status)) == "frozen"
    assert await db_session.scalar(select(Payment.total)) == Decimal(20000)


@pytest.mark.anyio
async def test_pay_after_expiry_is_rejected(client, db_session):
    """Pay checks expires_at itself; it does not wait for the background job."""
    ctx = await _setup(client)
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]
    await _make_stale(db_session, booking_id)

    resp = await client.post(f"/api/bookings/{booking_id}/pay", headers=ctx.renter)

    assert resp.status_code == 409, resp.text
    assert "expired" in resp.json()["detail"]
    assert await get_balance(client, ctx.renter) == Decimal(50000)
    assert await _payments(db_session) == 0


@pytest.mark.anyio
async def test_pay_by_another_user_is_forbidden(client, db_session):
    """Only the renter can pay; nothing changes for anyone."""
    ctx = await _setup(client)
    stranger = await register_and_login(client, "stranger")
    await top_up(client, stranger, 50000)
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]

    resp = await client.post(f"/api/bookings/{booking_id}/pay", headers=stranger)

    assert resp.status_code == 403, resp.text
    assert await _status(db_session, booking_id) == "pending"
    assert await get_balance(client, stranger) == Decimal(50000)
    assert await get_balance(client, ctx.renter) == Decimal(50000)


@pytest.mark.anyio
async def test_pay_twice_charges_once(client, db_session):
    """A repeated pay request is rejected with 409 and charges nothing."""
    ctx = await _setup(client)
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]
    url = f"/api/bookings/{booking_id}/pay"

    first = await client.post(url, headers=ctx.renter)
    second = await client.post(url, headers=ctx.renter)

    assert first.status_code == 200, first.text
    assert second.status_code == 409, second.text
    assert await get_balance(client, ctx.renter) == Decimal(30000)
    assert await _payments(db_session) == 1


@pytest.mark.anyio
async def test_concurrent_pay_charges_once(concurrent_client, db_session):
    """Two pay requests at the same time: the row lock lets only one through."""
    ctx = await _setup(concurrent_client)
    booking_id = (
        await hold(
            concurrent_client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2)
        )
    ).json()["id"]
    url = f"/api/bookings/{booking_id}/pay"

    responses = await asyncio.gather(
        concurrent_client.post(url, headers=ctx.renter),
        concurrent_client.post(url, headers=ctx.renter),
    )

    assert sorted(r.status_code for r in responses) == [200, 409]
    assert await get_balance(concurrent_client, ctx.renter) == Decimal(30000)
    assert await _payments(db_session) == 1


@pytest.mark.anyio
async def test_insufficient_funds_on_pay_keeps_hold_pending(client, db_session):
    """400 on pay: the hold stays pending, no payment, balance unchanged."""
    ctx = await _setup(client, balance=1000)
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]

    resp = await client.post(f"/api/bookings/{booking_id}/pay", headers=ctx.renter)

    assert resp.status_code == 400, resp.text
    assert await _status(db_session, booking_id) == "pending"
    assert await get_balance(client, ctx.renter) == Decimal(1000)
    assert await _payments(db_session) == 0

    # After a top-up the same hold can still be paid.
    await top_up(client, ctx.renter, 20000)
    retry = await client.post(f"/api/bookings/{booking_id}/pay", headers=ctx.renter)
    assert retry.status_code == 200, retry.text


@pytest.mark.anyio
async def test_cap_on_active_holds(client, db_session, monkeypatch):
    """A renter may have at most max_active_holds unexpired holds."""
    monkeypatch.setattr(settings, "max_active_holds", 2)
    ctx = await _setup(client)

    def nights(start: int) -> tuple[date, date]:
        """One night starting ``start`` days after D."""
        return D + timedelta(days=start), D + timedelta(days=start + 1)

    first = await hold(client, ctx.renter, ctx.premise_id, *nights(0))
    second = await hold(client, ctx.renter, ctx.premise_id, *nights(2))
    third = await hold(client, ctx.renter, ctx.premise_id, *nights(4))
    assert [first.status_code, second.status_code] == [201, 201]
    assert third.status_code == 409, third.text

    # An expired hold no longer counts.
    await _make_stale(db_session, first.json()["id"])
    again = await hold(client, ctx.renter, ctx.premise_id, *nights(4))
    assert again.status_code == 201, again.text


@pytest.mark.anyio
async def test_cancel_pending_hold_frees_dates(client, db_session):
    """Cancelling a hold moves no money and frees the dates at once."""
    ctx = await _setup(client)
    other = await register_and_login(client, "other")
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]

    cancel = await client.post(f"/api/bookings/{booking_id}/cancel", headers=ctx.renter)
    again = await client.post(f"/api/bookings/{booking_id}/cancel", headers=ctx.renter)
    other_hold = await hold(client, other, ctx.premise_id, D, D + timedelta(days=2))

    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "cancelled"
    assert again.status_code == 409, again.text
    assert other_hold.status_code == 201, other_hold.text
    assert await get_balance(client, ctx.renter) == Decimal(50000)
    assert await _payments(db_session) == 0


@pytest.mark.anyio
async def test_get_booking_is_owner_only(client, db_session):
    """GET /api/bookings/{id}: 200 for the renter, 403 for others, 404 if missing."""
    ctx = await _setup(client)
    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]

    own = await client.get(f"/api/bookings/{booking_id}", headers=ctx.renter)
    foreign = await client.get(f"/api/bookings/{booking_id}", headers=ctx.landlord)
    missing = await client.get(f"/api/bookings/{uuid.uuid4()}", headers=ctx.renter)

    assert own.status_code == 200, own.text
    assert own.json()["id"] == booking_id
    assert own.json()["seconds_left"] > 0
    assert foreign.status_code == 403
    assert missing.status_code == 404


@pytest.mark.anyio
async def test_deadlock_is_reported_as_conflict(client, db_session, monkeypatch):
    """If PostgreSQL aborts the insert with a deadlock (40P01), the user gets 409."""
    ctx = await _setup(client)

    class DeadlockError(Exception):
        sqlstate = "40P01"

    async def raise_deadlock(*args, **kwargs):
        """Stand-in for create_hold that fails like a PostgreSQL deadlock."""
        raise OperationalError("INSERT INTO bookings ...", {}, DeadlockError())

    monkeypatch.setattr(BookingRepo, "create_hold", raise_deadlock)

    resp = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))

    assert resp.status_code == 409, resp.text
    assert await db_session.scalar(select(func.count()).select_from(Booking)) == 0


@pytest.mark.anyio
async def test_expire_job_expires_only_stale_holds(client, db_session):
    """The job expires holds past expires_at, keeps fresh ones, and is idempotent."""
    ctx = await _setup(client)
    stale = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=1))
    ).json()["id"]
    fresh = (
        await hold(
            client,
            ctx.renter,
            ctx.premise_id,
            D + timedelta(days=2),
            D + timedelta(days=3),
        )
    ).json()["id"]
    await _make_stale(db_session, stale)

    await expire_pending_booking()
    await expire_pending_booking()  # a second run changes nothing

    assert await _status(db_session, stale) == "expired"
    assert await _status(db_session, fresh) == "pending"


@pytest.mark.anyio
async def test_rate_limit_on_booking_requests(client, db_session, monkeypatch):
    """Too many booking requests in one minute get 429 (Redis rate limit)."""
    monkeypatch.setattr(settings, "booking_rate_limit_per_minute", 2)
    ctx = await _setup(client)

    # Invalid dates (400) still count: the limit is checked before the service.
    statuses = [
        (await hold(client, ctx.renter, ctx.premise_id, D, D)).status_code
        for _ in range(3)
    ]

    assert statuses == [400, 400, 429]


@pytest.mark.anyio
async def test_booking_works_when_redis_is_down(client, db_session):
    """Redis is optional: with no Redis the rate limit is skipped, booking works."""
    ctx = await _setup(client)
    app.dependency_overrides[get_cache] = lambda: RedisCacheBackend(
        "redis://127.0.0.1:1/0"  # nothing listens on port 1
    )

    booking_id = (
        await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    ).json()["id"]
    pay = await client.post(f"/api/bookings/{booking_id}/pay", headers=ctx.renter)

    assert pay.status_code == 200, pay.text


async def _balances(client: AsyncClient, ctx: Ctx) -> tuple[Decimal, Decimal]:
    """Return the balances of the renter and the landlord."""
    return (
        await get_balance(client, ctx.renter),
        await get_balance(client, ctx.landlord),
    )


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["pending", "cancelled", "archived"])
async def test_hold_on_unavailable_premise_is_rejected(client, db_session, status):
    """No booking is created and no money moves."""
    ctx = await _setup(client)
    await set_premise_status(ctx.premise_id, status)
    before = await _balances(client, ctx)

    resp = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))

    assert resp.status_code == 409, resp.text
    assert "unavailable status" in resp.json()["detail"]
    assert await db_session.scalar(select(func.count()).select_from(Booking)) == 0
    assert await _balances(client, ctx) == before


async def _assert_pay_is_rejected(client, db: AsyncSession, ctx: Ctx, booking_id: str):
    """Paying gives 400 and rolls back the confirmation and the deduction."""
    before = await _balances(client, ctx)

    resp = await client.post(f"/api/bookings/{booking_id}/pay", headers=ctx.renter)

    assert resp.status_code == 409, resp.text
    # Not the other 409 of this endpoint, "Insufficient funds".
    assert "unavailable status" in resp.json()["detail"]
    assert await _status(db, booking_id) == "pending"
    assert await _payments(db) == 0
    assert await _balances(client, ctx) == before


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["pending", "cancelled"])
async def test_pay_for_unavailable_premise_is_rejected(client, db_session, status):
    """A hold cannot be paid while its premise is not available."""
    ctx = await _setup(client)
    resp = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    assert resp.status_code == 201, resp.text
    await set_premise_status(ctx.premise_id, status)

    await _assert_pay_is_rejected(client, db_session, ctx, resp.json()["id"])


@pytest.mark.anyio
async def test_pay_after_landlord_archived_the_premise_is_rejected(client, db_session):
    """The landlord archives the premise between the hold and the payment."""
    ctx = await _setup(client)
    resp = await hold(client, ctx.renter, ctx.premise_id, D, D + timedelta(days=2))
    assert resp.status_code == 201, resp.text
    archived = await client.patch(
        f"/api/premises/my-premises/{ctx.premise_id}/archive", headers=ctx.landlord
    )
    assert archived.status_code == 200, archived.text

    await _assert_pay_is_rejected(client, db_session, ctx, resp.json()["id"])
