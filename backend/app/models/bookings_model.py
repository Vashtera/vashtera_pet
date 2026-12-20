import uuid
from datetime import UTC, datetime
from decimal import Decimal

from database import Base
from sqlalchemy import DateTime, ForeignKey, Numeric, String, text
from sqlalchemy.dialects.postgresql import DATERANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    premise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("premises.id"), index=True, nullable=False
    )
    premise: Mapped["Premise"] = relationship(foreign_keys=[premise_id])
    renter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    during: Mapped[Range[datetime]] = mapped_column(DATERANGE, nullable=False)
    # "pending", "confirmed", "completed", "cancelled", "expired"
    status: Mapped[str] = mapped_column(String(64), nullable=False, default="pending")
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Total for the whole stay (nights x price), calculated by the backend when
    # the hold is created. Pay charges exactly this amount.
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # NULL while the booking is a pending hold; set when the renter pays.
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id"),
        index=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )

    __table_args__ = (
        # Final guard against double booking: two active bookings of the same
        # premise cannot have overlapping date ranges. Needs the btree_gist
        # extension (for "=" on uuid inside a GiST index). The name is fixed so
        # that create_all (tests) and the Alembic migration produce the same
        # constraint.
        ExcludeConstraint(
            ("premise_id", "="),
            ("during", "&&"),
            name="bookings_premise_id_during_excl",
            where=text("status NOT IN ('completed', 'cancelled', 'expired')"),
        ),
    )
