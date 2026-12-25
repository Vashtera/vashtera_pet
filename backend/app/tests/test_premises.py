"""Premises: search (filters, sorting, pagination, availability), histories, delete."""

from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from cache.redis import RedisCacheBackend, get_cache
from httpx import AsyncClient
from main import app
from models.premises_model import Premise
from sqlalchemy import update
from tests.helpers import (
    create_premise,
    hold,
    premise_payload,
    register_and_login,
    top_up,
)

D = date.today() + timedelta(days=10)


@dataclass
class Premises:
    landlord: dict[str, str]
    a: str  # Aktobe / Center / apartments / 10 000 / 2 rooms / 45 m2
    b: str  # Aktobe / North  / house      / 30 000 / 4 rooms / 120 m2
    c: str  # Almaty / Center / apartments / 20 000 / 1 room  / 30 m2


async def _three_premises(client: AsyncClient) -> Premises:
    """Create one landlord with the three premises described in ``Premises``."""
    landlord = await register_and_login(client, "landlord")
    a = await create_premise(client, landlord, price=10000, rooms=2, area=45)
    b = await create_premise(
        client,
        landlord,
        district="North",
        premise_type="house",
        price=30000,
        rooms=4,
        area=120,
    )
    c = await create_premise(
        client, landlord, city="Almaty", price=20000, rooms=1, area=30
    )
    return Premises(landlord, a, b, c)


async def _search(client: AsyncClient, headers: dict | None = None, **params) -> dict:
    """GET /api/premises with the given query parameters; assert 200."""
    resp = await client.get("/api/premises", params=params, headers=headers or {})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _ids(page: dict) -> set[str]:
    """IDs of the premises on a search page."""
    return {item["id"] for item in page["items"]}


@pytest.mark.anyio
async def test_search_without_filters_returns_everything(client, db_session):
    """No filters: every premise is returned."""
    p = await _three_premises(client)

    page = await _search(client)

    assert page["total"] == 3
    assert _ids(page) == {p.a, p.b, p.c}


@pytest.mark.anyio
@pytest.mark.parametrize("status", ["pending", "archived"])
@pytest.mark.parametrize("params", [{}, {"city": "Aktobe"}])
async def test_search_hides_unavailable_premises(client, db_session, status, params):
    """Pending and archived premises are not in the results or in the total."""
    landlord = await register_and_login(client, "landlord")
    visible = await create_premise(client, landlord)
    await create_premise(client, landlord, status=status)

    page = await _search(client, **params)

    assert page["total"] == 1
    assert _ids(page) == {visible}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"city": "aktobe "}, {"a", "b"}),  # case-insensitive, trimmed
        ({"district": "CENTER"}, {"a", "c"}),
        ({"premise_type": "house"}, {"b"}),
        ({"price_min": 15000}, {"b", "c"}),
        ({"price_max": 15000}, {"a"}),
        ({"price_min": 15000, "price_max": 25000}, {"c"}),
        ({"rooms_min": 2}, {"a", "b"}),
        ({"area_min": 40}, {"a", "b"}),
        ({"city": "Aktobe", "premise_type": "apartments"}, {"a"}),
    ],
)
async def test_search_filters(client, db_session, params, expected):
    """Each filter keeps exactly the matching premises."""
    p = await _three_premises(client)
    names = {p.a: "a", p.b: "b", p.c: "c"}

    page = await _search(client, **params)

    assert {names[i] for i in _ids(page)} == expected
    assert page["total"] == len(expected)


@pytest.mark.anyio
async def test_search_sorting(client, db_session):
    """Sorting by price in both directions."""
    p = await _three_premises(client)
    by_price_asc = await _search(client, sort="price", order="asc")
    by_price_desc = await _search(client, sort="price", order="desc")

    assert [i["id"] for i in by_price_asc["items"]] == [p.a, p.c, p.b]
    assert [i["id"] for i in by_price_desc["items"]] == [p.b, p.c, p.a]


@pytest.mark.anyio
async def test_search_rejects_sorting_by_views(client, db_session):
    """Views are not in the database any more, so they are not a sort option."""
    resp = await client.get("/api/premises", params={"sort": "views"})

    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["query", "sort"]


@pytest.mark.anyio
async def test_search_pagination(client, db_session):
    """limit/offset split the results; total counts all matches."""
    p = await _three_premises(client)

    first = await _search(client, sort="price", order="asc", limit=2, offset=0)
    second = await _search(client, sort="price", order="asc", limit=2, offset=2)

    assert [i["id"] for i in first["items"]] == [p.a, p.c]
    assert [i["id"] for i in second["items"]] == [p.b]
    assert first["total"] == second["total"] == 3
    assert (first["limit"], second["offset"]) == (2, 2)


