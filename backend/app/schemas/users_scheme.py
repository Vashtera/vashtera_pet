from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr = Field(max_length=100)


class UserCreate(UserBase):
    contact_number: str = Field(..., min_length=1, max_length=12)
    password: str = Field(min_length=8, max_length=64)


class UserUpdate(UserBase):
    image_file: str | None = Field(default=None, min_length=1, max_length=200)


class UserPrivate(UserBase):
    id: UUID
    image_file: str | None
    image_path: str
    contact_number: str | None
    balance: Decimal | None = Field(default=None, ge=0, max_length=9)
    role: str

    model_config = ConfigDict(from_attributes=True)


class UserPublic(BaseModel):
    id: UUID
    username: str
    image_file: str | None
    image_path: str

    model_config = ConfigDict(from_attributes=True)


class ModeratorPrivate(UserBase):
    id: UUID
    image_file: str | None
    image_path: str
    contact_number: str | None
    role: str

    model_config = ConfigDict(from_attributes=True)


class ModeratorPublic(BaseModel):
    username: str
    role: str

    model_config = ConfigDict(from_attributes=True)


class AdminPrivate(ModeratorPrivate):
    pass


class AdminPublic(ModeratorPublic):
    pass


class UserTopUpBalance(BaseModel):
    sum: Decimal = Field(gt=0)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr = Field(max_length=120)


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class Token(BaseModel):
    access_token: str
    token_type: str
