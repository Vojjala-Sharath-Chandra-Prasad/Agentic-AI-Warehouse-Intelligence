from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.inventory import Product
from app.database.models.operations import Facility, Inventory
from app.database.models.storage_assignment import ProductStorageAssignment
from app.database.models.storage_location import StorageBin
from app.database.models.warehouse_layout import (
    RackShelf,
    WarehouseAisle,
    WarehouseLayout,
    WarehouseRack,
    WarehouseZone,
)
from app.database.repositories.operations import stamp
from app.optimization.capacity_calculator import evaluate_bin_capacity, unit_volume_cm3
from app.optimization.compatibility_checker import check_compatibility
from app.schemas.warehouse_layout import (
    StorageAssignmentCreate,
    StorageBinCreate,
    StorageBinUpdate,
)
from app.services.audit import log_audit


def serialize_bin(
    b: StorageBin,
    *,
    zone_code: str = "",
    aisle_code: str = "",
    rack_code: str = "",
    shelf_code: str = "",
    shelf_level: int = 1,
    rack_status: str = "Active",
    assignments: list[dict] | None = None,
) -> dict:
    max_v = float(b.max_volume_cm3 or 0)
    occ_v = float(b.occupied_volume_cm3 or 0)
    max_w = float(b.max_weight_kg or 0)
    occ_w = float(b.occupied_weight_kg or 0)
    return {
        "id": b.id,
        "warehouse_id": b.warehouse_id,
        "layout_id": b.layout_id,
        "zone_id": b.zone_id,
        "zone_code": zone_code,
        "aisle_id": b.aisle_id,
        "aisle_code": aisle_code,
        "rack_id": b.rack_id,
        "rack_code": rack_code,
        "rack_status": rack_status,
        "shelf_id": b.shelf_id,
        "shelf_code": shelf_code,
        "shelf_level": shelf_level,
        "bin_code": b.bin_code,
        "location_code": b.location_code,
        "length_cm": float(b.length_cm),
        "width_cm": float(b.width_cm),
        "height_cm": float(b.height_cm),
        "max_weight_kg": max_w,
        "max_volume_cm3": max_v,
        "occupied_quantity": b.occupied_quantity,
        "occupied_weight_kg": occ_w,
        "occupied_volume_cm3": occ_v,
        "volume_utilization_pct": round((occ_v / max_v * 100.0) if max_v > 0 else 0.0, 2),
        "weight_utilization_pct": round((occ_w / max_w * 100.0) if max_w > 0 else 0.0, 2),
        "x_coord": b.x_coord,
        "y_coord": b.y_coord,
        "z_coord": float(b.z_coord),
        "access_x": b.access_x,
        "access_y": b.access_y,
        "storage_type": b.storage_type,
        "status": b.status,
        "assignments": assignments or [],
        "updated_at": stamp(b.updated_at or b.created_at),
    }


def list_storage_locations(
    db: Session,
    owner_id: int,
    warehouse_id: int,
    *,
    zone_id: int | None = None,
    status: str = "",
) -> list[dict]:
    fac = db.scalar(
        select(Facility).where(Facility.id == warehouse_id, Facility.owner_id == owner_id)
    )
    if not fac:
        raise HTTPException(404, "Warehouse facility not found.")

    q = (
        select(StorageBin, WarehouseZone.code, WarehouseAisle.code, WarehouseRack.code, WarehouseRack.status, RackShelf.code, RackShelf.level_number)
        .join(WarehouseZone, WarehouseZone.id == StorageBin.zone_id)
        .join(WarehouseAisle, WarehouseAisle.id == StorageBin.aisle_id)
        .join(WarehouseRack, WarehouseRack.id == StorageBin.rack_id)
        .join(RackShelf, RackShelf.id == StorageBin.shelf_id)
        .where(StorageBin.owner_id == owner_id, StorageBin.warehouse_id == warehouse_id)
    )
    if zone_id:
        q = q.where(StorageBin.zone_id == zone_id)
    if status.strip():
        q = q.where(StorageBin.status == status.strip())
    rows = db.execute(q.order_by(StorageBin.location_code)).all()

    assign_rows = db.execute(
        select(ProductStorageAssignment, Product.name, Product.sku, Product.category, Product.handling_type)
        .join(Product, Product.id == ProductStorageAssignment.product_id)
        .where(
            ProductStorageAssignment.warehouse_id == warehouse_id,
            ProductStorageAssignment.status == "Active",
        )
    ).all()
    by_bin: dict[int, list[dict]] = {}
    for a, pname, psku, pcat, phandling in assign_rows:
        by_bin.setdefault(a.bin_id, []).append(
            {
                "id": a.id,
                "product_id": a.product_id,
                "product_name": pname,
                "sku": psku,
                "category": pcat,
                "handling_type": phandling,
                "inventory_id": a.inventory_id,
                "assigned_quantity": a.assigned_quantity,
                "assigned_weight_kg": float(a.assigned_weight_kg),
                "assigned_volume_cm3": float(a.assigned_volume_cm3),
            }
        )

    return [
        serialize_bin(
            b,
            zone_code=zc,
            aisle_code=ac,
            rack_code=rc,
            rack_status=rstat,
            shelf_code=sc,
            shelf_level=slvl,
            assignments=by_bin.get(b.id, []),
        )
        for b, zc, ac, rc, rstat, sc, slvl in rows
    ]


