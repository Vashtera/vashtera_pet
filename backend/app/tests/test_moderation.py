"""Moderation: the list of pending premises, approve and reject."""

import pytest
from models.users_model import User
from sqlalchemy import update
from tests.helpers import create_premise, register_and_login

PENDING = "/api/premises/pending"


async def _login_with_role(client, db_session, role: str) -> dict[str, str]:
    """Register a user named after the role and give them that role."""
    headers = await register_and_login(client, role)
    await db_session.execute(
        update(User).where(User.username == role).values(role=role)
    )
    await db_session.commit()
    return headers


async def _moderate(client, headers: dict, premise_id: str, action: str):
    """PATCH the approve or reject endpoint."""
    return await client.patch(
        f"/api/premises/moderator/premises/{premise_id}/{action}", headers=headers
    )


async def _status(client, premise_id: str) -> str:
    return (await client.get(f"/api/premises/{premise_id}")).json()["status"]


@pytest.mark.anyio
async def test_pending_list_is_oldest_first_and_paginated(client, db_session):
    """Only pending premises are listed; the total does not depend on the page."""
    moderator = await _login_with_role(client, db_session, "moderator")
    landlord = await register_and_login(client, "landlord")
    first, second, third = [
        await create_premise(client, landlord, status="pending") for _ in range(3)
    ]
    for status in ("available", "archived", "cancelled"):
        await create_premise(client, landlord, status=status)

    page = (await client.get(PENDING, headers=moderator)).json()
    assert [p["id"] for p in page["items"]] == [first, second, third]
    assert (page["total"], page["limit"], page["offset"]) == (3, 20, 0)
    assert page["items"][0]["landlord"]["username"] == "landlord"

    page = (
        await client.get(PENDING, params={"limit": 1, "offset": 1}, headers=moderator)
    ).json()
    assert [p["id"] for p in page["items"]] == [second]
    assert page["total"] == 3


@pytest.mark.anyio
async def test_pending_list_is_for_moderators_only(client, db_session):
    """Guests get 401; users and admins get 403, like on approve and reject."""
    assert (await client.get(PENDING)).status_code == 401
    for role in ("user", "admin"):
        headers = await _login_with_role(client, db_session, role)
        assert (await client.get(PENDING, headers=headers)).status_code == 403


@pytest.mark.anyio
@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"offset": -1}])
async def test_pending_list_validates_the_page(client, db_session, params):
    moderator = await _login_with_role(client, db_session, "moderator")
    resp = await client.get(PENDING, params=params, headers=moderator)
    assert resp.status_code == 422


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("action", "result"), [("approve", "available"), ("reject", "cancelled")]
)
async def test_moderation_changes_a_pending_premise(client, db_session, action, result):
    """The premise gets its new status and leaves the list."""
    moderator = await _login_with_role(client, db_session, "moderator")
    landlord = await register_and_login(client, "landlord")
    premise_id = await create_premise(client, landlord, status="pending")

    resp = await _moderate(client, moderator, premise_id, action)

    assert resp.status_code == 200, resp.text
    assert await _status(client, premise_id) == result
    assert (await client.get(PENDING, headers=moderator)).json()["total"] == 0


@pytest.mark.anyio
@pytest.mark.parametrize("action", ["approve", "reject"])
@pytest.mark.parametrize("status", ["available", "cancelled", "archived"])
async def test_moderation_of_a_not_pending_premise_is_409(
    client, db_session, action, status
):
    """A premise that somebody already handled keeps its status."""
    moderator = await _login_with_role(client, db_session, "moderator")
    landlord = await register_and_login(client, "landlord")
    premise_id = await create_premise(client, landlord, status=status)

    resp = await _moderate(client, moderator, premise_id, action)

    assert resp.status_code == 409
    assert resp.json()["detail"] == "This premise is no longer awaiting approval."
    assert await _status(client, premise_id) == status


@pytest.mark.anyio
async def test_me_shows_the_role(client, db_session):
    user = await register_and_login(client, "landlord")
    moderator = await _login_with_role(client, db_session, "moderator")
    for headers, role in ((user, "user"), (moderator, "moderator")):
        me = (await client.get("/api/users/me", headers=headers)).json()
        assert me["role"] == role
