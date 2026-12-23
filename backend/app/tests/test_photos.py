"""Photos: premise photos and avatars. S3 is always the in-memory fake."""

import io
import json
import logging
import threading
from datetime import date, timedelta
from uuid import uuid4

import anyio
import pytest
from core.config import settings
from PIL import Image
from sqlalchemy import text
from tests.helpers import create_premise, hold, register_and_login
from utils import image_utils

BASE_URL = "https://test-bucket.s3.eu-north-1.amazonaws.com"
ORIENTATION, GPS_INFO = 0x0112, 0x8825


def make_image(
    fmt: str = "JPEG",
    size: tuple[int, int] = (60, 40),
    mode: str = "RGB",
    **save_options,
) -> bytes:
    """Return the bytes of a plain test image."""
    output = io.BytesIO()
    Image.new(mode, size).save(output, fmt, **save_options)
    return output.getvalue()


async def upload(client, premise_id, headers, data=None, name="photo.jpg"):
    """POST a photo of the premise."""
    return await client.post(
        f"/api/premises/{premise_id}/photos",
        files={"file": (name, make_image() if data is None else data, "image/jpeg")},
        headers=headers,
    )


async def put_avatar(client, headers, data=None):
    """PUT the avatar of the user."""
    return await client.put(
        "/api/users/me/avatar",
        files={"file": ("me.jpg", make_image() if data is None else data)},
        headers=headers,
    )


async def photos_of(client, premise_id, headers=None) -> list[dict]:
    """Return the photos shown on the premise page."""
    resp = await client.get(f"/api/premises/{premise_id}", headers=headers or {})
    assert resp.status_code == 200, resp.text
    return resp.json()["photos"]


def stored_image(fake_s3, key: str) -> Image.Image:
    """Open an uploaded object as an image."""
    return Image.open(io.BytesIO(fake_s3.objects[key]["Body"]))


@pytest.fixture
async def owned(client, db_session):
    """A landlord's headers and the id of their premise."""
    landlord = await register_and_login(client, "landlord")
    return landlord, await create_premise(client, landlord)


# --- premise photos


@pytest.mark.anyio
async def test_upload_stores_file_and_shows_it_everywhere(client, owned, fake_s3):
    """The object has a server-made name and every premise response links to it."""
    landlord, premise_id = owned
    renter = await register_and_login(client, "renter")

    first = await upload(client, premise_id, landlord, name="../../evil.php")
    second = await upload(client, premise_id, landlord)

    assert first.status_code == second.status_code == 201, first.text
    expected = [first.json(), second.json()]  # the first upload is the cover
    [key, _] = fake_s3.objects
    assert first.json()["url"] == f"{BASE_URL}/{key}"
    assert key.startswith("premise_photos/") and key.endswith(".webp")
    assert "evil" not in key
    assert fake_s3.objects[key]["ContentType"] == "image/webp"

    day = date.today() + timedelta(days=10)
    booking = await hold(client, renter, premise_id, day, day + timedelta(days=1))
    search = (await client.get("/api/premises")).json()["items"]
    mine = (await client.get("/api/users/me/premises", headers=landlord)).json()
    assert await photos_of(client, premise_id) == expected
    assert search[0]["photos"] == mine[0]["photos"] == expected
    assert booking.json()["premise"]["photos"] == expected


@pytest.mark.anyio
async def test_only_the_owner_changes_photos(client, owned, fake_s3):
    """Guests get 401 and other users 403, and nothing is stored or deleted."""
    landlord, premise_id = owned
    other = await register_and_login(client, "other")
    photo = (await upload(client, premise_id, landlord)).json()
    path = f"/api/premises/{premise_id}/photos/{photo['id']}"

    assert (await upload(client, premise_id, {})).status_code == 401
    assert (await upload(client, premise_id, other)).status_code == 403
    assert (await client.delete(path)).status_code == 401
    assert (await client.delete(path, headers=other)).status_code == 403
    assert (await upload(client, uuid4(), landlord)).status_code == 404

    assert len(fake_s3.objects) == 1
    assert await photos_of(client, premise_id) == [photo]


@pytest.mark.anyio
async def test_photo_of_another_premise_is_not_found(client, owned, fake_s3):
    """A photo id works only together with its own premise."""
    landlord, premise_id = owned
    second = await create_premise(client, landlord)
    photo = (await upload(client, premise_id, landlord)).json()

    resp = await client.delete(
        f"/api/premises/{second}/photos/{photo['id']}", headers=landlord
    )

    assert resp.status_code == 404
    assert len(fake_s3.objects) == 1