def get_storage_location(db: Session, owner_id: int, location_id: int) -> dict:
    row = db.execute(
        select(StorageBin, WarehouseZone.code, WarehouseAisle.code, WarehouseRack.code, WarehouseRack.status, RackShelf.code, RackShelf.level_number)
        .join(WarehouseZone, WarehouseZone.id == StorageBin.zone_id)
        .join(WarehouseAisle, WarehouseAisle.id == StorageBin.aisle_id)
        .join(WarehouseRack, WarehouseRack.id == StorageBin.rack_id)
        .join(RackShelf, RackShelf.id == StorageBin.shelf_id)
        .where(StorageBin.id == location_id, StorageBin.owner_id == owner_id)
    ).first()
    if not row:
        raise HTTPException(404, "Storage location not found.")
    b, zc, ac, rc, rstat, sc, slvl = row
    assigns = [
        {
            "id": a.id,
            "product_id": a.product_id,
            "product_name": pname,
            "sku": psku,
            "assigned_quantity": a.assigned_quantity,
        }
        for a, pname, psku in db.execute(
            select(ProductStorageAssignment, Product.name, Product.sku)
            .join(Product, Product.id == ProductStorageAssignment.product_id)
            .where(ProductStorageAssignment.bin_id == b.id, ProductStorageAssignment.status == "Active")
        ).all()
    ]
    return serialize_bin(
        b,
        zone_code=zc,
        aisle_code=ac,
        rack_code=rc,
        rack_status=rstat,
        shelf_code=sc,
        shelf_level=slvl,
        assignments=assigns,
    )


def create_storage_location(db: Session, owner_id: int, payload: StorageBinCreate) -> dict:
    shelf = db.scalar(
        select(RackShelf).where(RackShelf.id == payload.shelf_id, RackShelf.owner_id == owner_id)
    )
    if not shelf:
        raise HTTPException(404, "Shelf not found.")
    rack = db.get(WarehouseRack, shelf.rack_id)
    aisle = db.get(WarehouseAisle, rack.aisle_id)
    zone = db.get(WarehouseZone, aisle.zone_id)
    layout = db.get(WarehouseLayout, zone.layout_id)

    x_coord = payload.x_coord if payload.x_coord is not None else rack.x_coord
    y_coord = payload.y_coord if payload.y_coord is not None else rack.y_coord
    if x_coord >= layout.grid_cols or y_coord >= layout.grid_rows:
        raise HTTPException(422, "Bin coordinates exceed warehouse layout boundaries.")

    ax = payload.access_x if payload.access_x is not None else max(0, min(layout.grid_cols - 1, aisle.x_start))
    ay = payload.access_y if payload.access_y is not None else max(0, min(layout.grid_rows - 1, y_coord))

    bcode = payload.bin_code.upper()
    loc_code = f"{zone.code}-{aisle.code}-{rack.code}-{shelf.code}-{bcode}"
    max_vol = Decimal(str(unit_volume_cm3(payload.length_cm, payload.width_cm, payload.height_cm)))

    row = StorageBin(
        owner_id=owner_id,
        warehouse_id=zone.warehouse_id,
        layout_id=layout.id,
        zone_id=zone.id,
        aisle_id=aisle.id,
        rack_id=rack.id,
        shelf_id=shelf.id,
        bin_code=bcode,
        location_code=loc_code,
        length_cm=payload.length_cm,
        width_cm=payload.width_cm,
        height_cm=payload.height_cm,
        max_weight_kg=min(payload.max_weight_kg, shelf.max_weight_kg),
        max_volume_cm3=max_vol,
        x_coord=x_coord,
        y_coord=y_coord,
        z_coord=shelf.z_coord_m,
        access_x=ax,
        access_y=ay,
        storage_type=payload.storage_type,
        status=payload.status,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"Storage location {loc_code} already exists.") from None
    db.refresh(row)
    return serialize_bin(
        row,
        zone_code=zone.code,
        aisle_code=aisle.code,
        rack_code=rack.code,
        rack_status=rack.status,
        shelf_code=shelf.code,
        shelf_level=shelf.level_number,
    )


