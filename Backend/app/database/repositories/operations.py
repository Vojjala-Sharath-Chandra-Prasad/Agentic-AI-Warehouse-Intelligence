from datetime import datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Role, User
from app.database.models.data import DataRecord
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    StockMovement,
    Supplier,
    WarehouseActivity,
    WarehouseProposal,
)
from app.database.models.user import utc_now
from app.geospatial.locations import CENTRES, match_city_coords

IST = timedelta(hours=5, minutes=30)


def scoped(model, owner):
    query = select(model)
    if model is Inventory:
        query = query.where(Inventory.archived_at.is_(None))
        return query.join(Facility).where(Facility.owner_id == owner)
    return query.where(model.owner_id == owner)


def require_owned(db: Session, model, owner: int, key: int):
    row = db.scalar(scoped(model, owner).where(model.id == key).with_for_update())
    if row is None:
        raise HTTPException(404, "Record not found in this workspace.")
    return row


def activity(owner, page, label, detail):
    return WarehouseActivity(owner_id=owner, page=page, label=label, detail=detail)


def day(row):
    return (row.created_at + IST).date().isoformat()


def stamp(value):
    return (value + IST).strftime("%d %b %Y, %H:%M") if value else None


def proposal_info(proposal):
    return {
        "id": proposal.id,
        "request": proposal.request_id,
        "status": proposal.status,
        "analysis": {
            k: v for k, v in proposal.analysis.items() if not k.startswith("_")
        },
        "terms": proposal.terms,
        "created": stamp(proposal.created_at),
        "published": stamp(proposal.published_at),
        "answered": stamp(proposal.answered_at),
    }


def request_info(row):
    return {
        "id": row.id,
        "provider_id": row.owner_id,
        "company": row.company,
        "service": row.service,
        "city": row.city,
        "state": row.state,
        "postal_code": row.postal_code,
        "country": row.country or "India",
        "latitude": float(row.latitude) if row.latitude is not None else None,
        "longitude": float(row.longitude) if row.longitude is not None else None,
        "google_place_id": row.google_place_id,
        "preferred_radius_km": row.preferred_radius_km,
        "capacity": float(row.capacity),
        "storage": row.storage,
        "notes": row.notes,
        "product_category": row.product_category,
        "expected_units": row.expected_units,
        "preferred_budget_inr": (
            float(row.preferred_budget_inr)
            if row.preferred_budget_inr is not None
            else None
        ),
        "transport": row.transport,
        "instructions": row.instructions,
        "submitted": stamp(row.created_at),
        "reviewed": stamp(row.reviewed_at),
        "decided": stamp(row.decided_at),
        "status": row.status,
        "date": day(row),
    }


def company_workspace(db: Session, company: int):
    providers = db.execute(
        select(User.id, User.organization_name)
        .where(User.role == Role.warehouse, User.is_active.is_(True))
        .order_by(User.id)
    )
    requests = db.execute(
        select(CompanyRequest, User.organization_name)
        .join(User, User.id == CompanyRequest.owner_id)
        .where(CompanyRequest.company_id == company)
        .order_by(CompanyRequest.id.desc())
    )
    plans = [dict(request_info(r), provider=name) for r, name in requests]
    owned = {row["id"]: row for row in plans}
    proposals = []
    facilities = {}
    inventory = []
    for proposal, site in db.execute(
        select(WarehouseProposal, Facility)
        .join(CompanyRequest, CompanyRequest.id == WarehouseProposal.request_id)
        .join(Facility, Facility.id == WarehouseProposal.facility_id)
        .where(
            CompanyRequest.company_id == company,
            WarehouseProposal.published_at.is_not(None),
            Facility.owner_id == CompanyRequest.owner_id,
        )
        .order_by(WarehouseProposal.published_at.desc())
    ):
        plan = owned[proposal.request_id]
        proposals.append(
            {
                **proposal_info(proposal),
                "provider": plan["provider"],
                "capacity": plan["capacity"],
            }
        )
        if proposal.status == "Accepted":
            facility = facilities.setdefault(
                site.id,
                {
                    "id": site.id,
                    "name": site.name,
                    "city": site.city,
                    "address": site.address or site.city,
                    "state": site.state,
                    "latitude": float(site.latitude) if site.latitude is not None else None,
                    "longitude": float(site.longitude) if site.longitude is not None else None,
                    "provider": plan["provider"],
                    "capacity": 0,
                    "requests": [],
                },
            )
            facility["capacity"] = round(facility["capacity"] + plan["capacity"], 2)
            facility["requests"].append(plan["id"])
    for item, location in db.execute(
        select(Inventory, Facility.name)
        .join(WarehouseProposal, WarehouseProposal.id == Inventory.proposal_id)
        .join(CompanyRequest, CompanyRequest.id == WarehouseProposal.request_id)
        .join(Facility, Facility.id == Inventory.facility_id)
        .where(
            CompanyRequest.company_id == company,
            WarehouseProposal.status == "Accepted",
            WarehouseProposal.published_at.is_not(None),
            Facility.owner_id == CompanyRequest.owner_id,
            WarehouseProposal.facility_id == Inventory.facility_id,
            Inventory.archived_at.is_(None),
        )
    ):
        inventory.append(
            {
                "id": item.id,
                "city": location,
                "name": item.name,
                "quantity": item.quantity,
                "reorder": item.reorder,
            }
        )
    return {
        "centres": CENTRES,
        "facilities": list(facilities.values()),
        "inventory": inventory,
        "proposals": proposals,
        "providers": [
            {"id": key, "name": name or f"Provider {key}"} for key, name in providers
        ],
        "plans": plans,
    }


