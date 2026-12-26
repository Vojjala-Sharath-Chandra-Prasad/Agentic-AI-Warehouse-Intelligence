"""Company portal endpoints for Inventory, Order History, Analytics, Suppliers, and Warehouses."""

from fastapi import APIRouter
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Company
from app.schemas.company_portal import (
    CompanyInventoryCreate,
    CompanyInventoryUpdate,
    CompanyPurchaseRequestCreate,
    CompanySupplierCreate,
    CompanySupplierUpdate,
)
from app.services import company_portal_service as service

router = APIRouter(
    prefix="/company", tags=["Company Operations"], route_class=AuthRoute
)


@router.get("/inventory")
def list_company_inventory(
    user: Company,
    db: Database,
    q: str = "",
    warehouse_id: PositiveInt | None = None,
    category: str = "",
    status: str = "",
):
    return service.get_company_inventory(
        db, user, q=q, warehouse_id=warehouse_id, category=category, status=status
    )


@router.post("/inventory", status_code=201)
def create_company_inventory(
    payload: CompanyInventoryCreate, user: Company, db: Database
):
    return service.create_company_inventory(db, user, payload)


@router.patch("/inventory/{inventory_id}")
def update_company_inventory(
    inventory_id: PositiveInt,
    payload: CompanyInventoryUpdate,
    user: Company,
    db: Database,
):
    return service.update_company_inventory(db, user, inventory_id, payload)


@router.get("/orders")
def list_company_orders(
    user: Company,
    db: Database,
    q: str = "",
    status: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    warehouse_id: PositiveInt | None = None,
):
    return service.get_company_orders(
        db,
        user,
        q=q,
        status=status,
        date_from=date_from,
        date_to=date_to,
        warehouse_id=warehouse_id,
    )


@router.get("/analytics")
def company_analytics(
    user: Company,
    db: Database,
    warehouse_id: PositiveInt | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
):
    return service.get_company_analytics(
        db, user, warehouse_id=warehouse_id, date_from=date_from, date_to=date_to
    )


@router.get("/suppliers")
def list_company_suppliers(
    user: Company,
    db: Database,
    q: str = "",
    category: str = "",
    status: str = "",
):
    return service.get_company_suppliers(
        db, user, q=q, category=category, status=status
    )


@router.post("/suppliers", status_code=201)
def create_company_supplier(
    payload: CompanySupplierCreate, user: Company, db: Database
):
    return service.create_company_supplier(db, user, payload)


@router.patch("/suppliers/{supplier_id}")
def update_company_supplier(
    supplier_id: PositiveInt,
    payload: CompanySupplierUpdate,
    user: Company,
    db: Database,
):
    return service.update_company_supplier(db, user, supplier_id, payload)


@router.get("/warehouses")
def list_company_warehouses(
    user: Company,
    db: Database,
    q: str = "",
    city: str = "",
    status: str = "",
):
    return service.get_company_warehouses(db, user, q=q, city=city, status=status)


@router.post("/purchase-requests", status_code=201)
def create_company_purchase_request(
    payload: CompanyPurchaseRequestCreate, user: Company, db: Database
):
    return service.create_company_purchase_request(db, user, payload)


@router.post("/orders/{request_id}/receive")
def receive_company_order(
    request_id: PositiveInt, user: Company, db: Database
):
    return service.receive_company_order(db, user, request_id)
