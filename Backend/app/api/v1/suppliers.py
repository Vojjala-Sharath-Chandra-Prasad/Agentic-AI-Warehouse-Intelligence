from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.api.v1.operations import Admin, require_role
from app.database.models import Role, User
from app.schemas.auth import Profile, SessionProfile
from app.schemas.product import SupplierCatalogInput, SupplierCatalogUpdate
from app.services import supplier_service

router = APIRouter(tags=["Suppliers"], route_class=AuthRoute)

SupplierRole = Annotated[Profile, Depends(require_role(Role.supplier))]


def _warehouse_or_supplier(
    session: Annotated[SessionProfile, Depends(get_current_session)],
) -> Profile:
    if session.user.role not in (Role.warehouse, Role.supplier):
        raise HTTPException(403, "Unauthorized.")
    return session.user


@router.get("/suppliers")
def list_suppliers(
    user: Annotated[Profile, Depends(_warehouse_or_supplier)], db: Database
):
    return {"items": supplier_service.list_suppliers(db)}


@router.get("/suppliers/{supplier_id}/products")
def list_supplier_products(
    supplier_id: PositiveInt, user: Admin, db: Database
):
    return {"items": supplier_service.list_supplier_products(db, supplier_id)}


@router.get("/supplier/dashboard")
def get_supplier_dashboard(user: SupplierRole, db: Database):
    user_row = db.get(User, user.id)
    return supplier_service.get_supplier_dashboard(db, user_row)


@router.get("/supplier/transactions")
def get_supplier_transactions(user: SupplierRole, db: Database):
    user_row = db.get(User, user.id)
    return supplier_service.get_supplier_transactions(db, user_row)


@router.get("/supplier/catalog")
def get_supplier_catalog(user: SupplierRole, db: Database):
    user_row = db.get(User, user.id)
    return {"items": supplier_service.list_my_catalog(db, user_row)}


@router.post("/supplier/catalog", status_code=201)
def add_catalog_item(
    payload: SupplierCatalogInput, user: SupplierRole, db: Database
):
    user_row = db.get(User, user.id)
    return supplier_service.create_catalog_item(db, user_row, payload)


@router.patch("/supplier/catalog/{item_id}")
def update_catalog_item(
    item_id: PositiveInt,
    payload: SupplierCatalogUpdate,
    user: SupplierRole,
    db: Database,
):
    user_row = db.get(User, user.id)
    return supplier_service.update_catalog_item(db, user_row, item_id, payload)