def company_nearby_services(db: Session) -> dict:
    """Aggregate public provider facilities, GIS layers, and city land/rental benchmarks for Company discovery."""
    from app.database.repositories.data import (
        _match_city_coords,
        serialize_collection,
        serialize_facility,
    )

    layers: dict[str, list[dict]] = {
        "geographic": [],
        "population": [],
        "customers": [],
        "roads": [],
        "warehouses": [],
    }
    facilities_list: list[dict] = []
    for fac, provider_name in db.execute(
        select(Facility, User.organization_name)
        .join(User, User.id == Facility.owner_id)
        .where(User.role == Role.warehouse, User.is_active.is_(True))
        .order_by(Facility.id.desc())
    ):
        item = serialize_facility(fac)
        item["provider_id"] = fac.owner_id
        item["provider_name"] = provider_name or f"Provider {fac.owner_id}"
        item["utilization_pct"] = (
            round((item["used"] / item["capacity"]) * 100, 1)
            if item["capacity"] > 0
            else 0.0
        )
        coords = _match_city_coords(fac.city)
        if coords:
            item["latitude"], item["longitude"] = coords
        layers["warehouses"].append(item)
        facilities_list.append(item)

    land_by_city: dict[str, dict] = {}
    for row in db.scalars(
        select(DataRecord)
        .where(DataRecord.dataset.in_(["geographic", "population", "roads", "land"]))
        .order_by(DataRecord.id.desc())
    ):
        item = serialize_collection(row)
        if row.dataset == "land":
            city = item.get("city") or "Other"
            bucket = land_by_city.setdefault(
                city,
                {
                    "city": city,
                    "parcel_count": 0,
                    "total_available_area_m2": 0.0,
                    "_rental_sum": 0.0,
                    "_land_sum": 0.0,
                },
            )
            bucket["parcel_count"] += 1
            bucket["total_available_area_m2"] += float(item.get("available_area_m2") or 0)
            bucket["_rental_sum"] += float(item.get("rental_cost_inr_sqm_month") or 0)
            bucket["_land_sum"] += float(item.get("land_cost_inr_sqm") or 0)
        elif row.dataset in layers:
            layers[row.dataset].append(item)

    land_benchmarks = [
        {
            "city": b["city"],
            "parcel_count": b["parcel_count"],
            "total_available_area_m2": round(b["total_available_area_m2"], 2),
            "avg_rental_inr_sqm_month": round(b["_rental_sum"] / b["parcel_count"], 2),
            "avg_land_cost_inr_sqm": round(b["_land_sum"] / b["parcel_count"], 2),
        }
        for b in sorted(land_by_city.values(), key=lambda x: x["city"])
    ]
    return {
        "layers": layers,
        "facilities": facilities_list,
        "land_benchmarks": land_benchmarks,
        "centres": CENTRES,
    }


