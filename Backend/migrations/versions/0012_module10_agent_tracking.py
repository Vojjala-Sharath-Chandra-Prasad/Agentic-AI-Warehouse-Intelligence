"""module 10 unified agent execution tracking

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-17 21:40:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("initiating_user_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("organization_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("agent_name", sa.String(length=80), nullable=False),
        sa.Column("workflow_type", sa.String(length=48), nullable=False),
        sa.Column("request_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Pending"),
        sa.Column("input_reference", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("output_reference", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("error_details", sa.String(length=400), nullable=True),
        sa.Column("model_version", sa.String(length=64), nullable=False, server_default="deterministic"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_agent_runs_owner_id", "agent_runs", ["owner_id"])
    op.create_index("ix_agent_runs_agent_name", "agent_runs", ["agent_name"])
    op.create_index("ix_agent_runs_status", "agent_runs", ["status"])

    op.create_table(
        "agent_execution_steps",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("agent_run_id", sa.BigInteger(), sa.ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("step_name", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="Completed"),
        sa.Column("detail", sa.String(length=300), nullable=False, server_default=""),
    )
    op.create_index("ix_agent_execution_steps_run_id", "agent_execution_steps", ["agent_run_id"])


def downgrade() -> None:
    op.drop_table("agent_execution_steps")
    op.drop_table("agent_runs")
