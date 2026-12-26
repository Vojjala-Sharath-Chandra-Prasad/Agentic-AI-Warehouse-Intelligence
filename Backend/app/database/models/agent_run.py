from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.database.models.operations import Owned, Record
from app.database.models.user import utc_now


class AgentRun(Record, Owned, Base):
    __tablename__ = "agent_runs"
    initiating_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    agent_name: Mapped[str] = mapped_column(String(80), index=True)
    workflow_type: Mapped[str] = mapped_column(String(48), index=True)
    request_id: Mapped[int | None] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(24), default="Pending", index=True)
    input_reference: Mapped[str] = mapped_column(String(160), default="")
    output_reference: Mapped[str] = mapped_column(String(160), default="")
    error_details: Mapped[str | None] = mapped_column(String(400))
    model_version: Mapped[str] = mapped_column(String(64), default="deterministic")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(default=utc_now)
    completed_at: Mapped[datetime | None]


class AgentExecutionStep(Record, Base):
    __tablename__ = "agent_execution_steps"
    agent_run_id: Mapped[int] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), index=True
    )
    step_order: Mapped[int] = mapped_column(Integer, default=1)
    step_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), default="Completed")
    detail: Mapped[str] = mapped_column(String(300), default="")
