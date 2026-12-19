"""bookings hold total price and nullable payment

Revision ID: f603106bdac7
Revises: 113566d531b8
Create Date: 2026-12-19 15:02:45.423388

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f603106bdac7"
down_revision: Union[str, Sequence[str], None] = "113566d531b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add bookings.total_price and make bookings.payment_id nullable.

    A booking now starts as a pending hold without a payment, so payment_id
    must allow NULL. The price is stored on the booking when the hold is
    created. Existing bookings already have a payment, so their price is
    copied from it before the column becomes NOT NULL.
    """
    op.add_column(
        "bookings",
        sa.Column("total_price", sa.Numeric(precision=12, scale=2), nullable=True),
    )
    op.execute(
        """
        UPDATE bookings
        SET total_price = payments.total
        FROM payments
        WHERE payments.id = bookings.payment_id
        """
    )
    op.alter_column("bookings", "total_price", nullable=False)
    op.alter_column("bookings", "payment_id", existing_type=sa.UUID(), nullable=True)


def downgrade() -> None:
    """Revert to a NOT NULL payment_id and drop total_price.

    Fails on purpose if unpaid holds (payment_id IS NULL) still exist: they
    must be removed or expired by hand first, the migration will not delete data.
    """
    op.alter_column("bookings", "payment_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("bookings", "total_price")
