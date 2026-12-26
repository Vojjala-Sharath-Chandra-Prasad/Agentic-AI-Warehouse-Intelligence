from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import PositiveInt
from sqlalchemy import update

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.database.models import Role
from app.database.models.operations import (
    Facility,
    Inventory,
    Supplier,
    WarehouseActivity,
)
from app.database.repositories import operations as repo
from app.schemas.auth import Profile, SessionProfile
from app.schemas.operations import (
    AnalysisInput,
    Intake,
    ProposalDecision,
    ReadThrough,
    Review,
    SiteInput,
    StockInput,
    Submission,
    SupplierInput,
)
from app.services import operations as service
from app.services import proposals

router = APIRouter(tags=["Operations"], route_class=AuthRoute)


def require_role(role: Role):
    def check(session: Annotated[SessionProfile, Depends(get_current_session)]):
        if session.user.role != role:
            raise HTTPException(403, "This account cannot access that workspace.")
        return session.user

    return check


Admin = Annotated[Profile, Depends(require_role(Role.warehouse))]
Company = Annotated[Profile, Depends(require_role(Role.company))]


@router.get("/warehouse/dashboard")
def dashboard(user: Admin, db: Database):
    return repo.dashboard(db, user.id)


@router.get("/company/planning-requests")
def company_requests(user: Company, db: Database):
    return repo.company_workspace(db, user.id)


@router.get("/company/nearby-services")
def company_nearby_services(user: Company, db: Database):
    return repo.company_nearby_services(db)


@router.post("/company/planning-requests", status_code=204)
def submit(data: Submission, user: Company, db: Database):
    service.submit_request(db, user, data)


@router.post("/warehouse/planning-requests/{key}/analysis", status_code=204)
def analyze(key: PositiveInt, data: AnalysisInput, user: Admin, db: Database):
    proposals.analyze(db, user.id, key, data)


@router.post("/warehouse/planning-requests/{key}/publish", status_code=204)
def publish(key: PositiveInt, revision: PositiveInt, user: Admin, db: Database):
    proposals.publish(db, user.id, key, revision)


@router.patch("/company/proposals/{key}", status_code=204)
def decide(key: PositiveInt, data: ProposalDecision, user: Company, db: Database):
    proposals.respond(db, user.id, key, data.status)


@router.post("/warehouse/planning-requests", status_code=204)
def record_request(data: Intake, user: Admin, db: Database):
    service.submit_request(db, user, data)


@router.patch("/warehouse/planning-requests/{key}", status_code=204)
def review(key: PositiveInt, data: Review, user: Admin, db: Database):
    service.review_request(db, user.id, key, data.status)


@router.post("/warehouse/facilities", status_code=204)
def add_facility(data: SiteInput, user: Admin, db: Database):
    service.save_record(db, user.id, Facility, data)


@router.put("/warehouse/facilities/{key}", status_code=204)
def edit_facility(
    key: PositiveInt, version: PositiveInt, data: SiteInput, user: Admin, db: Database
):
    service.save_record(db, user.id, Facility, data, key, version)


@router.post("/warehouse/inventory", status_code=204)
def add_stock(data: StockInput, user: Admin, db: Database):
    service.save_record(db, user.id, Inventory, data)


@router.put("/warehouse/inventory/{key}", status_code=204)
def edit_stock(
    key: PositiveInt, version: PositiveInt, data: StockInput, user: Admin, db: Database
):
    service.save_record(db, user.id, Inventory, data, key, version)


@router.post("/warehouse/suppliers", status_code=204)
def add_supplier(data: SupplierInput, user: Admin, db: Database):
    service.save_record(db, user.id, Supplier, data)


@router.put("/warehouse/suppliers/{key}", status_code=204)
def edit_supplier(
    key: PositiveInt,
    version: PositiveInt,
    data: SupplierInput,
    user: Admin,
    db: Database,
):
    service.save_record(db, user.id, Supplier, data, key, version)


@router.patch("/warehouse/notifications/read", status_code=204)
def mark_read(data: ReadThrough, user: Admin, db: Database):
    db.execute(
        update(WarehouseActivity)
        .where(
            WarehouseActivity.owner_id == user.id, WarehouseActivity.id <= data.through
        )
        .values(seen=True)
    )
    db.commit()
