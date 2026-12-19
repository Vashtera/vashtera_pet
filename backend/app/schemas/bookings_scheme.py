from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from schemas.premises_scheme import ShortPremiseResponse
from schemas.users_scheme import UserPublic


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BookingCreate(ORMBase):
    premise_id: UUID
    date_from: date
    date_to: date


class BookingResponse(ORMBase):
    id: UUID
    premise: ShortPremiseResponse
    landlord: UserPublic
    date_from: date
    date_to: date
    status: Literal["pending", "approve", "reject"]
    payment: str
    created_at: datetime


class BookingUpdate(ORMBase):
    date_from: datetime | None
    date_to: datetime | None
