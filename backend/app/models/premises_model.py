import uuid
from datetime import UTC, datetime
from decimal import Decimal

from database import Base
from sqlalchemy import DECIMAL, TEXT, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from utils.s3_utils import PREMISE_PHOTOS, public_url


class Premise(Base):
    __tablename__ = "premises"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    landlord_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    landlord: Mapped["User"] = relationship(
        back_populates="user_premises",
        single_parent=True,
        foreign_keys=[landlord_id],
    )

    address_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("premise_address.id"), index=True, nullable=False
    )
    address: Mapped["PremiseAddress"] = relationship(
        back_populates="premise",
        foreign_keys=[address_id],
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )
    description: Mapped[str | None] = mapped_column(TEXT)

    feature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("premise_feature.id"), index=True, nullable=False
    )
    feature: Mapped["PremiseFeature"] = relationship(
        back_populates="premise",
        foreign_keys=[feature_id],
    )
    # available, archived, cancelled, pending
    status: Mapped[str] = mapped_column(String, default="pending")
    contact_number: Mapped[str] = mapped_column(String(12), nullable=False)

    premise_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    # The first photo is the cover.
    photos: Mapped[list["PremisePhoto"]] = relationship(
        back_populates="premise",
        order_by="PremisePhoto.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class PremiseAddress(Base):
    __tablename__ = "premise_address"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    city: Mapped[str] = mapped_column(String(128), nullable=False)
    district: Mapped[str] = mapped_column(String(128), nullable=False)
    street: Mapped[str] = mapped_column(String(128), nullable=False)
    house_number: Mapped[str] = mapped_column(String(128), nullable=False)
    premise: Mapped["Premise"] = relationship(back_populates="address")


class PremiseFeature(Base):
    __tablename__ = "premise_feature"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    floor: Mapped[int | None] = mapped_column(nullable=True, default=1)
    rooms: Mapped[int | None] = mapped_column(nullable=True)
    area: Mapped[float] = mapped_column(DECIMAL(10, 2), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal(0))
    premise: Mapped["Premise"] = relationship(back_populates="feature")


class PremisePhoto(Base):
    """A photo stored in S3 under ``premise_photos/<file_name>``."""

    __tablename__ = "premise_photos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    premise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("premises.id", ondelete="CASCADE"), index=True, nullable=False
    )
    file_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    position: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    premise: Mapped["Premise"] = relationship(back_populates="photos")

    @property
    def url(self) -> str:
        return public_url(PREMISE_PHOTOS, self.file_name)
