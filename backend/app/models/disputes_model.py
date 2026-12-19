import uuid
from datetime import UTC, datetime

from database import Base
from sqlalchemy import TEXT, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column


class Dispute(Base):
    __tablename__ = "disputes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    renter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    landlord_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id"), index=True, nullable=False
    )
    mod_dispute: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(TEXT, nullable=False)
    # under_review, two_party_dispute_resolution, three_party_dispute_resolution, completed
    status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="under_review"
    )
    decision: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )
