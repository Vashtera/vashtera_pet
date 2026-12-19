from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ShortAddressResponse(ORMBase):
    street: str
    city: str
    district: str


class FullAddressResponse(ShortAddressResponse):
    house_number: int | None


class AddressCreate(FullAddressResponse):
    pass


class LandlordResponse(ORMBase):
    id: UUID
    username: str
    image_file: str | None = None


class FeatureResponse(ORMBase):
    image: str | None = None
    floor: int | None
    area: float
    rooms: int
    price: int


class FeatureCreate(FeatureResponse):
    pass


class PremiseResponse(ORMBase):
    id: UUID
    views: int
    contact_number: str
    created_at: datetime
    description: str | None
    status: str
    address: FullAddressResponse
    landlord: LandlordResponse
    premise_type: str
    feature: FeatureResponse


class ShortPremiseResponse(ORMBase):
    id: UUID
    views: int
    created_at: datetime
    premise_type: str
    feature: FeatureResponse
    address: ShortAddressResponse


class SetPremiseInCache(PremiseResponse):
    pass


class PremiseCreate(ORMBase):
    premise_type: Literal[
        "apartments", "house", "country_house", "commercial", "warehouse"
    ]
    description: str | None
    contact_number: str


class PremiseUpdate(ORMBase):
    contact_number: str | None
    description: str | None
    premise_type: (
        Literal["apartments", "house", "country_house", "commercial", "warehouse"]
        | None
    )
