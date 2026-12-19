"""Users: sign-up, cookie auth, /me endpoints, health check."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from cache.redis import RedisCacheBackend, get_cache
from main import app
from tests.helpers import (
    create_premise,
    create_test_user,
    get_balance,
    hold,
    register_and_login,
    top_up,
)

D = date.today() + timedelta(days=10)


@pytest.mark.anyio
async def test_sign_up_returns_201_without_password(client, db_session):
    """Sign-up returns 201 and never echoes the password."""
    resp = await client.post(
        "/api/users/auth/sign-up",
        json={
            "username": "newbie",
            "email": "newbie@mail.com",
            "password": "123456789",
            "contact_number": "87770009999",
        },
    )

    assert resp.status_code == 201, resp.text
    assert "password" not in resp.text and "password_hash" not in resp.json()
    assert Decimal(resp.json()["balance"]) == 0


@pytest.mark.anyio
async def test_me_and_top_up(client, db_session):
    """GET /me returns the profile; top-up increases the balance."""
    user = await register_and_login(client, "user")

    me = await client.get("/api/users/me", headers=user)
    await top_up(client, user, 1500)

    assert me.status_code == 200, me.text
    assert me.json()["username"] == "user"
    assert await get_balance(client, user) == Decimal(1500)


@pytest.mark.anyio
async def test_me_requires_authentication(client, db_session):
    """Without a valid token /me is 401."""
    client.cookies.clear()
    assert (await client.get("/api/users/me")).status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert (await client.get("/api/users/me", headers=bad)).status_code == 401


@pytest.mark.anyio
async def test_cookie_sign_in_and_sign_out(client, db_session):
    """The browser flow: sign-in sets an httpOnly cookie, sign-out deletes it."""
    await create_test_user(client, email="cookie@mail.com", username="cookie")
    client.cookies.clear()

    login = await client.post(
        "/api/users/auth/sign-in",
        data={"username": "cookie@mail.com", "password": "testpassword123"},
    )
    set_cookie = login.headers["set-cookie"].lower()
    assert "access_token=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    # No Authorization header: the cookie alone authenticates the request.
    me = await client.get("/api/users/me")
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "cookie@mail.com"

    out = await client.post("/api/users/auth/sign-out")
    assert out.status_code == 204
    assert (await client.get("/api/users/me")).status_code == 401


@pytest.mark.anyio
async def test_my_bookings_premises_and_landlord_bookings(client, db_session):
    """Renter and landlord each see their own bookings and premises."""
    landlord = await register_and_login(client, "landlord")
    renter = await register_and_login(client, "renter")
    premise_id = await create_premise(client, landlord)
    booking = await hold(client, renter, premise_id, D, D + timedelta(days=2))
    assert booking.status_code == 201, booking.text
    booking_id = booking.json()["id"]

    renter_bookings = await client.get("/api/users/me/bookings", headers=renter)
    landlord_bookings = await client.get(
        "/api/users/me/premises/bookings", headers=landlord
    )
    landlord_premises = await client.get("/api/users/me/premises", headers=landlord)
    renter_premises = await client.get("/api/users/me/premises", headers=renter)

    assert [b["id"] for b in renter_bookings.json()] == [booking_id]
    assert renter_bookings.json()[0]["premise"]["id"] == premise_id
    assert [b["id"] for b in landlord_bookings.json()] == [booking_id]
    assert [p["id"] for p in landlord_premises.json()] == [premise_id]
    assert renter_premises.json() == []
    # The landlord sees no bookings as a renter, the renter owns no premises.
    assert (await client.get("/api/users/me/bookings", headers=landlord)).json() == []


@pytest.mark.anyio
async def test_health(client, db_session):
    """Health check with database and Redis up."""
    resp = await client.get("/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok", "redis": "ok"}


@pytest.mark.anyio
async def test_health_reports_redis_down_but_stays_ok(client, db_session):
    """Redis down is reported, but the API stays healthy."""
    app.dependency_overrides[get_cache] = lambda: RedisCacheBackend(
        "redis://127.0.0.1:1/0"  # nothing listens on port 1
    )

    resp = await client.get("/health")

    assert resp.status_code == 200
    assert resp.json()["redis"] == "unavailable"
