from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.cost_evaluation import analyze
from app.database.models.data import DataRecord
from app.database.repositories.data import _match_city_coords, serialize_collection


def _load_inputs(db: Session, owner: int) -> dict:
    inputs: dict[str, list[dict]] = {
        "candidates": [],
        "land": [],
        "roads": [],
        "population": [],
    }
    rows = db.scalars(
        select(DataRecord)
        .where(
            DataRecord.owner_id == owner,
            DataRecord.dataset.in_(["geographic", "land", "roads", "population"]),
        )
        .order_by(DataRecord.id)
    )
    for row in rows:
        item = serialize_collection(row)
        if row.dataset == "geographic":
            if item.get("region_type") == "Candidate location":
                inputs["candidates"].append(item)
        elif row.dataset == "land":
            if item.get("latitude") is None or item.get("longitude") is None:
                coords = _match_city_coords(item.get("city"))
                if coords:
                    item["latitude"], item["longitude"] = coords
            inputs["land"].append(item)
        elif row.dataset in ("roads", "population"):
            inputs[row.dataset].append(item)
    return inputs


def _land_as_candidates(land_parcels: list[dict]) -> list[dict]:
    return [
        {
            "id": parcel["id"],
            "region_code": parcel["site_code"],
            "region_name": parcel["land_location"],
            "city": parcel["city"],
            "latitude": parcel.get("latitude"),
            "longitude": parcel.get("longitude"),
            "connectivity_score": None,
            "_standalone_parcel": parcel,
        }
        for parcel in land_parcels
    ]


def overview(db: Session, owner: int, target_area_m2: int) -> dict:
    inputs = _load_inputs(db, owner)
    candidates = inputs["candidates"]
    land_parcels = inputs["land"]

    if not candidates and not land_parcels:
        return {
            "status": "Needs data",
            "reason": "Add Candidate location records in Geographic Data or parcels in Land and Rental Cost Data to run cost evaluation.",
            "target_area_m2": target_area_m2,
            "currency": "INR",
            "method": "cost-suitability-agent-v1",
            "summary": {
                "evaluated_count": 0,
                "total_candidates": 0,
                "avg_land_cost_inr_sqm": None,
                "avg_rental_cost_inr_sqm_month": None,
                "lowest_cost_location": None,
                "highest_suitability_location": None,
            },
            "sites": [],
        }

    eval_candidates = candidates if candidates else _land_as_candidates(land_parcels)
    result = analyze(
        eval_candidates,
        land_parcels,
        inputs["roads"],
        inputs["population"],
        target_area_m2,
    )
    evaluated = result["summary"]["evaluated_count"]
    total = result["summary"]["total_candidates"]

    if evaluated == 0:
        status = "Partial"
        reason = "Add matching Land and Rental Cost Data records for your candidate cities to compute INR cost and suitability scores."
    elif evaluated < total:
        status = "Partial"
        reason = f"Evaluated {evaluated} of {total} candidates. Add Land and Rental Cost Data for remaining candidate cities for complete comparison."
    elif not candidates:
        status = "Partial"
        reason = "Evaluated uploaded Land and Rental Cost parcels directly. Add Candidate locations in Geographic Data to bind spatial coordinates."
    else:
        status = "Ready"
        reason = None

    return {
        "status": status,
        "reason": reason,
        "target_area_m2": target_area_m2,
        "currency": "INR",
        "method": "cost-suitability-agent-v1",
        "summary": result["summary"],
        "sites": result["sites"],
    }
