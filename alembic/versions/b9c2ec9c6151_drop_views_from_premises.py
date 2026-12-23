"""drop views from premises

Revision ID: b9c2ec9c6151
Revises: 263febcdb15b
Create Date: 2026-12-23 16:25:54.737110

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b9c2ec9c6151'
down_revision: Union[str, Sequence[str], None] = '263febcdb15b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop the column: views are counted only in Redis."""
    op.drop_column("premises", "views")


def downgrade() -> None:
    """Add the column back. The old values are gone, so every row gets 0."""
    op.add_column(
        "premises",
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
    )
