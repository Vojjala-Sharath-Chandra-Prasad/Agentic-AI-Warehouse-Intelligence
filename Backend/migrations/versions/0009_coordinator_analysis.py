"""coordinator agent runs and request budget

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-17 15:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add request budget column and coordinator_runs table."""
    op.add_column(
        "company_requests",
        sa.Column(
            "preferred_budget_inr", sa.Numeric(precision=14, scale=2), nullable=True
        ),
    )
    op.create_table(
        "coordinator_runs",
        sa.Column("company_id", sa.BigInteger(), nullable=True),
        sa.Column("provider_id", sa.BigInteger(), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("weights", sa.JSON(), nullable=False),
        sa.Column("agent_statuses", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["provider_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["request_id"], ["company_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_coordinator_runs_company_id"),
        "coordinator_runs",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_coordinator_runs_provider_id"),
        "coordinator_runs",
        ["provider_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_coordinator_runs_request_id"),
        "coordinator_runs",
        ["request_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove coordinator_runs table and request budget column."""
    op.drop_index(op.f("ix_coordinator_runs_request_id"), table_name="coordinator_runs")
    op.drop_index(op.f("ix_coordinator_runs_provider_id"), table_name="coordinator_runs")
    op.drop_index(op.f("ix_coordinator_runs_company_id"), table_name="coordinator_runs")
    op.drop_table("coordinator_runs")
    op.drop_column("company_requests", "preferred_budget_inr")
