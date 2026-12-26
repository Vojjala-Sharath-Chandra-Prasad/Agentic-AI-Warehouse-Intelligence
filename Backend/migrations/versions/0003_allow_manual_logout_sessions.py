"""allow manual logout sessions

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 16:05:52.899826

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(
        "user_sessions", "expires_at", existing_type=mysql.DATETIME(), nullable=True
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Older releases require a deadline and cannot use persistent sessions.
    sessions = sa.table("user_sessions", sa.column("expires_at"))
    op.execute(
        sessions.update()
        .where(sessions.c.expires_at.is_(None))
        .values(expires_at=sa.func.utc_timestamp())
    )
    op.alter_column(
        "user_sessions", "expires_at", existing_type=mysql.DATETIME(), nullable=False
    )
