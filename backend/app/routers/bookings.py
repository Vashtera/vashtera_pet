from uuid import UUID

from auth import CurrentUser
from cache.redis import RedisCacheBackend, get_cache
from database import get_db
from dependencies.rate_limit import limit_booking_creation
from fastapi import APIRouter, Depends, status
from schemas.bookings_scheme import BookingCreate, BookingResponse
from services.bookings_service import BookingService

router = APIRouter()


def get_booking_service(
    session=Depends(get_db),
    cache: RedisCacheBackend = Depends(get_cache),
):
    """Provides a `BookingService` instance as a FastAPI dependency.

    Args:
        session: Database session injected via the `get_db` dependency.
        cache: Shared Redis backend injected via the `get_cache` dependency.

    Returns:
        BookingService: Service wrapping the given database session.
    """
    return BookingService(session, cache)


@router.post(
    "",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_booking_creation)],
)
async def create_booking(
    renter: CurrentUser,
    booking: BookingCreate,
    db: BookingService = Depends(get_booking_service),
):
    """Creates a booking as a 15-minute hold for the current user.

    The dates are blocked, but no money moves yet. The response contains the
    price calculated by the server and ``seconds_left`` for the countdown.
    The renter pays with ``POST /api/bookings/{booking_id}/pay``.

    Args:
        renter (CurrentUser): Authenticated user making the booking.
        booking (BookingCreate): Premise and dates (request body).
        db (BookingService): Booking service injected via dependency.

    Returns:
        BookingResponse: The new ``pending`` booking (HTTP 201).
    """
    return await db.create_hold(renter.id, booking)


@router.get(
    "/{booking_id}", response_model=BookingResponse, status_code=status.HTTP_200_OK
)
async def get_booking(
    booking_id: UUID,
    renter: CurrentUser,
    db: BookingService = Depends(get_booking_service),
):
    """Returns one of the current user's bookings.

    The booking page uses it to survive a page reload (status and countdown).

    Args:
        booking_id (UUID): ID of the booking (path parameter).
        renter (CurrentUser): Authenticated user; must be the booking's renter.
        db (BookingService): Booking service injected via dependency.

    Returns:
        BookingResponse: The booking with a fresh ``seconds_left``.
    """
    return await db.get_booking(booking_id, renter.id)


@router.post(
    "/{booking_id}/pay",
    response_model=BookingResponse,
    status_code=status.HTTP_200_OK,
)
async def pay_booking(
    booking_id: UUID,
    renter: CurrentUser,
    db: BookingService = Depends(get_booking_service),
):
    """Pays for the current user's hold and confirms the booking.

    Charges the price stored on the booking. 409 if the hold has expired or
    the booking is already paid or cancelled; 400 if the balance is too low.
    See ``BookingService.pay_booking`` for the full rules.

    Args:
        booking_id (UUID): ID of the booking (path parameter).
        renter (CurrentUser): Authenticated user; must be the booking's renter.
        db (BookingService): Booking service injected via dependency.

    Returns:
        BookingResponse: The ``confirmed`` booking.
    """
    return await db.pay_booking(booking_id, renter.id)


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    status_code=status.HTTP_200_OK,
)
async def cancel_booking(
    booking_id: UUID,
    renter: CurrentUser,
    db: BookingService = Depends(get_booking_service),
):
    """Cancel the current user's booking.

    An unpaid hold is simply cancelled. For a paid booking the renter is
    refunded if the arrival date has not come yet; otherwise the landlord
    is paid minus commission. See ``BookingService.cancel_booking_and_payment``
    for the full rules.

    Returns:
        BookingResponse: The ``cancelled`` booking.
    """
    return await db.cancel_booking_and_payment(booking_id, renter.id)
