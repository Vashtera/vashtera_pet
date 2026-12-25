"""The seed script. Pixabay is a mock transport and S3 is the in-memory fake."""

import logging
from collections import Counter

import httpx
import pytest
from main import app
from models.premises_model import Premise, PremisePhoto
from models.users_model import User
from scripts import seed as seed_module
from scripts.seed import SeedError, photo_id, seed
from scripts.seed_data import LISTINGS
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from tests.helpers import register_and_login
from tests.test_photos import make_image
from utils.s3_utils import get_storage

PHOTO_COUNT = sum(len(item.photos) for item in LISTINGS)
SECRETS = {"password": "seed-test-password", "pixabay_key": "pixabay-test-key"}


class FakePixabay:
    """Answers every search with the same images, as overlapping searches do."""

    def __init__(self) -> None:
        self.broken: set[int] = set()
        self.search_status = 200
        self.searches = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Handle one request of the script."""
        if request.url.path == "/api/":
            self.searches += 1
            hits = [
                {
                    "id": n,
                    "tags": "room, young woman" if n == 1 else "room, sofa",
                    "largeImageURL": f"https://pixabay.com/get/{n}.jpg",
                }
                for n in range(1, 151)
            ]
            return httpx.Response(self.search_status, json={"hits": hits})
        number = int(request.url.path.split("/")[-1].removesuffix(".jpg"))
        if number in self.broken:
            return httpx.Response(404)
        return httpx.Response(200, content=make_image())


@pytest.fixture
def pixabay(monkeypatch):
    """The fake API, without waiting between retries."""

    async def no_sleep(_delay: float) -> None:
        return None

    monkeypatch.setattr(seed_module.asyncio, "sleep", no_sleep)
    return FakePixabay()


@pytest.fixture
def run(test_engine, fake_s3, pixabay):
    """Run the seed against the test database."""
    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def _run(**overrides) -> int:
        values = {"email": "seed@mail.com", **SECRETS, **overrides}
        async with httpx.AsyncClient(transport=httpx.MockTransport(pixabay)) as http:
            return await seed(
                factory, app.dependency_overrides[get_storage](), http, **values
            )

    return _run


async def count(session, model) -> int:
    """Return the number of rows of a table."""
    return await session.scalar(select(func.count()).select_from(model))


@pytest.mark.anyio
async def test_listings():
    """Five premises per city, unique texts and addresses, 2-3 photos each."""
    assert Counter(item.city for item in LISTINGS) == dict.fromkeys(
        ("Aktobe", "Astana", "Kostanay", "Almaty", "Aktau", "Atyrau", "Uralsk"), 5
    )
    assert len({item.description for item in LISTINGS}) == 35
    assert len({(i.city, i.street, i.house_number) for i in LISTINGS}) == 35
    assert {len(item.photos) for item in LISTINGS} == {2, 3}
    assert PHOTO_COUNT == 80


@pytest.mark.anyio
async def test_seed_twice_creates_everything_once(
    run, client, db_session, fake_s3, pixabay, caplog
):
    """The second run changes nothing and does not call Pixabay."""
    for name in ("", "seed", "httpx"):
        caplog.set_level(logging.INFO, logger=name)
    assert await run() == 0
    searches = pixabay.searches
    assert await run() == 0

    assert pixabay.searches == searches
    assert await count(db_session, Premise) == 35
    assert await count(db_session, PremisePhoto) == len(fake_s3.objects) == PHOTO_COUNT
    [user] = (await db_session.scalars(select(User))).all()
    assert user.role == "user"
    page = (await client.get("/api/premises", params={"city": "Uralsk"})).json()
    assert page["total"] == 5  # search shows only available premises
    ids = set(await db_session.scalars(select(PremisePhoto.id)))
    assert photo_id(1) not in ids  # tagged with a person
    assert ids <= {photo_id(n) for n in range(2, 151)}
    assert not any(secret in caplog.text for secret in SECRETS.values())


@pytest.mark.anyio
async def test_failed_download_uses_another_image(run, db_session, pixabay):
    """Broken images are skipped and all premises still get their photos."""
    pixabay.broken = {2, 3, 40}
    assert await run() == 0
    assert await count(db_session, PremisePhoto) == PHOTO_COUNT


@pytest.mark.anyio
@pytest.mark.parametrize("failure", ["pixabay", "s3"])
async def test_next_run_adds_missing_photos(
    run, db_session, pixabay, fake_s3, failure
):
    """An outage leaves premises without photos; the next run adds them."""
    pixabay.search_status = 400 if failure == "pixabay" else 200
    fake_s3.fail_put = failure == "s3"
    assert await run() == PHOTO_COUNT
    assert await count(db_session, Premise) == 35

    pixabay.search_status = 200
    fake_s3.fail_put = False
    assert await run() == 0
    assert await count(db_session, Premise) == 35
    assert await count(db_session, PremisePhoto) == PHOTO_COUNT


@pytest.mark.anyio
async def test_account_is_not_taken_over(run, client, db_session):
    """An existing account with another password stops the script."""
    await register_and_login(client, "seed")
    with pytest.raises(SeedError, match="does not match"):
        await run()
    assert await count(db_session, Premise) == 0


@pytest.mark.anyio
async def test_invalid_password_is_not_printed(run, db_session):
    """Validation errors name the field, not its value."""
    with pytest.raises(SeedError) as error:
        await run(password="short")
    assert "password" in str(error.value)
    assert "short" not in str(error.value)
