"""Fill the site with test premises and photos.

Run from ``backend/app``: ``python -m scripts.seed``. Needs the environment
variables ``SEED_EMAIL``, ``SEED_PASSWORD`` and ``PIXABAY_API_KEY`` in addition
to the usual backend settings.

Safe to run again: existing premises are kept and only missing ones, and
missing photos, are added.
"""

import asyncio
import io
import logging
import os
import re
import sys
from collections.abc import Iterator
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from core.security import verify_password
from database import AsyncSessionFactory, engine
from fastapi import HTTPException, UploadFile
from models.premises_model import PremisePhoto
from models.users_model import User
from pydantic import ValidationError
from repositories.premises_repo import PremiseRepo, PremiseStatuses
from repositories.users_repo import Roles, UserRepo
from schemas.premises_scheme import AddressCreate, FeatureCreate, PremiseCreate
from schemas.users_scheme import UserCreate
from scripts.seed_data import LISTINGS, Listing
from services.photos_service import PhotoService
from services.users_service import UserService
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from utils.s3_utils import S3Storage, storage

logger = logging.getLogger("seed")

PIXABAY_URL = "https://pixabay.com/api/"
SEED_USERNAME = "seed_host"
SEED_PHONE = "+70000000000"  # not a real number
# How many different images to try for one photo before giving up.
MAX_CANDIDATES = 5
MAX_TRIES = 3
# Pixabay cannot exclude people, so images tagged with these words are skipped.
# fmt: off
PEOPLE_WORDS = frozenset((
    "adult", "baby", "barista", "boy", "bride", "businessman", "businesswoman", "child",
    "children", "couple", "crowd", "customer", "customers", "employee", "face",
    "family", "female", "girl", "groom", "guy", "human", "kid", "kids", "lady", "male",
    "man", "men", "model", "people", "person", "persons", "portrait", "selfie", "staff",
    "student", "students", "team", "teamwork", "woman", "women", "worker", "workers",
))
# fmt: on

SessionFactory = async_sessionmaker[AsyncSession]


class SeedError(Exception):
    """The script cannot continue. The message never contains secrets."""


class PixabayError(Exception):
    """A request failed. The message never contains the URL: it has the key."""


def photo_id(pixabay_id: int) -> UUID:
    """Return the fixed database id of a Pixabay image.

    Storing it as the photo's primary key records which images are in use, so
    a later run does not pick them again.
    """
    return uuid5(NAMESPACE_URL, f"https://pixabay.com/images/id-{pixabay_id}/")


