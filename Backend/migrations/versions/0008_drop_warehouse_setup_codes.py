"""drop warehouse setup codes

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17 14:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop unused warehouse_setup_codes table."""
    op.drop_table("warehouse_setup_codes")


def downgrade() -> None:
    """Recreate warehouse_setup_codes table."""
    op.create_table(
        "warehouse_setup_codes",
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("email"),
    )
