from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin, require_role
from app.database.models import Role
from app.schemas.auth import Profile
from app.schemas.purchase_request import (
    DispatchRequestInput,
    ReceiveDeliveryInput,
    RejectRequestInput,
)
from app.services import replenishment_service

router = APIRouter(
    prefix="/purchase-requests", tags=["Purchase Requests"], route_class=AuthRoute
)

SupplierRole = Annotated[Profile, Depends(require_role(Role.supplier))]


@router.get("")
def list_purchase_requests(user: SupplierRole, db: Database, status: str = ""):
    return {"items": replenishment_service.list_purchase_requests(db, user, status=status)}


@router.get("/{request_id}")
def get_purchase_request(request_id: PositiveInt, user: SupplierRole, db: Database):
    return replenishment_service.get_purchase_request(db, user, request_id)


@router.post("/{request_id}/accept")
def accept_purchase_request(
    request_id: PositiveInt, user: SupplierRole, db: Database
):
    return replenishment_service.accept_request(db, user, request_id)


@router.post("/{request_id}/reject")
def reject_purchase_request(
    request_id: PositiveInt,
    payload: RejectRequestInput,
    user: SupplierRole,
    db: Database,
):
    return replenishment_service.reject_request(db, user, request_id, payload)


@router.post("/{request_id}/dispatch")
def dispatch_purchase_request(
    request_id: PositiveInt,
    user: SupplierRole,
    db: Database,
    payload: DispatchRequestInput | None = None,
):
    return replenishment_service.dispatch_request(
        db, user, request_id, payload or DispatchRequestInput()
    )


@router.post("/{request_id}/receive")
def receive_purchase_delivery(
    request_id: PositiveInt,
    user: Admin,
    db: Database,
    payload: ReceiveDeliveryInput | None = None,
):
    return replenishment_service.receive_delivery(
        db, user, request_id, payload or ReceiveDeliveryInput()
    )
