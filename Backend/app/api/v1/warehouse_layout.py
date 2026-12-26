from fastapi import APIRouter
from pydantic import PositiveInt

from app.api.v1.auth import AuthRoute, Database
from app.api.v1.operations import Admin
from app.schemas.warehouse_layout import (
    AisleInput,
    LayoutCreateInput,
    LayoutUpdateInput,
    RackInput,
    ShelfInput,
    StorageAssignmentCreate,
    StorageBinCreate,
    StorageBinUpdate,
    ZoneInput,
)
from app.services import layout_service, storage_service

router = APIRouter(tags=["Warehouse Layout & Storage"], route_class=AuthRoute)


@router.get("/warehouses/{warehouse_id}/layout")
def get_warehouse_layout(warehouse_id: PositiveInt, user: Admin, db: Database):
    return layout_service.get_full_layout_view(db, user.id, warehouse_id)


@router.post("/warehouses/{warehouse_id}/layout", status_code=201)
def create_warehouse_layout(
    warehouse_id: PositiveInt, payload: LayoutCreateInput, user: Admin, db: Database
):
    return layout_service.create_layout(db, user.id, warehouse_id, payload)


@router.patch("/warehouses/{warehouse_id}/layout")
def update_warehouse_layout(
    warehouse_id: PositiveInt, payload: LayoutUpdateInput, user: Admin, db: Database
):
    return layout_service.update_layout(db, user.id, warehouse_id, payload)


@router.get("/warehouses/{warehouse_id}/zones")
def list_warehouse_zones(warehouse_id: PositiveInt, user: Admin, db: Database):
    return {"items": layout_service.list_zones(db, user.id, warehouse_id)}


@router.post("/warehouses/{warehouse_id}/zones", status_code=201)
def create_warehouse_zone(
    warehouse_id: PositiveInt, payload: ZoneInput, user: Admin, db: Database
):
    return layout_service.create_zone(db, user.id, warehouse_id, payload)


@router.post("/warehouses/{warehouse_id}/aisles", status_code=201)
def create_warehouse_aisle(
    warehouse_id: PositiveInt, payload: AisleInput, user: Admin, db: Database
):
    return layout_service.create_aisle(db, user.id, warehouse_id, payload)


@router.post("/warehouses/{warehouse_id}/racks", status_code=201)
def create_warehouse_rack(
    warehouse_id: PositiveInt, payload: RackInput, user: Admin, db: Database
):
    return layout_service.create_rack(db, user.id, warehouse_id, payload)


@router.post("/warehouses/{warehouse_id}/shelves", status_code=201)
def create_warehouse_shelf(
    warehouse_id: PositiveInt, payload: ShelfInput, user: Admin, db: Database
):
    return layout_service.create_shelf(db, user.id, warehouse_id, payload)


@router.get("/warehouses/{warehouse_id}/storage-locations")
def list_storage_locations(
    warehouse_id: PositiveInt,
    user: Admin,
    db: Database,
    zone_id: PositiveInt | None = None,
    status: str = "",
):
    return {
        "items": storage_service.list_storage_locations(
            db, user.id, warehouse_id, zone_id=zone_id, status=status
        )
    }


@router.post("/storage-locations", status_code=201)
def create_storage_location(payload: StorageBinCreate, user: Admin, db: Database):
    return storage_service.create_storage_location(db, user.id, payload)


@router.get("/storage-locations/{location_id}")
def get_storage_location(location_id: PositiveInt, user: Admin, db: Database):
    return storage_service.get_storage_location(db, user.id, location_id)


@router.patch("/storage-locations/{location_id}")
def update_storage_location(
    location_id: PositiveInt, payload: StorageBinUpdate, user: Admin, db: Database
):
    return storage_service.update_storage_location(db, user.id, location_id, payload)


@router.delete("/storage-locations/{location_id}")
def delete_storage_location(location_id: PositiveInt, user: Admin, db: Database):
    return storage_service.delete_storage_location(db, user.id, location_id)


@router.get("/storage-assignments")
def list_storage_assignments(
    user: Admin,
    db: Database,
    warehouse_id: PositiveInt | None = None,
):
    return {
        "items": storage_service.list_storage_assignments(
            db, user.id, warehouse_id=warehouse_id
        )
    }


@router.post("/storage-assignments", status_code=201)
def assign_product_to_storage(
    payload: StorageAssignmentCreate, user: Admin, db: Database
):
    return storage_service.assign_product_to_bin(db, user.id, payload)
