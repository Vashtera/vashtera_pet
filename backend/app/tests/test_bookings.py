import asyncio
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from models import Booking, Payment, User
from services.bookings_service import BookingService
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from tests.helpers import auth_header, set_premise_status

PREMISE_JSON = {
    "premise_data": {
        "premise_type": "apartments",
        "description": "Test apartment",
        "contact_number": "87770001122",
    },
    "address": {
        "street": "Test street",
        "city": "Aktobe",
        "district": "Test district",
        "house_number": 1,
    },
    "features": {"floor": 3, "area": 45.5, "rooms": 2, "price": 10000},
}


@dataclass
class Ctx:  # context
    landlord_id: UUID
    renter_id: UUID
    premise_id: UUID
    landlord_headers: dict[str, str]
    renter_headers: dict[str, str]


async def _register_and_login(
    client: AsyncClient, username: str, email: str, contact_number: str
) -> dict[str, str]:
    """Register a user and return auth headers for them."""
    password = "123456789"
    reg = await client.post(
        "/api/users/auth/sign-up",
        json={
            "username": username,
            "email": email,
            "password": password,
            "contact_number": contact_number,
        },
    )
    assert reg.status_code in (200, 201), reg.text
    login = await client.post(
        "/api/users/auth/sign-in", data={"username": email, "password": password}
    )
    assert login.status_code == 200, login.text
    return auth_header(login.json()["access_token"])


async def _setup(
    client: AsyncClient, db: AsyncSession, renter_balance: str = "50000"
) -> Ctx:
    """Create a landlord with a premise (10 000 per night) and a funded renter."""
    landlord_headers = await _register_and_login(
        client, "landlord", "landlord@mail.com", "87770001122"
    )
    renter_headers = await _register_and_login(
        client, "renter", "renter@mail.com", "87770001133"
    )
    resp = await client.post(
        "/api/premises/new", json=PREMISE_JSON, headers=landlord_headers
    )
    assert resp.status_code in (200, 201), resp.text

    landlord_id = await db.scalar(
        select(User.id).where(User.email == "landlord@mail.com")
    )
    renter_id = await db.scalar(select(User.id).where(User.email == "renter@mail.com"))
    premise_id = UUID(resp.json()["id"])
    await set_premise_status(str(premise_id), "available")

    # Fund the renter directly in the DB so the tests don't depend on /top-up.
    await db.execute(
        update(User).where(User.id == renter_id).values(balance=Decimal(renter_balance))
    )
    await db.commit()
    return Ctx(landlord_id, renter_id, premise_id, landlord_headers, renter_headers)


