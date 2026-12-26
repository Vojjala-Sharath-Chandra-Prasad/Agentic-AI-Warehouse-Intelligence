from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.schemas.auth import Profile, SessionProfile
from app.services import agent_tracker

router = APIRouter(prefix="/agents", tags=["Agent Execution"], route_class=AuthRoute)


def _current_user(
    session: Annotated[SessionProfile, Depends(get_current_session)],
) -> Profile:
    return session.user


CurrentUser = Annotated[Profile, Depends(_current_user)]


@router.get("/runs")
def list_agent_runs(
    user: CurrentUser,
    db: Database,
    agent_name: str = "",
    status: str = "",
    limit: int = Query(default=50, ge=1, le=200),
):
    return {
        "items": agent_tracker.list_agent_runs(
            db, user, agent_name=agent_name, status=status, limit=limit
        )
    }


@router.get("/runs/{run_id}")
def get_agent_run(run_id: PositiveInt, user: CurrentUser, db: Database):
    return agent_tracker.get_agent_run(db, user, run_id)


@router.get("/summary")
def get_agent_summary(user: CurrentUser, db: Database):
    return agent_tracker.agent_summary(db, user)
