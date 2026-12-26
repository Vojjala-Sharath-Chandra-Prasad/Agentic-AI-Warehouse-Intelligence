from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models.data import DataRecord, DataUpload
from app.database.models.operations import Facility, Inventory
from app.database.repositories.operations import day, stamp
from app.geospatial.locations import CENTRES
from app.schemas.data import ManagedDataset


def warehouse_status(row: Facility) -> str:
    if row.used >= row.capacity:
        return "Full"
    if row.used > 0:
        return "Active"
    return "Available"


def serialize_facility(row: Facility) -> dict:
    capacity = float(row.capacity)
    used = float(row.used)
    return {
        "id": row.id,
        "name": row.name,
        "city": row.city,
        "address": row.address or row.city,
        "state": row.state,
        "postal_code": row.postal_code,
        "country": row.country or "India",
        "latitude": float(row.latitude) if row.latitude is not None else None,
        "longitude": float(row.longitude) if row.longitude is not None else None,
        "google_place_id": row.google_place_id,
        "location_category": row.location_category or "Existing warehouse",
        "warehouse_type": row.warehouse_type or "Ambient",
        "monthly_rental_cost_inr": (
            float(row.monthly_rental_cost_inr)
            if row.monthly_rental_cost_inr is not None
            else None
        ),
        "availability_status": row.availability_status or warehouse_status(row),
        "data_source": row.data_source or "application",
        "is_demo": bool(getattr(row, "is_demo", False)),
        "capacity": capacity,
        "used": used,
        "available_area": round(max(0.0, capacity - used), 2),
        "status": warehouse_status(row),
        "version": row.version,
        "created_at": stamp(row.created_at),
        "date": day(row),
    }


def serialize_inventory(row: Inventory, warehouse_name: str) -> dict:
    status = (
        "Out of stock"
        if row.quantity == 0
        else "Low stock"
        if row.quantity <= row.reorder
        else "In stock"
    )
    return {
        "id": row.id,
        "facility_id": row.facility_id,
        "warehouse_name": warehouse_name,
        "name": row.name,
        "quantity": row.quantity,
        "reorder": row.reorder,
        "status": status,
        "proposal_id": row.proposal_id,
        "version": row.version,
        "created_at": stamp(row.created_at),
        "date": day(row),
    }


def serialize_collection(row: DataRecord) -> dict:
    return {
        "id": row.id,
        "reference": row.reference,
        "version": row.version,
        "created_at": stamp(row.created_at),
        "date": day(row),
        **row.payload,
    }


def serialize_upload(row: DataUpload) -> dict:
    return {
        "id": row.id,
        "dataset": row.dataset,
        "filename": row.filename,
        "size": row.size,
        "count": row.count,
        "uploaded_at": stamp(row.created_at),
    }


def list_uploads(db: Session, owner: int, dataset: ManagedDataset) -> list[dict]:
    rows = db.scalars(
        select(DataUpload)
        .where(DataUpload.owner_id == owner, DataUpload.dataset == dataset)
        .order_by(DataUpload.id.desc())
        .limit(20)
    )
    return [serialize_upload(row) for row in rows]


def list_dataset(db: Session, owner: int, dataset: ManagedDataset) -> dict:
    uploads = list_uploads(db, owner, dataset)
    facilities = list(
        db.scalars(
            select(Facility)
            .where(Facility.owner_id == owner)
            .order_by(Facility.id.desc())
        )
    )
    warehouse_options = [{"id": f.id, "name": f.name} for f in facilities]

    if dataset == "warehouses":
        records = [serialize_facility(row) for row in facilities]
        return {
            "dataset": dataset,
            "records": records,
            "uploads": uploads,
            "warehouses": warehouse_options,
        }

    if dataset == "inventory":
        rows = db.execute(
            select(Inventory, Facility.name)
            .join(Facility)
            .where(Facility.owner_id == owner, Inventory.archived_at.is_(None))
            .order_by(Inventory.id.desc())
        )
        records = [serialize_inventory(item, wh_name) for item, wh_name in rows]
        return {
            "dataset": dataset,
            "records": records,
            "uploads": uploads,
            "warehouses": warehouse_options,
        }

    rows = db.scalars(
        select(DataRecord)
        .where(DataRecord.owner_id == owner, DataRecord.dataset == dataset)
        .order_by(DataRecord.id.desc())
    )
    records = [serialize_collection(row) for row in rows]
    return {
        "dataset": dataset,
        "records": records,
        "uploads": uploads,
        "warehouses": warehouse_options,
    }


def _match_city_coords(city_text: str | None) -> tuple[float, float] | None:
    if not city_text:
        return None
    lowered = city_text.lower()
    for city, coords in CENTRES.items():
        if city.lower() in lowered:
            return coords
    return None


def geographic_overview(db: Session, owner: int) -> dict:
    layers: dict[str, list[dict]] = {
        "geographic": [],
        "population": [],
        "customers": [],
        "roads": [],
        "warehouses": [],
    }
    rows = db.scalars(
        select(DataRecord)
        .where(
            DataRecord.owner_id == owner,
            DataRecord.dataset.in_(["geographic", "population", "customers", "roads"]),
        )
        .order_by(DataRecord.id.desc())
    )
    for row in rows:
        item = serialize_collection(row)
        if row.dataset == "customers" and (
            item.get("latitude") is None or item.get("longitude") is None
        ):
            coords = _match_city_coords(item.get("customer_location"))
            if coords:
                item["latitude"], item["longitude"] = coords
        layers[row.dataset].append(item)

    for facility in db.scalars(
        select(Facility).where(Facility.owner_id == owner).order_by(Facility.id.desc())
    ):
        item = serialize_facility(facility)
        coords = _match_city_coords(facility.city)
        if coords:
            item["latitude"], item["longitude"] = coords
        layers["warehouses"].append(item)

    return {"layers": layers, "centres": CENTRES}
