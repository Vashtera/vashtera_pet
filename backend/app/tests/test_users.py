"""Users: sign-up, cookie auth, /me endpoints, health check."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from cache.redis import RedisCacheBackend, get_cache
from core.config import settings
from dependencies.rate_limit import hash_ip
from httpx import ASGITransport, AsyncClient, Response
from main import app
from tests.helpers import (
    auth_header,
    create_premise,
    create_test_user,
    get_balance,
    hold,
    login_user,
    register_and_login,
    top_up,
)
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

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


@pytest.mark.anyio
async def test_me_returns_contact_number(client, db_session):
    """The profile page shows the phone given at sign-up."""
    await create_test_user(client, contact_number="87771112233")
    headers = auth_header(await login_user(client))

    me = await client.get("/api/users/me", headers=headers)

    assert me.json()["contact_number"] == "87771112233"


@pytest.fixture
def sent_emails(monkeypatch) -> list[str]:
    """Collect the addresses of reset emails instead of sending them."""
    sent: list[str] = []

    async def fake_send(to_email: str, username: str, token: str) -> None:
        sent.append(to_email)

    monkeypatch.setattr("services.users_service.send_password_reset_email", fake_send)
    return sent


async def _forgot(client, email: str) -> int:
    """POST /api/users/forgot-password and return the status code."""
    resp = await client.post("/api/users/forgot-password", json={"email": email})
    return resp.status_code


async def _post_forgot(
    ip: str, email: str, *, asgi_app=app, headers: dict[str, str] | None = None
) -> Response:
    """POST /api/users/forgot-password over a connection from the given IP.

    The ``client`` fixture must be active: it sets the database override.
    """
    transport = ASGITransport(app=asgi_app, client=(ip, 12345))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/api/users/forgot-password", json={"email": email}, headers=headers
        )


async def _forgot_from(ip: str, email: str) -> int:
    """Like ``_forgot``, but the request comes from the given IP address."""
    return (await _post_forgot(ip, email)).status_code


@pytest.mark.anyio
async def test_forgot_password_is_limited_per_email(
    client, db_session, sent_emails, monkeypatch
):
    """Over the limit: 429 and no email. Letter case does not avoid the limit.

    Every request has its own IP address, so only the email limit can block it.
    """
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 2)
    await create_test_user(client, email="ann@example.com")
    await create_test_user(
        client, username="bob", email="bob@example.com", contact_number="87770000002"
    )

    statuses = [
        await _forgot_from(f"10.0.0.{n}", email)
        for n, email in enumerate(
            ("ann@example.com", "ANN@example.com", "ann@example.com"), start=1
        )
    ]

    assert statuses == [202, 202, 429]
    assert sent_emails == ["ann@example.com"] * 2
    assert await _forgot_from("10.0.0.4", "bob@example.com") == 202


@pytest.mark.anyio
async def test_forgot_password_ip_within_limit_is_allowed(
    client, db_session, sent_emails, monkeypatch
):
    """One IP address may ask for different emails up to the limit."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 2)
    await create_test_user(client, email="ann@example.com")

    assert await _forgot_from("10.0.0.1", "ann@example.com") == 202
    assert await _forgot_from("10.0.0.1", "nobody@example.com") == 202
    assert sent_emails == ["ann@example.com"]


@pytest.mark.anyio
async def test_forgot_password_ip_over_limit_is_blocked(
    client, db_session, sent_emails, monkeypatch
):
    """Changing the email does not avoid the IP limit, and no email is sent."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 2)
    await create_test_user(client, email="ann@example.com")

    statuses = [
        await _forgot_from("10.0.0.1", email)
        for email in ("one@example.com", "two@example.com", "ann@example.com")
    ]

    assert statuses == [202, 202, 429]
    assert sent_emails == []


@pytest.mark.anyio
async def test_forgot_password_ips_are_counted_separately(
    client, db_session, sent_emails, monkeypatch
):
    """A blocked IP address does not block another one."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 1)
    await create_test_user(client, email="ann@example.com")

    assert await _forgot_from("10.0.0.1", "one@example.com") == 202
    assert await _forgot_from("10.0.0.1", "two@example.com") == 429
    assert await _forgot_from("10.0.0.2", "ann@example.com") == 202
    assert sent_emails == ["ann@example.com"]


