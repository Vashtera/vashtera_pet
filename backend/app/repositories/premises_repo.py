import logging
from collections.abc import Collection
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from models.bookings_model import Booking
from models.premises_model import Premise, PremiseAddress, PremiseFeature
from models.users_model import User
from repositories.bookings_repo import INACTIVE_STATUSES
from schemas.premises_scheme import (
    AddressCreate,
    FeatureCreate,
    PremiseCreate,
    PremiseSearch,
    PremiseUpdate,
)
from sqlalchemy import exists, func, select, update
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


class PremiseStatuses(StrEnum):
    PENDING = "pending"
    AVAILABLE = "available"
    ARCHIVED = "archived"
    CANCELLED = "cancelled"


class PremiseRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_premise_by_id(self, premise_id: UUID) -> Premise | None:
        """
        Get premise by id

        Args:
            premise_id: UUID, the ID of the premise we want to retrieve

        Returns:
            Return the premises model or None
        """
        stmt = (
            select(Premise)
            .where(Premise.id == premise_id)
            .options(
                selectinload(Premise.landlord),
                selectinload(Premise.address),
                selectinload(Premise.feature),
                selectinload(Premise.photos),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def search_premises(
        self, filters: PremiseSearch
    ) -> tuple[list[Premise], int]:
        """Find premises matching the filters, with sorting and pagination.

        Availability (``date_from``/``date_to``) uses NOT EXISTS: a premise is
        kept only if no active booking overlaps the requested range. "Active"
        is the same rule as in the exclusion constraint (pending and confirmed
        bookings block dates).

        Args:
            filters: Validated search parameters; ``None`` fields are ignored.

        Returns:
            The premises of the requested page, and the total number of
            matches (for pagination).
        """
        conditions = []
        if filters.city:
            conditions.append(
                # Convert all values to the same case and normalize user input
                func.lower(PremiseAddress.city) == filters.city.strip().lower()
            )
        if filters.district:
            conditions.append(
                func.lower(PremiseAddress.district) == filters.district.strip().lower()
            )
        if filters.premise_type:
            conditions.append(Premise.premise_type == filters.premise_type)
        if filters.price_min is not None:
            conditions.append(PremiseFeature.price >= filters.price_min)
        if filters.price_max is not None:
            conditions.append(PremiseFeature.price <= filters.price_max)
        if filters.rooms_min is not None:
            conditions.append(PremiseFeature.rooms >= filters.rooms_min)
        if filters.area_min is not None:
            conditions.append(PremiseFeature.area >= filters.area_min)
        if filters.date_from and filters.date_to:
            requested = Range(filters.date_from, filters.date_to, bounds="[)")

            # Check for existence based on the filters, and this is faster than using the JOIN method and return Bool.
            overlapping_booking = exists().where(
                Booking.premise_id == Premise.id,
                Booking.status.not_in(INACTIVE_STATUSES),
                Booking.during.overlaps(requested),
            )
            # `~` - The SQL expression-level equivalent of Python's `not`.
            conditions.append(~overlapping_booking)

        base = (
            select(Premise)
            .join(Premise.address)
            .join(Premise.feature)
            .where(*conditions, Premise.status == PremiseStatuses.AVAILABLE)
        )
        total = await self.session.scalar(
            # A query inside another query: logically, the inner `SELECT` runs first,
            # and the outer query uses its result as an intermediate table or as a value for comparison.
            select(func.count()).select_from(base.subquery())
        )

        sort_column = {
            "price": PremiseFeature.price,
            "created_at": Premise.created_at,
        }[filters.sort]
        order = sort_column.asc() if filters.order == "asc" else sort_column.desc()
        stmt = (
            base.options(
                selectinload(Premise.address),
                selectinload(Premise.feature),
                selectinload(Premise.photos),
            )
            # Premise.id as a tie-breaker keeps pages stable when sort values repeat.
            .order_by(order, Premise.id)
            .limit(filters.limit)
            .offset(filters.offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total

    async def list_pending(self, limit: int, offset: int) -> tuple[list[Premise], int]:
        """Return one page of pending premises, oldest first, and their total."""
        pending = Premise.status == PremiseStatuses.PENDING
        total = await self.session.scalar(
            select(func.count()).select_from(Premise).where(pending)
        )
        stmt = (
            select(Premise)
            .where(pending)
            .options(
                selectinload(Premise.landlord),
                selectinload(Premise.address),
                selectinload(Premise.feature),
                selectinload(Premise.photos),
            )
            # Premise.id as a tie-breaker keeps pages stable.
            .order_by(Premise.created_at, Premise.id)
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total

    async def get_statuses(self, premise_ids: Collection[UUID]) -> dict[UUID, str]:
        """Return the current status of each premise that still exists."""
        stmt = select(Premise.id, Premise.status).where(Premise.id.in_(premise_ids))
        result = await self.session.execute(stmt)
        return {premise_id: status for premise_id, status in result}

    async def list_by_landlord(self, landlord_id: UUID) -> list[Premise]:
        """Return all premises owned by a landlord, newest first."""
        stmt = (
            select(Premise)
            .where(Premise.landlord_id == landlord_id)
            .options(
                selectinload(Premise.address),
                selectinload(Premise.feature),
                selectinload(Premise.photos),
            )
            .order_by(Premise.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_premise(
        self,
        address: AddressCreate,
        features: FeatureCreate,
        landlord: int,
        premise_data: PremiseCreate,
    ):
        """
        Create a premise for authorizated user

        Args:
            address: schema containing street, city, district, and house_number for create
            features: schema containing an optional `floor`, `area`, `rooms`, and `price`
            landlord: the ID of the user we want to retrieve
            premise_data: schema containing `premise_type` with Literal list of types, an optional `description` and `contact_number`

        Returns:
            Premise model
        """
        try:
            db_address = PremiseAddress(**address.model_dump())
            self.session.add(db_address)
            db_features = PremiseFeature(**features.model_dump())
            self.session.add(db_features)
            db_premise = Premise(
                address=db_address,
                feature=db_features,
                landlord_id=landlord,
                **premise_data.model_dump(),
            )
            self.session.add(db_premise)
            await self.session.commit()
            await self.session.refresh(db_premise)
            # We need to retrieve the newly created premise and return it
            premise = await self.get_premise_by_id(db_premise.id)
            return premise
        except SQLAlchemyError:
            logger.exception("Unexpected error while create premise")
            await self.session.rollback()
            raise

    async def delete_premise_by_id(self, premise_id: UUID) -> list[str]:
        """
        Delete premise by id

        Args:
            premise_id: UUID, the ID of the premise we want to retrieve for delete only

        Returns:
            File names of the deleted photos, to remove them from S3
        """
        # The lock stops a parallel upload from adding a photo after we read them.
        stmt = (
            select(Premise)
            .where(Premise.id == premise_id)
            .options(selectinload(Premise.photos))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        try:
            premise = result.scalar_one_or_none()
            if premise is None:  # deleted by a parallel request
                await self.session.rollback()
                return []
            file_names = [photo.file_name for photo in premise.photos]
            await self.session.delete(premise)
            await self.session.commit()
            return file_names
        except SQLAlchemyError:
            # For example a foreign key violation: a booking still points here.
            await self.session.rollback()
            raise

    async def update_premise_by_id(
        self, premise_id: UUID, premise_data: PremiseUpdate
    ) -> Premise:
        """
        Update a premise by premise_id using the provided data

        Args:
            premise_id: UUID, the ID of the premise we want to update
            premise_data: schema containing an optional `description`, `contact_number` and `premise_type` with literal list of types

        Returns:
            Updated premise
        """
        premise = await self.get_premise_by_id(premise_id)
        # exclude_unset - used to modify only those parameters passed by the user
        # The provided parameters are converted into a dictionary.
        # Then, a loop uses the setattr() function to pass the premise, the name of the attribute to update,and the new value.
        # It automatically replaces the existing values, which are then committed to the database
        update_data = premise_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(premise, field, value)

        await self.session.commit()
        # This line is needed to load the landlord data into this table because
        # it is not available in the current variable.
        # We use attribute_names to fetch this information for the Response
        await self.session.refresh(premise, attribute_names=["landlord"])
        return premise

    async def get_premises_landlord(self, premise_id: UUID) -> User | None:
        """
        Get the landlord of a premise by premise_id

        Args:
            premise_id: UUID, the ID of the premise we want to retrieve

        Returns:
            User or `None`
        """
        stmt = (
            select(Premise)
            .where(Premise.id == premise_id)
            .options(selectinload(Premise.landlord))
        )
        premise = (await self.session.execute(stmt)).scalar_one_or_none()
        landlord = premise.landlord if premise else None
        return landlord

    async def get_premise_price_by_premise_id(self, premise_id: UUID) -> Decimal:
        stmt = (
            select(PremiseFeature.price)
            .join(PremiseFeature.premise)
            .where(Premise.id == premise_id)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_premise_status_to_available(self, premise_id: UUID) -> bool:
        """Set a ``pending`` premise's status to ``available`` and commit.

        Returns:
            True if the premise was approved, False if it was no longer pending.
        """
        stmt = (
            update(Premise)
            .where(Premise.id == premise_id, Premise.status == PremiseStatuses.PENDING)
            .values(status=PremiseStatuses.AVAILABLE)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount == 1

    async def update_premise_status_to_cancelled(self, premise_id: UUID) -> bool:
        """Set a ``pending`` premise's status to ``cancelled`` and commit.

        Returns:
            True if the premise was rejected, False if it was no longer pending.
        """
        stmt = (
            update(Premise)
            .where(Premise.id == premise_id, Premise.status == PremiseStatuses.PENDING)
            .values(status=PremiseStatuses.CANCELLED)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount == 1

    async def update_premise_status_to_archived(
        self, premise_id: UUID, landlord_id: UUID
    ) -> None:
        stmt = (
            update(Premise)
            .where(
                Premise.landlord_id == landlord_id,
                Premise.id == premise_id,
                Premise.status == PremiseStatuses.AVAILABLE,
            )
            .values(status=PremiseStatuses.ARCHIVED)
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def get_premise_for_share(self, premise_id: UUID) -> Premise | None:
        stmt = (
            select(Premise).where(Premise.id == premise_id).with_for_update(read=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