@pytest.mark.anyio
async def test_search_availability(client, db_session):
    """A pending or confirmed booking hides the premise for overlapping dates."""
    p = await _three_premises(client)
    renter = await register_and_login(client, "renter")
    await top_up(client, renter, 100000)
    held = await hold(client, renter, p.a, D, D + timedelta(days=2))
    assert held.status_code == 201, held.text

    def dates(start: int, end: int) -> dict:
        """Query parameters for the stay from D+start to D+end."""
        return {
            "date_from": (D + timedelta(days=start)).isoformat(),
            "date_to": (D + timedelta(days=end)).isoformat(),
        }

    overlapping = await _search(client, **dates(1, 3))
    back_to_back = await _search(client, **dates(2, 4))
    assert p.a not in _ids(overlapping)
    assert _ids(back_to_back) == {p.a, p.b, p.c}

    # Paid (confirmed) bookings block too.
    await client.post(f"/api/bookings/{held.json()['id']}/pay", headers=renter)
    assert p.a not in _ids(await _search(client, **dates(0, 2)))

    # A cancelled booking frees the dates.
    await client.post(f"/api/bookings/{held.json()['id']}/cancel", headers=renter)
    assert p.a in _ids(await _search(client, **dates(0, 2)))


@pytest.mark.anyio
@pytest.mark.parametrize(
    "params",
    [
        {"date_from": D.isoformat()},  # only one date
        {"date_from": D.isoformat(), "date_to": D.isoformat()},  # zero nights
        {"price_min": 500, "price_max": 100},
    ],
)
async def test_search_rejects_invalid_parameters(client, db_session, params):
    """Inconsistent dates or prices give 400."""
    resp = await client.get("/api/premises", params=params)
    assert resp.status_code == 400, resp.text


@pytest.mark.anyio
async def test_search_limit_is_capped(client, db_session):
    """A page has at most 50 items (422 above that)."""
    resp = await client.get("/api/premises", params={"limit": 51})
    assert resp.status_code == 422


@pytest.mark.anyio
async def test_search_history(client, db_session, test_cache):
    """Searches of logged-in users are saved without duplicates, last 5 only."""
    user = await register_and_login(client, "user")

    await _search(client, user, city="Aktobe")
    await _search(client, user, city="aktobe ")  # same search after normalizing
    await _search(client, user)  # no filters: not saved
    await _search(client, user, limit=5)  # pagination only: not saved
    history = (await client.get("/api/users/me/search-history", headers=user)).json()
    assert len(history) == 1
    assert history[0]["city"] == "aktobe"
    assert "limit" not in history[0]

    for price in (1, 2, 3, 4, 5):
        await _search(client, user, price_min=price)
    history = (await client.get("/api/users/me/search-history", headers=user)).json()
    assert [h["price_min"] for h in history] == ["5", "4", "3", "2", "1"]

    # Guests have no history.
    client.cookies.clear()
    keys_before = await test_cache.redis.dbsize()
    await _search(client, city="Almaty")
    assert await test_cache.redis.dbsize() == keys_before


@pytest.mark.anyio
async def test_viewing_history(client, db_session, test_cache):
    """Viewed premises: newest first, a re-view moves to the top, last 5 only."""
    p = await _three_premises(client)
    user = await register_and_login(client, "user")

    for premise_id in (p.a, p.b, p.a):
        resp = await client.get(f"/api/premises/{premise_id}", headers=user)
        assert resp.status_code == 200, resp.text
    viewed = (await client.get("/api/users/me/viewed", headers=user)).json()
    assert [v["id"] for v in viewed] == [p.a, p.b]

    more = [await create_premise(client, p.landlord) for _ in range(4)]
    for premise_id in more:
        await client.get(f"/api/premises/{premise_id}", headers=user)
    viewed = (await client.get("/api/users/me/viewed", headers=user)).json()
    assert [v["id"] for v in viewed] == [*reversed(more), p.a]


async def _open(
    client: AsyncClient, premise_id: str, headers: dict | None = None
) -> int:
    """Open a premise page and return the number of views it shows."""
    resp = await client.get(f"/api/premises/{premise_id}", headers=headers or {})
    assert resp.status_code == 200, resp.text
    return resp.json()["views"]


@pytest.mark.anyio
async def test_guest_views_are_counted_on_every_open(client, db_session):
    """Each open by a guest adds one view, only to the opened premise."""
    p = await _three_premises(client)

    assert [await _open(client, p.a) for _ in range(3)] == [1, 2, 3]
    assert await _open(client, p.b) == 1


@pytest.mark.anyio
async def test_user_view_is_counted_once_while_in_history(client, db_session):
    """A repeat visit is not counted, but still shows the current number."""
    p = await _three_premises(client)
    ann = await register_and_login(client, "ann")
    bob = await register_and_login(client, "bob")

    assert await _open(client, p.a, ann) == 1
    assert await _open(client, p.a, ann) == 1
    assert await _open(client, p.a, bob) == 2  # another user has a separate history
    assert await _open(client, p.a) == 3
    # The premise comes from Ann's history, the number does not.
    assert await _open(client, p.a, ann) == 3


@pytest.mark.anyio
async def test_user_view_counts_again_after_leaving_history(client, db_session):
    """The history keeps five premises. After five others the first is new again."""
    p = await _three_premises(client)
    user = await register_and_login(client, "user")
    others = [await create_premise(client, p.landlord) for _ in range(5)]

    assert await _open(client, p.a, user) == 1
    for premise_id in others:
        await _open(client, premise_id, user)

    assert await _open(client, p.a, user) == 2