def update_storage_location(
    db: Session, owner_id: int, location_id: int, payload: StorageBinUpdate
) -> dict:
    row = db.scalar(
        select(StorageBin).where(StorageBin.id == location_id, StorageBin.owner_id == owner_id)
    )
    if not row:
        raise HTTPException(404, "Storage location not found.")

    if payload.status in ("Blocked", "Maintenance") and row.occupied_quantity > 0:
        raise HTTPException(
            409,
            f"Bin {row.location_code} holds {row.occupied_quantity} units; reassign stock before blocking.",
        )

    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(row, k, v)
    row.max_volume_cm3 = Decimal(str(unit_volume_cm3(row.length_cm, row.width_cm, row.height_cm)))
    if float(row.occupied_volume_cm3) > float(row.max_volume_cm3) or float(row.occupied_weight_kg) > float(row.max_weight_kg):
        db.rollback()
        raise HTTPException(409, "Reduced bin capacity cannot fit currently assigned stock.")
    row.version += 1
    db.commit()
    return get_storage_location(db, owner_id, location_id)


def delete_storage_location(db: Session, owner_id: int, location_id: int) -> dict:
    row = db.scalar(
        select(StorageBin).where(StorageBin.id == location_id, StorageBin.owner_id == owner_id)
    )
    if not row:
        raise HTTPException(404, "Storage location not found.")
    if row.occupied_quantity > 0:
        raise HTTPException(
            409,
            f"Cannot delete occupied bin {row.location_code} ({row.occupied_quantity} units active). Reassign inventory first.",
        )
    db.delete(row)
    db.commit()
    return {"id": location_id, "deleted": True}


def list_storage_assignments(
    db: Session, owner_id: int, *, warehouse_id: int | None = None
) -> list[dict]:
    q = (
        select(ProductStorageAssignment, Product.name, Product.sku, Product.handling_type, StorageBin.location_code)
        .join(Product, Product.id == ProductStorageAssignment.product_id)
        .join(StorageBin, StorageBin.id == ProductStorageAssignment.bin_id)
        .where(
            ProductStorageAssignment.owner_id == owner_id,
            ProductStorageAssignment.status == "Active",
        )
    )
    if warehouse_id:
        q = q.where(ProductStorageAssignment.warehouse_id == warehouse_id)
    rows = db.execute(q.order_by(ProductStorageAssignment.id.desc())).all()
    return [
        {
            "id": a.id,
            "warehouse_id": a.warehouse_id,
            "product_id": a.product_id,
            "product_name": pname,
            "sku": psku,
            "handling_type": phandling,
            "inventory_id": a.inventory_id,
            "bin_id": a.bin_id,
            "location_code": loc,
            "assigned_quantity": a.assigned_quantity,
            "assigned_weight_kg": float(a.assigned_weight_kg),
            "assigned_volume_cm3": float(a.assigned_volume_cm3),
            "status": a.status,
            "assigned_at": stamp(a.assigned_at),
        }
        for a, pname, psku, phandling, loc in rows
    ]