@pytest.mark.anyio
async def test_delete_removes_row_and_object(client, owned, fake_s3):
    """After deleting the cover, the next photo takes its place."""
    landlord, premise_id = owned
    first = (await upload(client, premise_id, landlord)).json()
    second = (await upload(client, premise_id, landlord)).json()
    path = f"/api/premises/{premise_id}/photos/{first['id']}"

    assert (await client.delete(path, headers=landlord)).status_code == 204
    assert (await client.delete(path, headers=landlord)).status_code == 404

    assert await photos_of(client, premise_id) == [second]
    assert [f"{BASE_URL}/{key}" for key in fake_s3.objects] == [second["url"]]


@pytest.mark.anyio
async def test_photo_limit(client, owned, fake_s3, monkeypatch):
    """Over the limit: 409, and no object is left in S3."""
    monkeypatch.setattr(settings, "max_photos_per_premise", 2)
    landlord, premise_id = owned

    statuses = [
        (await upload(client, premise_id, landlord)).status_code for _ in range(3)
    ]

    assert statuses == [201, 201, 409]
    assert len(fake_s3.objects) == 2


@pytest.mark.anyio
async def test_parallel_uploads_respect_the_limit(
    concurrent_client, fake_s3, monkeypatch
):
    """Five uploads race for two places: two win, the others leave no objects."""
    monkeypatch.setattr(settings, "max_photos_per_premise", 2)
    client = concurrent_client
    landlord = await register_and_login(client, "landlord")
    premise_id = await create_premise(client, landlord)
    statuses: list[int] = []

    async def one() -> None:
        statuses.append((await upload(client, premise_id, landlord)).status_code)

    async with anyio.create_task_group() as tasks:
        for _ in range(5):
            tasks.start_soon(one)

    assert sorted(statuses) == [201, 201, 409, 409, 409]
    assert len(fake_s3.objects) == 2
    assert len(await photos_of(client, premise_id)) == 2


@pytest.mark.anyio
async def test_deleting_a_premise_deletes_its_photos(
    client, owned, fake_s3, db_session
):
    """The rows go with the premise, and the objects are removed from S3."""
    landlord, premise_id = owned
    other = await create_premise(client, landlord)
    await upload(client, premise_id, landlord)
    kept = (await upload(client, other, landlord)).json()

    resp = await client.delete(f"/api/premises/{premise_id}", headers=landlord)

    assert resp.status_code == 204
    assert await db_session.scalar(text("SELECT count(*) FROM premise_photos")) == 1
    assert [f"{BASE_URL}/{key}" for key in fake_s3.objects] == [kept["url"]]


@pytest.mark.anyio
async def test_booked_premise_keeps_its_photos(client, owned, fake_s3):
    """A refused premise delete does not touch S3."""
    landlord, premise_id = owned
    renter = await register_and_login(client, "renter")
    await upload(client, premise_id, landlord)
    day = date.today() + timedelta(days=10)
    await hold(client, renter, premise_id, day, day + timedelta(days=1))

    resp = await client.delete(f"/api/premises/{premise_id}", headers=landlord)

    assert resp.status_code == 409
    assert len(fake_s3.objects) == 1


@pytest.mark.anyio
async def test_viewing_history_shows_current_photos(client, owned, test_cache):
    """Photos added or deleted after a visit are right on the next visit."""
    landlord, premise_id = owned
    user = await register_and_login(client, "user")
    old = (await upload(client, premise_id, landlord)).json()
    assert await photos_of(client, premise_id, user) == [old]

    await client.delete(
        f"/api/premises/{premise_id}/photos/{old['id']}", headers=landlord
    )
    new = (await upload(client, premise_id, landlord)).json()

    assert await photos_of(client, premise_id, user) == [new]
    viewed = (await client.get("/api/users/me/viewed", headers=user)).json()
    assert [v["photos"] for v in viewed] == [[new]]


@pytest.mark.anyio
async def test_history_entry_from_before_photos_is_not_duplicated(
    client, owned, test_cache
):
    """Entries saved by the previous version still work and are replaced."""
    _, premise_id = owned
    user = await register_and_login(client, "user")
    await photos_of(client, premise_id, user)
    [key] = await test_cache.redis.keys("viewing:history:*")
    entry = json.loads(await test_cache.redis.lpop(key))
    del entry["photos"]
    entry["feature"]["image"] = None
    await test_cache.redis.lpush(key, json.dumps(entry))

    assert await photos_of(client, premise_id, user) == []

    assert await test_cache.redis.llen(key) == 1


