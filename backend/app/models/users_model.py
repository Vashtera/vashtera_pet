import uuid
from datetime import UTC, datetime
from decimal import Decimal

from core.config import settings
from database import Base
from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )
    contact_number: Mapped[str] = mapped_column(
        String(12), nullable=True, unique=True, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(200), nullable=False)
    image_file: Mapped[str | None] = mapped_column(String(200))
    reset_tokens: Mapped["PasswordResetToken"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    # user, landlord, moderator, admin
    role: Mapped[str] = mapped_column(String, default="user")
    user_premises: Mapped[list["Premise"]] = relationship(
        back_populates="landlord",
        cascade="all, delete-orphan",
    )

    # TEMPORARY
    @property
    def image_path(self) -> str:
        if self.image_file:
            return f"https://{settings.s3_bucket_name}.s3.{settings.s3_region}.amazonaws.com/profile_pics/{self.image_file}"
        return "/static/profile_pics/default.png"


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )
    user: Mapped["User"] = relationship(
        back_populates="reset_tokens",
    )
