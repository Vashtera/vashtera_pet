from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from schemas.premises_scheme import ShortPremiseResponse


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BookingCreate(ORMBase):
    """Request body for creating a booking (a 15-minute hold).

    The price is not part of the request: the backend calculates it.
    """

    premise_id: UUID
    date_from: date
    date_to: date


class BookingResponse(BaseModel):
    """A booking as returned by the API.

    ``seconds_left`` is calculated with the database clock, so the frontend
    countdown does not depend on the browser's clock. It is 0 for bookings
    that are not pending.
    """

    id: UUID
    premise: ShortPremiseResponse
    renter_id: UUID
    date_from: date
    date_to: date
    status: Literal["pending", "confirmed", "completed", "cancelled", "expired"]
    total_price: Decimal = Field(gt=0, max_length=9)
    payment_id: UUID | None
    expires_at: datetime
    seconds_left: int
    created_at: datetime