# --- failures


@pytest.mark.anyio
async def test_s3_failure_saves_nothing(client, owned, fake_s3):
    """If S3 refuses the file: 502 and no photo in the database."""
    landlord, premise_id = owned
    fake_s3.fail_put = True

    resp = await upload(client, premise_id, landlord)

    assert resp.status_code == 502
    assert "AccessDenied" not in resp.text
    assert await photos_of(client, premise_id) == []


@pytest.mark.anyio
@pytest.mark.parametrize("target", ["premise", "avatar"])
async def test_db_failure_leaves_no_orphan(
    client, owned, fake_s3, db_session, monkeypatch, target
):
    """If the commit fails after the upload, the new object is deleted again."""
    landlord, premise_id = owned
    real_commit = db_session.commit

    async def failing_commit() -> None:
        if fake_s3.objects:  # only the commit that follows the upload
            raise RuntimeError("database is gone")
        await real_commit()

    monkeypatch.setattr(db_session, "commit", failing_commit)
    with pytest.raises(RuntimeError, match="database is gone"):
        if target == "premise":
            await upload(client, premise_id, landlord)
        else:
            await put_avatar(client, landlord)
    monkeypatch.undo()

    assert fake_s3.objects == {}
    assert await photos_of(client, premise_id) == []


@pytest.mark.anyio
async def test_failed_s3_delete_is_logged(client, owned, fake_s3, caplog):
    """The photo is gone for users, and the log names the orphan object."""
    landlord, premise_id = owned
    photo = (await upload(client, premise_id, landlord)).json()
    [key] = fake_s3.objects
    fake_s3.fail_delete = True

    with caplog.at_level(logging.ERROR):
        resp = await client.delete(
            f"/api/premises/{premise_id}/photos/{photo['id']}", headers=landlord
        )

    assert resp.status_code == 204
    assert await photos_of(client, premise_id) == []
    assert key in caplog.text


# --- file checks


@pytest.mark.anyio
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>",
        b"\xff\xd8\xff\xe0 not really a jpeg",
        make_image()[:-200],
        make_image("GIF"),
    ],
    ids=["empty", "svg", "fake-jpeg", "truncated", "gif"],
)
async def test_content_is_checked_not_the_name(client, owned, fake_s3, data):
    """The name and type say JPEG, the content does not: 415."""
    landlord, premise_id = owned

    resp = await upload(client, premise_id, landlord, data)

    assert resp.status_code == 415, resp.text
    assert fake_s3.objects == {}


@pytest.mark.anyio
async def test_file_size_limit(client, owned, fake_s3, monkeypatch):
    """A file of exactly the limit is accepted, one byte more is not."""
    landlord, premise_id = owned
    data = make_image()
    monkeypatch.setattr(settings, "max_uploads_bytes", len(data))

    assert (await upload(client, premise_id, landlord, data)).status_code == 201
    too_big = await upload(client, premise_id, landlord, data + b"\0")

    assert too_big.status_code == 413
    assert len(fake_s3.objects) == 1


@pytest.mark.anyio
async def test_pixel_limit(client, owned, fake_s3, monkeypatch):
    """A small file with a huge picture inside is refused."""
    monkeypatch.setattr(image_utils, "MAX_PIXELS", 60 * 40 - 1)
    landlord, premise_id = owned

    assert (await upload(client, premise_id, landlord)).status_code == 413
    assert fake_s3.objects == {}


@pytest.mark.anyio
async def test_metadata_is_removed_and_rotation_applied(client, owned, fake_s3):
    """No EXIF, GPS or comment is stored. A sideways photo is turned upright."""
    landlord, premise_id = owned
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # rotate by 90 degrees to view
    exif[0x010F] = "SecretCamera"
    exif.get_ifd(GPS_INFO)[1] = "N"
    data = make_image(size=(60, 40), exif=exif, comment=b"SecretComment")
    assert b"SecretCamera" in data and b"SecretComment" in data

    await upload(client, premise_id, landlord, data)

    [key] = fake_s3.objects
    body = fake_s3.objects[key]["Body"]
    assert b"Secret" not in body and b"EXIF" not in body.upper()
    assert stored_image(fake_s3, key).size == (40, 60)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("fmt", "mode", "stored_mode"),
    [
        ("PNG", "RGBA", "RGBA"),  # transparency is kept
        ("PNG", "P", "RGB"),
        ("PNG", "L", "RGB"),
        ("JPEG", "CMYK", "RGB"),
        ("WEBP", "RGB", "RGB"),
    ],
)
async def test_image_kinds(client, owned, fake_s3, fmt, mode, stored_mode):
    """Every allowed format and colour mode is stored as WebP."""
    landlord, premise_id = owned

    resp = await upload(client, premise_id, landlord, make_image(fmt, mode=mode))

    assert resp.status_code == 201, resp.text
    [key] = fake_s3.objects
    image = stored_image(fake_s3, key)
    assert (image.format, image.mode) == ("WEBP", stored_mode)


