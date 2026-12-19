import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from core.config import settings
from fastapi import HTTPException, status
from repositories.bookings_repo import BookingRepo, BookingStatus
from repositories.payments_repo import PaymentRepo
from repositories.premises_repo import PremiseRepo
from repositories.users_repo import UserRepo
from schemas.bookings_scheme import BookingCreate
from schemas.payments_scheme import PaymentCreate
from services.payments_service import PaymentService
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

COMMISSION_RATE = Decimal("0.05")


class BookingService:
    def __init__(self, db: AsyncSession):
        self.session = db
        # This session is used exclusively to maintain a single session throughout the entire booking creation, complete and cancel functions.
        self.booking_repo = BookingRepo(db)
        self.payment_repo = PaymentRepo(db)
        self.premise_repo = PremiseRepo(db)
        self.user_repo = UserRepo(db)

    async def check_conflicts_service(self, booking: BookingCreate) -> None:
        """
        Function for checking conflicts and protecting against incorrect date input.

        Args:
            booking - Schema for creating a booking that contains the premise ID, check-in date, and check-out date.
        """
        if booking.date_from >= booking.date_to:
            # Validation to prevent the check-out date from being equal to the check-in date and avoid database-level errors.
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
            # Validation to prevent creating a booking for dates in the past.
            logger.warning(
                "Booking rejected: check-in in the past, premise_id=%s, date_from=%s",
                booking.premise_id,
                booking.date_from,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot enter a date from the past.",
            )
        conflicts = await self.booking_repo.check_conflict(booking)
        # A variable that calls the repository to check for conflicts at the database level and prevent date overlaps.
        if conflicts:
            logger.warning(
                "Booking rejected: dates overlap, premise_id=%s, date_from=%s, date_to=%s",
                booking.premise_id,
                booking.date_from,
                booking.date_to,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The selected time range is conflicts with an existing bookings for this time",
            )

    async def create_booking(self, renter_id: UUID, booking: BookingCreate):
        """
        Function for creating a booking for a registered user.

        Args:
            renter_id - ID of the registered user who creates the booking.
            booking - Schema for creating a booking that contains the premise ID, check-in date, and check-out date.

        Returns:
            A new booking with an associated released_payment created for it and the booking marked as paid.

        Raises:
            HTTP_404 - In case the landlord or the premises do not exist.
            HTTP_409 - Foreign key, uniqueness, or date constraint violation.
            HTTP_403 - If user wants book his own premise
        """
        await self.check_conflicts_service(booking)
        # First, check for date conflicts and overlapping dates at the database level.

        try:
            landlord = await self.premise_repo.get_premises_landlord(booking.premise_id)
            if landlord is None:
                logger.error(
                    "Booking rejected: landlord is None, premise_id=%s",
                    booking.premise_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Landlord not found"
                )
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
            if premise.status == BookingStatus.CONFIRMED:
                logger.error(
                    "Booking rejected: attempt to book an already booked space, premise_id=%s",
                    booking.premise_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="You cannot book a space that has already been booked",
                )

            premise_price = await self.premise_repo.get_premise_price_by_premise_id(
                booking.premise_id
            )

            total_price = PaymentService.calculator(
                premise_price, Range(booking.date_from, booking.date_to)
            )
            # This variable retrieves the total amount by calling a separate function that calculates the number of nights for the booking.

            deducted = await self.payment_repo.balance_deduction(renter_id, total_price)
            # The user's balance is being deducted along with the total booking amount.
            if deducted is None:
                logger.warning(
                    "Booking rejected: insufficient funds, renter_id=%s, total=%s",
                    renter_id,
                    total_price,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail="Insufficient funds"
                )

            payment_data = PaymentCreate(
                from_user_id=renter_id,
                to_landlord_id=landlord.id,
                for_premise_id=premise.id,
                total=total_price,
            )
            new_payment = await self.payment_repo.create_payment(payment_data)
            # If an error occurs in the previous balance deduction function,
            # the released_payment creation function will not be called, and the transaction will be rolled back using `rollback()`.

            expires_at = datetime.now(UTC) + timedelta(
                minutes=settings.booking_hold_minutes
            )

            new_booking = await self.booking_repo.create_booking(
                renter_id, booking, new_payment.id, expires_at
            )
            # Finally, if the previous functions execute successfully,
            # the booking will be created and the ID of the newly created released_payment will be passed to it.
            new_booking_id = await self.booking_repo.get_a_new_booking_id_by_renter_id(
                renter_id
            )
            await self.booking_repo.update_status_to_confirmed(new_booking_id)

            await self.session.flush()
            await self.session.commit()
            return new_booking
        except IntegrityError as e:
            # If the database raises an integrity error inside the `try` block (foreign key, uniqueness, or our date constraint violation),
            # this block is executed. `e` stores information about the error.
            await self.session.rollback()
            if getattr(e.orig, "sqlstate", None) == "23P01":
                # `e.orig` is the original PostgreSQL driver error.
                # It has a `sqlstate` code. `23P01` means "exclusion constraint violation",
                # which indicates a violation of our date-overlap constraint.
                # `getattr(..., None)` safely returns `None` if the attribute does not exist, preventing the code from crashing.
                logger.warning(
                    "Booking rejected by DB constraint (race condition): "
                    "premise_id=%s, date_from=%s, date_to=%s",
                    booking.premise_id,
                    booking.date_from,
                    booking.date_to,
                )
                raise HTTPException(status_code=409, detail="Dates are already booked")
            logger.exception(
                "Unexpected integrity error while creating booking: premise_id=%s",
                booking.premise_id,
            )
            raise
        except OperationalError as e:
            await self.session.rollback()
            if getattr(e.orig, "sqlstate", None) == "40P01":
                logger.warning(
                    "Deadlock while creating booking: premise_id=%s", booking.premise_id
                )
                raise HTTPException(status_code=409, detail="Dates are already booked")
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

    async def cancel_booking_and_payment(self, booking_id: UUID, renter_id: UUID) -> None:
        """Cancel a confirmed booking and settle its frozen payment.

        The booking is always cancelled, so its dates become available again.
        The money depends on the current date:

        * Before the arrival date: the payment is refunded to the renter.
        * On or after the arrival date: no refund. The payment is released to
          the landlord minus the platform commission.

        All changes happen in a single transaction: the booking status, the
        payment status and the balance update are committed together, or
        rolled back together on any error.

        Args:
            booking_id: ID of the booking to cancel.
            renter_id: ID of the user who requests the cancellation. Must be
                the renter who made the booking.

        Raises:
            HTTPException: 404 if the booking does not exist or belongs to
                another user, or if its payment is not in the expected state.
        """
        booking = await self.booking_repo.get_booking_with_renter_by_id(
            booking_id, renter_id
        )
        if booking is None:
            logger.warning(
                "Complete booking rejected: bookingnot found, booking_id=%s", booking_id
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Booking doesn't exist"
            )
        try:
            arrival_date = await self.booking_repo.get_arrival_date_by_id(booking_id)
            if arrival_date is None:
                logger.error(
                    "Cancel booking rejected: booking not found, booking_id=%s",
                    booking_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Booking doesn't exist",
                )

            await self.booking_repo.update_status_to_cancelled(booking_id)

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
        except Exception:
            logger.exception(
                "Unexpected error while cancel statuses, booking_id=%s", booking_id
            )
            await self.session.rollback()
            raise
