import logging
from datetime import date, datetime
from typing import NoReturn
from uuid import UUID

from cache.redis import RedisCacheBackend
from core.config import settings
from fastapi import HTTPException, status
from models.bookings_model import Booking
from repositories.bookings_repo import BookingRepo, BookingStatus
from repositories.payments_repo import PaymentRepo
from repositories.premises_repo import PremiseRepo, PremiseStatuses
from repositories.users_repo import UserRepo
from schemas.bookings_scheme import BookingCreate, BookingResponse
from schemas.payments_scheme import PaymentCreate
from schemas.premises_scheme import ShortPremiseResponse
from services.payments_service import PaymentService
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# PostgreSQL error codes (SQLSTATE) we translate into 409 Conflict.
EXCLUSION_VIOLATION = "23P01"  # the dates overlap an active booking
DEADLOCK_DETECTED = "40P01"  # two transactions waited for each other

DATES_TAKEN = "These dates are already booked. Please choose other dates."


class BookingService:
    def __init__(self, db: AsyncSession, cache: RedisCacheBackend | None = None):
        """Create the repositories on one shared session.

        ``cache`` is only used to show premise views in responses. Background
        jobs build no responses and leave it out.
        """
        self.session = db
        self.cache = cache
        # One session for all repositories, so a booking flow (hold, pay,
        # cancel, complete) is a single transaction: one commit or one rollback.
        self.booking_repo = BookingRepo(db)
        self.payment_repo = PaymentRepo(db)
        self.premise_repo = PremiseRepo(db)
        self.user_repo = UserRepo(db)

    @staticmethod
    def to_response(booking: Booking, db_now: datetime) -> BookingResponse:
        """Build the API response for a booking (its premise must be loaded).

        Args:
            booking: The booking with ``premise``, its address and features loaded.
            db_now: Current database time, used for ``seconds_left``.
        """
        seconds_left = 0
        if booking.status == BookingStatus.PENDING:
            # returns the greater of the provided values
            seconds_left = max(0, int((booking.expires_at - db_now).total_seconds()))
        return BookingResponse(
            id=booking.id,
            premise=ShortPremiseResponse.model_validate(booking.premise),
            renter_id=booking.renter_id,
            date_from=booking.during.lower,
            date_to=booking.during.upper,
            status=booking.status,
            total_price=booking.total_price,
            payment_id=booking.payment_id,
            expires_at=booking.expires_at,
            seconds_left=seconds_left,
            created_at=booking.created_at,
        )

    async def _to_responses(self, bookings: list[Booking]) -> list[BookingResponse]:
        """Build responses with the database clock and the current premise views."""
        db_now = await self.booking_repo.get_db_now()
        responses = [self.to_response(b, db_now) for b in bookings]
        if self.cache is not None:
            await self.cache.fill_views([r.premise for r in responses])
        return responses

    async def _response_for(self, booking_id: UUID) -> BookingResponse:
        """Load a booking and build its response with the database clock."""
        booking = await self.booking_repo.get_booking_by_id(booking_id)
        responses = await self._to_responses([booking])
        return responses[0]

    async def _get_own_booking(self, booking_id: UUID, renter_id: UUID) -> Booking:
        """Return the booking if it belongs to ``renter_id``.

        Raises:
            HTTPException: 404 if the booking does not exist, 403 if it belongs
                           to another user.
        """
        booking = await self.booking_repo.get_booking_by_id(booking_id)
        if booking is None:
            logger.warning("Booking not found: booking_id=%s", booking_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Booking doesn't exist"
            )
        if booking.renter_id != renter_id:
            logger.warning(
                "Access to another user's booking rejected: booking_id=%s, user_id=%s",
                booking_id,
                renter_id,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This booking belongs to another user",
            )
        return booking

    @staticmethod
    def _validate_dates(booking: BookingCreate) -> None:
        """Reject impossible stays before touching the database.

        Raises:
            HTTPException: 400 if check-out is not after check-in, or if
                check-in is in the past.
        """
        if booking.date_from >= booking.date_to:
            logger.warning(
                "Booking rejected: check-out must be later than check-in, "
                "premise_id=%s, date_from=%s, date_to=%s",
                booking.premise_id,
                booking.date_from,
                booking.date_to,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The check-out date must be later than the check-in date.",
            )
        if booking.date_from < date.today():
            logger.warning(
                "Booking rejected: check-in in the past, premise_id=%s, date_from=%s",
                booking.premise_id,
                booking.date_from,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot enter a date from the past.",
            )

    async def create_hold(
        self, renter_id: UUID, booking: BookingCreate
    ) -> BookingResponse:
        """Create a 15-minute hold: a ``pending`` booking that blocks the dates.

        No money moves. The renter pays later with ``pay_booking``; if they do
        not, the hold expires and the dates become free again.

        Steps, all in one transaction:

        1. Validate the dates (400), the premise (404) and that the renter is
           not its landlord (403).
        2. Lock the renter's row and check the cap on active holds (409).
        3. Expire stale holds of this premise, so nobody waits for the job.
        4. Calculate the price on the server and insert the hold. The
           exclusion constraint rejects overlapping dates (409).

        Args:
            renter_id: ID of the authenticated user making the booking.
            booking: Premise and dates (the price is never taken from the client).

        Returns:
            The new booking, including ``total_price`` and ``seconds_left``.
        """
        self._validate_dates(booking)
        try:
            premise = await self.premise_repo.get_premise_by_id(booking.premise_id)
            if premise is None:
                logger.warning(
                    "Booking rejected: premise not found, premise_id=%s",
                    booking.premise_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Premise not found"
                )
            if premise.landlord_id == renter_id:
                logger.warning(
                    "Booking rejected: landlord tried to book his own premise, premise_id=%s",
                    booking.premise_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You cannot book your own premise",
                )
            if premise.status != PremiseStatuses.AVAILABLE:
                logger.warning(
                    "Booking rejected: user tried book premise with unavailable status, premise_id=%s, user_id=%s",
                    booking.premise_id,
                    renter_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="You cannot book premise with unavailable status",
                )

            await self.user_repo.lock_user(renter_id)
            active_holds = await self.booking_repo.count_active_holds(renter_id)
            if active_holds >= settings.max_active_holds:
                logger.warning(
                    "Booking rejected: too many active holds, renter_id=%s, holds=%s",
                    renter_id,
                    active_holds,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"You already have {active_holds} unpaid bookings. "
                        "Pay for or cancel one of them first."
                    ),
                )

            expired = await self.booking_repo.expire_stale_holds(booking.premise_id)
            if expired:
                logger.info(
                    "Expired %s stale holds before booking: premise_id=%s",
                    expired,
                    booking.premise_id,
                )

            total_price = PaymentService.calculator(
                premise.feature.price, Range(booking.date_from, booking.date_to)
            )
            booking_id = await self.booking_repo.create_hold(
                renter_id, booking, total_price, settings.booking_hold_minutes
            )
            await self.session.commit()
        except IntegrityError as e:
            await self.session.rollback()
            # e.orig is the original PostgreSQL driver error; sqlstate 23P01
            # means our exclusion constraint rejected overlapping dates.
            if getattr(e.orig, "sqlstate", None) == EXCLUSION_VIOLATION:
                logger.warning(
                    "Booking rejected by DB constraint: premise_id=%s, "
                    "date_from=%s, date_to=%s",
                    booking.premise_id,
                    booking.date_from,
                    booking.date_to,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=DATES_TAKEN
                )
            logger.exception(
                "Unexpected integrity error while creating booking: premise_id=%s",
                booking.premise_id,
            )
            raise
        except OperationalError as e:
            await self.session.rollback()
            if getattr(e.orig, "sqlstate", None) == DEADLOCK_DETECTED:
                # 40P01 (deadlock_detected): two transactions wait for each other's locks.
                # Postgres aborts only one of them and rolls it back completely; the other
                # continues from where it was waiting. The aborted one must rollback and
                # can only be retried from the beginning.
                logger.warning(
                    "Deadlock while creating booking: premise_id=%s", booking.premise_id
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail=DATES_TAKEN
                )
            logger.exception(
                "Unexpected database error while creating booking: premise_id=%s",
                booking.premise_id,
            )
            raise
        except HTTPException:
            # Expected business errors are already logged as warnings where they are raised.
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Unexpected error while creating booking: premise_id=%s",
                booking.premise_id,
            )
            raise

        logger.info(
            "Hold created: booking_id=%s, renter_id=%s, total=%s",
            booking_id,
            renter_id,
            total_price,
        )
        return await self._response_for(booking_id)

    async def pay_booking(self, booking_id: UUID, renter_id: UUID) -> BookingResponse:
        """Pay for a hold: charge the renter and confirm the booking.

        Everything happens in ONE transaction:

        1. Conditional UPDATE: the booking must be this renter's ``pending``
           hold with ``expires_at > now()``. It becomes ``confirmed``. Expiry
           is checked here, never left to the background job.
        2. Deduct the stored ``total_price`` from the renter's balance
           (``WHERE balance >= amount``).
        3. Create the ``frozen`` payment and link it to the booking.

        Any failure rolls back all three steps, so the booking stays pending
        and no money moves.

        Raises:
            HTTPException: 404 if the booking does not exist, 403 if it belongs
                to another user, 409 if it is expired, already paid or
                cancelled, 400 if the balance is too low.
        """
        try:
            confirmed = await self.booking_repo.confirm_hold(booking_id, renter_id)
            if confirmed is None:
                await self._raise_cannot_pay(booking_id, renter_id)
            premise_id, total_price = confirmed

            premise = await self.premise_repo.get_premise_for_share(premise_id)
            if premise.status != PremiseStatuses.AVAILABLE:
                logger.warning(
                    "Booking rejected: user tried book premise with unavailable status, premise_id=%s, user_id=%s",
                    premise.id,
                    renter_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="You cannot book premise with unavailable status",
                )

            deducted = await self.payment_repo.balance_deduction(renter_id, total_price)
            if deducted is None:
                logger.warning(
                    "Payment rejected: insufficient funds, renter_id=%s, total=%s",
                    renter_id,
                    total_price,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Insufficient funds. Please top up your balance.",
                )

            payment = await self.payment_repo.create_payment(
                PaymentCreate(
                    from_user_id=renter_id,
                    to_landlord_id=premise.landlord_id,
                    for_premise_id=premise_id,
                    total=total_price,
                )
            )
            if payment is None:
                logger.warning(
                    "Payment rejected: payment is None, renter_id=%s, total=%s",
                    renter_id,
                    total_price,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Payment is None, because total is less than 0",
                )
            await self.booking_repo.set_payment(booking_id, payment.id)
            await self.session.commit()
        except HTTPException:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Unexpected error while paying booking: booking_id=%s", booking_id
            )
            raise

        logger.info(
            "Booking paid: booking_id=%s, renter_id=%s, total=%s",
            booking_id,
            renter_id,
            total_price,
        )
        return await self._response_for(booking_id)

    async def _raise_cannot_pay(self, booking_id: UUID, renter_id: UUID) -> NoReturn:
        """Explain why ``confirm_hold`` changed nothing, as an HTTP error.

        Raises:
            HTTPException: 404, 403 or 409 (expired, paid or cancelled).
        """
        booking = await self._get_own_booking(booking_id, renter_id)
        # Still "pending" here means expires_at has passed but the background
        # job has not marked it yet: for the user it is expired.
        if booking.status in (BookingStatus.PENDING, BookingStatus.EXPIRED):
            detail = "The hold has expired. Please book the dates again."
        elif booking.status in (BookingStatus.CONFIRMED, BookingStatus.COMPLETED):
            detail = "This booking is already paid."
        else:
            detail = "This booking is cancelled."
        logger.warning(
            "Payment rejected: booking_id=%s, status=%s", booking_id, booking.status
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    async def get_booking(self, booking_id: UUID, renter_id: UUID) -> BookingResponse:
        """Return one of the renter's bookings (used to restore the booking page).

        Raises:
            HTTPException: 404 if it does not exist, 403 if it belongs to
                another user.
        """
        booking = await self._get_own_booking(booking_id, renter_id)
        return (await self._to_responses([booking]))[0]

    async def list_renter_bookings(self, renter_id: UUID) -> list[BookingResponse]:
        """Return all bookings made by the user, newest first."""
        bookings = await self.booking_repo.list_by_renter(renter_id)
        return await self._to_responses(bookings)

    async def list_landlord_bookings(self, landlord_id: UUID) -> list[BookingResponse]:
        """Return all bookings of the user's premises, newest first."""
        bookings = await self.booking_repo.list_by_landlord(landlord_id)
        return await self._to_responses(bookings)

    async def expire_stale_holds(self) -> int:
        """Expire every pending hold whose time is over and commit (background job).

        Returns:
            The number of bookings that were expired.
        """
        try:
            expired = await self.booking_repo.expire_stale_holds()
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception("Unexpected error while expiring holds")
            raise
        return expired

    async def complete_booking_and_payment(self, booking_id: UUID) -> None:
        """Complete a finished booking and pay out the landlord.

        In one transaction: marks the booking as ``completed``, releases the
        frozen released_payment, and credits the landlord's balance with the released_payment total
        minus the platform commission. Everything is committed once at the end; on
        any error the whole transaction is rolled back.

        Args:
            booking_id (UUID): ID of the booking to complete.

        Raises:
            HTTPException: 404 if the booking does not exist.
            HTTPException: 404 if the released_payment does not exist or was already released.
        """
        booking = await self.booking_repo.get_booking_by_id(booking_id)
        if booking is None:
            logger.warning(
                "Complete booking rejected: bookingnot found, booking_id=%s", booking_id
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Booking doesn't exist"
            )
        try:
            await self.booking_repo.update_status_to_completed(booking_id)
            # Changing the booking status

            released_payment = await self.payment_repo.update_status_to_released(
                booking.payment_id
            )
            if released_payment is None:
                logger.error(
                    "Update payment status rejected: payment not found, booking_id=%s",
                    booking_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Payment doesn't exist",
                )
            # Only after the booking status has been successfully changed do we call the function to update the released_payment status.

            commission = PaymentService.commission_calculation(released_payment[0])
            user_id = released_payment[1]
            payout = released_payment[0] - commission
            await self.user_repo.credit_balance(user_id, payout)
            await self.session.commit()
        except HTTPException:
            # Expected business errors are already logged as warnings where they are raised.
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "Unexpected error while complete statuses, booking_id=%s", booking_id
            )
            raise

    async def cancel_booking_and_payment(
        self, booking_id: UUID, renter_id: UUID
    ) -> BookingResponse:
        """Cancel the renter's booking. The dates become available again.

        * A ``pending`` hold has no payment: it is just marked ``cancelled``.
        * A ``confirmed`` booking settles its frozen payment, depending on the
          current date:

          * Before the arrival date: the payment is refunded to the renter.
          * On or after the arrival date: no refund. The payment is released
            to the landlord minus the platform commission.

        All changes happen in a single transaction: the booking status, the
        payment status and the balance update are committed together, or
        rolled back together on any error.

        Args:
            booking_id: ID of the booking to cancel.
            renter_id: ID of the user who requests the cancellation. Must be
                the renter who made the booking.

        Returns:
            The cancelled booking.

        Raises:
            HTTPException: 404 if the booking does not exist, 403 if it belongs
                to another user, 409 if it is already cancelled, completed or
                expired (so money can never move twice), 404 if its payment is
                not in the expected state.
        """
        booking = await self._get_own_booking(booking_id, renter_id)
        try:
            if booking.status == BookingStatus.PENDING:
                if not await self.booking_repo.cancel_hold(booking_id):
                    self._raise_cannot_cancel(booking_id)
                await self.session.commit()
                logger.info("Hold cancelled: booking_id=%s", booking_id)
                return await self._response_for(booking_id)

            arrival_date = await self.booking_repo.get_arrival_date_by_id(booking_id)
            # A conditional UPDATE: False if the booking is no longer confirmed
            # (already cancelled, completed, expired, or a parallel cancel won).
            if arrival_date is None or not (
                await self.booking_repo.update_status_to_cancelled(booking_id)
            ):
                self._raise_cannot_cancel(booking_id)

            if date.today() < arrival_date:
                refunded_payment = await self.payment_repo.update_status_to_refunded(
                    booking.payment_id
                )
                if refunded_payment is None:
                    logger.warning(
                        "Update payment status to refunded rejected: payment not found, booking_id=%s",
                        booking_id,
                    )
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Payment doesn't exist",
                    )
                await self.user_repo.credit_balance(booking.renter_id, refunded_payment)
            else:
                released_payment = await self.payment_repo.update_status_to_released(
                    booking.payment_id
                )
                if released_payment is None:
                    logger.warning(
                        "Update payment status to released rejected: payment not found, booking_id=%s",
                        booking_id,
                    )
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Payment doesn't exist",
                    )

                commission = PaymentService.commission_calculation(released_payment[0])
                user_id = released_payment[1]
                payout = released_payment[0] - commission
                await self.user_repo.credit_balance(user_id, payout)
            await self.session.commit()
        except HTTPException:
            # Expected business errors are already logged as warnings where they are raised.
            await self.session.rollback()
            raise
        except Exception:
            logger.exception(
                "Unexpected error while cancel statuses, booking_id=%s", booking_id
            )
            await self.session.rollback()
            raise

        logger.info("Booking cancelled: booking_id=%s", booking_id)
        return await self._response_for(booking_id)

    @staticmethod
    def _raise_cannot_cancel(booking_id: UUID) -> NoReturn:
        """Reject a cancel of a booking that is no longer pending or confirmed.

        Raises:
            HTTPException: Always 409.
        """
        logger.warning(
            "Cancel rejected: booking is not active, booking_id=%s", booking_id
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This booking is already cancelled, completed or expired.",
        )
