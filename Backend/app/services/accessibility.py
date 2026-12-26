from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.accessibility import MAJOR_TYPES, analyze
from app.database.models.data import DataRecord
from app.database.repositories.data import _match_city_coords, serialize_collection


def _load_layers(db: Session, owner: int) -> dict:
    layers: dict[str, list[dict]] = {
        "candidates": [],
        "boundaries": [],
        "customers": [],
        "roads": [],
    }
    rows = db.scalars(
        select(DataRecord)
        .where(
            DataRecord.owner_id == owner,
            DataRecord.dataset.in_(["geographic", "customers", "roads"]),
        )
        .order_by(DataRecord.id)
    )
    for row in rows:
        item = serialize_collection(row)
        if row.dataset == "geographic":
            if item.get("region_type") == "Candidate location":
                layers["candidates"].append(item)
            elif isinstance(item.get("geometry"), dict) and item["geometry"].get("type") in (
                "Polygon",
                "MultiPolygon",
            ):
                layers["boundaries"].append(item)
        elif row.dataset == "customers":
            if item.get("latitude") is None or item.get("longitude") is None:
                coords = _match_city_coords(item.get("customer_location"))
                if coords:
                    item["latitude"], item["longitude"] = coords
            if item.get("latitude") is not None and item.get("longitude") is not None:
                layers["customers"].append(item)
        elif row.dataset == "roads":
            classification = (
                "major" if item.get("road_type") in MAJOR_TYPES else "secondary"
            )
            layers["roads"].append({**item, "classification": classification})
    return layers


def overview(db: Session, owner: int, max_time_min: int) -> dict:
    layers = _load_layers(db, owner)
    candidates = layers["candidates"]
    customers = layers["customers"]
    roads = layers["roads"]

    if not candidates:
        return {
            "status": "Needs data",
            "reason": "Add at least one Candidate location in Geographic Data to evaluate accessibility.",
            "max_time_min": max_time_min,
            "method": "road-network-dijkstra-v1",
            "layers": layers,
            "sites": [],
            "routes": [],
        }

    result = analyze(candidates, customers, roads, max_time_min)
    google_used = any(
        r.get("routing_source") == "google_routes" for r in result["routes"]
    )
    missing = []
    if not roads and not google_used:
        missing.append("road segments")
    if not customers:
        missing.append("customer locations with coordinates or a recognized city")

    reason = (
        f"Full connectivity and travel-time scoring requires {' and '.join(missing)}."
        if missing
        else None
    )
    status = "Partial" if missing else "Ready"

    return {
        "status": status,
        "reason": reason,
        "max_time_min": max_time_min,
        "method": (
            "google-routes+dijkstra-hybrid"
            if google_used
            else "road-network-dijkstra-v1"
        ),
        "google_maps_used": google_used,
        "layers": layers,
        "sites": result["sites"],
        "routes": result["routes"],
    }
