from datetime import UTC, datetime

from database import Base
from sqlalchemy import DateTime, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import DATERANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True, unique=True, index=True)
    premise_id: Mapped[int] = mapped_column(
        ForeignKey("premises.id"), index=True, nullable=False
    )
    renter_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    during: Mapped[Range[datetime]] = mapped_column(DATERANGE, nullable=False)
    # "pending", "confirmed", "completed", "cancelled", "expired"
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id"),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        ExcludeConstraint(
            ("premise_id", "="),
            ("during", "&&"),
            where=text("status NOT IN ('completed', 'cancelled', 'expired')"),
        ),
    )
