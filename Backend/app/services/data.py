import io
import json
from decimal import Decimal
from typing import Any, get_args

import pandas as pd
from fastapi import HTTPException, UploadFile
from pydantic import ValidationError
from python_calamine import CalamineError
from shapely.errors import ShapelyError
from shapely.geometry import shape
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models.data import DataRecord, DataUpload
from app.database.models.operations import (
    Facility,
    Inventory,
    PurchaseOrder,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.database.repositories import data as repo
from app.database.repositories.operations import activity, require_owned
from app.schemas.data import SCHEMAS, DatasetKey, ManagedDataset, ReferenceDataset
from app.schemas.operations import SiteInput, StockInput
from app.services import operations as ops_service

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 1000
ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".geojson", ".json"}

ALIASES: dict[str, str] = {
    "code": "region_code",
    "region code": "region_code",
    "region id": "region_code",
    "region": "region_name",
    "region name": "region_name",
    "location name": "region_name",
    "region type": "region_type",
    "type": "region_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "area": "area_km2",
    "area km2": "area_km2",
    "connectivity": "connectivity_score",
    "connectivity score": "connectivity_score",
    "area name": "area_name",
    "population": "population",
    "density": "density_per_km2",
    "density per km2": "density_per_km2",
    "growth rate": "growth_rate_pct",
    "growth rate pct": "growth_rate_pct",
    "demand index": "demand_index",
    "customer id": "customer_id",
    "customer name": "customer_name",
    "customer location": "customer_location",
    "order frequency": "order_frequency",
    "order id": "order_id",
    "order date": "order_date",
    "delivery location": "delivery_location",
    "road name": "road_name",
    "highway": "road_name",
    "road type": "road_type",
    "freight access score": "freight_access_score",
    "access score": "freight_access_score",
    "start lat": "start_lat",
    "start lon": "start_lon",
    "end lat": "end_lat",
    "end lon": "end_lon",
    "site code": "site_code",
    "parcel id": "site_code",
    "land location": "land_location",
    "available area": "available_area_m2",
    "available area m2": "available_area_m2",
    "land cost": "land_cost_inr_sqm",
    "land cost inr sqm": "land_cost_inr_sqm",
    "rental cost": "rental_cost_inr_sqm_month",
    "rental cost inr sqm month": "rental_cost_inr_sqm_month",
    "warehouse name": "name",
    "facility": "name",
    "facility name": "name",
    "warehouse address": "address",
    "address": "address",
    "location": "city",
    "state": "state",
    "postal code": "postal_code",
    "pin code": "postal_code",
    "pincode": "postal_code",
    "country": "country",
    "google place id": "google_place_id",
    "place id": "google_place_id",
    "warehouse type": "warehouse_type",
    "monthly rental cost inr": "monthly_rental_cost_inr",
    "monthly rental cost": "monthly_rental_cost_inr",
    "availability status": "availability_status",
    "data source": "data_source",
    "is demo": "is_demo",
    "warehouse capacity": "capacity",
    "capacity": "capacity",
    "occupied area": "used",
    "used": "used",
    "sku": "sku",
    "product name": "product_name",
    "unit price": "unit_price_inr",
    "unit price inr": "unit_price_inr",
    "weight": "weight_kg",
    "weight kg": "weight_kg",
    "volume": "volume_m3",
    "volume m3": "volume_m3",
    "storage type": "storage_type",
    "warehouse": "warehouse_name",
    "item": "name",
    "item name": "name",
    "product": "name",
    "on hand": "quantity",
    "units": "quantity",
    "reorder at": "reorder",
    "reorder level": "reorder",
    "facility id": "facility_id",
}

DATASET_LABELS: dict[ManagedDataset, str] = {
    "geographic": "Geographic Data",
    "orders": "Order History",
    "land": "Land and Rental Cost Data",
    "warehouses": "Warehouse Data",
    "inventory": "Inventory Data",
}


def _normalize_key(raw_key: Any, dataset: DatasetKey) -> str:
    text = str(raw_key).strip().lower().replace("_", " ").replace("-", " ")
    text = " ".join(text.split())
    if dataset == "orders" and text == "product":
        return "product"
    if dataset == "inventory" and text == "warehouse name":
        return "warehouse_name"
    if dataset == "warehouses" and text == "location":
        return "city"
    if dataset == "customers" and text == "address":
        return "customer_location"
    if text in ALIASES:
        return ALIASES[text]
    return text.replace(" ", "_")


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if hasattr(value, "isoformat") and not isinstance(value, str):
        return value.isoformat()
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return value


