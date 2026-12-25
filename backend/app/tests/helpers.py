import itertools
from datetime import date
from decimal import Decimal
from uuid import UUID

from database import get_db
from httpx import AsyncClient, Response
from main import app
from models.premises_model import Premise
from sqlalchemy import update


async def create_test_user(
    client: AsyncClient,
    username: str = "testuser",
    email: str = "test@example.com",
    password: str = "testpassword123",
    contact_number: str = "87770001122",
) -> dict:
    response = await client.post(
        "/api/users/auth/sign-up",
        json={
            "username": username,
            "email": email,
            "password": password,
            "contact_number": contact_number,
        },
    )
    assert response.status_code == 201, f"Failed to create user: {response.text}"
    return response.json()


async def login_user(
    client: AsyncClient,
    email: str = "test@example.com",
    password: str = "testpassword123",
) -> str:
    response = await client.post(
        "/api/users/auth/sign-in",
        data={
            "username": email,
            "password": password,
        },
    )
    assert response.status_code == 200, f"Failed to login: {response.text}"
    return response.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


_phone_numbers = itertools.count(1)


def premise_payload(
    city: str = "Aktobe",
    district: str = "Center",
    premise_type: str = "apartments",
    price: int = 10000,
    rooms: int = 2,
    area: float = 45.5,
) -> dict:
    """Request body for POST /api/premises/new."""
    return {
        "premise_data": {
            "premise_type": premise_type,
            "description": "Test premise",
            "contact_number": "87770001122",
        },
        "address": {
            "street": "Test street",
            "city": city,
            "district": district,
            "house_number": 1,
        },
        "features": {"floor": 3, "area": area, "rooms": rooms, "price": price},
    }


async def register_and_login(client: AsyncClient, name: str) -> dict[str, str]:
    """Register ``name`` (email ``name@mail.com``) and return its auth headers.

    The cookie that sign-in sets is cleared, so every request in the tests
    is authenticated only by the headers it passes explicitly.
    """
    email = f"{name}@mail.com"
    await create_test_user(
        client,
        username=name,
        email=email,
        contact_number=f"8777{next(_phone_numbers):07d}",
    )
    token = await login_user(client, email=email)
    client.cookies.clear()
    return auth_header(token)


async def _set_premise_status(premise_id: str, status: str) -> None:
    """Write the status directly, through the session of the active client fixture."""
    async for session in app.dependency_overrides[get_db]():
        await session.execute(
            update(Premise).where(Premise.id == UUID(premise_id)).values(status=status)
        )
        await session.commit()


async def create_premise(
    client: AsyncClient, headers: dict, *, status: str = "available", **kwargs
) -> str:
    """Create a premise (see ``premise_payload`` for options) and return its id.

    The API creates premises as ``pending``, which search does not show, so the
    helper sets ``status`` afterwards.
    """
    resp = await client.post(
        "/api/premises/new", json=premise_payload(**kwargs), headers=headers
    )
    assert resp.status_code == 201, resp.text
    premise_id = resp.json()["id"]
    await _set_premise_status(premise_id, status)
    return premise_id


async def top_up(client: AsyncClient, headers: dict, amount: int) -> None:
    """Add ``amount`` to the user's balance through the API."""
    resp = await client.post(
        "/api/users/me/top-up", json={"sum": amount}, headers=headers
    )
    assert resp.status_code == 200, resp.text


async def get_balance(client: AsyncClient, headers: dict) -> Decimal:
    """Return the user's current balance from GET /api/users/me."""
    resp = await client.get("/api/users/me", headers=headers)
    assert resp.status_code == 200, resp.text
    return Decimal(resp.json()["balance"])


async def hold(
    client: AsyncClient,
    headers: dict,
    premise_id: str,
    date_from: date,
    date_to: date,
) -> Response:
    """POST /api/bookings: create a hold for the given dates."""
    return await client.post(
        "/api/bookings",
        json={
            "premise_id": premise_id,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
        },
        headers=headers,
    )
