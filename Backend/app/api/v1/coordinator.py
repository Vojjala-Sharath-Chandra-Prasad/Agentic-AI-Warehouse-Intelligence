from fastapi import APIRouter
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin, Company
from app.schemas.coordinator import CoordinatorRunInput, WeightsInput
from app.services import coordinator

router = APIRouter(tags=["Operations"], route_class=AuthRoute)


@router.get("/company/coordinator/runs")
def company_runs(user: Company, db: Database):
    return coordinator.list_company_runs(db, user.id)


@router.get("/company/coordinator/runs/{run_id}")
def company_run_detail(run_id: PositiveInt, user: Company, db: Database):
    return coordinator.get_company_run(db, user.id, run_id)


@router.post("/company/coordinator/run")
def run_company_coordinator(
    data: CoordinatorRunInput, user: Company, db: Database
):
    return coordinator.execute_run(
        db, company_id=user.id, provider_owner=None, payload=data
    )


@router.patch("/company/coordinator/runs/{run_id}/reweight")
def reweight_company_coordinator(
    run_id: PositiveInt, data: WeightsInput, user: Company, db: Database
):
    return coordinator.reweight_company_run(db, user.id, run_id, data)


@router.get("/warehouse/coordinator/requests/{request_id}")
def warehouse_request_coordinator(
    request_id: PositiveInt, user: Admin, db: Database
):
    return coordinator.get_warehouse_request_run(db, user.id, request_id)


@router.post("/warehouse/coordinator/requests/{request_id}/run")
def run_warehouse_request_coordinator(
    request_id: PositiveInt,
    user: Admin,
    db: Database,
    data: WeightsInput | None = None,
):
    payload = CoordinatorRunInput(
        request_id=request_id, weights=data or WeightsInput()
    )
    return coordinator.execute_run(
        db, company_id=None, provider_owner=user.id, payload=payload
    )