def assign_product_to_bin(
    db: Session,
    owner_id: int,
    payload: StorageAssignmentCreate,
    *,
    auto_commit: bool = True,
) -> dict:
    bin_row = db.scalar(
        select(StorageBin)
        .where(StorageBin.id == payload.bin_id, StorageBin.owner_id == owner_id)
        .with_for_update()
    )
    if not bin_row:
        raise HTTPException(404, "Target storage bin not found.")
    prod = db.scalar(
        select(Product).where(
            Product.id == payload.product_id,
            Product.owner_id == owner_id,
            Product.deleted_at.is_(None),
        )
    )
    if not prod:
        raise HTTPException(404, "Product not found.")

    inv = None
    if payload.inventory_id:
        inv = db.scalar(
            select(Inventory).where(
                Inventory.id == payload.inventory_id,
                Inventory.facility_id == bin_row.warehouse_id,
            )
        )
        if not inv:
            raise HTTPException(404, "Matching warehouse inventory record not found.")

    shelf = db.get(RackShelf, bin_row.shelf_id)
    rack = db.get(WarehouseRack, bin_row.rack_id)
    prod_dict = {
        "length_cm": float(prod.length_cm) if prod.length_cm is not None else None,
        "width_cm": float(prod.width_cm) if prod.width_cm is not None else None,
        "height_cm": float(prod.height_cm) if prod.height_cm is not None else None,
        "weight_kg": float(prod.weight_kg) if prod.weight_kg is not None else None,
        "handling_type": prod.handling_type,
    }
    bin_dict = {
        "status": bin_row.status,
        "rack_status": rack.status if rack else "Active",
        "storage_type": bin_row.storage_type,
        "shelf_level": shelf.level_number if shelf else 1,
        "length_cm": float(bin_row.length_cm),
        "width_cm": float(bin_row.width_cm),
        "height_cm": float(bin_row.height_cm),
        "max_weight_kg": float(bin_row.max_weight_kg),
        "max_volume_cm3": float(bin_row.max_volume_cm3),
        "occupied_weight_kg": float(bin_row.occupied_weight_kg),
        "occupied_volume_cm3": float(bin_row.occupied_volume_cm3),
    }

    ok, msg = check_compatibility(prod_dict, bin_dict)
    if not ok:
        raise HTTPException(422, msg)

    cap = evaluate_bin_capacity(prod_dict, bin_dict, payload.assigned_quantity)
    if not cap["feasible"] or cap["assignable_qty"] < payload.assigned_quantity:
        raise HTTPException(
            409,
            f"Bin {bin_row.location_code} cannot fit {payload.assigned_quantity} units ({cap['reason']}; max assignable: {cap.get('max_assignable', 0)}).",
        )

    add_vol = Decimal(str(round(cap["unit_volume_cm3"] * payload.assigned_quantity, 2)))
    add_wt = Decimal(str(round(float(prod.weight_kg) * payload.assigned_quantity, 2)))

    assign = db.scalar(
        select(ProductStorageAssignment).where(
            ProductStorageAssignment.bin_id == bin_row.id,
            ProductStorageAssignment.product_id == prod.id,
            ProductStorageAssignment.status == "Active",
        )
    )
    if assign:
        assign.assigned_quantity += payload.assigned_quantity
        assign.assigned_volume_cm3 = Decimal(assign.assigned_volume_cm3) + add_vol
        assign.assigned_weight_kg = Decimal(assign.assigned_weight_kg) + add_wt
    else:
        assign = ProductStorageAssignment(
            owner_id=owner_id,
            warehouse_id=bin_row.warehouse_id,
            company_id=inv.company_id if inv else None,
            product_id=prod.id,
            inventory_id=inv.id if inv else None,
            bin_id=bin_row.id,
            assigned_quantity=payload.assigned_quantity,
            assigned_volume_cm3=add_vol,
            assigned_weight_kg=add_wt,
            status="Active",
        )
        db.add(assign)

    bin_row.occupied_quantity += payload.assigned_quantity
    bin_row.occupied_volume_cm3 = Decimal(bin_row.occupied_volume_cm3) + add_vol
    bin_row.occupied_weight_kg = Decimal(bin_row.occupied_weight_kg) + add_wt
    bin_row.status = (
        "Full"
        if float(bin_row.occupied_volume_cm3) >= float(bin_row.max_volume_cm3) * 0.95
        or float(bin_row.occupied_weight_kg) >= float(bin_row.max_weight_kg) * 0.95
        else "Occupied"
    )
    bin_row.version += 1

    db.flush()
    log_audit(
        db,
        owner_id=owner_id,
        actor_id=owner_id,
        entity_type="storage_assignment",
        entity_id=assign.id,
        action="assigned",
        details={"bin": bin_row.location_code, "product": prod.sku, "qty": payload.assigned_quantity},
    )
    if auto_commit:
        db.commit()
        db.refresh(assign)
    return {
        "id": assign.id,
        "bin_id": bin_row.id,
        "location_code": bin_row.location_code,
        "product_id": prod.id,
        "assigned_quantity": assign.assigned_quantity,
        "bin_status": bin_row.status,
    }