class Pixabay:
    """Searches and downloads images. Results are kept for the whole run."""

    def __init__(self, client: httpx.AsyncClient, key: str):
        """Keep the HTTP client and the API key."""
        # httpx logs full URLs at INFO, and the search URL contains the key.
        for name in ("httpx", "httpcore"):
            logging.getLogger(name).setLevel(logging.WARNING)
        self._client = client
        self._key = key
        self._results: dict[str, Iterator[tuple[int, str]]] = {}

    async def candidates(self, query: str) -> Iterator[tuple[int, str]]:
        """Return the remaining ``(id, url)`` pairs of a search.

        The iterator is shared by all callers with the same query, so an image
        is offered only once. A failed search counts as an empty one.
        """
        if query not in self._results:
            try:
                hits = await self._search(query)
            except PixabayError as error:
                logger.warning("Search failed: query=%r, error=%s", query, error)
                hits = []
            self._results[query] = iter(hits)
        return self._results[query]

    async def _search(self, query: str) -> list[tuple[int, str]]:
        """Ask the API for photos and drop those tagged with people."""
        response = await self._get(
            PIXABAY_URL,
            {
                "key": self._key,
                "q": query,
                "image_type": "photo",
                "orientation": "horizontal",
                "safesearch": "true",
                "min_width": 1200,
                "per_page": 200,
            },
        )
        try:
            return [
                (int(hit["id"]), str(hit["largeImageURL"]))
                for hit in response.json()["hits"]
                if PEOPLE_WORDS.isdisjoint(re.findall(r"[a-z]+", hit["tags"].lower()))
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise PixabayError("unexpected answer") from None

    async def download(self, url: str) -> bytes:
        """Return the content of an image."""
        return (await self._get(url)).content

    async def _get(self, url: str, params: dict | None = None) -> httpx.Response:
        """GET with a few retries for network errors, 429 and 5xx."""
        for attempt in range(1, MAX_TRIES + 1):
            delay = float(attempt)
            try:
                response = await self._client.get(url, params=params)
            except (httpx.HTTPError, httpx.InvalidURL) as error:
                reason = type(error).__name__
            else:
                if response.is_success:
                    return response
                reason = f"HTTP {response.status_code}"
                if response.status_code == 429:
                    reset = response.headers.get("X-RateLimit-Reset", "")
                    delay = min(float(reset), 60) if reset.isdecimal() else 10
                elif response.status_code < 500:
                    break
            if attempt < MAX_TRIES:
                await asyncio.sleep(delay)
        raise PixabayError(reason)


async def get_owner(session: AsyncSession, email: str, password: str) -> UUID:
    """Return the id of the seed user, registering the account if needed.

    An existing account is used only if the password matches and it is a
    regular user, so a wrong email cannot fill somebody else's account.
    """
    repo = UserRepo(session)
    user = await repo.get_user_by_email(email)
    if user is not None:
        if not verify_password(password, user.password_hash):
            raise SeedError("SEED_EMAIL exists, but SEED_PASSWORD does not match.")
        if user.role != Roles.USER:
            raise SeedError("SEED_EMAIL belongs to an account with a special role.")
        return user.id

    try:
        data = UserCreate(
            username=SEED_USERNAME,
            email=email,
            contact_number=SEED_PHONE,
            password=password,
        )
    except ValidationError as error:
        # The full error would print the values.
        fields = ", ".join(str(e["loc"][0]) for e in error.errors())
        raise SeedError(f"Invalid seed account values: {fields}.") from None
    # The insert would fail, and the log would contain the row's values.
    if await session.scalar(select(User.id).where(User.contact_number == SEED_PHONE)):
        raise SeedError("The seed phone number belongs to another account.")
    try:
        user = await UserService(session).register(data)
    except HTTPException as error:
        raise SeedError(f"Seed user not created: {error.detail}.") from None
    logger.info("Seed user created")
    return user.id


async def create_missing_premises(
    session: AsyncSession, owner_id: UUID
) -> list[tuple[UUID, Listing]]:
    """Create the listings the owner does not have yet and approve them.

    A premise that was archived or rejected by hand keeps its status.
    """
    repo = PremiseRepo(session)
    existing = {
        (p.address.city, p.address.street, p.address.house_number): p
        for p in await repo.list_by_landlord(owner_id)
    }
    result = []
    created = 0
    for item in LISTINGS:
        premise = existing.get((item.city, item.street, str(item.house_number)))
        if premise is None:
            premise = await repo.create_premise(
                AddressCreate(
                    city=item.city,
                    district=item.district,
                    street=item.street,
                    house_number=item.house_number,
                ),
                FeatureCreate(
                    floor=item.floor,
                    area=item.area,
                    rooms=item.rooms,
                    price=Decimal(item.price),
                ),
                owner_id,
                PremiseCreate(
                    premise_type=item.premise_type,
                    description=item.description,
                    contact_number=SEED_PHONE,
                ),
            )
            created += 1
        # Also finishes a premise whose run stopped before the approval.
        if premise.status == PremiseStatuses.PENDING:
            await repo.update_premise_status_to_available(premise.id)
        result.append((premise.id, item))
    logger.info("Premises: created=%d, existing=%d", created, len(result) - created)
    return result


async def add_photo(
    session: AsyncSession,
    s3: S3Storage,
    pixabay: Pixabay,
    premise_id: UUID,
    owner_id: UUID,
    query: str,
    used: set[UUID],
) -> bool:
    """Add one unused photo to the premise. Return False if that failed."""
    tried = 0
    for pixabay_id, url in await pixabay.candidates(query):
        new_id = photo_id(pixabay_id)
        if new_id in used:
            continue
        tried += 1
        try:
            content = await pixabay.download(url)
            file = UploadFile(io.BytesIO(content), filename=f"{pixabay_id}.jpg")
            photo = await PhotoService(session, s3).add_premise_photo(
                premise_id, owner_id, file
            )
        except PixabayError as error:
            logger.warning("Download failed: image=%d, error=%s", pixabay_id, error)
        except HTTPException as error:
            logger.warning("Photo refused: image=%d, %s", pixabay_id, error.detail)
            if error.status_code not in (413, 415):
                return False  # not about this image, so another will not help
        else:
            used.add(new_id)
            photo.id = new_id
            await session.commit()
            return True
        if tried == MAX_CANDIDATES:
            break
    logger.warning("No photo found: query=%r, premise_id=%s", query, premise_id)
    return False


async def add_missing_photos(
    factory: SessionFactory,
    s3: S3Storage,
    pixabay: Pixabay,
    owner_id: UUID,
    premises: list[tuple[UUID, Listing]],
) -> int:
    """Fill every premise up to its planned photos. Return how many are missing."""
    async with factory() as session:
        used: set[UUID] = set()
        counts: dict[UUID, int] = {}
        for row_id, premise_id in await session.execute(
            select(PremisePhoto.id, PremisePhoto.premise_id)
        ):
            used.add(row_id)
            counts[premise_id] = counts.get(premise_id, 0) + 1

    added = missing = 0
    for premise_id, item in premises:
        todo = item.photos[counts.get(premise_id, 0) :]
        done = 0
        try:
            async with factory() as session:
                for query in todo:
                    # Stop at the first failure: the next run continues from the
                    # number of photos, so they must be added in order.
                    if not await add_photo(
                        session, s3, pixabay, premise_id, owner_id, query, used
                    ):
                        break
                    done += 1
        except SQLAlchemyError as error:
            logger.error(
                "Photo not saved: premise_id=%s, error=%s",
                premise_id,
                type(error).__name__,
            )
        added += done
        missing += len(todo) - done
    logger.info("Photos: added=%d, missing=%d", added, missing)
    return missing


async def seed(
    factory: SessionFactory,
    s3: S3Storage,
    client: httpx.AsyncClient,
    *,
    email: str,
    password: str,
    pixabay_key: str,
) -> int:
    """Create the user, premises and photos. Return the number of missing photos."""
    async with factory() as session:
        owner_id = await get_owner(session, email, password)
        premises = await create_missing_premises(session, owner_id)
    return await add_missing_photos(
        factory, s3, Pixabay(client, pixabay_key), owner_id, premises
    )


async def main() -> int:
    """Read the environment, run the seed and return the exit code."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    names = ("SEED_EMAIL", "SEED_PASSWORD", "PIXABAY_API_KEY")
    email, password, key = (os.environ.get(name, "") for name in names)
    unset = [name for name in names if not os.environ.get(name)]
    if unset:
        logger.error("Set these environment variables: %s", ", ".join(unset))
        return 1
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            missing = await seed(
                AsyncSessionFactory,
                storage,
                client,
                email=email,
                password=password,
                pixabay_key=key,
            )
    except SeedError as error:
        logger.error("%s", error)
        return 1
    except SQLAlchemyError as error:
        # The full error would contain the row's values.
        logger.error("Database error: %s", type(error).__name__)
        return 1
    finally:
        await engine.dispose()
    if missing:
        logger.warning("Run the script again to add the missing photos.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
