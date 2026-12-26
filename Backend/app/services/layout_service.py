from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.operations import Facility
from app.database.models.storage_location import StorageBin
from app.database.models.warehouse_layout import (
    RackShelf,
    WarehouseAisle,
    WarehouseLayout,
    WarehouseRack,
    WarehouseZone,
)
from app.database.repositories.operations import stamp
from app.schemas.warehouse_layout import (
    AisleInput,
    LayoutCreateInput,
    LayoutUpdateInput,
    RackInput,
    ShelfInput,
    ZoneInput,
)


def _owned_facility(db: Session, owner_id: int, warehouse_id: int) -> Facility:
    fac = db.scalar(
        select(Facility).where(Facility.id == warehouse_id, Facility.owner_id == owner_id)
    )
    if not fac:
        raise HTTPException(404, "Warehouse facility not found.")
    return fac


def _serialize_layout(layout: WarehouseLayout) -> dict:
    return {
        "id": layout.id,
        "warehouse_id": layout.warehouse_id,
        "layout_version": layout.layout_version,
        "name": layout.name,
        "length_m": float(layout.length_m),
        "width_m": float(layout.width_m),
        "height_m": float(layout.height_m),
        "total_floor_area_m2": float(layout.total_floor_area_m2),
        "grid_rows": layout.grid_rows,
        "grid_cols": layout.grid_cols,
        "receiving_x": layout.receiving_x,
        "receiving_y": layout.receiving_y,
        "dispatch_x": layout.dispatch_x,
        "dispatch_y": layout.dispatch_y,
        "blocked_cells": layout.blocked_cells or [],
        "walkable_paths": layout.walkable_paths or [],
        "status": layout.status,
        "updated_at": stamp(layout.updated_at or layout.created_at),
    }


def _check_grid_bounds(layout: WarehouseLayout, x: int, y: int, label: str) -> None:
    if x < 0 or y < 0 or x >= layout.grid_cols or y >= layout.grid_rows:
        raise HTTPException(
            422,
            f"{label} coordinates ({x}, {y}) exceed warehouse grid bounds ({layout.grid_cols}x{layout.grid_rows}).",
        )


def get_active_layout(db: Session, owner_id: int, warehouse_id: int) -> WarehouseLayout:
    _owned_facility(db, owner_id, warehouse_id)
    layout = db.scalar(
        select(WarehouseLayout)
        .where(
            WarehouseLayout.owner_id == owner_id,
            WarehouseLayout.warehouse_id == warehouse_id,
            WarehouseLayout.status == "Active",
        )
        .order_by(WarehouseLayout.layout_version.desc())
    )
    if not layout:
        raise HTTPException(404, "No active floor layout exists for this warehouse.")
    return layout


