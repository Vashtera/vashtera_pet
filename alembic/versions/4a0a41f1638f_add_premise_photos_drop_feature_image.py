"""add premise photos drop feature image

Revision ID: 4a0a41f1638f
Revises: b9c2ec9c6151
Create Date: 2026-12-23 16:44:36.731455

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4a0a41f1638f'
down_revision: Union[str, Sequence[str], None] = 'b9c2ec9c6151'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the photos table and drop the old image URL of the features."""
    op.create_table(
        "premise_photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("premise_id", sa.Uuid(), nullable=False),
        sa.Column("file_name", sa.String(length=64), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["premise_id"], ["premises.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_name"),
    )
    op.create_index(
        op.f("ix_premise_photos_premise_id"), "premise_photos", ["premise_id"]
    )
    op.drop_column("premise_feature", "image")


def downgrade() -> None:
    """Bring the old column back empty and drop the photos table.

    The files stay in S3: remove the ``premise_photos/`` prefix by hand.
    """
    op.add_column("premise_feature", sa.Column("image", sa.String(), nullable=True))
    op.drop_index(op.f("ix_premise_photos_premise_id"), table_name="premise_photos")
    op.drop_table("premise_photos")
