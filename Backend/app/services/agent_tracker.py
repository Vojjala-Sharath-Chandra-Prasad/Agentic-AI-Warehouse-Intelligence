"""Unified execution tracking for all 7 LangGraph/domain agents."""

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import Role
from app.database.models.agent_run import AgentExecutionStep, AgentRun
from app.database.models.user import utc_now
from app.database.repositories.operations import stamp
from app.schemas.auth import Profile

SLOTTING_ERROR = "Optimization failed. Check the layout and inventory, then retry."


def sanitize_error_message(raw: str | None) -> str | None:
    if not raw:
        return None
    # Strip paths, secrets, URLs, or stack traces before persisting user-visible failures
    clean = str(raw).splitlines()[0][:240]
    for token in ("api_key", "key=", "password", "secret", "mysql"):
        if token in clean.lower():
            return "Internal agent dependency error occurred; please inspect server configuration."
    return clean


def record_agent_execution(
    db: Session,
    *,
    owner_id: int,
    initiating_user_id: int,
    agent_name: str,
    workflow_type: str,
    status: str,
    request_id: int | None = None,
    input_reference: str = "",
    output_reference: str = "",
    error_details: str | None = None,
    model_version: str = "deterministic",
    duration_ms: int = 0,
    steps: list[dict] | None = None,
    auto_commit: bool = False,
) -> AgentRun:
    now = utc_now()
    run = AgentRun(
        owner_id=owner_id,
        initiating_user_id=initiating_user_id,
        organization_id=owner_id,
        agent_name=agent_name,
        workflow_type=workflow_type,
        request_id=request_id,
        status=status,
        input_reference=input_reference[:155],
        output_reference=output_reference[:155],
        error_details=sanitize_error_message(error_details),
        model_version=model_version[:60],
        duration_ms=max(0, int(duration_ms)),
        started_at=now,
        completed_at=now if status in ("Completed", "Failed") else None,
    )
    db.add(run)
    db.flush()
    for idx, step in enumerate(steps or [], start=1):
        db.add(
            AgentExecutionStep(
                agent_run_id=run.id,
                step_order=idx,
                step_name=str(step.get("step_name", f"Step {idx}"))[:115],
                status=str(step.get("status", status))[:24],
                detail=str(step.get("detail", ""))[:295],
            )
        )
    if auto_commit:
        db.commit()
        db.refresh(run)
    return run


def serialize_agent_run(db: Session, r: AgentRun, *, include_steps: bool = False) -> dict:
    payload = {
        "id": r.id,
        "agent_name": r.agent_name,
        "workflow_type": r.workflow_type,
        "request_id": r.request_id,
        "initiating_user_id": r.initiating_user_id,
        "organization_id": r.organization_id,
        "status": r.status,
        "input_reference": r.input_reference,
        "output_reference": r.output_reference,
        # Older slotting runs could include a provider's raw exception string.
        "error_details": (
            SLOTTING_ERROR
            if r.workflow_type == "slotting" and r.error_details
            else sanitize_error_message(r.error_details)
        ),
        "model_version": r.model_version,
        "duration_ms": r.duration_ms,
        "started_at": stamp(r.started_at),
        "completed_at": stamp(r.completed_at),
    }
    if include_steps:
        steps = list(
            db.scalars(
                select(AgentExecutionStep)
                .where(AgentExecutionStep.agent_run_id == r.id)
                .order_by(AgentExecutionStep.step_order)
            )
        )
        payload["steps"] = [
            {
                "id": s.id,
                "step_order": s.step_order,
                "step_name": s.step_name,
                "status": s.status,
                "detail": s.detail,
            }
            for s in steps
        ]
    return payload


def list_agent_runs(
    db: Session, user: Profile, *, agent_name: str = "", status: str = "", limit: int = 50
) -> list[dict]:
    if user.role == Role.supplier:
        raise HTTPException(403, "Suppliers cannot access internal planning agent logs.")

    q = select(AgentRun)
    if user.role == Role.warehouse:
        q = q.where(AgentRun.owner_id == user.id)
    else:
        q = q.where(
            or_(AgentRun.initiating_user_id == user.id, AgentRun.organization_id == user.id)
        )
    if agent_name.strip():
        q = q.where(AgentRun.agent_name == agent_name.strip())
    if status.strip():
        q = q.where(AgentRun.status == status.strip())
    rows = list(db.scalars(q.order_by(AgentRun.id.desc()).limit(min(200, max(1, limit)))))
    return [serialize_agent_run(db, r, include_steps=True) for r in rows]


def get_agent_run(db: Session, user: Profile, run_id: int) -> dict:
    if user.role == Role.supplier:
        raise HTTPException(403, "Unauthorized.")
    row = db.get(AgentRun, run_id)
    if not row:
        raise HTTPException(404, "Agent run not found.")
    if user.role == Role.warehouse and row.owner_id != user.id:
        raise HTTPException(404, "Agent run not found.")
    if user.role == Role.company and row.initiating_user_id != user.id:
        raise HTTPException(403, "Unauthorized access to organization agent run.")
    return serialize_agent_run(db, row, include_steps=True)


def agent_summary(db: Session, user: Profile) -> dict:
    runs = list_agent_runs(db, user, limit=200)
    by_agent: dict[str, dict] = {}
    for r in runs:
        b = by_agent.setdefault(
            r["agent_name"],
            {"agent_name": r["agent_name"], "runs": 0, "completed": 0, "failed": 0, "avg_duration_ms": 0},
        )
        b["runs"] += 1
        if r["status"] == "Completed":
            b["completed"] += 1
        elif r["status"] == "Failed":
            b["failed"] += 1
        b["avg_duration_ms"] += r["duration_ms"]
    for b in by_agent.values():
        b["avg_duration_ms"] = round(b["avg_duration_ms"] / max(1, b["runs"]), 1)
    return {
        "total_runs": len(runs),
        "completed_runs": sum(1 for r in runs if r["status"] == "Completed"),
        "failed_runs": sum(1 for r in runs if r["status"] == "Failed"),
        "agents": list(by_agent.values()),
    }
