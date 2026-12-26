from fastapi import APIRouter
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.schemas.optimization import (
    CompleteMovementTaskInput,
    RejectRecommendationInput,
    RunSlottingInput,
)
from app.services import optimization_service

router = APIRouter(
    prefix="/optimization", tags=["Product Slotting Optimization"], route_class=AuthRoute
)


@router.post("/slotting/run")
def run_slotting_optimization(payload: RunSlottingInput, user: Admin, db: Database):
    return optimization_service.run_slotting_optimization(db, user.id, payload)


@router.post("/slotting/seed-sample")
def seed_slotting_sample(
    user: Admin, db: Database, warehouse_id: PositiveInt | None = None
):
    return optimization_service.seed_slotting_sample(db, user.id, warehouse_id=warehouse_id)


@router.get("/runs")
def list_optimization_runs(
    user: Admin, db: Database, warehouse_id: PositiveInt | None = None
):
    return {"items": optimization_service.list_runs(db, user.id, warehouse_id=warehouse_id)}


@router.get("/runs/{run_id}")
def get_optimization_run(run_id: PositiveInt, user: Admin, db: Database):
    return optimization_service.get_run(db, user.id, run_id)


@router.get("/runs/{run_id}/recommendations")
def get_run_recommendations(
    run_id: PositiveInt, user: Admin, db: Database, status: str = ""
):
    return {
        "items": optimization_service.list_run_recommendations(
            db, user.id, run_id, status=status
        )
    }


@router.get("/runs/{run_id}/metrics")
def get_run_metrics(run_id: PositiveInt, user: Admin, db: Database):
    return optimization_service.get_run_metrics(db, user.id, run_id)


@router.post("/recommendations/{rec_id}/accept")
def accept_recommendation(rec_id: PositiveInt, user: Admin, db: Database):
    return optimization_service.accept_recommendation(db, user.id, rec_id)


@router.post("/recommendations/{rec_id}/reject")
def reject_recommendation(
    rec_id: PositiveInt,
    user: Admin,
    db: Database,
    payload: RejectRecommendationInput | None = None,
):
    return optimization_service.reject_recommendation(
        db, user.id, rec_id, payload or RejectRecommendationInput()
    )


@router.get("/movement-tasks")
def list_movement_tasks(
    user: Admin,
    db: Database,
    status: str = "",
    warehouse_id: PositiveInt | None = None,
):
    return {
        "items": optimization_service.list_movement_tasks(
            db, user.id, status=status, warehouse_id=warehouse_id
        )
    }


@router.post("/movement-tasks/{task_id}/complete")
def complete_movement_task(
    task_id: PositiveInt,
    user: Admin,
    db: Database,
    payload: CompleteMovementTaskInput | None = None,
):
    return optimization_service.complete_movement_task(
        db, user.id, user.id, task_id, payload or CompleteMovementTaskInput()
    )
