"""Authenticated Google Maps Platform status & Places/Routes helper endpoints (/api/v1/geo)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.v1.auth import AuthRoute, Database, get_current_session
from app.geospatial.locations import CENTRES
from app.schemas.auth import SessionProfile
from app.services import google_maps

router = APIRouter(prefix="/geo", tags=["Google Maps Platform"], route_class=AuthRoute)

Authenticated = Annotated[SessionProfile, Depends(get_current_session)]


class RouteRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lon: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lon: float = Field(..., ge=-180, le=180)
    alternatives: bool = False


@router.get("/status")
def map_status(_session: Authenticated):
    return google_maps.status_info()


@router.get("/geocode")
def resolve_location(
    session: Authenticated,
    db: Database,
    address: Annotated[str, Query(min_length=2, max_length=200)],
):
    google_maps.check_user_rate_limit(session.user.id)
    result = google_maps.find_place(address, db=db)
    if result is not None:
        return result
    needle = address.strip().lower()
    for city, (lat, lon) in CENTRES.items():
        if needle == city.lower() or needle in city.lower() or city.lower() in needle:
            return {
                "query": address.strip(),
                "formatted_address": f"{city}, India (reference city centre)",
                "latitude": lat,
                "longitude": lon,
                "city": city,
                "place_id": None,
                "source": "city_reference",
            }
    raise HTTPException(404, "Location could not be resolved.")


@router.get("/places/nearby")
def nearby_places(
    session: Authenticated,
    db: Database,
    query: Annotated[str, Query(min_length=2, max_length=120)] = "warehouse logistics park",
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_m: Annotated[float, Query(ge=500, le=50000)] = 20000.0,
    max_results: Annotated[int, Query(ge=1, le=15)] = 8,
    category: Annotated[str | None, Query(max_length=80)] = None,
):
    google_maps.check_user_rate_limit(session.user.id)
    if not google_maps.places_enabled():
        return {
            "source": "unavailable",
            "places": [],
            "message": "Google Places API (New) is not enabled or configured.",
        }
    places = google_maps.search_nearby_places(
        query,
        latitude=lat,
        longitude=lon,
        radius_m=radius_m,
        max_results=max_results,
        category=category,
        db=db,
        raise_on_error=True,
    )
    return {"source": "google_places", "places": places, "message": None}


@router.post("/routes/compute")
def compute_route(body: RouteRequest, session: Authenticated, db: Database):
    google_maps.check_user_rate_limit(session.user.id)
    return google_maps.compute_route(
        (body.origin_lat, body.origin_lon),
        (body.dest_lat, body.dest_lon),
        alternatives=body.alternatives,
        db=db,
        raise_on_error=True,
    )
