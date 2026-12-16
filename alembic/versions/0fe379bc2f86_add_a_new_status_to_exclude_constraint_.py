"""add a new status to exclude constraint in booking model

Revision ID: 0fe379bc2f86
Revises: 1c171190deef
Create Date: 2026-12-16 15:49:41.689705

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0fe379bc2f86"
down_revision: Union[str, Sequence[str], None] = "1c171190deef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Remove legacy objects and fix the booking exclusion constraint."""
    # Legacy objects (order matters: FK and column first, then tables)
    op.drop_constraint("premises_type_id_fkey", "premises", type_="foreignkey")
    op.drop_index("ix_premises_type_id", table_name="premises")
    op.drop_column("premises", "type_id")
    op.drop_index("ix_premise_type_id", table_name="premise_type")
    op.drop_table("premise_type")
    op.drop_index("ix_roles_id", table_name="roles")
    op.drop_table("roles")

    # Exclusion constraint: finished, cancelled and expired bookings must not block dates
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_premise_id_during_excl")
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT bookings_premise_id_during_excl
        EXCLUDE USING gist (premise_id WITH =, during WITH &&)
        WHERE (status NOT IN ('completed', 'cancelled', 'expired'))
        """
    )


def downgrade() -> None:
    """Restore the previous constraint (legacy tables are intentionally not recreated)."""
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_premise_id_during_excl")
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT bookings_premise_id_during_excl
        EXCLUDE USING gist (premise_id WITH =, during WITH &&)
        """
    )
    # ### end Alembic commands ###