async def _book(client: AsyncClient, ctx: Ctx, date_from: date, date_to: date):
    """Book and pay in one go: POST /api/bookings (hold), then /pay.

    Returns the hold response (201) when both steps succeed, otherwise the
    first failing response, so tests can assert on a single status code.
    """
    hold = await client.post(
        "/api/bookings",
        json={
            "premise_id": str(ctx.premise_id),
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
        headers=ctx.renter_headers,
    )
    if hold.status_code != 201:
        return hold
    pay = await client.post(
        f"/api/bookings/{hold.json()['id']}/pay", headers=ctx.renter_headers
    )
    if pay.status_code != 200:
        return pay
    return hold


async def _balance(db: AsyncSession, user_id: UUID) -> Decimal:
    # Selecting a column (not the ORM object) always returns the fresh DB value.
    return await db.scalar(select(User.balance).where(User.id == user_id))


@pytest.mark.anyio
async def test_create_double_bookings(concurrent_client: AsyncClient, db_session):
    landlord = await _register_and_login(
        concurrent_client, "landlord", "landlord@mail.com", "87770001122"
    )
    renters = []
    for i in range(5):
        headers = await _register_and_login(
            concurrent_client, f"renter{i}", f"renter{i}@mail.com", f"877700011{i}0"
        )
        renters.append(headers)
        top_up = await concurrent_client.post(
            "/api/users/me/top-up", json={"sum": 50000}, headers=headers
        )
        assert top_up.status_code in (200, 201), top_up.text

    premise_response = await concurrent_client.post(
        "/api/premises/new",
        json={
            "premise_data": {
                "premise_type": "apartments",
                "description": "Test apartment",
                "contact_number": "87770001122",
            },
            "address": {
                "street": "Test street",
                "city": "Aktobe",
                "district": "Test district",
                "house_number": 1,
            },
            "features": {
                "floor": 3,
                "area": 45.5,
                "rooms": 2,
                "price": 10000,
            },
        },
        headers=landlord,
    )
    assert premise_response.status_code in (200, 201), premise_response.text
    premise_id = premise_response.json()["id"]
    await set_premise_status(premise_id, "available")

    today = date.today()
    payload = {
        "premise_id": premise_id,
        "date_from": (today + timedelta(days=10)).isoformat(),
        "date_to": (today + timedelta(days=12)).isoformat(),
    }

    responses = await asyncio.gather(
        *[
            concurrent_client.post("/api/bookings", json=payload, headers=h)
            for h in renters
        ]
    )

    statuses = sorted(r.status_code for r in responses)
    assert statuses == [201, 409, 409, 409, 409], [r.text for r in responses]

    # The race is decided at the hold; the single winner then pays.
    winner_index = next(i for i, r in enumerate(responses) if r.status_code == 201)
    pay = await concurrent_client.post(
        f"/api/bookings/{responses[winner_index].json()['id']}/pay",
        headers=renters[winner_index],
    )
    assert pay.status_code == 200, pay.text

    # Exactly one payment must exist and only one renter has paid.
    payments = await db_session.scalar(select(func.count()).select_from(Payment))
    assert payments == 1

    renter_ids = (
        await db_session.scalars(select(User.id).where(User.email.like("renter%")))
    ).all()
    assert len(renter_ids) == 5
    balances = [await _balance(db_session, user_id) for user_id in renter_ids]
    assert sorted(balances) == [Decimal(30000)] + [Decimal(50000)] * 4


@pytest.mark.anyio
async def test_cancel_before_arrival_refunds_renter(client, db_session):
    """Cancelling before the check-in day returns the full amount to the renter."""
    ctx = await _setup(client, db_session)
    today = date.today()

    resp = await _book(
        client, ctx, today + timedelta(days=1), today + timedelta(days=3)
    )
    assert resp.status_code == 201, resp.text
    assert await _balance(db_session, ctx.renter_id) == Decimal(30000)  # 2 nights

    booking_id = await db_session.scalar(select(Booking.id))
    cancel = await client.post(
        f"/api/bookings/{booking_id}/cancel", headers=ctx.renter_headers
    )
    assert cancel.status_code == 200, cancel.text

    assert await _balance(db_session, ctx.renter_id) == Decimal(50000)
    assert await _balance(db_session, ctx.landlord_id) == Decimal(0)
    assert await db_session.scalar(select(Payment.status)) == "refunded"
    assert await db_session.scalar(select(Booking.status)) == "cancelled"


@pytest.mark.anyio
async def test_cancel_on_arrival_day_pays_landlord(client, db_session):
    """Cancelling on the check-in day: no refund, landlord gets total minus 5%."""
    ctx = await _setup(client, db_session)
    today = date.today()

    resp = await _book(client, ctx, today, today + timedelta(days=2))
    assert resp.status_code == 201, resp.text

    booking_id = await db_session.scalar(select(Booking.id))
    cancel = await client.post(
        f"/api/bookings/{booking_id}/cancel", headers=ctx.renter_headers
    )
    assert cancel.status_code == 200, cancel.text

    assert await _balance(db_session, ctx.renter_id) == Decimal(30000)  # no refund
    assert await _balance(db_session, ctx.landlord_id) == Decimal(19000)  # 20000 - 5%
    assert await db_session.scalar(select(Payment.status)) == "released"
    assert await db_session.scalar(select(Booking.status)) == "cancelled"


@pytest.mark.anyio
async def test_second_cancel_does_not_refund_twice(client, db_session):
    """A repeated cancel request must not move money a second time."""
    ctx = await _setup(client, db_session)
    today = date.today()
    await _book(client, ctx, today + timedelta(days=1), today + timedelta(days=3))
    booking_id = await db_session.scalar(select(Booking.id))
    url = f"/api/bookings/{booking_id}/cancel"

    first = await client.post(url, headers=ctx.renter_headers)
    assert first.status_code == 200, first.text

    second = await client.post(url, headers=ctx.renter_headers)
    assert second.status_code == 409, second.text

    assert await _balance(db_session, ctx.renter_id) == Decimal(50000)  # not 70000


@pytest.mark.anyio
async def test_insufficient_funds_leaves_everything_unchanged(client, db_session):
    """Not enough money: pay fails, the hold stays pending, no payment, balance untouched."""
    ctx = await _setup(client, db_session, renter_balance="1000")
    today = date.today()

    resp = await _book(
        client, ctx, today + timedelta(days=1), today + timedelta(days=3)
    )
    assert resp.status_code == 400, resp.text

    assert await _balance(db_session, ctx.renter_id) == Decimal(1000)
    # The hold was created before the payment step, and the failed payment
    # rolled back only itself: the booking stays pending (no money) so the
    # renter can top up and pay before it expires.
    assert await db_session.scalar(select(Booking.status)) == "pending"
    assert await db_session.scalar(select(Booking.payment_id)) is None
    assert await db_session.scalar(select(func.count()).select_from(Payment)) == 0


@pytest.mark.anyio
async def test_cannot_cancel_someone_elses_booking(client, db_session):
    """Another user gets 403 and nothing changes."""
    ctx = await _setup(client, db_session)
    today = date.today()
    await _book(client, ctx, today + timedelta(days=1), today + timedelta(days=3))
    booking_id = await db_session.scalar(select(Booking.id))

    stranger = await _register_and_login(
        client, "stranger", "stranger@mail.com", "87770001144"
    )
    resp = await client.post(f"/api/bookings/{booking_id}/cancel", headers=stranger)
    assert resp.status_code == 403

    assert await db_session.scalar(select(Booking.status)) == "confirmed"
    assert await db_session.scalar(select(Payment.status)) == "frozen"


async def _create_finished_booking(client, db: AsyncSession, ctx: Ctx) -> UUID:
    """Create a booking via the API, then move its dates into the past."""
    today = date.today()
    resp = await _book(
        client, ctx, today + timedelta(days=1), today + timedelta(days=3)
    )
    assert resp.status_code == 201, resp.text
    booking_id = await db.scalar(select(Booking.id))

    # The API rejects past dates, so shift the stay into the past directly in the DB.
    await db.execute(
        text(
            "UPDATE bookings "
            "SET during = daterange(CAST(:d_from AS date), CAST(:d_to AS date), '[)') "
            "WHERE id = :id"
        ),
        {
            "d_from": today - timedelta(days=3),
            "d_to": today - timedelta(days=1),
            "id": booking_id,
        },
    )
    await db.commit()
    return booking_id


@pytest.mark.anyio
async def test_complete_booking_pays_landlord_minus_commission(client, db_session):
    """A finished booking is completed and the landlord gets total minus 5%."""
    ctx = await _setup(client, db_session)
    booking_id = await _create_finished_booking(client, db_session, ctx)
    service = BookingService(db_session)

    # The scheduler job would pick this booking up.
    finished = await service.booking_repo.get_finished_booking_ids(date.today())
    assert finished == [booking_id]

    await service.complete_booking_and_payment(booking_id)

    assert await _balance(db_session, ctx.landlord_id) == Decimal(19000)  # 20000 - 5%
    assert await _balance(db_session, ctx.renter_id) == Decimal(30000)  # unchanged
    assert await db_session.scalar(select(Payment.status)) == "released"
    assert await db_session.scalar(select(Booking.status)) == "completed"


@pytest.mark.anyio
async def test_complete_booking_twice_does_not_pay_twice(client, db_session):
    """Running the payout again must not credit the landlord a second time."""
    ctx = await _setup(client, db_session)
    booking_id = await _create_finished_booking(client, db_session, ctx)
    service = BookingService(db_session)

    await service.complete_booking_and_payment(booking_id)
    try:
        await service.complete_booking_and_payment(booking_id)
    except HTTPException:
        pass  # a rejected repeat is fine; paying twice is not

    assert await _balance(db_session, ctx.landlord_id) == Decimal(19000)  # not 38000


@pytest.mark.anyio
async def test_repeated_booking_request_charges_once(client, db_session):
    """Double click: the same booking sent twice is charged only once."""
    ctx = await _setup(client, db_session)
    d = date.today() + timedelta(days=10)

    first = await _book(client, ctx, d, d + timedelta(days=2))
    second = await _book(client, ctx, d, d + timedelta(days=2))

    assert first.status_code == 201, first.text
    assert second.status_code == 409, second.text
    assert await _balance(db_session, ctx.renter_id) == Decimal(30000)
    assert await db_session.scalar(select(func.count()).select_from(Payment)) == 1


@pytest.mark.anyio
async def test_checkout_day_equals_next_checkin_is_allowed(client, db_session):
    """Back-to-back stays: check-out day of one guest is check-in day of the next."""
    ctx = await _setup(client, db_session, renter_balance="500000")
    d = date.today() + timedelta(days=10)

    first = await _book(client, ctx, d, d + timedelta(days=2))
    second = await _book(client, ctx, d + timedelta(days=2), d + timedelta(days=4))

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text


@pytest.mark.anyio
async def test_one_night_overlap_is_rejected(client, db_session):
    """Even a single shared night must be a conflict."""
    ctx = await _setup(client, db_session, renter_balance="500000")
    d = date.today() + timedelta(days=10)

    first = await _book(client, ctx, d, d + timedelta(days=2))
    second = await _book(client, ctx, d + timedelta(days=1), d + timedelta(days=3))

    assert first.status_code == 201, first.text
    assert second.status_code == 409, second.text


@pytest.mark.anyio
async def test_same_dates_on_another_premise_are_allowed(client, db_session):
    """Dates are blocked per premise, not globally."""
    ctx = await _setup(client, db_session, renter_balance="500000")
    d = date.today() + timedelta(days=10)

    resp = await client.post(
        "/api/premises/new", json=PREMISE_JSON, headers=ctx.landlord_headers
    )
    assert resp.status_code in (200, 201), resp.text
    second_premise_id = UUID(resp.json()["id"])
    await set_premise_status(str(second_premise_id), "available")
    other = replace(ctx, premise_id=second_premise_id)

    first = await _book(client, ctx, d, d + timedelta(days=2))
    second = await _book(client, other, d, d + timedelta(days=2))

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text


@pytest.mark.anyio
async def test_cancelled_booking_frees_the_dates(client, db_session):
    """booking -> cancel -> the same dates can be booked again."""
    ctx = await _setup(client, db_session)
    d = date.today() + timedelta(days=10)

    first = await _book(client, ctx, d, d + timedelta(days=2))
    assert first.status_code == 201, first.text
    booking_id = await db_session.scalar(select(Booking.id))

    cancel = await client.post(
        f"/api/bookings/{booking_id}/cancel", headers=ctx.renter_headers
    )
    assert cancel.status_code == 200, cancel.text

    again = await _book(client, ctx, d, d + timedelta(days=2))
    assert again.status_code == 201, again.text
    # Refunded once, paid once more: 50000 - 20000 = 30000.
    assert await _balance(db_session, ctx.renter_id) == Decimal(30000)


@pytest.mark.anyio
async def test_checkout_equal_to_checkin_is_rejected(client, db_session):
    ctx = await _setup(client, db_session)
    d = date.today() + timedelta(days=10)

    resp = await _book(client, ctx, d, d)

    assert resp.status_code == 400, resp.text
    assert await _balance(db_session, ctx.renter_id) == Decimal(50000)


@pytest.mark.anyio
async def test_checkin_in_the_past_is_rejected(client, db_session):
    ctx = await _setup(client, db_session)
    today = date.today()

    resp = await _book(
        client, ctx, today - timedelta(days=2), today + timedelta(days=1)
    )

    assert resp.status_code == 400, resp.text
    assert await _balance(db_session, ctx.renter_id) == Decimal(50000)


@pytest.mark.anyio
async def test_checkout_before_checkin_is_rejected(client, db_session):
    ctx = await _setup(client, db_session)
    d = date.today() + timedelta(days=10)

    resp = await _book(client, ctx, d + timedelta(days=3), d)

    assert resp.status_code == 400, resp.text
    assert await _balance(db_session, ctx.renter_id) == Decimal(50000)
