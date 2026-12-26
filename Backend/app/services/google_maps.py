"""Server-side Google Maps Platform client strictly using Places API (New) and Routes API.

Security & cost controls:
- Uses GOOGLE_MAPS_SERVER_API_KEY solely in backend code (never returned to browser clients).
- Enforces feature flags, per-user minute rate limits, persistent MySQL daily usage quotas,
  short-lived in-memory deduplication/caching, field masks, timeouts, and controlled retries.
- Does NOT use standalone Geocoding API, Map Tiles API, OSRM, OpenStreetMap, or Nominatim.
"""

from __future__ import annotations

import json
import math
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from typing import Any

import h3
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models.data import MapsUsageCounter

_PLACES_TEXT_URL = "https://places.googleapis.com/v1/places:searchText"
_PLACES_NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
_PLACES_DETAILS_URL = "https://places.googleapis.com/v1/places"
_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
_ROUTE_MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"

_MAX_CACHE_ENTRIES = 256
_MAX_POLYLINE_POINTS = 350
_MAX_MATRIX_ELEMENTS = 25

# Verified Places API (New) Table A place types paired with Text Search categories
NEARBY_SERVICE_CATEGORIES: dict[str, dict[str, Any]] = {
    "Warehouses": {"type": "storage", "text": "warehouse facility"},
    "Logistics companies": {"type": None, "text": "logistics company freight hub"},
    "Transportation services": {"type": "courier_service", "text": "transportation cargo service"},
    "Cold storage facilities": {"type": None, "text": "cold storage warehouse"},
    "Industrial facilities": {"type": None, "text": "industrial estate manufacturing park"},
    "Truck parking facilities": {"type": "parking", "text": "truck parking transport hub"},
    "Distribution centers": {"type": None, "text": "distribution center logistics park"},
    "Fuel stations": {"type": "gas_station", "text": "highway fuel station diesel"},
}

_lock = threading.Lock()
_places_cache: dict[str, tuple[float, Any]] = {}
_route_cache: dict[str, tuple[float, dict | None]] = {}
_user_rate_windows: dict[int, list[float]] = {}
_ssl_ctx = ssl.create_default_context()


def is_configured() -> bool:
    """Return True when a backend Google Maps API key is configured."""
    return bool(settings.google_maps_key)


def places_enabled() -> bool:
    return is_configured() and bool(settings.GOOGLE_MAPS_ENABLE_PLACES)


def routes_enabled() -> bool:
    return is_configured() and bool(settings.GOOGLE_MAPS_ENABLE_ROUTES)


