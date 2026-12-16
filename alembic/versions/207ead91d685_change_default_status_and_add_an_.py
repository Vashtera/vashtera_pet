"""change default status and add an expires_at column in booking model

Revision ID: 207ead91d685
Revises: 40dd7b8c37af
Create Date: 2026-12-16 15:37:03.516448

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "207ead91d685"
down_revision: Union[str, Sequence[str], None] = "40dd7b8c37af"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add expires_at column to bookings (booking hold expiration time)."""
    op.add_column(
        "bookings",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Remove expires_at column from bookings."""
    op.drop_column("bookings", "expires_at")
    # ### end Alembic commands ###
