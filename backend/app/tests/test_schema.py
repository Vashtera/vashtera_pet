"""Database schema tests.

1. The exclusion constraint itself (without the service-level checks) blocks
   overlapping active bookings on a UUID ``premise_id``.
2. Schema-drift guard: the tests build their database from the models with
   ``create_all``, but production uses Alembic. This test builds a second,
   empty database with ``alembic upgrade head`` and checks that both agree.
"""

import os
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import anyio
import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from database import Base
from models import Booking, Payment, Premise, PremiseAddress, PremiseFeature, User
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool
from tests.conftest import ADMIN_URL, TEST_DB_NAME, TEST_URL

REPO_ROOT = Path(__file__).resolve().parents[3]
EXCL_NAME = "bookings_premise_id_during_excl"
CONSTRAINT_DEF_SQL = text(
    "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = :name"
)


async def _make_booking_parents(db: AsyncSession) -> tuple[Premise, User, Payment]:
    """Insert the rows a booking points to (landlord, renter, premise, payment)."""
    landlord = User(username="landlord", email="l@mail.com", password_hash="x")
    renter = User(username="renter", email="r@mail.com", password_hash="x")
    premise = Premise(
        landlord=landlord,
        address=PremiseAddress(
            city="Aktobe", district="D", street="S", house_number="1"
        ),
        feature=PremiseFeature(area=Decimal(40), price=Decimal(10000)),
        contact_number="87770001122",
        premise_type="apartments",
    )
    db.add_all([landlord, renter, premise])
    await db.flush()
    payment = Payment(
        from_user_id=renter.id,
        to_landlord_id=landlord.id,
        for_premise_id=premise.id,
        total=Decimal(20000),
    )
    db.add(payment)
    await db.flush()
    return premise, renter, payment


def _booking(premise: Premise, renter: User, payment: Payment, d: date) -> Booking:
    """Build a two-night confirmed booking starting on ``d``."""
    return Booking(
        premise_id=premise.id,
        renter_id=renter.id,
        payment_id=payment.id,
        during=Range(d, d + timedelta(days=2)),
        status="confirmed",
        total_price=Decimal(20000),
        expires_at=datetime.now(UTC),
    )


@pytest.mark.anyio
async def test_exclusion_constraint_blocks_overlap_on_uuid_premise(db_session):
    """Inserting an overlapping active booking directly fails with 23P01."""
    premise, renter, payment = await _make_booking_parents(db_session)
    d = date.today() + timedelta(days=10)
    db_session.add(_booking(premise, renter, payment, d))
    await db_session.commit()

    db_session.add(_booking(premise, renter, payment, d + timedelta(days=1)))
    with pytest.raises(IntegrityError) as exc_info:
        await db_session.flush()
    await db_session.rollback()

    assert exc_info.value.orig.sqlstate == "23P01"  # exclusion_violation


@pytest.mark.anyio
async def test_exclusion_constraint_ignores_cancelled_bookings(db_session):
    """A cancelled booking does not block the same dates."""
    premise, renter, payment = await _make_booking_parents(db_session)
    d = date.today() + timedelta(days=10)
    cancelled = _booking(premise, renter, payment, d)
    cancelled.status = "cancelled"
    db_session.add(cancelled)
    await db_session.commit()

    db_session.add(_booking(premise, renter, payment, d))
    await db_session.commit()  # must not raise


@pytest.mark.anyio
async def test_migrations_match_models(db_session):
    """``alembic upgrade head`` on an empty DB produces the same schema as the models."""
    migrations_db = f"{TEST_DB_NAME}_migrations"
    admin = create_async_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{migrations_db}"'))
        await conn.execute(text(f'CREATE DATABASE "{migrations_db}"'))

    migrations_url = TEST_URL.rsplit("/", 1)[0] + "/" + migrations_db
    try:
        # anyio.run_process does not block the event loop (unlike subprocess.run).
        result = await anyio.run_process(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=REPO_ROOT,
            env={**os.environ, "DATABASE_URL": migrations_url},
            check=False,
        )
        # Only the last line: a full traceback could print the database URL.
        last_line = result.stderr.decode().strip().splitlines()[-1:]
        assert result.returncode == 0, last_line

        engine = create_async_engine(migrations_url, poolclass=NullPool)
        async with engine.connect() as conn:
            diff = await conn.run_sync(
                lambda sync_conn: compare_metadata(
                    MigrationContext.configure(sync_conn), Base.metadata
                )
            )
            migrated_excl = await conn.scalar(CONSTRAINT_DEF_SQL, {"name": EXCL_NAME})
        await engine.dispose()
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{migrations_db}"'))
        await admin.dispose()

    assert diff == [], f"Models and migrations differ: {diff}"

    # Autogenerate ignores exclusion constraints, so compare them explicitly:
    # the migrated one must equal the one create_all builds from the model.
    model_excl = await db_session.scalar(CONSTRAINT_DEF_SQL, {"name": EXCL_NAME})
    assert migrated_excl is not None, "exclusion constraint missing after migrations"
    assert migrated_excl == model_excl
    assert "EXCLUDE USING gist (premise_id WITH =, during WITH &&)" in migrated_excl
    for status in ("completed", "cancelled", "expired"):
        assert status in migrated_excl