def _normalize_row(raw: dict[str, Any], dataset: DatasetKey) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        norm_key = _normalize_key(key, dataset)
        val = _clean_value(val)
        if val is not None:
            if norm_key in {"order_id", "customer_id", "region_code", "sku", "site_code"} and isinstance(val, (int, float)):
                val = str(val)
            cleaned[norm_key] = val
    # Strip read-only metadata fields if exported CSV/JSON is re-uploaded.
    if dataset == "warehouses" and "address" in cleaned and "city" not in cleaned:
        cleaned["city"] = cleaned["address"]
    if dataset == "land" and "address" in cleaned and "land_location" not in cleaned:
        cleaned["land_location"] = cleaned["address"]
    for meta in ("id", "reference", "version", "created_at", "date", "status", "available_area", "address"):
        if meta == "status" and dataset == "orders":
            continue
        if meta == "address" and dataset in ("warehouses", "land", "geographic"):
            continue
        cleaned.pop(meta, None)
    return cleaned


def _reference_for(dataset: DatasetKey, valid_data: dict[str, Any]) -> str:
    if dataset == "geographic":
        return str(valid_data["region_code"]).upper()
    if dataset == "population":
        return f"{valid_data['area_name']}::{valid_data['city']}".lower()[:160]
    if dataset == "customers":
        return str(valid_data["customer_id"]).upper()
    if dataset == "orders":
        return str(valid_data["order_id"]).upper()
    if dataset == "roads":
        return f"{valid_data['road_name']}::{valid_data['city']}".lower()[:160]
    if dataset == "land":
        return str(valid_data["site_code"]).upper()
    if dataset == "products":
        return str(valid_data["sku"]).upper()
    raise ValueError(f"No reference key for {dataset}")