def straight_line_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Return straight-line geodesic km (strictly distinct from Google Routes driving distance)."""
    return round(float(h3.great_circle_distance(a, b, unit="km")), 2)


def _prune_cache(cache: dict[str, tuple[float, Any]]) -> None:
    now = time.time()
    for k in [k for k, (exp, _) in cache.items() if exp <= now]:
        cache.pop(k, None)
    if len(cache) >= _MAX_CACHE_ENTRIES:
        oldest = sorted(cache.items(), key=lambda item: item[1][0])[
            : max(1, len(cache) - _MAX_CACHE_ENTRIES + 1)
        ]
        for k, _ in oldest:
            cache.pop(k, None)


def check_user_rate_limit(user_id: int) -> None:
    """Enforce per-user sliding 60-second limit on explicit Google Maps API calls."""
    limit = max(1, int(settings.GOOGLE_MAPS_RATE_LIMIT_PER_MINUTE))
    now = time.time()
    with _lock:
        timestamps = [t for t in _user_rate_windows.get(user_id, []) if now - t < 60.0]
        if len(timestamps) >= limit:
            raise HTTPException(
                429,
                "Too many Google Maps requests in a short window. Wait a moment and retry.",
            )
        timestamps.append(now)
        _user_rate_windows[user_id] = timestamps


def _record_usage(db: Session | None, service_name: str, *, is_error: bool = False) -> None:
    if db is None:
        return
    today = datetime.now(UTC).date()
    try:
        row = db.scalar(
            select(MapsUsageCounter)
            .where(
                MapsUsageCounter.usage_date == today,
                MapsUsageCounter.service_name == service_name,
            )
        )
        if row is None:
            row = MapsUsageCounter(
                usage_date=today,
                service_name=service_name,
                request_count=0 if is_error else 1,
                error_count=1 if is_error else 0,
            )
            db.add(row)
        else:
            if is_error:
                row.error_count += 1
            else:
                row.request_count += 1
        db.commit()
    except SQLAlchemyError:
        db.rollback()


def _check_daily_quota(db: Session | None, service_name: str) -> None:
    if db is None:
        return
    limit = (
        int(settings.GOOGLE_MAPS_DAILY_PLACES_LIMIT)
        if service_name == "places"
        else int(settings.GOOGLE_MAPS_DAILY_ROUTES_LIMIT)
    )
    if limit <= 0:
        raise HTTPException(503, f"Google {service_name.title()} requests are disabled by quota policy.")
    today = datetime.now(UTC).date()
    row = db.scalar(
        select(MapsUsageCounter).where(
            MapsUsageCounter.usage_date == today,
            MapsUsageCounter.service_name == service_name,
        )
    )
    if row and row.request_count >= limit:
        raise HTTPException(
            429,
            f"Daily application quota reached for Google {service_name.title()} API.",
        )


def get_usage_summary(db: Session | None) -> dict:
    today = datetime.now(UTC).date()
    places_used = 0
    places_err = 0
    routes_used = 0
    routes_err = 0
    if db is not None:
        rows = list(
            db.scalars(select(MapsUsageCounter).where(MapsUsageCounter.usage_date == today))
        )
        for r in rows:
            if r.service_name == "places":
                places_used, places_err = r.request_count, r.error_count
            elif r.service_name == "routes":
                routes_used, routes_err = r.request_count, r.error_count
    return {
        "date": today.isoformat(),
        "places_requests": places_used,
        "places_errors": places_err,
        "places_daily_limit": int(settings.GOOGLE_MAPS_DAILY_PLACES_LIMIT),
        "routes_requests": routes_used,
        "routes_errors": routes_err,
        "routes_daily_limit": int(settings.GOOGLE_MAPS_DAILY_ROUTES_LIMIT),
        "places_enabled": places_enabled(),
        "routes_enabled": routes_enabled(),
    }


def _friendly_google_error(status_code: int, raw_body: bytes) -> str:
    msg = f"Google Maps service returned HTTP {status_code}."
    try:
        parsed = json.loads(raw_body.decode("utf-8"))
        err = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(err, dict):
            g_status = str(err.get("status") or "")
            g_msg = str(err.get("message") or "")
            low = g_msg.lower()
            if "billing" in low:
                return "Google Cloud billing is not enabled or is inactive for this project."
            if "api key" in low and ("invalid" in low or "not valid" in low or "expired" in low):
                return "Google Maps server API key is invalid or expired."
            if g_status in ("PERMISSION_DENIED", "REQUEST_DENIED") or "not authorized" in low or "disabled" in low:
                return "Requested Google Maps API is not enabled or key permissions denied."
            if g_status == "RESOURCE_EXHAUSTED" or status_code == 429:
                return "Google Maps API quota exceeded. Try again later."
    except (UnicodeDecodeError, ValueError):
        pass
    return msg


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict | None = None,
    timeout: float | None = None,
    raise_on_error: bool = False,
) -> Any | None:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "application/json"}
    if body is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    wait = timeout if timeout is not None else max(2.0, float(settings.GOOGLE_MAPS_TIMEOUT_SECONDS))
    retries = max(0, min(3, int(settings.GOOGLE_MAPS_MAX_RETRIES)))

    last_error = "Google Maps service request failed."
    last_status = 502
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=wait, context=_ssl_ctx) as resp:
                raw = resp.read()
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read()
            last_error = _friendly_google_error(exc.code, err_body)
            last_status = 429 if exc.code == 429 else (503 if exc.code >= 500 else 502)
            # Do not retry client/permission/billing errors
            if exc.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            last_error = "Network timeout or connectivity failure reaching Google Maps Platform."
            last_status = 503
        if attempt < retries:
            time.sleep(0.25 * (attempt + 1))

    if raise_on_error:
        raise HTTPException(last_status, last_error)
    return None


def _parse_duration_minutes(duration: str | None) -> float | None:
    if not isinstance(duration, str) or not duration.endswith("s"):
        return None
    try:
        return round(float(duration[:-1]) / 60.0, 1)
    except ValueError:
        return None


def _parse_address_components(components: list[dict] | None) -> dict[str, str | None]:
    out = {"city": None, "state": None, "postal_code": None, "country": None}
    for comp in components or []:
        types = set(comp.get("types") or [])
        text = comp.get("longText") or comp.get("shortText")
        if not text:
            continue
        if not out["city"] and ("locality" in types or "administrative_area_level_2" in types):
            out["city"] = str(text)
        if "administrative_area_level_1" in types and not out["state"]:
            out["state"] = str(text)
        if "postal_code" in types and not out["postal_code"]:
            out["postal_code"] = str(text)
        if "country" in types and not out["country"]:
            out["country"] = str(text)
    return out


def decode_polyline(encoded: str) -> list[list[float]]:
    """Decode a Google encoded polyline string into [[lat, lon], ...] coordinates."""
    if not encoded or not isinstance(encoded, str):
        return []
    coords: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)
    while index < length:
        shift = 0
        result = 0
        while True:
            if index >= length:
                return coords
            byte = ord(encoded[index]) - 63
            index += 1
            result |= (byte & 0x1F) << shift
            shift += 5
            if byte < 0x20:
                break
        lat += ~(result >> 1) if (result & 1) else (result >> 1)

        shift = 0
        result = 0
        while True:
            if index >= length:
                return coords
            byte = ord(encoded[index]) - 63
            index += 1
            result |= (byte & 0x1F) << shift
            shift += 5
            if byte < 0x20:
                break
        lng += ~(result >> 1) if (result & 1) else (result >> 1)
        coords.append([round(lat / 1e5, 5), round(lng / 1e5, 5)])

    if len(coords) > _MAX_POLYLINE_POINTS:
        step = len(coords) / (_MAX_POLYLINE_POINTS - 1)
        sampled = [coords[round(i * step)] for i in range(_MAX_POLYLINE_POINTS - 1)]
        sampled.append(coords[-1])
        return sampled
    return coords


def status_info() -> dict:
    """Return safe public metadata for Google Maps Platform services (never exposes API keys)."""
    return {
        "provider": "google_maps",
        "google_maps_enabled": is_configured(),
        "services": {
            "maps_javascript_api": True,
            "places_api_new": places_enabled(),
            "routes_api": routes_enabled(),
        },
        "attribution": "Map data © Google Maps Platform",
        "nearby_categories": list(NEARBY_SERVICE_CATEGORIES.keys()),
    }


def _normalize_place(place: dict, *, ref_point: tuple[float, float] | None = None) -> dict | None:
    loc = place.get("location") or {}
    lat, lon = loc.get("latitude"), loc.get("longitude")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return None
    disp = place.get("displayName") or {}
    parts = _parse_address_components(place.get("addressComponents"))
    dist = straight_line_km(ref_point, (float(lat), float(lon))) if ref_point else None
    return {
        "place_id": place.get("id"),
        "name": str(disp.get("text") or "Unnamed place"),
        "address": str(place.get("formattedAddress") or ""),
        "city": parts["city"],
        "state": parts["state"],
        "postal_code": parts["postal_code"],
        "country": parts["country"] or "India",
        "latitude": round(float(lat), 6),
        "longitude": round(float(lon), 6),
        "primary_type": place.get("primaryType"),
        "types": [str(t) for t in (place.get("types") or [])[:4]],
        "rating": place.get("rating"),
        "straight_line_km": dist,
        "google_maps_uri": place.get("googleMapsUri"),
        "source": "google_places",
        "is_demo": False,
    }


def search_places_text(
    query: str,
    *,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_m: float = 25000.0,
    max_results: int = 8,
    db: Session | None = None,
    raise_on_error: bool = False,
) -> list[dict]:
    """Search Google Places API (New) using Text Search with field masks & caching."""
    text = str(query or "").strip()
    if not text or not places_enabled():
        if raise_on_error and not places_enabled():
            raise HTTPException(503, "Google Places API (New) is not enabled or configured.")
        return []
    limit = max(1, min(20, int(max_results)))
    lat_k = round(float(latitude), 3) if latitude is not None else "any"
    lon_k = round(float(longitude), 3) if longitude is not None else "any"
    cache_key = f"text::{text.lower()}::{lat_k}:{lon_k}:{int(radius_m)}:{limit}"
    now = time.time()
    with _lock:
        hit = _places_cache.get(cache_key)
        if hit and hit[0] > now:
            return hit[1]

    _check_daily_quota(db, "places")
    body: dict[str, Any] = {
        "textQuery": text,
        "languageCode": "en",
        "regionCode": "IN",
        "maxResultCount": limit,
    }
    if latitude is not None and longitude is not None:
        body["locationBias"] = {
            "circle": {
                "center": {"latitude": float(latitude), "longitude": float(longitude)},
                "radius": max(500.0, min(50000.0, float(radius_m))),
            }
        }
    headers = {
        "X-Goog-Api-Key": settings.google_maps_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,"
            "places.location,places.addressComponents,places.primaryType,places.types,places.rating"
        ),
    }
    ref = (float(latitude), float(longitude)) if latitude is not None and longitude is not None else None
    try:
        payload = _http_json(
            _PLACES_TEXT_URL,
            method="POST",
            headers=headers,
            body=body,
            raise_on_error=raise_on_error,
        )
        _record_usage(db, "places", is_error=(payload is None))
    except HTTPException:
        _record_usage(db, "places", is_error=True)
        raise

    items: list[dict] = []
    if isinstance(payload, dict):
        for place in payload.get("places") or []:
            norm = _normalize_place(place, ref_point=ref)
            if norm is not None:
                items.append(norm)

    ttl = 900 if items else 60
    with _lock:
        _prune_cache(_places_cache)
        _places_cache[cache_key] = (now + ttl, items)
    return items


def find_place(query: str, *, db: Session | None = None) -> dict | None:
    """Resolve a single place coordinate & formatted address strictly via Places API (New)."""
    results = search_places_text(query, max_results=1, db=db)
    if not results:
        return None
    top = results[0]
    return {
        "query": query.strip(),
        "formatted_address": top["address"] or top["name"],
        "name": top["name"],
        "city": top.get("city"),
        "state": top.get("state"),
        "postal_code": top.get("postal_code"),
        "country": top.get("country") or "India",
        "latitude": top["latitude"],
        "longitude": top["longitude"],
        "place_id": top.get("place_id"),
        "source": "google_places",
    }


def search_nearby_places(
    query: str = "warehouse",
    *,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_m: float = 20000.0,
    max_results: int = 8,
    category: str | None = None,
    db: Session | None = None,
    raise_on_error: bool = False,
) -> list[dict]:
    """Use Nearby Search (for supported Google Table A types) or Text Search cleanly."""
    if not places_enabled():
        if raise_on_error:
            raise HTTPException(503, "Google Places API (New) is not enabled or configured.")
        return []
    spec = NEARBY_SERVICE_CATEGORIES.get(category or "") if category else None
    place_type = spec["type"] if spec else None
    search_text = spec["text"] if spec else query

    if place_type and latitude is not None and longitude is not None:
        limit = max(1, min(20, int(max_results)))
        lat_r, lon_r = round(float(latitude), 3), round(float(longitude), 3)
        rad = max(500.0, min(50000.0, float(radius_m)))
        cache_key = f"nearby::{place_type}::{lat_r}:{lon_r}:{int(rad)}:{limit}"
        now = time.time()
        with _lock:
            hit = _places_cache.get(cache_key)
            if hit and hit[0] > now:
                return hit[1]

        _check_daily_quota(db, "places")
        body = {
            "includedTypes": [place_type],
            "maxResultCount": limit,
            "rankPreference": "DISTANCE",
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": float(latitude), "longitude": float(longitude)},
                    "radius": rad,
                }
            },
        }
        headers = {
            "X-Goog-Api-Key": settings.google_maps_key,
            "X-Goog-FieldMask": (
                "places.id,places.displayName,places.formattedAddress,"
                "places.location,places.addressComponents,places.primaryType,places.types,places.rating"
            ),
        }
        try:
            payload = _http_json(
                _PLACES_NEARBY_URL,
                method="POST",
                headers=headers,
                body=body,
                raise_on_error=raise_on_error,
            )
            _record_usage(db, "places", is_error=(payload is None))
        except HTTPException:
            _record_usage(db, "places", is_error=True)
            raise

        items: list[dict] = []
        ref = (float(latitude), float(longitude))
        if isinstance(payload, dict):
            for place in payload.get("places") or []:
                norm = _normalize_place(place, ref_point=ref)
                if norm is not None:
                    norm["category"] = category or place_type
                    items.append(norm)
        with _lock:
            _prune_cache(_places_cache)
            _places_cache[cache_key] = (now + (900 if items else 60), items)
        if items:
            return items

    results = search_places_text(
        search_text,
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        max_results=max_results,
        db=db,
        raise_on_error=raise_on_error,
    )
    if category:
        # Keep request-specific categories out of the shared text-search cache.
        return [dict(item, category=category) for item in results]
    return results


def get_place_details(
    place_id: str,
    *,
    session_token: str | None = None,
    db: Session | None = None,
) -> dict:
    """Fetch essential Place Details (New) fields for a user-selected Google Place ID."""
    if not places_enabled():
        raise HTTPException(503, "Google Places API (New) is not enabled or configured.")
    cleaned_id = str(place_id or "").strip()
    if not cleaned_id:
        raise HTTPException(422, "Valid Google Place ID is required.")
    cache_key = f"details::{cleaned_id}"
    now = time.time()
    with _lock:
        hit = _places_cache.get(cache_key)
        if hit and hit[0] > now:
            return hit[1]

    _check_daily_quota(db, "places")
    url = f"{_PLACES_DETAILS_URL}/{urllib.parse.quote(cleaned_id, safe='')}"
    if session_token:
        url += f"?sessionToken={urllib.parse.quote(session_token.strip())}"
    headers = {
        "X-Goog-Api-Key": settings.google_maps_key,
        "X-Goog-FieldMask": (
            "id,displayName,formattedAddress,location,addressComponents,"
            "primaryType,types,rating,nationalPhoneNumber,googleMapsUri"
        ),
    }
    try:
        payload = _http_json(url, method="GET", headers=headers, raise_on_error=True)
        _record_usage(db, "places", is_error=False)
    except HTTPException:
        _record_usage(db, "places", is_error=True)
        raise

    if not isinstance(payload, dict):
        raise HTTPException(404, "Place details unavailable.")
    norm = _normalize_place(payload)
    if norm is None:
        raise HTTPException(404, "Place coordinates unavailable.")
    norm["phone"] = payload.get("nationalPhoneNumber")
    with _lock:
        _prune_cache(_places_cache)
        _places_cache[cache_key] = (now + 900, norm)
    return norm


def compute_route(
    origin: tuple[float, float],
    destination: tuple[float, float],
    *,
    alternatives: bool = False,
    db: Session | None = None,
    raise_on_error: bool = False,
) -> dict | None:
    """Compute a driving route (with optional alternatives) via Google Routes API."""
    if not routes_enabled():
        if raise_on_error:
            raise HTTPException(503, "Google Routes API is not enabled or configured.")
        return None
    olat, olon = round(float(origin[0]), 5), round(float(origin[1]), 5)
    dlat, dlon = round(float(destination[0]), 5), round(float(destination[1]), 5)
    cache_key = f"{olat},{olon}->{dlat},{dlon}:alt={int(alternatives)}"
    now = time.time()
    with _lock:
        hit = _route_cache.get(cache_key)
        if hit and hit[0] > now:
            return hit[1]

    _check_daily_quota(db, "routes")
    body = {
        "origin": {"location": {"latLng": {"latitude": olat, "longitude": olon}}},
        "destination": {"location": {"latLng": {"latitude": dlat, "longitude": dlon}}},
        "travelMode": "DRIVE",
        "computeAlternativeRoutes": bool(alternatives),
        "languageCode": "en-IN",
        "units": "METRIC",
    }
    headers = {
        "X-Goog-Api-Key": settings.google_maps_key,
        "X-Goog-FieldMask": (
            "routes.distanceMeters,routes.duration,"
            "routes.polyline.encodedPolyline,routes.routeLabels"
        ),
    }
    try:
        payload = _http_json(
            _ROUTES_URL,
            method="POST",
            headers=headers,
            body=body,
            raise_on_error=raise_on_error,
        )
        _record_usage(db, "routes", is_error=(payload is None))
    except HTTPException:
        _record_usage(db, "routes", is_error=True)
        raise

    parsed: dict | None = None
    if isinstance(payload, dict):
        routes = payload.get("routes") or []
        parsed_list = []
        for idx, entry in enumerate(routes[:3]):
            meters = entry.get("distanceMeters")
            duration_min = _parse_duration_minutes(entry.get("duration"))
            enc = (entry.get("polyline") or {}).get("encodedPolyline") or ""
            path = decode_polyline(enc)
            if isinstance(meters, (int, float)) and duration_min is not None:
                parsed_list.append(
                    {
                        "index": idx,
                        "distance_km": round(float(meters) / 1000.0, 2),
                        "travel_time_min": duration_min,
                        "path": path if len(path) >= 2 else [[olat, olon], [dlat, dlon]],
                        "labels": entry.get("routeLabels") or [],
                        "source": "google_routes",
                    }
                )
        if parsed_list:
            primary = parsed_list[0]
            parsed = {
                **primary,
                "straight_line_km": straight_line_km((olat, olon), (dlat, dlon)),
                "alternatives": parsed_list[1:],
                "disclaimer": (
                    "Standard driving estimate only; verify heavy commercial truck "
                    "height, weight, and corridor restrictions separately."
                ),
            }

    if raise_on_error and parsed is None:
        raise HTTPException(404, "No drivable Google route was found between the coordinates.")

    ttl = 900 if parsed is not None else 60
    with _lock:
        _prune_cache(_route_cache)
        _route_cache[cache_key] = (now + ttl, parsed)
    return parsed


def compute_route_matrix(
    origins: list[tuple[float, float]],
    destinations: list[tuple[float, float]],
    *,
    db: Session | None = None,
    raise_on_error: bool = False,
) -> list[dict] | None:
    """Compute multi-point distances and durations via Google Routes API Route Matrix."""
    if not routes_enabled() or not origins or not destinations:
        if raise_on_error and not routes_enabled():
            raise HTTPException(503, "Google Routes API is not enabled or configured.")
        return None
    if len(origins) * len(destinations) > _MAX_MATRIX_ELEMENTS:
        if raise_on_error:
            raise HTTPException(
                422, f"Route matrix exceeds maximum {_MAX_MATRIX_ELEMENTS} pairs per request."
            )
        return None

    _check_daily_quota(db, "routes")
    body = {
        "origins": [
            {
                "waypoint": {
                    "location": {
                        "latLng": {
                            "latitude": round(float(lat), 5),
                            "longitude": round(float(lon), 5),
                        }
                    }
                }
            }
            for lat, lon in origins
        ],
        "destinations": [
            {
                "waypoint": {
                    "location": {
                        "latLng": {
                            "latitude": round(float(lat), 5),
                            "longitude": round(float(lon), 5),
                        }
                    }
                }
            }
            for lat, lon in destinations
        ],
        "travelMode": "DRIVE",
    }
    headers = {
        "X-Goog-Api-Key": settings.google_maps_key,
        "X-Goog-FieldMask": "originIndex,destinationIndex,distanceMeters,duration,condition",
    }
    try:
        payload = _http_json(
            _ROUTE_MATRIX_URL,
            method="POST",
            headers=headers,
            body=body,
            raise_on_error=raise_on_error,
        )
        _record_usage(db, "routes", is_error=(payload is None))
    except HTTPException:
        _record_usage(db, "routes", is_error=True)
        raise

    if not isinstance(payload, list):
        return None
    rows: list[dict] = []
    for entry in payload:
        if not isinstance(entry, dict) or entry.get("condition") != "ROUTE_EXISTS":
            continue
        meters = entry.get("distanceMeters")
        duration_min = _parse_duration_minutes(entry.get("duration"))
        oi = entry.get("originIndex")
        di = entry.get("destinationIndex")
        if (
            isinstance(oi, int)
            and isinstance(di, int)
            and isinstance(meters, (int, float))
            and duration_min is not None
            and math.isfinite(float(meters))
        ):
            rows.append(
                {
                    "origin_index": oi,
                    "destination_index": di,
                    "distance_km": round(float(meters) / 1000.0, 2),
                    "travel_time_min": duration_min,
                    "source": "google_routes",
                }
            )
    return rows or None


def clear_caches() -> None:
    """Clear in-memory caches and rate limit windows (for unit tests)."""
    with _lock:
        _places_cache.clear()
        _route_cache.clear()
        _user_rate_windows.clear()
