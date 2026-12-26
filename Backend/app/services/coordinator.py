from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.coordinator import (
    DEFAULT_WEIGHTS,
    analyze,
    reweight_recommendations,
)
from app.database.models import Role, User
from app.database.models.data import DataRecord
from app.database.models.operations import CompanyRequest, CoordinatorRun, Facility
from app.database.repositories.data import _match_city_coords, serialize_collection
from app.database.repositories.operations import activity, stamp
from app.geospatial.locations import CENTRES
from app.schemas.coordinator import CoordinatorRunInput, WeightsInput
from app.services import google_maps
from app.services.agent_tracker import record_agent_execution


def _serialize_run(run: CoordinatorRun, provider_name: str | None = None) -> dict:
    return {
        "id": run.id,
        "company_id": run.company_id,
        "provider_id": run.provider_id,
        "provider_name": provider_name,
        "request_id": run.request_id,
        "status": run.status,
        "weights": run.weights,
        "agent_statuses": run.agent_statuses,
        "recommendations": run.recommendations,
        "summary": run.summary,
        "created_at": stamp(run.created_at),
    }


def _facility_candidates(db: Session, provider_id: int) -> list[dict]:
    sites = db.scalars(
        select(Facility).where(Facility.owner_id == provider_id).order_by(Facility.id)
    )
    items = []
    for f in sites:
        coords = (
            (float(f.latitude), float(f.longitude))
            if f.latitude is not None and f.longitude is not None
            else (_match_city_coords(f.city) or CENTRES.get(f.city))
        )
        if not coords and google_maps.places_enabled() and f.city:
            geo = google_maps.find_place(f"{f.city}, India")
            if geo:
                coords = (geo["latitude"], geo["longitude"])
        items.append(
            {
                "id": f.id,
                "region_code": f"WH-{f.id}",
                "region_name": f.name,
                "city": f.city,
                "latitude": coords[0] if coords else None,
                "longitude": coords[1] if coords else None,
                "connectivity_score": None,
            }
        )
    return items


def _load_provider_inputs(db: Session, provider_id: int) -> dict:
    inputs: dict[str, list[dict]] = {
        "candidates": [],
        "population_rows": [],
        "orders": [],
        "products": [],
        "customers": [],
        "roads": [],
        "land_parcels": [],
    }
    rows = db.scalars(
        select(DataRecord)
        .where(DataRecord.owner_id == provider_id)
        .order_by(DataRecord.id)
    )
    for row in rows:
        item = serialize_collection(row)
        if row.dataset == "geographic":
            if item.get("region_type") == "Candidate location":
                inputs["candidates"].append(item)
        elif row.dataset == "population":
            inputs["population_rows"].append(item)
        elif row.dataset == "orders":
            inputs["orders"].append(item)
        elif row.dataset == "products":
            inputs["products"].append(item)
        elif row.dataset == "customers":
            if item.get("latitude") is None or item.get("longitude") is None:
                coords = _match_city_coords(item.get("customer_location"))
                if coords:
                    item["latitude"], item["longitude"] = coords
            if item.get("latitude") is not None and item.get("longitude") is not None:
                inputs["customers"].append(item)
        elif row.dataset == "roads":
            classification = (
                "major"
                if item.get("road_type") in ("Expressway", "National Highway")
                else "secondary"
            )
            inputs["roads"].append({**item, "classification": classification})
        elif row.dataset == "land":
            if item.get("latitude") is None or item.get("longitude") is None:
                coords = _match_city_coords(item.get("city"))
                if not coords and google_maps.places_enabled() and item.get("city"):
                    geo = google_maps.find_place(
                        f"{item.get('land_location') or ''}, {item.get('city')}, India".strip(", ")
                    )
                    if geo:
                        coords = (geo["latitude"], geo["longitude"])
                if coords:
                    item["latitude"], item["longitude"] = coords
            inputs["land_parcels"].append(item)

    if not inputs["candidates"] and inputs["land_parcels"]:
        inputs["candidates"] = [
            {
                "id": p["id"],
                "region_code": p["site_code"],
                "region_name": p["land_location"],
                "city": p["city"],
                "latitude": p.get("latitude"),
                "longitude": p.get("longitude"),
                "connectivity_score": None,
                "_standalone_parcel": p,
            }
            for p in inputs["land_parcels"]
        ]
    elif not inputs["candidates"]:
        inputs["candidates"] = _facility_candidates(db, provider_id)
    return inputs


def _resolve_context(
    db: Session, company_id: int | None, provider_owner: int | None, payload: CoordinatorRunInput
):
    req_row = None
    if payload.request_id is not None:
        query = select(CompanyRequest).where(CompanyRequest.id == payload.request_id)
        if company_id is not None:
            query = query.where(CompanyRequest.company_id == company_id)
        if provider_owner is not None:
            query = query.where(CompanyRequest.owner_id == provider_owner)
        req_row = db.scalar(query)
        if not req_row:
            raise HTTPException(404, "Location planning request not found.")
        provider_id = req_row.owner_id
    else:
        provider_id = provider_owner or payload.provider_id
        if provider_id is None:
            first = db.scalar(
                select(User.id)
                .where(User.role == Role.warehouse, User.is_active.is_(True))
                .order_by(User.id)
            )
            if not first:
                raise HTTPException(404, "No warehouse service provider available.")
            provider_id = first

    provider = db.scalar(
        select(User).where(
            User.id == provider_id,
            User.role == Role.warehouse,
            User.is_active.is_(True),
        )
    )
    if not provider:
        raise HTTPException(404, "Warehouse service provider unavailable.")

    context = {
        "request_id": req_row.id if req_row else None,
        "provider_id": provider.id,
        "provider_name": provider.organization_name or provider.full_name,
        "preferred_region": (
            req_row.city if req_row else (payload.preferred_region or "")
        ),
        "required_capacity_m2": (
            float(req_row.capacity)
            if req_row
            else float(payload.required_capacity_m2 or 5000.0)
        ),
        "preferred_budget_inr": (
            float(req_row.preferred_budget_inr)
            if req_row and req_row.preferred_budget_inr is not None
            else payload.preferred_budget_inr
        ),
        "product_category": (
            req_row.product_category if req_row else payload.product_category
        ),
        "expected_units": (
            req_row.expected_units if req_row else payload.expected_units
        ),
    }
    return provider, req_row, context


