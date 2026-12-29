from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PremiseType = Literal["apartments", "house", "country_house", "commercial", "warehouse"]


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ShortAddressResponse(ORMBase):
    street: str
    city: str
    district: str


class FullAddressResponse(ShortAddressResponse):
    house_number: int | None


class AddressCreate(FullAddressResponse):
    # Required: the DB column is NOT NULL.
    house_number: int


class LandlordResponse(ORMBase):
    id: UUID
    username: str
    image_file: str | None = None


class FeatureResponse(ORMBase):
    floor: int | None
    area: float
    rooms: int
    # Decimal, not int: an int would silently drop the cents of the price.
    price: Decimal = Field(gt=0, max_digits=10)


class FeatureCreate(FeatureResponse):
    pass


class PremisePhotoResponse(ORMBase):
    id: UUID
    url: str


class PremiseResponse(ORMBase):
    id: UUID
    # Not a DB column: the service fills it from the Redis counter.
    views: int = 0
    contact_number: str = Field(min_length=1, max_length=12)
    created_at: datetime
    description: str | None
    status: str
    address: FullAddressResponse
    landlord: LandlordResponse
    premise_type: str
    feature: FeatureResponse
    # In display order: the first one is the cover.
    photos: list[PremisePhotoResponse] = []


class ShortPremiseResponse(ORMBase):
    id: UUID
    # Not a DB column: the service fills it from the Redis counter.
    views: int = 0
    created_at: datetime
    status: str
    premise_type: str
    feature: FeatureResponse
    address: ShortAddressResponse
    # In display order: the first one is the cover.
    photos: list[PremisePhotoResponse] = []


class SetPremiseInCache(PremiseResponse):
    pass


class PremiseCreate(ORMBase):
    premise_type: PremiseType
    description: str | None
    contact_number: str = Field(min_length=1, max_length=12)


class PremiseUpdate(ORMBase):
    contact_number: str | None = Field(min_length=1, max_length=12)
    description: str | None
    premise_type: PremiseType | None


class PremiseSearch(BaseModel):
    """Query parameters of ``GET /api/premises``. Every filter is optional.

    ``date_from`` and ``date_to`` must be given together: they keep only
    premises that have no active booking overlapping ``[date_from, date_to)``.
    """

    city: str | None = None
    district: str | None = None
    premise_type: PremiseType | None = None
    price_min: Decimal | None = Field(default=None, ge=0)
    price_max: Decimal | None = Field(default=None, ge=0)
    rooms_min: int | None = Field(default=None, ge=0)
    area_min: Decimal | None = Field(default=None, ge=0)
    date_from: date | None = None
    date_to: date | None = None
    sort: Literal["price", "created_at"] = "created_at"
    order: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class PremisePage(BaseModel):
    """One page of search results plus the total number of matches."""

    items: list[ShortPremiseResponse]
    total: int
    limit: int
    offset: int


class PendingPremisePage(BaseModel):
    """One page of premises awaiting approval plus their total number."""

    items: list[PremiseResponse]
    total: int
    limit: int
    offset: int
