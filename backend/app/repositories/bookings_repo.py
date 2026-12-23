from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from models.bookings_model import Booking
from models.premises_model import Premise
from schemas.bookings_scheme import BookingCreate
from sqlalchemy import exists, func, insert, select, update
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


# Bookings in these statuses no longer block their dates. This is the same
# rule as the WHERE clause of the exclusion constraint on the bookings table.
INACTIVE_STATUSES = (
    BookingStatus.COMPLETED,
    BookingStatus.CANCELLED,
    BookingStatus.EXPIRED,
)

# Load the premise with its address and features, for BookingResponse.
WITH_PREMISE = selectinload(Booking.premise).selectinload(Premise.address)
WITH_FEATURE = selectinload(Booking.premise).selectinload(Premise.feature)
WITH_PHOTOS = selectinload(Booking.premise).selectinload(Premise.photos)


class BookingRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_db_now(self) -> datetime:
        """Return the database clock (``now()``, the start of the transaction).

        Hold expiry is always decided by the database clock, so the API uses
        the same clock to calculate ``seconds_left``.
        """
        return await self.session.scalar(select(func.now()))

    async def get_booking_by_id(self, booking_id: UUID) -> Booking | None:
        """Return a booking with its premise (address and features) loaded."""
        stmt = (
            select(Booking)
            .where(Booking.id == booking_id)
            .options(WITH_PREMISE, WITH_FEATURE, WITH_PHOTOS)
            # populate_existing: re-read the row even if this session already
            # holds the object, so status changes made by UPDATEs are visible.
            # OR Overwrite the fields of the already-loaded object with
            # the data that this request has just retrieved from the database.
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_renter(self, renter_id: UUID) -> list[Booking]:
        """Return all bookings made by a renter, newest first."""
        stmt = (
            select(Booking)
            .where(Booking.renter_id == renter_id)
            .options(WITH_PREMISE, WITH_FEATURE, WITH_PHOTOS)
            .order_by(Booking.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_landlord(self, landlord_id: UUID) -> list[Booking]:
        """Return all bookings of the premises owned by a landlord, newest first."""
        stmt = (
            select(Booking)
            .join(Booking.premise)
            .where(Premise.landlord_id == landlord_id)
            .options(WITH_PREMISE, WITH_FEATURE, WITH_PHOTOS)
            .order_by(Booking.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def premise_has_bookings(self, premise_id: UUID) -> bool:
        """Return True if the premise has any booking, in any status."""
        stmt = select(exists().where(Booking.premise_id == premise_id))
        return bool(await self.session.scalar(stmt))

    async def count_active_holds(self, renter_id: UUID) -> int:
        """Count the renter's pending bookings that have not expired yet."""
        stmt = select(func.count()).where(
            Booking.renter_id == renter_id,
            Booking.status == BookingStatus.PENDING,
            Booking.expires_at > func.now(),
        )
        return await self.session.scalar(stmt)

    async def expire_stale_holds(self, premise_id: UUID | None = None) -> int:
        """Mark pending bookings whose hold time is over as ``expired``.

        The conditional UPDATE is idempotent: a second run finds nothing to
        change. Flushes but does not commit.

        Args:
            premise_id: Only expire holds of this premise. ``None`` expires
                stale holds of every premise (the background job).

        Returns:
            The number of bookings that were expired.
        """
        stmt = (
            update(Booking)
            .where(
                Booking.status == BookingStatus.PENDING,
                Booking.expires_at <= func.now(),
            )
            .values(status=BookingStatus.EXPIRED)
        )
        if premise_id is not None:
            stmt = stmt.where(Booking.premise_id == premise_id)
        result = await self.session.execute(stmt)
        return result.rowcount

    async def create_hold(
        self,
        renter_id: UUID,
        booking: BookingCreate,
        total_price: Decimal,
        hold_minutes: int,
    ) -> UUID:
        """Insert a ``pending`` booking that blocks the dates for ``hold_minutes``.

        ``expires_at`` is calculated by the database (``now() + interval``), so
        the hold length never depends on the application server's clock. No
        payment is created and no money moves. If the dates overlap another
        active booking, the exclusion constraint raises an IntegrityError.

        Returns:
            The ID of the new booking.
        """
        stmt = (
            insert(Booking)
            .values(
                premise_id=booking.premise_id,
                renter_id=renter_id,
                during=Range(booking.date_from, booking.date_to, bounds="[)"),
                status=BookingStatus.PENDING,
                total_price=total_price,
                expires_at=func.now() + timedelta(minutes=hold_minutes),
            )
            .returning(Booking.id)
        )
        return await self.session.scalar(stmt)

    async def confirm_hold(
        self, booking_id: UUID, renter_id: UUID
    ) -> tuple[UUID, Decimal] | None:
        """Atomically move the renter's unexpired hold to ``confirmed``.

        The WHERE clause checks owner, status and expiry in one statement, and
        the row lock it takes makes a concurrent second payment wait and then
        find nothing to update. Expiry is checked here, not left to the
        background job. Flushes but does not commit.

        Returns:
            ``(premise_id, total_price)`` of the booking, or None if the booking
            is not this renter's unexpired pending hold.
        """
        stmt = (
            update(Booking)
            .where(
                Booking.id == booking_id,
                Booking.renter_id == renter_id,
                Booking.status == BookingStatus.PENDING,
                Booking.expires_at > func.now(),
            )
            .values(status=BookingStatus.CONFIRMED)
            .returning(Booking.premise_id, Booking.total_price)
        )
        result = await self.session.execute(stmt)
        row = result.one_or_none()
        return None if row is None else (row.premise_id, row.total_price)

    async def set_payment(self, booking_id: UUID, payment_id: UUID) -> None:
        """Link a booking to its payment. Does not commit."""
        await self.session.execute(
            update(Booking)
            .where(Booking.id == booking_id)
            .values(payment_id=payment_id)
        )

    async def cancel_hold(self, booking_id: UUID) -> bool:
        """Move a ``pending`` hold to ``cancelled``; it frees the dates.

        No money is involved: a hold has no payment yet. Does not commit.

        Returns:
            True if the hold was cancelled, False if it was no longer pending.
        """
        stmt = (
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.PENDING)
            .values(status=BookingStatus.CANCELLED)
        )
        result = await self.session.execute(stmt)
        return result.rowcount == 1

    async def get_finished_booking_ids(self, today: date) -> list[UUID]:
        """Return IDs of confirmed bookings whose stay is already over.

        A booking is finished when its check-out date (the exclusive upper
        bound of ``during``) is on or before ``today``.

        Args:
            today: Current date used as the cutoff.

        Returns:
            IDs of bookings with status ``confirmed`` that are ready to be
            completed and paid out.
        """
        stmt = select(Booking.id).where(
            Booking.status == BookingStatus.CONFIRMED,
            func.upper(Booking.during) <= today,
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def update_status_to_completed(self, booking_id: UUID) -> None:
        """Set the booking status to ``completed``.

        Flushes the change but does not commit; the caller owns the transaction.

        Args:
            booking_id: ID of the booking to update.
        """
        stmt = (
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.CONFIRMED)
            .values(status=BookingStatus.COMPLETED)
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def update_status_to_cancelled(self, booking_id: UUID) -> bool:
        """Set a ``confirmed`` booking's status to ``cancelled``.

        Flushes the change but does not commit; the caller owns the transaction.
        A cancelled booking no longer blocks its dates.

        Args:
            booking_id: ID of the booking to update.

        Returns:
            True if the booking was cancelled, False if it was no longer
            ``confirmed`` (for example, a concurrent cancel was faster).
        """
        stmt = (
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == BookingStatus.CONFIRMED)
            .values(status=BookingStatus.CANCELLED)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount == 1

    async def get_arrival_date_by_id(self, booking_id: UUID) -> date | None:
        """Return the check-in date of a confirmed booking.

        Args:
            booking_id: ID of the booking.

        Returns:
            The lower bound of ``during``, or None if the booking does not
            exist or is not in ``confirmed`` status.
        """
        stmt = select(func.lower(Booking.during)).where(
            Booking.id == booking_id, Booking.status == BookingStatus.CONFIRMED
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