def create_layout(
    db: Session, owner_id: int, warehouse_id: int, payload: LayoutCreateInput
) -> dict:
    _owned_facility(db, owner_id, warehouse_id)
    if (
        payload.receiving_x >= payload.grid_cols
        or payload.receiving_y >= payload.grid_rows
        or payload.dispatch_x >= payload.grid_cols
        or payload.dispatch_y >= payload.grid_rows
    ):
        raise HTTPException(422, "Receiving or dispatch coordinates exceed warehouse grid boundaries.")

    latest = db.scalar(
        select(WarehouseLayout)
        .where(WarehouseLayout.warehouse_id == warehouse_id)
        .order_by(WarehouseLayout.layout_version.desc())
    )
    next_ver = (latest.layout_version + 1) if latest else 1
    if latest and latest.status == "Active":
        latest.status = "Archived"

    area = Decimal(payload.length_m) * Decimal(payload.width_m)
    row = WarehouseLayout(
        owner_id=owner_id,
        warehouse_id=warehouse_id,
        layout_version=next_ver,
        name=payload.name,
        length_m=payload.length_m,
        width_m=payload.width_m,
        height_m=payload.height_m,
        total_floor_area_m2=area,
        grid_rows=payload.grid_rows,
        grid_cols=payload.grid_cols,
        receiving_x=payload.receiving_x,
        receiving_y=payload.receiving_y,
        dispatch_x=payload.dispatch_x,
        dispatch_y=payload.dispatch_y,
        blocked_cells=payload.blocked_cells,
        walkable_paths=payload.walkable_paths,
        status="Active",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_layout(row)


def update_layout(
    db: Session, owner_id: int, warehouse_id: int, payload: LayoutUpdateInput
) -> dict:
    layout = get_active_layout(db, owner_id, warehouse_id)
    data = payload.model_dump(exclude_none=True)
    for k, v in data.items():
        setattr(layout, k, v)
    _check_grid_bounds(layout, layout.receiving_x, layout.receiving_y, "Receiving dock")
    _check_grid_bounds(layout, layout.dispatch_x, layout.dispatch_y, "Dispatch bay")
    layout.total_floor_area_m2 = Decimal(layout.length_m) * Decimal(layout.width_m)
    db.commit()
    db.refresh(layout)
    return _serialize_layout(layout)


def list_zones(db: Session, owner_id: int, warehouse_id: int) -> list[dict]:
    _owned_facility(db, owner_id, warehouse_id)
    rows = list(
        db.scalars(
            select(WarehouseZone)
            .where(WarehouseZone.owner_id == owner_id, WarehouseZone.warehouse_id == warehouse_id)
            .order_by(WarehouseZone.code)
        )
    )
    return [
        {
            "id": z.id,
            "layout_id": z.layout_id,
            "warehouse_id": z.warehouse_id,
            "code": z.code,
            "name": z.name,
            "zone_type": z.zone_type,
            "x_start": z.x_start,
            "y_start": z.y_start,
            "x_end": z.x_end,
            "y_end": z.y_end,
            "color_hex": z.color_hex,
        }
        for z in rows
    ]


def create_zone(db: Session, owner_id: int, warehouse_id: int, payload: ZoneInput) -> dict:
    layout = (
        db.scalar(
            select(WarehouseLayout).where(
                WarehouseLayout.id == payload.layout_id,
                WarehouseLayout.owner_id == owner_id,
                WarehouseLayout.warehouse_id == warehouse_id,
            )
        )
        if payload.layout_id
        else get_active_layout(db, owner_id, warehouse_id)
    )
    if not layout:
        raise HTTPException(404, "Layout not found.")
    if payload.x_end < payload.x_start or payload.y_end < payload.y_start:
        raise HTTPException(422, "Zone end coordinates must be >= start coordinates.")
    _check_grid_bounds(layout, payload.x_end, payload.y_end, f"Zone {payload.code}")

    # Prevent overlapping zones inside the same layout
    existing = list(
        db.scalars(select(WarehouseZone).where(WarehouseZone.layout_id == layout.id))
    )
    for z in existing:
        overlap_x = not (payload.x_end < z.x_start or payload.x_start > z.x_end)
        overlap_y = not (payload.y_end < z.y_start or payload.y_start > z.y_end)
        if overlap_x and overlap_y:
            raise HTTPException(
                409, f"Zone {payload.code} overlaps existing zone {z.code}."
            )

    row = WarehouseZone(
        owner_id=owner_id,
        layout_id=layout.id,
        warehouse_id=warehouse_id,
        code=payload.code.upper(),
        name=payload.name,
        zone_type=payload.zone_type,
        x_start=payload.x_start,
        y_start=payload.y_start,
        x_end=payload.x_end,
        y_end=payload.y_end,
        color_hex=payload.color_hex,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A zone with this code already exists in this layout.") from None
    db.refresh(row)
    return {
        "id": row.id,
        "layout_id": row.layout_id,
        "warehouse_id": row.warehouse_id,
        "code": row.code,
        "name": row.name,
        "zone_type": row.zone_type,
        "x_start": row.x_start,
        "y_start": row.y_start,
        "x_end": row.x_end,
        "y_end": row.y_end,
        "color_hex": row.color_hex,
    }


def create_aisle(db: Session, owner_id: int, warehouse_id: int, payload: AisleInput) -> dict:
    zone = db.scalar(
        select(WarehouseZone).where(
            WarehouseZone.id == payload.zone_id,
            WarehouseZone.owner_id == owner_id,
            WarehouseZone.warehouse_id == warehouse_id,
        )
    )
    if not zone:
        raise HTTPException(404, "Zone not found in this warehouse.")
    layout = db.get(WarehouseLayout, zone.layout_id)
    _check_grid_bounds(layout, payload.x_end, payload.y_end, f"Aisle {payload.code}")
    row = WarehouseAisle(
        owner_id=owner_id,
        zone_id=zone.id,
        warehouse_id=warehouse_id,
        code=payload.code.upper(),
        name=payload.name,
        x_start=payload.x_start,
        y_start=payload.y_start,
        x_end=payload.x_end,
        y_end=payload.y_end,
        width_m=payload.width_m,
        is_walkable=payload.is_walkable,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Aisle code already exists in this zone.") from None
    db.refresh(row)
    return {
        "id": row.id,
        "zone_id": row.zone_id,
        "warehouse_id": row.warehouse_id,
        "code": row.code,
        "name": row.name,
        "x_start": row.x_start,
        "y_start": row.y_start,
        "x_end": row.x_end,
        "y_end": row.y_end,
        "width_m": float(row.width_m),
        "is_walkable": row.is_walkable,
    }


def create_rack(db: Session, owner_id: int, warehouse_id: int, payload: RackInput) -> dict:
    aisle = db.scalar(
        select(WarehouseAisle).where(
            WarehouseAisle.id == payload.aisle_id,
            WarehouseAisle.owner_id == owner_id,
            WarehouseAisle.warehouse_id == warehouse_id,
        )
    )
    if not aisle:
        raise HTTPException(404, "Aisle not found in this warehouse.")
    zone = db.get(WarehouseZone, aisle.zone_id)
    layout = db.get(WarehouseLayout, zone.layout_id)
    _check_grid_bounds(layout, payload.x_coord, payload.y_coord, f"Rack {payload.code}")
    conflict = db.scalar(
        select(WarehouseRack).where(
            WarehouseRack.warehouse_id == warehouse_id,
            WarehouseRack.x_coord == payload.x_coord,
            WarehouseRack.y_coord == payload.y_coord,
        )
    )
    if conflict:
        raise HTTPException(409, f"Rack {conflict.code} already occupies ({payload.x_coord}, {payload.y_coord}).")

    row = WarehouseRack(
        owner_id=owner_id,
        aisle_id=aisle.id,
        zone_id=aisle.zone_id,
        warehouse_id=warehouse_id,
        code=payload.code.upper(),
        x_coord=payload.x_coord,
        y_coord=payload.y_coord,
        max_weight_kg=payload.max_weight_kg,
        allowed_storage_type=payload.allowed_storage_type,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Rack code already exists in this aisle.") from None
    db.refresh(row)
    return {
        "id": row.id,
        "aisle_id": row.aisle_id,
        "zone_id": row.zone_id,
        "warehouse_id": row.warehouse_id,
        "code": row.code,
        "x_coord": row.x_coord,
        "y_coord": row.y_coord,
        "max_weight_kg": float(row.max_weight_kg),
        "allowed_storage_type": row.allowed_storage_type,
        "status": row.status,
    }


def create_shelf(db: Session, owner_id: int, warehouse_id: int, payload: ShelfInput) -> dict:
    rack = db.scalar(
        select(WarehouseRack).where(
            WarehouseRack.id == payload.rack_id,
            WarehouseRack.owner_id == owner_id,
            WarehouseRack.warehouse_id == warehouse_id,
        )
    )
    if not rack:
        raise HTTPException(404, "Rack not found in this warehouse.")
    row = RackShelf(
        owner_id=owner_id,
        rack_id=rack.id,
        warehouse_id=warehouse_id,
        code=payload.code.upper(),
        level_number=payload.level_number,
        z_coord_m=payload.z_coord_m,
        max_weight_kg=payload.max_weight_kg,
        height_cm=payload.height_cm,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Shelf code already exists in this rack.") from None
    db.refresh(row)
    return {
        "id": row.id,
        "rack_id": row.rack_id,
        "warehouse_id": row.warehouse_id,
        "code": row.code,
        "level_number": row.level_number,
        "z_coord_m": float(row.z_coord_m),
        "max_weight_kg": float(row.max_weight_kg),
        "height_cm": float(row.height_cm),
    }


def get_full_layout_view(db: Session, owner_id: int, warehouse_id: int) -> dict:
    _owned_facility(db, owner_id, warehouse_id)
    layout = db.scalar(
        select(WarehouseLayout)
        .where(
            WarehouseLayout.owner_id == owner_id,
            WarehouseLayout.warehouse_id == warehouse_id,
            WarehouseLayout.status == "Active",
        )
        .order_by(WarehouseLayout.layout_version.desc())
    )
    if not layout:
        return {
            "layout": None,
            "zones": [],
            "aisles": [],
            "racks": [],
            "shelves": [],
            "bin_count": 0,
        }
    zones = list_zones(db, owner_id, warehouse_id)
    aisles = [
        {
            "id": a.id,
            "zone_id": a.zone_id,
            "code": a.code,
            "name": a.name,
            "x_start": a.x_start,
            "y_start": a.y_start,
            "x_end": a.x_end,
            "y_end": a.y_end,
            "width_m": float(a.width_m),
            "is_walkable": a.is_walkable,
        }
        for a in db.scalars(
            select(WarehouseAisle).where(WarehouseAisle.warehouse_id == warehouse_id).order_by(WarehouseAisle.code)
        )
    ]
    racks = [
        {
            "id": r.id,
            "aisle_id": r.aisle_id,
            "zone_id": r.zone_id,
            "code": r.code,
            "x_coord": r.x_coord,
            "y_coord": r.y_coord,
            "max_weight_kg": float(r.max_weight_kg),
            "allowed_storage_type": r.allowed_storage_type,
            "status": r.status,
        }
        for r in db.scalars(
            select(WarehouseRack).where(WarehouseRack.warehouse_id == warehouse_id).order_by(WarehouseRack.code)
        )
    ]
    shelves = [
        {
            "id": s.id,
            "rack_id": s.rack_id,
            "code": s.code,
            "level_number": s.level_number,
            "z_coord_m": float(s.z_coord_m),
            "max_weight_kg": float(s.max_weight_kg),
            "height_cm": float(s.height_cm),
        }
        for s in db.scalars(
            select(RackShelf).where(RackShelf.warehouse_id == warehouse_id).order_by(RackShelf.rack_id, RackShelf.level_number)
        )
    ]
    bins_count = db.query(StorageBin).filter(StorageBin.warehouse_id == warehouse_id).count()
    return {
        "layout": _serialize_layout(layout),
        "zones": zones,
        "aisles": aisles,
        "racks": racks,
        "shelves": shelves,
        "bin_count": bins_count,
    }