@pytest.mark.anyio
async def test_large_photo_is_scaled_down(client, owned, fake_s3):
    """The longer side is at most 2000 pixels, with the same proportions."""
    landlord, premise_id = owned

    await upload(client, premise_id, landlord, make_image(size=(5000, 2500)))

    [key] = fake_s3.objects
    assert stored_image(fake_s3, key).size == (2000, 1000)


@pytest.mark.anyio
async def test_slow_work_is_off_the_event_loop(client, owned, fake_s3, monkeypatch):
    """Decoding and the S3 calls run in worker threads."""
    landlord, premise_id = owned
    threads: dict[str, int] = {}

    def record(name, function):
        def wrapper(*args, **kwargs):
            threads[name] = threading.get_ident()
            return function(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(
        image_utils, "_reencode", record("image", image_utils._reencode)
    )
    monkeypatch.setattr(fake_s3, "put_object", record("put", fake_s3.put_object))
    monkeypatch.setattr(fake_s3, "delete_object", record("del", fake_s3.delete_object))
    photo = (await upload(client, premise_id, landlord)).json()
    await client.delete(
        f"/api/premises/{premise_id}/photos/{photo['id']}", headers=landlord
    )

    assert set(threads) == {"image", "put", "del"}
    assert threading.get_ident() not in threads.values()


# --- avatar


@pytest.mark.anyio
async def test_avatar_replace_and_delete(client, db_session, fake_s3):
    """Replacing deletes the old object, deleting removes the last one."""
    user = await register_and_login(client, "user")

    first = await put_avatar(client, user, make_image(size=(1000, 500)))
    [old_key] = fake_s3.objects
    assert first.status_code == 200, first.text
    assert first.json()["image_path"] == f"{BASE_URL}/{old_key}"
    assert old_key.startswith("profile_pics/")
    assert stored_image(fake_s3, old_key).size == (512, 256)

    second = await put_avatar(client, user)
    [new_key] = fake_s3.objects
    assert new_key != old_key
    me = (await client.get("/api/users/me", headers=user)).json()
    assert me["image_path"] == second.json()["image_path"] == f"{BASE_URL}/{new_key}"

    for _ in range(2):  # deleting twice is fine
        resp = await client.delete("/api/users/me/avatar", headers=user)
        assert resp.status_code == 204
    assert fake_s3.objects == {}
    me = (await client.get("/api/users/me", headers=user)).json()
    assert me["image_file"] is None


@pytest.mark.anyio
async def test_avatar_changes_only_the_current_user(client, db_session, fake_s3):
    """Guests get 401. One user's avatar does not touch another's."""
    ann = await register_and_login(client, "ann")
    bob = await register_and_login(client, "bob")

    assert (await put_avatar(client, {})).status_code == 401
    assert (await client.delete("/api/users/me/avatar")).status_code == 401
    await put_avatar(client, ann)
    await client.delete("/api/users/me/avatar", headers=bob)

    assert len(fake_s3.objects) == 1
    assert (await client.get("/api/users/me", headers=bob)).json()["image_file"] is None


@pytest.mark.anyio
async def test_failed_avatar_upload_keeps_the_old_one(client, db_session, fake_s3):
    """A refused file or an S3 error leaves the current avatar in place."""
    user = await register_and_login(client, "user")
    before = (await put_avatar(client, user)).json()

    assert (await put_avatar(client, user, b"text")).status_code == 415
    fake_s3.fail_put = True
    assert (await put_avatar(client, user)).status_code == 502

    assert (await client.get("/api/users/me", headers=user)).json() == before
    assert len(fake_s3.objects) == 1


@pytest.mark.anyio
async def test_parallel_avatars_leave_one_object(concurrent_client, fake_s3):
    """Each parallel change deletes the file of the one before it."""
    client = concurrent_client
    user = await register_and_login(client, "user")

    async with anyio.create_task_group() as tasks:
        for _ in range(4):
            tasks.start_soon(put_avatar, client, user)

    me = (await client.get("/api/users/me", headers=user)).json()
    assert [f"{BASE_URL}/{key}" for key in fake_s3.objects] == [me["image_path"]]