@pytest.mark.anyio
async def test_blocked_ip_does_not_use_up_the_email_limit(
    client, db_session, sent_emails, monkeypatch
):
    """An attacker with one IP address cannot lock the victim out."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 1)
    await create_test_user(client, email="victim@example.com")
    assert await _forgot_from("10.0.0.1", "one@example.com") == 202

    for _ in range(3):
        assert await _forgot_from("10.0.0.1", "victim@example.com") == 429

    assert await _forgot_from("10.0.0.2", "victim@example.com") == 202
    assert sent_emails == ["victim@example.com"]


@pytest.mark.anyio
async def test_forgot_password_429_names_the_limit(client, db_session, monkeypatch):
    """The message says whether the IP address or the email is limited."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 1)
    await _post_forgot("10.0.0.1", "ann@example.com")

    by_ip = await _post_forgot("10.0.0.1", "bob@example.com")
    by_email = await _post_forgot("10.0.0.2", "ann@example.com")

    assert by_ip.status_code == by_email.status_code == 429
    assert "from your network" in by_ip.json()["detail"]
    assert "for this email" in by_email.json()["detail"]


@pytest.mark.anyio
@pytest.mark.parametrize("redis_down", [False, True])
async def test_forgot_password_does_not_log_or_store_the_ip(
    client, db_session, test_cache, monkeypatch, caplog, redis_down
):
    """Logs and Redis keys hold only a hash, also when Redis is down."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 0)
    if redis_down:
        app.dependency_overrides[get_cache] = lambda: RedisCacheBackend(
            "redis://127.0.0.1:1/0"  # nothing listens on port 1
        )

    status = await _forgot_from("203.0.113.7", "ann@example.com")

    assert status == (202 if redis_down else 429)
    assert hash_ip("203.0.113.7") in caplog.text
    assert "203.0.113.7" not in caplog.text
    keys = await test_cache.redis.keys("*")
    assert not any("203.0.113.7" in str(key) for key in keys)


NGINX = "172.30.0.10"  # FORWARDED_ALLOW_IPS in compose.yaml


@pytest.mark.anyio
async def test_forwarded_ip_is_used_only_from_our_proxy(
    client, db_session, monkeypatch
):
    """Behind nginx clients are counted apart; a direct client cannot fake its IP."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 1)
    behind_proxy = ProxyHeadersMiddleware(app, trusted_hosts=NGINX)

    async def forgot(peer: str, forwarded_for: str, email: str) -> int:
        resp = await _post_forgot(
            peer,
            email,
            asgi_app=behind_proxy,
            headers={"X-Forwarded-For": forwarded_for},
        )
        return resp.status_code

    assert await forgot(NGINX, "203.0.113.1", "a@example.com") == 202
    assert await forgot(NGINX, "203.0.113.2", "b@example.com") == 202
    assert await forgot(NGINX, "203.0.113.1", "c@example.com") == 429

    assert await forgot("172.30.0.99", "198.51.100.1", "d@example.com") == 202
    assert await forgot("172.30.0.99", "198.51.100.2", "e@example.com") == 429


@pytest.mark.anyio
async def test_forgot_password_limit_does_not_reveal_accounts(
    client, db_session, sent_emails, monkeypatch
):
    """An unknown address gets the same answers as a registered one."""
    monkeypatch.setattr(settings, "forgot_password_rate_limit", 1)

    statuses = [await _forgot(client, "nobody@example.com") for _ in range(2)]

    assert statuses == [202, 429]
    assert sent_emails == []


@pytest.mark.anyio
async def test_forgot_password_limit_starts_a_window(
    client, db_session, sent_emails, test_cache
):
    """The counter expires, and its key does not contain the address."""
    await _forgot(client, "ann@example.com")

    [key] = await test_cache.redis.keys("rate:forgot-password:*")
    assert "ann" not in key
    ttl = await test_cache.redis.ttl(key)
    assert 0 < ttl <= settings.forgot_password_rate_window_seconds


@pytest.mark.anyio
async def test_forgot_password_works_when_redis_is_down(
    client, db_session, sent_emails
):
    """Without Redis the limit is skipped and the email is still sent."""
    await create_test_user(client, email="ann@example.com")
    app.dependency_overrides[get_cache] = lambda: RedisCacheBackend(
        "redis://127.0.0.1:1/0"  # nothing listens on port 1
    )

    assert await _forgot(client, "ann@example.com") == 202
    assert sent_emails == ["ann@example.com"]