def execute_run(
    db: Session,
    *,
    company_id: int | None,
    provider_owner: int | None,
    payload: CoordinatorRunInput,
) -> dict:
    provider, req_row, context = _resolve_context(
        db, company_id, provider_owner, payload
    )
    weights = payload.weights.model_dump()
    inputs = _load_provider_inputs(db, provider.id)
    t0 = perf_counter()
    result = analyze(inputs, weights, context)
    elapsed_ms = int((perf_counter() - t0) * 1000)

    run = CoordinatorRun(
        company_id=req_row.company_id if req_row else company_id,
        provider_id=provider.id,
        request_id=req_row.id if req_row else None,
        status=result["status"],
        weights=result["weights"],
        agent_statuses=result["agent_statuses"],
        recommendations=result["recommendations"],
        summary=result["summary"],
    )
    db.add(run)
    db.flush()
    record_agent_execution(
        db,
        owner_id=provider.id,
        initiating_user_id=company_id or provider_owner or provider.id,
        agent_name="Coordinator Agent",
        workflow_type="location_planning",
        request_id=req_row.id if req_row else None,
        status=result["status"],
        input_reference=f"region={context['preferred_region'] or 'ALL'}",
        output_reference=f"coordinator_run:{run.id}",
        model_version=(result.get("summary") or {}).get("ai_provider", "deterministic"),
        duration_ms=elapsed_ms,
        steps=[
            {
                "step_name": s.get("agent", "Sub-Agent"),
                "status": s.get("status", "Completed"),
                "detail": s.get("detail", ""),
            }
            for s in (result.get("agent_statuses") or [])
        ],
    )
    top = result["summary"].get("top_location")
    detail = (
        f"{top['location_name']} ({top['overall_score']}/100)"
        if top
        else result["status"]
    )
    db.add(
        activity(
            provider.id,
            "requests",
            "Coordinator AI analysis completed",
            detail,
        )
    )
    db.commit()
    db.refresh(run)
    return _serialize_run(run, provider.organization_name or provider.full_name)


def list_company_runs(db: Session, company_id: int) -> dict:
    rows = db.execute(
        select(CoordinatorRun, User.organization_name)
        .join(User, User.id == CoordinatorRun.provider_id)
        .where(CoordinatorRun.company_id == company_id)
        .order_by(CoordinatorRun.id.desc())
        .limit(20)
    ).all()
    runs = [_serialize_run(run, name) for run, name in rows]
    return {
        "default_weights": DEFAULT_WEIGHTS,
        "runs": runs,
    }


def get_company_run(db: Session, company_id: int, run_id: int) -> dict:
    row = db.execute(
        select(CoordinatorRun, User.organization_name)
        .join(User, User.id == CoordinatorRun.provider_id)
        .where(CoordinatorRun.id == run_id, CoordinatorRun.company_id == company_id)
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Coordinator analysis run not found.")
    run, name = row
    return _serialize_run(run, name)


def reweight_company_run(
    db: Session, company_id: int, run_id: int, weights: WeightsInput
) -> dict:
    row = db.execute(
        select(CoordinatorRun, User.organization_name)
        .join(User, User.id == CoordinatorRun.provider_id)
        .where(CoordinatorRun.id == run_id, CoordinatorRun.company_id == company_id)
        .with_for_update()
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Coordinator analysis run not found.")
    run, name = row
    w_dict = weights.model_dump()
    updated = reweight_recommendations(
        list(run.recommendations or []), w_dict, dict(run.summary or {})
    )
    run.weights = w_dict
    run.recommendations = updated["recommendations"]
    run.summary = {**dict(run.summary or {}), "top_location": updated["top_location"]}
    db.commit()
    db.refresh(run)
    return _serialize_run(run, name)


def get_warehouse_request_run(db: Session, owner_id: int, request_id: int) -> dict:
    req = db.scalar(
        select(CompanyRequest).where(
            CompanyRequest.id == request_id, CompanyRequest.owner_id == owner_id
        )
    )
    if not req:
        raise HTTPException(404, "Company request not found.")
    row = db.execute(
        select(CoordinatorRun, User.organization_name)
        .join(User, User.id == CoordinatorRun.provider_id)
        .where(
            CoordinatorRun.request_id == request_id,
            CoordinatorRun.provider_id == owner_id,
        )
        .order_by(CoordinatorRun.id.desc())
        .limit(1)
    ).first()
    if not row:
        return {"run": None, "default_weights": DEFAULT_WEIGHTS}
    run, name = row
    return {"run": _serialize_run(run, name), "default_weights": DEFAULT_WEIGHTS}
