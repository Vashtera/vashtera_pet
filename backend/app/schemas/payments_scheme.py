from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from schemas.premises_scheme import PremiseResponse
from schemas.users_scheme import UserPrivate, UserPublic


class PaymentBase(BaseModel):
    id: UUID
    from_user: UserPublic
    to_landlord: UserPrivate
    for_premise: PremiseResponse
    total: Decimal = Field(gt=0, max_length=9)


class PaymentCreate(BaseModel):
    from_user_id: UUID
    to_landlord_id: UUID
    for_premise_id: UUID
    total: Decimal = Field(gt=0, max_length=9)

    model_config = ConfigDict(
        from_attributes=True,
    )


class PaymentResponse(PaymentBase):
    model_config = ConfigDict(
        from_attributes=True,
    )
