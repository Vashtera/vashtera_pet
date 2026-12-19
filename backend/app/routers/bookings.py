from uuid import UUID

from auth import CurrentUser
from database import get_db
from fastapi import APIRouter, Depends, status
from schemas.bookings_scheme import BookingCreate
from services.bookings_service import BookingService

router = APIRouter()


def get_booking_service(session=Depends(get_db)):
    """Provides a `BookingService` instance as a FastAPI dependency.

    Args:
        session: Database session injected via the `get_db` dependency.

    Returns:
        BookingService: Service wrapping the given database session.
    """
    return BookingService(session)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_booking(
    renter: CurrentUser,
    booking: BookingCreate,
    db: BookingService = Depends(get_booking_service),
):
    """Creates a new booking for the current user.

    The authenticated user is recorded as the renter of the booking.

    Args:
        renter (CurrentUser): Authenticated user making the booking.
        booking (BookingCreate): Booking details (request body).
        db (BookingService): Booking service injected via dependency.

    Returns:
        The newly created booking (HTTP 201).
    """
    return await db.create_booking(renter.id, booking)


@router.post("/{booking_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel_booking(
    booking_id: UUID,
    renter: CurrentUser,
    db: BookingService = Depends(get_booking_service),
):
    """Cancel the current user's booking.

    Refunds the renter if the arrival date has not come yet; otherwise
    pays the landlord minus commission. See
    ``BookingService.cancel_booking_and_payment`` for the full rules.
    """
    return await db.cancel_booking_and_payment(booking_id, renter.id)
