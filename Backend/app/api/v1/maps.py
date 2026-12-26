"""Comprehensive /api/maps and /api/v1/maps endpoints for Google Maps Platform workflows."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.api.v1.operations import Admin
from app.database.models import Role, User
from app.database.models.data import DataRecord, LogisticsServiceRecord
from app.database.models.inventory import PurchaseRequest, SupplierProfile
from app.database.models.operations import (
    CompanyRequest,
    CoordinatorRun,
    Facility,
    Supplier,
    WarehouseProposal,
)
from app.database.repositories.data import (
    _match_city_coords,
    serialize_collection,
    serialize_facility,
)
from app.geospatial.locations import CENTRES
from app.schemas.auth import SessionProfile
from app.services import google_maps

router = APIRouter(prefix="/maps", tags=["Maps Platform"], route_class=AuthRoute)

Authenticated = Annotated[SessionProfile, Depends(get_current_session)]
Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Lon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class PlaceSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=2, max_length=160)
    latitude: Lat | None = None
    longitude: Lon | None = None
    radius_m: float = Field(default=25000.0, ge=500, le=50000)
    max_results: int = Field(default=8, ge=1, le=15)


class NearbyDiscoverInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    latitude: Lat
    longitude: Lon
    radius_km: int = Field(default=25, ge=1, le=50)
    category: str | None = Field(default=None, max_length=80)
    query: str | None = Field(default=None, max_length=120)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    include_google_places: bool = True
    max_results: int = Field(default=10, ge=1, le=20)


class RouteComputeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin_lat: Lat
    origin_lon: Lon
    dest_lat: Lat
    dest_lon: Lon
    alternatives: bool = True


class RouteWaypoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(default=None, max_length=120)
    latitude: Lat
    longitude: Lon


class RouteMatrixInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origins: list[RouteWaypoint] = Field(min_length=1, max_length=5)
    destinations: list[RouteWaypoint] = Field(min_length=1, max_length=5)


class LogisticsServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    service_name: str = Field(min_length=2, max_length=150)
    service_category: str = Field(min_length=2, max_length=100)
    address: str | None = Field(default=None, max_length=255)
    city: str = Field(min_length=2, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str = Field(default="India", max_length=100)
    latitude: Lat
    longitude: Lon
    google_place_id: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=24)
    facility_id: int | None = None
    is_demo: bool = False


def _fill_coords(item: dict, hint: str | None = None) -> dict:
    if item.get("latitude") is not None and item.get("longitude") is not None:
        return item
    coords = _match_city_coords(hint or item.get("city") or item.get("address"))
    if coords:
        item["latitude"], item["longitude"] = coords
    return item


def _with_straight_line(item: dict, origin_lat: float | None, origin_lon: float | None) -> dict:
    if (
        origin_lat is not None
        and origin_lon is not None
        and item.get("latitude") is not None
        and item.get("longitude") is not None
    ):
        item["straight_line_km"] = google_maps.straight_line_km(
            (origin_lat, origin_lon), (float(item["latitude"]), float(item["longitude"]))
        )
    return item


@router.get("/warehouses")
def list_authorized_warehouses(
    session: Authenticated,
    db: Database,
    origin_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    origin_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
):
    """Return strictly role-scoped authorized warehouse locations and user marker."""
    user = session.user
    role = user.role
    rows: list[tuple[Facility, str | None]] = []

    if role == Role.warehouse:
        facs = db.scalars(
            select(Facility).where(Facility.owner_id == user.id).order_by(Facility.id.desc())
        )
        rows = [(f, user.organization_name) for f in facs]
    elif role == Role.company:
        # Assigned facilities + active directory service facilities (no private inventory/requests leaked)
        assigned_ids = set(
            db.scalars(
                select(WarehouseProposal.facility_id)
                .join(CompanyRequest)
                .where(
                    CompanyRequest.company_id == user.id,
                    WarehouseProposal.status == "Accepted",
                )
            )
        )
        for fac, org in db.execute(
            select(Facility, User.organization_name)
            .join(User, User.id == Facility.owner_id)
            .where(User.role == Role.warehouse, User.is_active.is_(True))
            .order_by(Facility.id.desc())
        ):
            item = _fill_coords(serialize_facility(fac))
            item["warehouse_id"] = fac.id
            item["warehouse_name"] = fac.name
            item["provider_id"] = fac.owner_id
            item["provider_name"] = org or f"Provider {fac.owner_id}"
            item["is_assigned"] = fac.id in assigned_ids
            _with_straight_line(item, origin_lat, origin_lon)
            rows.append(item)  # type: ignore[arg-type]
    else:
        # Supplier sees ONLY warehouses tied to purchase requests assigned to them
        supplier_profile_ids = set(
            db.scalars(
                select(SupplierProfile.id).where(SupplierProfile.user_id == user.id)
            )
        )
        wh_ids = set()
        if supplier_profile_ids:
            wh_ids = set(
                db.scalars(
                    select(PurchaseRequest.warehouse_id).where(
                        (PurchaseRequest.supplier_user_id == user.id)
                        | (PurchaseRequest.supplier_profile_id.in_(supplier_profile_ids))
                    )
                )
            )
        if wh_ids:
            for fac, org in db.execute(
                select(Facility, User.organization_name)
                .join(User, User.id == Facility.owner_id)
                .where(Facility.id.in_(wh_ids))
            ):
                rows.append((fac, org))

    items = []
    if role == Role.company:
        items = rows  # already serialized above
    else:
        for fac, org in rows:  # type: ignore[misc]
            item = _fill_coords(serialize_facility(fac))
            item["warehouse_id"] = fac.id
            item["warehouse_name"] = fac.name
            item["provider_id"] = fac.owner_id
            item["provider_name"] = org or f"Provider {fac.owner_id}"
            item["is_assigned"] = False
            _with_straight_line(item, origin_lat, origin_lon)
            items.append(item)

    return {
        "warehouses": items,
        "count": len(items),
        "user_location": {
            "name": user.organization_name or user.full_name,
            "address": user.address,
            "city": user.city,
            "state": user.state,
            "latitude": float(user.latitude) if user.latitude is not None else None,
            "longitude": float(user.longitude) if user.longitude is not None else None,
            "google_place_id": user.google_place_id,
            "location_category": user.location_category,
        },
        "centres": CENTRES,
    }


@router.get("/properties")
def list_land_properties(
    session: Authenticated,
    db: Database,
    warehouse_id: int | None = None,
):
    """Return authorized land and rental cost properties with MySQL-owned pricing and distance."""
    user = session.user
    if user.role == Role.supplier:
        raise HTTPException(403, "Suppliers cannot access land and rental property records.")

    ref_coords: tuple[float, float] | None = None
    if warehouse_id is not None:
        fac_q = select(Facility).where(Facility.id == warehouse_id)
        if user.role == Role.warehouse:
            fac_q = fac_q.where(Facility.owner_id == user.id)
        fac = db.scalar(fac_q)
        if fac:
            if fac.latitude is not None and fac.longitude is not None:
                ref_coords = (float(fac.latitude), float(fac.longitude))
            else:
                ref_coords = _match_city_coords(fac.city)

    query = select(DataRecord).where(DataRecord.dataset == "land").order_by(DataRecord.id.desc())
    if user.role == Role.warehouse:
        query = query.where(DataRecord.owner_id == user.id)

    properties = []
    for row in db.scalars(query):
        item = _fill_coords(serialize_collection(row), hint=row.city)
        item["state"] = item.get("state") or row.state
        item["postal_code"] = item.get("postal_code") or row.postal_code
        item["country"] = item.get("country") or row.country or "India"
        item["google_place_id"] = item.get("google_place_id") or row.google_place_id
        item["data_source"] = item.get("data_source") or row.data_source or "application"
        item["is_demo"] = bool(item.get("is_demo", row.is_demo))
        item["location_category"] = "Land and rental property"
        if ref_coords and item.get("latitude") is not None and item.get("longitude") is not None:
            item["straight_line_km"] = google_maps.straight_line_km(
                ref_coords, (float(item["latitude"]), float(item["longitude"]))
            )
        properties.append(item)

    return {
        "properties": properties,
        "count": len(properties),
        "pricing_source": "MySQL application records",
    }


@router.get("/services")
def list_registered_services(session: Authenticated, db: Database):
    """Return internally registered logistics services and authorized partner hubs."""
    user = session.user
    query = select(LogisticsServiceRecord).order_by(LogisticsServiceRecord.id.desc())
    if user.role == Role.warehouse:
        query = query.where(LogisticsServiceRecord.owner_id == user.id)
    registered = []
    for row in db.scalars(query):
        registered.append(
            {
                "id": row.id,
                "service_name": row.service_name,
                "service_category": row.service_category,
                "address": row.address or row.city,
                "city": row.city,
                "state": row.state,
                "postal_code": row.postal_code,
                "country": row.country or "India",
                "latitude": float(row.latitude) if row.latitude is not None else None,
                "longitude": float(row.longitude) if row.longitude is not None else None,
                "google_place_id": row.google_place_id,
                "location_category": row.location_category or "Logistics service",
                "contact_phone": row.contact_phone,
                "facility_id": row.facility_id,
                "data_source": row.data_source or "application",
                "is_demo": bool(row.is_demo),
                "source": "internal",
            }
        )

    suppliers_list = []
    if user.role == Role.warehouse:
        for sup in db.scalars(
            select(Supplier).where(Supplier.owner_id == user.id).order_by(Supplier.id.desc())
        ):
            item = _fill_coords(
                {
                    "id": sup.id,
                    "name": sup.name,
                    "city": sup.city,
                    "address": sup.address or sup.city,
                    "state": sup.state,
                    "postal_code": sup.postal_code,
                    "country": sup.country or "India",
                    "latitude": float(sup.latitude) if sup.latitude is not None else None,
                    "longitude": float(sup.longitude) if sup.longitude is not None else None,
                    "google_place_id": sup.google_place_id,
                    "category": sup.category,
                    "location_category": "Supplier location",
                    "data_source": sup.data_source or "application",
                    "is_demo": bool(sup.is_demo),
                    "source": "internal",
                }
            )
            suppliers_list.append(item)

    return {"services": registered, "suppliers": suppliers_list}


@router.post("/services", status_code=201)
def create_registered_service(
    body: LogisticsServiceCreate, user: Admin, db: Database
):
    row = LogisticsServiceRecord(
        owner_id=user.id,
        service_name=body.service_name,
        service_category=body.service_category,
        address=body.address or body.city,
        city=body.city,
        state=body.state,
        postal_code=body.postal_code,
        country=body.country,
        latitude=body.latitude,
        longitude=body.longitude,
        google_place_id=body.google_place_id,
        location_category="Logistics service",
        data_source="DEMO DATA" if body.is_demo else "application",
        is_demo=body.is_demo,
        contact_phone=body.contact_phone,
        facility_id=body.facility_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "service_name": row.service_name,
        "service_category": row.service_category,
        "city": row.city,
        "latitude": float(row.latitude),
        "longitude": float(row.longitude),
        "is_demo": row.is_demo,
        "data_source": row.data_source,
    }


@router.post("/places/search")
def places_search(body: PlaceSearchInput, session: Authenticated, db: Database):
    google_maps.check_user_rate_limit(session.user.id)
    places = google_maps.search_places_text(
        body.query,
        latitude=body.latitude,
        longitude=body.longitude,
        radius_m=body.radius_m,
        max_results=body.max_results,
        db=db,
        raise_on_error=True,
    )
    return {"source": "google_places", "places": places}


@router.get("/places/details/{place_id}")
def place_details(
    place_id: str,
    session: Authenticated,
    db: Database,
    sessionToken: str | None = None,
):
    google_maps.check_user_rate_limit(session.user.id)
    return google_maps.get_place_details(place_id, session_token=sessionToken, db=db)


@router.post("/nearby")
def discover_nearby_services(
    body: NearbyDiscoverInput, session: Authenticated, db: Database
):
    """Combine verified/demo internal warehouses + registered services + live Google Places."""
    ref = (float(body.latitude), float(body.longitude))
    radius_km = float(body.radius_km)

    # 1. Internal warehouses & registered logistics services within radius
    internal_items: list[dict] = []
    fac_q = (
        select(Facility, User.organization_name)
        .join(User, User.id == Facility.owner_id)
        .where(User.role == Role.warehouse, User.is_active.is_(True))
    )
    if session.user.role == Role.warehouse:
        fac_q = fac_q.where(Facility.owner_id == session.user.id)
    elif session.user.role == Role.supplier:
        fac_q = fac_q.where(Facility.id == -1)  # suppliers don't browse competitor facilities

    for fac, org in db.execute(fac_q):
        item = _fill_coords(serialize_facility(fac))
        if item.get("latitude") is None or item.get("longitude") is None:
            continue
        dist = google_maps.straight_line_km(ref, (item["latitude"], item["longitude"]))
        if dist <= radius_km:
            internal_items.append(
                {
                    "id": f"wh-{fac.id}",
                    "warehouse_id": fac.id,
                    "name": fac.name,
                    "provider_name": org or f"Provider {fac.owner_id}",
                    "category": item.get("warehouse_type") or "Warehouse",
                    "address": item.get("address") or item.get("city"),
                    "city": item.get("city"),
                    "state": item.get("state"),
                    "latitude": item["latitude"],
                    "longitude": item["longitude"],
                    "capacity": item.get("capacity"),
                    "available_area": item.get("available_area"),
                    "rating": None,
                    "straight_line_km": dist,
                    "is_demo": bool(item.get("is_demo")),
                    "data_source": item.get("data_source") or "application",
                    "source": "internal_warehouse",
                }
            )

    svc_q = select(LogisticsServiceRecord)
    if session.user.role == Role.warehouse:
        svc_q = svc_q.where(LogisticsServiceRecord.owner_id == session.user.id)
    for svc in db.scalars(svc_q):
        if body.category and body.category.lower() not in svc.service_category.lower():
            continue
        if svc.latitude is None or svc.longitude is None:
            continue
        dist = google_maps.straight_line_km(ref, (float(svc.latitude), float(svc.longitude)))
        if dist <= radius_km:
            internal_items.append(
                {
                    "id": f"svc-{svc.id}",
                    "name": svc.service_name,
                    "category": svc.service_category,
                    "address": svc.address or svc.city,
                    "city": svc.city,
                    "state": svc.state,
                    "latitude": float(svc.latitude),
                    "longitude": float(svc.longitude),
                    "rating": None,
                    "straight_line_km": dist,
                    "is_demo": bool(svc.is_demo),
                    "data_source": svc.data_source or "application",
                    "source": "internal_service",
                }
            )
    internal_items.sort(key=lambda x: x["straight_line_km"] or 0.0)

    # 2. Live Google Places API (New) results strictly separated from internal records
    google_places: list[dict] = []
    google_notice: str | None = None
    if body.include_google_places:
        if not google_maps.places_enabled():
            google_notice = "Google Places API (New) is disabled or server API key is not configured."
        else:
            google_maps.check_user_rate_limit(session.user.id)
            try:
                raw_places = google_maps.search_nearby_places(
                    body.query or body.category or "warehouse",
                    latitude=body.latitude,
                    longitude=body.longitude,
                    radius_m=float(body.radius_km) * 1000.0,
                    max_results=max(int(body.max_results), 20),
                    category=body.category,
                    db=db,
                    raise_on_error=True,
                )
                for p in raw_places:
                    dist_km = p.get("straight_line_km")
                    if dist_km is not None and float(dist_km) > radius_km:
                        continue
                    if body.min_rating is not None and (p.get("rating") or 0.0) < body.min_rating:
                        continue
                    google_places.append(p)
                google_places.sort(key=lambda x: x.get("straight_line_km") or 0.0)
                google_places = google_places[: int(body.max_results)]
            except HTTPException as exc:
                google_notice = str(exc.detail)

    return {
        "center": {"latitude": body.latitude, "longitude": body.longitude},
        "radius_km": body.radius_km,
        "internal_services": internal_items,
        "google_places": google_places,
        "google_notice": google_notice,
        "attribution": "Google Places data © Google Maps Platform · Internal/Demo rows stored in MySQL",
    }


@router.post("/routes")
def compute_route(body: RouteComputeInput, session: Authenticated, db: Database):
    google_maps.check_user_rate_limit(session.user.id)
    return google_maps.compute_route(
        (body.origin_lat, body.origin_lon),
        (body.dest_lat, body.dest_lon),
        alternatives=body.alternatives,
        db=db,
        raise_on_error=True,
    )


@router.post("/route-matrix")
def compute_matrix(body: RouteMatrixInput, session: Authenticated, db: Database):
    google_maps.check_user_rate_limit(session.user.id)
    origins = [(o.latitude, o.longitude) for o in body.origins]
    dests = [(d.latitude, d.longitude) for d in body.destinations]
    rows = google_maps.compute_route_matrix(origins, dests, db=db, raise_on_error=True)
    if not rows:
        raise HTTPException(404, "No drivable matrix routes found for those locations.")
    return {"elements": rows, "source": "google_routes"}


@router.get("/recommendations")
def authorized_recommendations(session: Authenticated, db: Database):
    """Return authorized AI-recommended locations from Coordinator runs scoped to user role."""
    user = session.user
    if user.role == Role.supplier:
        raise HTTPException(403, "Suppliers cannot view warehouse location recommendations.")

    q = select(CoordinatorRun).order_by(CoordinatorRun.id.desc()).limit(10)
    if user.role == Role.company:
        q = q.where(CoordinatorRun.company_id == user.id)
    else:
        q = q.where(CoordinatorRun.provider_id == user.id)

    runs = list(db.scalars(q))
    latest = runs[0] if runs else None
    return {
        "run_id": latest.id if latest else None,
        "status": latest.status if latest else "No runs yet",
        "recommendations": list(latest.recommendations or []) if latest else [],
        "summary": latest.summary if latest else None,
    }


@router.get("/usage")
def usage_monitoring(session: Authenticated, db: Database):
    """Return safe daily Google Maps API usage counters and configured quotas."""
    return google_maps.get_usage_summary(db)