def daily_stock(db, owner):
    today = (utc_now() + IST).date()
    days = {
        today - timedelta(days=i): {"inbound": 0, "outbound": 0}
        for i in range(13, -1, -1)
    }
    start = datetime.combine(min(days), time.min) - IST
    changes = db.scalars(
        select(StockMovement)
        .join(Inventory)
        .join(Facility)
        .where(Facility.owner_id == owner, StockMovement.created_at >= start)
    )
    for change in changes:
        date = (change.created_at + IST).date()
        if date in days:
            days[date]["inbound" if change.delta > 0 else "outbound"] += abs(
                change.delta
            )
    return [dict(date=date.isoformat(), **totals) for date, totals in days.items()]


def dashboard(db: Session, owner: int):
    def rows(model):
        return db.scalars(scoped(model, owner).order_by(model.id.desc()))

    sites = {}
    for r in rows(Facility):
        lat = float(r.latitude) if r.latitude is not None else None
        lon = float(r.longitude) if r.longitude is not None else None
        if lat is None or lon is None:
            matched = match_city_coords(r.city)
            if matched:
                lat, lon = matched
        sites[r.id] = {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "address": r.address or r.city,
            "state": r.state,
            "postal_code": r.postal_code,
            "country": r.country or "India",
            "latitude": lat,
            "longitude": lon,
            "google_place_id": r.google_place_id,
            "warehouse_type": r.warehouse_type or "Ambient",
            "monthly_rental_cost_inr": (
                float(r.monthly_rental_cost_inr)
                if r.monthly_rental_cost_inr is not None
                else None
            ),
            "is_demo": bool(getattr(r, "is_demo", False)),
            "data_source": getattr(r, "data_source", None) or "application",
            "capacity": float(r.capacity),
            "used": float(r.used),
            "version": r.version,
        }
    suppliers = {
        r.id: {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "category": r.category,
            "version": r.version,
        }
        for r in rows(Supplier)
    }
    events = db.scalars(
        scoped(WarehouseActivity, owner)
        .where(WarehouseActivity.page.not_in((
            "purchases", "system", "data-customers", "data-population", "data-roads", "data-products",
        )))
        .order_by(WarehouseActivity.id.desc())
        .limit(50)
    )
    land_rows = [
        {
            "id": r.id,
            "site_code": r.payload.get("site_code", f"LND-{r.id}"),
            "land_location": r.payload.get("land_location", ""),
            "city": r.payload.get("city", ""),
            "available_area_m2": float(r.payload.get("available_area_m2") or 0),
            "land_cost_inr_sqm": float(r.payload.get("land_cost_inr_sqm") or 0),
            "rental_cost_inr_sqm_month": float(r.payload.get("rental_cost_inr_sqm_month") or 0),
            "zoning": r.payload.get("zoning", "Industrial"),
        }
        for r in db.scalars(
            select(DataRecord)
            .where(DataRecord.owner_id == owner, DataRecord.dataset == "land")
            .order_by(DataRecord.id.desc())
            .limit(25)
        )
    ]
    proposals = {
        p.request_id: {**proposal_info(p), "facility_id": p.facility_id}
        for p in db.scalars(
            select(WarehouseProposal)
            .join(CompanyRequest)
            .where(CompanyRequest.owner_id == owner)
        )
    }
    return {
        "centres": CENTRES,
        "facilities": list(sites.values()),
        "plans": [
            {
                **request_info(r),
                "registered": r.company_id is not None,
                "proposal": proposals.get(r.id),
            }
            for r in rows(CompanyRequest)
        ],
        "inventory": [
            {
                "id": r.id,
                "facility_id": r.facility_id,
                "proposal_id": r.proposal_id,
                "city": sites[r.facility_id]["name"],
                "name": r.name,
                "quantity": r.quantity,
                "reorder": r.reorder,
                "version": r.version,
            }
            for r in rows(Inventory)
        ],
        "suppliers": list(suppliers.values()),
        "land_parcels": land_rows,
        "activity": [
            {
                "id": r.id,
                "label": r.label,
                "detail": r.detail,
                "page": r.page,
                "seen": r.seen,
                "time": (r.created_at + IST).strftime("%d %b, %H:%M"),
            }
            for r in events
        ],
        "movement": daily_stock(db, owner),
    }