def _json_safe(data: dict[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, val in data.items():
        if isinstance(val, Decimal):
            safe[key] = float(val)
        elif hasattr(val, "isoformat"):
            safe[key] = val.isoformat()
        else:
            safe[key] = val
    return safe


def _format_validation_error(err: ValidationError) -> str:
    parts = []
    for item in err.errors():
        loc = ".".join(str(x) for x in item.get("loc", [])) or "row"
        msg = item.get("msg", "Invalid value")
        msg = msg.removeprefix("Value error, ")
        parts.append(f"{loc}: {msg}")
    return "; ".join(parts[:3])


def _extract_geojson_rows(payload: Any, dataset: DatasetKey) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise HTTPException(422, "GeoJSON root must be an object.")
    if payload.get("type") == "FeatureCollection":
        features = payload.get("features")
        if not isinstance(features, list):
            raise HTTPException(422, "GeoJSON FeatureCollection requires a features list.")
    elif payload.get("type") == "Feature":
        features = [payload]
    else:
        raise HTTPException(422, "Upload a GeoJSON FeatureCollection or Feature.")

    rows: list[dict[str, Any]] = []
    for feat in features:
        if not isinstance(feat, dict) or feat.get("type") != "Feature" or not isinstance(feat.get("properties"), dict):
            raise HTTPException(422, "Each GeoJSON feature needs a properties object.")
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry")
        if geom is not None:
            if not isinstance(geom, dict) or not geom.get("type"):
                raise HTTPException(422, "Invalid GeoJSON geometry.")
            try:
                shp = shape(geom)
                if shp.is_empty or not shp.is_valid:
                    raise HTTPException(422, "Empty or invalid GeoJSON geometry.")
                if not shp.is_empty:
                    gtype = geom.get("type")
                    if dataset == "roads" and gtype in ("LineString", "MultiLineString"):
                        coords = (
                            list(shp.coords)
                            if gtype == "LineString"
                            else list(shp.geoms[0].coords)
                        )
                        if len(coords) >= 2:
                            props.setdefault("start_lon", round(coords[0][0], 6))
                            props.setdefault("start_lat", round(coords[0][1], 6))
                            props.setdefault("end_lon", round(coords[-1][0], 6))
                            props.setdefault("end_lat", round(coords[-1][1], 6))
                    else:
                        centroid = shp.centroid
                        props.setdefault("longitude", round(centroid.x, 6))
                        props.setdefault("latitude", round(centroid.y, 6))
                    if dataset in ("geographic", "roads"):
                        props["geometry"] = geom
            except (ShapelyError, TypeError, ValueError, KeyError, IndexError):
                raise HTTPException(
                    422, "Invalid GeoJSON geometry in one or more features."
                ) from None
        rows.append(props)
    return rows


def _parse_upload_bytes(
    filename: str, content: bytes, dataset: DatasetKey
) -> list[dict[str, Any]]:
    lower = filename.lower()
    ext = "." + lower.rsplit(".", 1)[-1] if "." in lower else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            422, "Unsupported file format. Upload a CSV, Excel (.xlsx/.xls), or GeoJSON file."
        )
    if not content:
        raise HTTPException(422, "The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, "File exceeds the 5 MB limit.")

    try:
        if ext == ".csv":
            frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, nrows=MAX_IMPORT_ROWS + 1)
            rows = frame.to_dict(orient="records")
        elif ext in (".xlsx", ".xls"):
            frame = pd.read_excel(io.BytesIO(content), engine="calamine", dtype=object, keep_default_na=False, nrows=MAX_IMPORT_ROWS + 1)
            rows = frame.to_dict(orient="records")
        else:
            parsed = json.loads(content.decode("utf-8"))
            rows = _extract_geojson_rows(parsed, dataset)
    except HTTPException:
        raise
    except UnicodeDecodeError:
        raise HTTPException(422, "File must be UTF-8 encoded.") from None
    except (ValueError, KeyError, TypeError, OSError, CalamineError, pd.errors.ParserError, pd.errors.EmptyDataError):
        raise HTTPException(422, "Could not parse the uploaded file. Check the file format.") from None

    if not rows:
        raise HTTPException(422, "No data rows were found in the uploaded file.")
    if len(rows) > MAX_IMPORT_ROWS:
        raise HTTPException(422, f"Upload at most {MAX_IMPORT_ROWS} rows at a time.")
    return rows


def _validate_rows(
    db: Session, owner: int, dataset: DatasetKey, raw_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    schema = SCHEMAS[dataset]
    facilities_by_name: dict[str, int] = {}
    facilities_by_id: dict[int, str] = {}
    if dataset == "inventory":
        for f in db.scalars(select(Facility).where(Facility.owner_id == owner)):
            facilities_by_name[f.name.strip().lower()] = f.id
            facilities_by_id[f.id] = f.name

    preview_rows: list[dict[str, Any]] = []
    valid_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for index, raw in enumerate(raw_rows, start=1):
        norm = _normalize_row(raw, dataset)
        try:
            model = schema.model_validate(norm)
            dumped = _json_safe(model.model_dump())
            if dataset == "inventory":
                fid = dumped.get("facility_id")
                wname = dumped.get("warehouse_name")
                if fid is not None and fid not in facilities_by_id:
                    raise ValueError(f"Warehouse #{fid} was not found in this workspace.")
                if fid is None and wname:
                    matched = facilities_by_name.get(wname.strip().lower())
                    if not matched:
                        raise ValueError(f"Warehouse '{wname}' was not found in this workspace.")
                    dumped["facility_id"] = matched
                dumped["warehouse_name"] = facilities_by_id[dumped["facility_id"]]
            valid_rows.append(dumped)
            preview_rows.append({"row": index, "valid": True, "data": dumped, "error": None})
        except ValidationError as exc:
            msg = _format_validation_error(exc)
            errors.append({"row": index, "error": msg})
            preview_rows.append({"row": index, "valid": False, "data": norm, "error": msg})
        except ValueError as exc:
            msg = str(exc)
            errors.append({"row": index, "error": msg})
            preview_rows.append({"row": index, "valid": False, "data": norm, "error": msg})

    return preview_rows, valid_rows, errors


async def preview_upload(
    db: Session, owner: int, dataset: DatasetKey, file: UploadFile
) -> dict[str, Any]:
    filename = file.filename or "upload"
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, "File exceeds the 5 MB limit.")
    raw_rows = _parse_upload_bytes(filename, content, dataset)
    preview_rows, valid_rows, errors = _validate_rows(db, owner, dataset, raw_rows)
    return {
        "dataset": dataset,
        "filename": filename[:255],
        "size": len(content),
        "total": len(preview_rows),
        "valid_count": len(valid_rows),
        "error_count": len(errors),
        "rows": preview_rows,
        "errors": errors,
    }


def _commit_db(db: Session, duplicate_message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig and exc.orig.args and exc.orig.args[0] == 1062:
            raise HTTPException(409, duplicate_message) from None
        raise


def create_record(
    db: Session, owner: int, dataset: ManagedDataset, payload: dict[str, Any]
) -> dict[str, Any]:
    schema = SCHEMAS[dataset]
    try:
        model = schema.model_validate(_normalize_row(payload, dataset))
    except ValidationError as exc:
        raise HTTPException(422, _format_validation_error(exc)) from None

    if dataset == "warehouses":
        site_in = SiteInput(
            name=model.name,
            city=model.city,
            address=model.address,
            state=model.state,
            postal_code=model.postal_code,
            country=model.country,
            latitude=model.latitude,
            longitude=model.longitude,
            google_place_id=model.google_place_id,
            warehouse_type=model.warehouse_type,
            monthly_rental_cost_inr=model.monthly_rental_cost_inr,
            availability_status=model.availability_status,
            data_source=model.data_source or ("places_autocomplete" if model.google_place_id else "application"),
            is_demo=model.is_demo,
            capacity=model.capacity,
            used=model.used,
        )
        row = ops_service.stage_record(db, owner, Facility, site_in)
        _commit_db(db, "That warehouse name already exists.")
        db.refresh(row)
        return repo.serialize_facility(row)

    if dataset == "inventory":
        facility_id = model.facility_id
        if facility_id is None and model.warehouse_name:
            fac = db.scalar(
                select(Facility).where(
                    Facility.owner_id == owner,
                    Facility.name == model.warehouse_name,
                )
            )
            if not fac:
                raise HTTPException(422, f"Warehouse '{model.warehouse_name}' was not found.")
            facility_id = fac.id
        stock_in = StockInput(
            facility_id=facility_id,
            name=model.name,
            quantity=model.quantity,
            reorder=model.reorder,
        )
        row = ops_service.stage_record(db, owner, Inventory, stock_in)
        _commit_db(db, "That inventory item already exists in this warehouse.")
        db.refresh(row)
        wh_name = db.scalar(select(Facility.name).where(Facility.id == row.facility_id)) or ""
        return repo.serialize_inventory(row, wh_name)

    clean = _json_safe(model.model_dump())
    ref = _reference_for(dataset, clean)
    row = DataRecord(owner_id=owner, dataset=dataset, reference=ref, payload=clean)
    db.add(row)
    db.add(activity(owner, "data-" + dataset, f"{DATASET_LABELS[dataset]} added", ref))
    _commit_db(db, "A record with this code or identifier already exists.")
    db.refresh(row)
    return repo.serialize_collection(row)


def update_record(
    db: Session,
    owner: int,
    dataset: ManagedDataset,
    key: int,
    version: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    schema = SCHEMAS[dataset]
    try:
        model = schema.model_validate(_normalize_row(payload, dataset))
    except ValidationError as exc:
        raise HTTPException(422, _format_validation_error(exc)) from None

    if dataset == "warehouses":
        site_in = SiteInput(
            name=model.name,
            city=model.city,
            address=model.address,
            state=model.state,
            postal_code=model.postal_code,
            country=model.country,
            latitude=model.latitude,
            longitude=model.longitude,
            google_place_id=model.google_place_id,
            warehouse_type=model.warehouse_type,
            monthly_rental_cost_inr=model.monthly_rental_cost_inr,
            availability_status=model.availability_status,
            data_source=model.data_source,
            is_demo=model.is_demo,
            capacity=model.capacity,
            used=model.used,
        )
        row = ops_service.stage_record(db, owner, Facility, site_in, key, version)
        _commit_db(db, "That warehouse name already exists.")
        db.refresh(row)
        return repo.serialize_facility(row)

    if dataset == "inventory":
        existing = require_owned(db, Inventory, owner, key)
        stock_in = StockInput(
            facility_id=model.facility_id or existing.facility_id,
            proposal_id=existing.proposal_id,
            name=model.name,
            quantity=model.quantity,
            reorder=model.reorder,
        )
        row = ops_service.stage_record(db, owner, Inventory, stock_in, key, version)
        _commit_db(db, "That inventory item already exists in this warehouse.")
        db.refresh(row)
        wh_name = db.scalar(select(Facility.name).where(Facility.id == row.facility_id)) or ""
        return repo.serialize_inventory(row, wh_name)

    row = db.scalar(
        select(DataRecord)
        .where(
            DataRecord.id == key,
            DataRecord.owner_id == owner,
            DataRecord.dataset == dataset,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Record not found in this workspace.")
    if row.version != version:
        raise HTTPException(409, "This record changed. Refresh before editing.")

    clean = _json_safe(model.model_dump())
    ref = _reference_for(dataset, clean)
    row.reference = ref
    row.payload = clean
    row.version += 1
    db.add(activity(owner, "data-" + dataset, f"{DATASET_LABELS[dataset]} updated", ref))
    _commit_db(db, "A record with this code or identifier already exists.")
    db.refresh(row)
    return repo.serialize_collection(row)


def delete_record(db: Session, owner: int, dataset: ManagedDataset, key: int) -> None:
    if dataset == "warehouses":
        row = require_owned(db, Facility, owner, key)
        has_links = (
            db.scalar(select(Inventory.id).where(Inventory.facility_id == key))
            or db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.facility_id == key))
            or db.scalar(
                select(WarehouseProposal.id).where(WarehouseProposal.facility_id == key)
            )
        )
        if has_links:
            raise HTTPException(
                409,
                "Warehouse has active inventory, orders, or proposals and cannot be deleted.",
            )
        name = row.name
        db.delete(row)
        db.add(activity(owner, "data-warehouses", "Warehouse deleted", name))
        db.commit()
        return

    if dataset == "inventory":
        row = require_owned(db, Inventory, owner, key)
        row.archived_at = utc_now()
        row.version += 1
        db.add(activity(owner, "data-inventory", "Inventory item archived", row.name))
        db.commit()
        return

    row = db.scalar(
        select(DataRecord)
        .where(
            DataRecord.id == key,
            DataRecord.owner_id == owner,
            DataRecord.dataset == dataset,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Record not found in this workspace.")
    ref = row.reference
    db.delete(row)
    db.add(activity(owner, "data-" + dataset, f"{DATASET_LABELS[dataset]} deleted", ref))
    db.commit()


def import_rows(
    db: Session,
    owner: int,
    dataset: DatasetKey,
    filename: str,
    size: int,
    raw_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    _, valid_rows, errors = _validate_rows(db, owner, dataset, raw_rows)
    if errors:
        raise HTTPException(
            422, f"Fix validation errors before importing (row {errors[0]['row']}: {errors[0]['error']})."
        )
    if not valid_rows:
        raise HTTPException(422, "No valid rows to import.")

    for clean in valid_rows:
        if dataset == "warehouses":
            site_in = SiteInput(
                name=clean["name"],
                city=clean["city"],
                address=clean.get("address"),
                state=clean.get("state"),
                postal_code=clean.get("postal_code"),
                country=clean.get("country"),
                latitude=clean.get("latitude"),
                longitude=clean.get("longitude"),
                google_place_id=clean.get("google_place_id"),
                warehouse_type=clean.get("warehouse_type"),
                monthly_rental_cost_inr=(
                    Decimal(str(clean["monthly_rental_cost_inr"]))
                    if clean.get("monthly_rental_cost_inr") is not None
                    else None
                ),
                availability_status=clean.get("availability_status"),
                data_source=clean.get("data_source") or "csv_import",
                is_demo=bool(clean.get("is_demo", False)),
                capacity=Decimal(str(clean["capacity"])),
                used=Decimal(str(clean.get("used", 0))),
            )
            ops_service.stage_record(db, owner, Facility, site_in)
        elif dataset == "inventory":
            stock_in = StockInput(
                facility_id=clean["facility_id"],
                name=clean["name"],
                quantity=int(clean["quantity"]),
                reorder=int(clean.get("reorder", 0)),
            )
            ops_service.stage_record(db, owner, Inventory, stock_in)
        else:
            ref = _reference_for(dataset, clean)
            db.add(DataRecord(owner_id=owner, dataset=dataset, reference=ref, payload=clean))

    upload = DataUpload(
        owner_id=owner,
        dataset=dataset,
        filename=filename[:255],
        size=size,
        count=len(valid_rows),
    )
    db.add(upload)
    reference_input = dataset in get_args(ReferenceDataset)
    db.add(
        activity(
            owner,
            "planning" if reference_input else "data-" + dataset,
            "Planning inputs imported" if reference_input else f"{DATASET_LABELS[dataset]} imported",
            f"{len(valid_rows)} records from {filename[:80]}",
        )
    )
    _commit_db(
        db,
        "Import contains duplicate codes or names that conflict with existing records.",
    )
    db.refresh(upload)
    return {
        "upload": repo.serialize_upload(upload),
        "imported": len(valid_rows),
    }