@pytest.mark.anyio
async def test_missing_premise_is_not_counted(client, db_session, test_cache):
    """A 404 leaves no counter behind."""
    resp = await client.get(f"/api/premises/{uuid4()}")

    assert resp.status_code == 404
    assert await test_cache.redis.keys("views:*") == []


@pytest.mark.anyio
async def test_all_premise_lists_show_views(client, db_session):
    """Search, my premises, viewed history and bookings show the Redis counter."""
    p = await _three_premises(client)
    user = await register_and_login(client, "user")
    await _open(client, p.a, user)
    await _open(client, p.a)
    booking = await hold(client, user, p.a, D, D + timedelta(days=2))

    async def get(path: str, headers: dict):
        return (await client.get(path, headers=headers)).json()

    search = {i["id"]: i["views"] for i in (await _search(client))["items"]}
    mine = {
        i["id"]: i["views"] for i in await get("/api/users/me/premises", p.landlord)
    }
    assert search == mine == {p.a: 2, p.b: 0, p.c: 0}
    assert [i["views"] for i in await get("/api/users/me/viewed", user)] == [2]
    assert booking.json()["premise"]["views"] == 2
    renter_list = await get("/api/users/me/bookings", user)
    landlord_list = await get("/api/users/me/premises/bookings", p.landlord)
    assert renter_list[0]["premise"]["views"] == 2
    assert landlord_list[0]["premise"]["views"] == 2


@pytest.mark.anyio
async def test_search_and_histories_work_when_redis_is_down(client, db_session):
    """Without Redis, search and premise pages work; histories are empty."""
    p = await _three_premises(client)
    user = await register_and_login(client, "user")
    app.dependency_overrides[get_cache] = lambda: RedisCacheBackend(
        "redis://127.0.0.1:1/0"  # nothing listens on port 1
    )

    page = await _search(client, user, city="Aktobe")
    view = await client.get(f"/api/premises/{p.a}", headers=user)
    history = await client.get("/api/users/me/search-history", headers=user)
    viewed = await client.get("/api/users/me/viewed", headers=user)

    assert page["total"] == 2
    assert view.status_code == 200
    assert view.json()["views"] == 0
    assert {item["views"] for item in page["items"]} == {0}
    assert history.json() == [] and viewed.json() == []


@pytest.mark.anyio
async def test_delete_premise_without_bookings(client, db_session):
    """A premise without bookings can be deleted."""
    p = await _three_premises(client)

    resp = await client.delete(f"/api/premises/{p.a}", headers=p.landlord)

    assert resp.status_code == 204, resp.text
    assert (await client.get(f"/api/premises/{p.a}")).status_code == 404


@pytest.mark.anyio
async def test_delete_premise_with_bookings_is_rejected(client, db_session):
    """A premise with bookings cannot be deleted (409)."""
    p = await _three_premises(client)
    renter = await register_and_login(client, "renter")
    assert (
        await hold(client, renter, p.a, D, D + timedelta(days=1))
    ).status_code == 201

    resp = await client.delete(f"/api/premises/{p.a}", headers=p.landlord)

    assert resp.status_code == 409, resp.text
    assert (await client.get(f"/api/premises/{p.a}")).status_code == 200


@pytest.mark.anyio
@pytest.mark.parametrize("missing", ["null", "absent", "empty"])
async def test_create_premise_requires_house_number(client: AsyncClient, missing: str):
    """No house number is a 422 on that field, not a NOT NULL error from the DB."""
    landlord = await register_and_login(client, "landlord")
    payload = premise_payload()
    if missing == "absent":
        del payload["address"]["house_number"]
    else:
        payload["address"]["house_number"] = None if missing == "null" else ""

    resp = await client.post("/api/premises/new", json=payload, headers=landlord)

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"][0]["loc"] == ["body", "address", "house_number"]


@pytest.mark.anyio
async def test_archived_status_is_shown_everywhere(client, db_session):
    """A premise archived after it was viewed is not shown with its old status."""
    landlord = await register_and_login(client, "landlord")
    user = await register_and_login(client, "user")
    premise_id = await create_premise(client, landlord)
    await _open(client, premise_id, user)  # saves a copy in the viewing history
    await hold(client, user, premise_id, D, D + timedelta(days=2))
    await db_session.execute(
        update(Premise).where(Premise.id == UUID(premise_id)).values(status="archived")
    )
    await db_session.commit()

    async def get(path: str, headers: dict):
        return (await client.get(path, headers=headers)).json()

    assert (await get(f"/api/premises/{premise_id}", user))["status"] == "archived"
    for path, headers in (
        ("/api/users/me/viewed", user),
        ("/api/users/me/premises", landlord),
    ):
        assert [p["status"] for p in await get(path, headers)] == ["archived"]
    [booking] = await get("/api/users/me/bookings", user)
    assert booking["premise"]["status"] == "archived"
