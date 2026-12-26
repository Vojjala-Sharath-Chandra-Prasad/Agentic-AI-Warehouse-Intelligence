"""Unit & API tests for Google Maps Platform (Maps JS, Places API New, Routes API)."""

from datetime import UTC, datetime
from secrets import token_hex

import pytest
from fastapi import HTTPException

from app import config
from app.agents import accessibility, coordinator, location
from app.config import settings
from app.services import google_maps
from tests.test_auth import sign_in

pytest_plugins = ["tests.test_auth"]


def _company_payload():
    return {
        "account_type": "company",
        "organization_name": "Meridian Logistics",
        "address": "HITEC City, Hyderabad",
        "city": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.4435,
        "longitude": 78.3772,
        "full_name": "Kavya Rao",
        "email": f"gmap-{token_hex(4)}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543210",
        "business_type": "Retail",
    }


def _supplier_payload():
    return {
        "account_type": "supplier",
        "organization_name": "Apex Packaging Co",
        "address": "Peenya Industrial Area, Bengaluru",
        "city": "Bengaluru",
        "state": "Karnataka",
        "latitude": 13.0285,
        "longitude": 77.5197,
        "full_name": "Arun Nair",
        "email": f"sup-gmap-{token_hex(4)}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543211",
        "product_categories": ["Packaging", "Industrial Supplies"],
    }


def _warehouse_payload():
    return {
        "account_type": "warehouse",
        "organization_name": f"Hub South {token_hex(3)}",
        "address": "Shamshabad, Hyderabad",
        "city": "Hyderabad",
        "state": "Telangana",
        "latitude": 17.2403,
        "longitude": 78.4294,
        "warehouse_capacity_m2": "12000",
        "full_name": "Vikram Reddy",
        "email": f"wh-gmap-{token_hex(4)}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543212",
    }


@pytest.mark.parametrize("environment", ["development", "production"])
def test_missing_server_key_never_falls_back_to_legacy_keys(monkeypatch, environment):
    monkeypatch.setattr(settings, "APP_ENV", environment)
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "  ")
    monkeypatch.setattr(settings, "GOOGLE_MAPS_PLATFORM_API", token_hex(16))
    monkeypatch.setattr(settings, "GOOGLE_MAPS_API_KEY", token_hex(16))
    assert not settings.google_maps_key
    assert not google_maps.is_configured()


@pytest.mark.parametrize(
    "source", ["process", ".env", ".env.local", ".env.production", ".env.staging.local"]
)
def test_browser_key_reuse_disables_only_server_maps(monkeypatch, tmp_path, source):
    browser, server = token_hex(16), token_hex(16)
    frontend = tmp_path / "Frontend"
    frontend.mkdir()
    monkeypatch.setattr(config, "BASE_DIR", tmp_path / "Backend")
    monkeypatch.setenv(
        "VITE_GOOGLE_MAPS_API_KEY", browser if source == "process" else token_hex(16)
    )
    if source != "process":
        value = f"`{browser}`#public" if source == ".env.local" else f'" {browser} " # public'
        (frontend / source).write_text(
            f"VITE_GOOGLE_MAPS_API_KEY={value}\n", encoding="utf-8-sig"
        )
    cfg = config.Settings(
        _env_file=None,
        DB_USER="fixture",
        DB_PASSWORD=token_hex(16),
        JWT_SECRET_KEY=token_hex(32),
        GOOGLE_MAPS_SERVER_API_KEY=f" {browser} ",
    )
    monkeypatch.setattr(google_maps, "settings", cfg)
    monkeypatch.setattr(
        google_maps, "_http_json", lambda *a, **kw: pytest.fail("Unexpected HTTP")
    )
    assert not cfg.google_maps_key
    info = google_maps.status_info()
    assert not info["google_maps_enabled"]
    assert info["services"]["maps_javascript_api"]
    assert google_maps.search_places_text("Hyderabad") == []
    with pytest.raises(HTTPException) as error:
        google_maps.compute_route((17.38, 78.48), (13.08, 80.27), raise_on_error=True)
    assert error.value.status_code == 503
    assert browser not in repr(info) + repr(cfg) + cfg.model_dump_json() + str(error.value)

    cfg.GOOGLE_MAPS_SERVER_API_KEY = f" {server} "
    assert cfg.google_maps_key == server
    assert google_maps.is_configured()
    assert server not in repr(cfg) + cfg.model_dump_json() + repr(google_maps.status_info())


@pytest.mark.parametrize("value", [b"\xff", b"$GOOGLE_MAPS_SERVER_API_KEY"])
def test_unverifiable_local_browser_key_keeps_api_startup_safe(monkeypatch, tmp_path, value):
    frontend = tmp_path / "Frontend"
    frontend.mkdir()
    monkeypatch.setattr(config, "BASE_DIR", tmp_path / "Backend")
    (frontend / ".env").write_bytes(b"VITE_GOOGLE_MAPS_API_KEY=" + value)
    cfg = config.Settings(
        _env_file=None,
        DB_USER="fixture",
        DB_PASSWORD=token_hex(16),
        JWT_SECRET_KEY=token_hex(32),
        GOOGLE_MAPS_SERVER_API_KEY=token_hex(16),
    )
    assert not cfg.google_maps_key


def test_decode_polyline_and_status_never_leaks_key(monkeypatch):
    pts = google_maps.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert len(pts) == 3
    assert pts[0] == [38.5, -120.2]
    assert google_maps.decode_polyline("") == []
    assert google_maps.straight_line_km((17.385, 78.4867), (13.0827, 80.2707)) > 450

    secret = "AIzaTEST_SECRET_VALUE_SHOULD_NOT_LEAK_123"
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", secret)
    monkeypatch.setattr(settings, "GOOGLE_MAPS_PLATFORM_API", "")
    info = google_maps.status_info()
    assert info["google_maps_enabled"] is True
    assert info["provider"] == "google_maps"
    assert info["services"]["places_api_new"] is True
    assert info["services"]["routes_api"] is True
    assert secret not in str(info)


@pytest.mark.parametrize("prefix", ["/api/maps", "/api/v1/maps"])
def test_places_new_and_routes_v2_endpoints(client, monkeypatch, prefix):
    google_maps.clear_caches()
    assert client.get("/api/v1/geo/status").status_code == 401
    assert client.get("/api/maps/warehouses").status_code == 401

    sign_in(client, _company_payload())
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "")
    monkeypatch.setattr(settings, "GOOGLE_MAPS_PLATFORM_API", "")

    unconf = client.get("/api/v1/geo/status")
    assert unconf.status_code == 200
    assert unconf.json()["google_maps_enabled"] is False

    # Removed Map Tiles proxy must not exist
    assert client.get("/api/v1/geo/tiles/roadmap/5/23/14").status_code == 404

    # Find-place geocode falls back to CENTRES when key is unset
    fallback_geo = client.get("/api/v1/geo/geocode", params={"address": "Hyderabad"})
    assert fallback_geo.status_code == 200
    assert fallback_geo.json()["source"] == "city_reference"

    # Unconfigured places search & computeRoutes return 503 clearly
    assert (
        client.post("/api/maps/places/search", json={"query": "Shamshabad park"}).status_code
        == 503
    )
    assert (
        client.post(
            "/api/maps/routes",
            json={
                "origin_lat": 17.385,
                "origin_lon": 78.4867,
                "dest_lat": 13.0827,
                "dest_lon": 80.2707,
            },
        ).status_code
        == 503
    )

    # Enable key & mock Places API (New) and Routes API v2 HTTP responses
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "AIzaMOCKKEY1234567890")
    google_maps.clear_caches()

    def fake_http(url, *, method="GET", headers=None, body=None, **kwargs):
        if "places:searchText" in url or "places:searchNearby" in url:
            return {
                "places": [
                    {
                        "id": "ChIJ_shamshabad_1",
                        "displayName": {"text": "Shamshabad Logistics Park"},
                        "formattedAddress": "NH-44, Shamshabad, Telangana 501218, India",
                        "location": {"latitude": 17.2403, "longitude": 78.4294},
                        "primaryType": "storage",
                        "types": ["storage"],
                        "rating": 4.5,
                        "addressComponents": [
                            {"longText": "Hyderabad", "types": ["locality"]},
                            {"longText": "Telangana", "types": ["administrative_area_level_1"]},
                            {"longText": "501218", "types": ["postal_code"]},
                            {"longText": "India", "types": ["country"]},
                        ],
                    }
                ]
            }
        if "/v1/places/" in url:
            return {
                "id": "ChIJ_shamshabad_1",
                "displayName": {"text": "Shamshabad Logistics Park"},
                "formattedAddress": "NH-44, Shamshabad, Telangana 501218, India",
                "location": {"latitude": 17.2403, "longitude": 78.4294},
                "addressComponents": [
                    {"longText": "Hyderabad", "types": ["locality"]},
                    {"longText": "Telangana", "types": ["administrative_area_level_1"]},
                    {"longText": "501218", "types": ["postal_code"]},
                    {"longText": "India", "types": ["country"]},
                ],
            }
        if "computeRoutes" in url:
            return {
                "routes": [
                    {
                        "distanceMeters": 629400,
                        "duration": "41400s",
                        "description": "NH 44 South",
                        "polyline": {"encodedPolyline": "_p~iF~ps|U_ulLnnqC_mqNvxq`@"},
                    },
                    {
                        "distanceMeters": 658000,
                        "duration": "43800s",
                        "description": "NH 65 & NH 16",
                        "polyline": {"encodedPolyline": "_p~iF~ps|U_ulLnnqC_mqNvxq`@"},
                    },
                ]
            }
        if "computeRouteMatrix" in url:
            return [
                {
                    "originIndex": 0,
                    "destinationIndex": 0,
                    "distanceMeters": 629400,
                    "duration": "41400s",
                    "condition": "ROUTE_EXISTS",
                }
            ]
        return None

    monkeypatch.setattr(google_maps, "_http_json", fake_http)

    # /api/v1/geo/geocode now uses Places API (New) text search
    geo = client.get("/api/v1/geo/geocode", params={"address": "Shamshabad"})
    assert geo.status_code == 200
    assert geo.json()["source"] == "google_places"
    assert geo.json()["city"] == "Hyderabad"
    assert geo.json()["postal_code"] == "501218"

    # /api/maps/places/search & details
    places = client.post(prefix + "/places/search", json={"query": "logistics park"})
    assert places.status_code == 200
    assert places.json()["places"][0]["place_id"] == "ChIJ_shamshabad_1"

    details = client.get(prefix + "/places/details/ChIJ_shamshabad_1")
    assert details.status_code == 200
    assert details.json()["state"] == "Telangana"

    # /api/maps/nearby with radius & rating filters separates internal_services and google_places
    nearby = client.post(
        prefix + "/nearby",
        json={
            "latitude": 17.385,
            "longitude": 78.4867,
            "radius_km": 50,
            "category": "Warehouses",
            "min_rating": 4.0,
        },
    )
    assert nearby.status_code == 200
    body = nearby.json()
    assert "internal_services" in body
    assert body["google_places"][0]["name"] == "Shamshabad Logistics Park"

    # /api/maps/routes with alternatives & commercial disclaimer
    route = client.post(
        prefix + "/routes",
        json={
            "origin_lat": 17.385,
            "origin_lon": 78.4867,
            "dest_lat": 13.0827,
            "dest_lon": 80.2707,
            "alternatives": True,
        },
    )
    assert route.status_code == 200
    rdata = route.json()
    assert rdata["distance_km"] == 629.4
    assert client.get("/api/v1/geo/places/nearby?lat=17.385&lon=78.4867").status_code == 200
    assert client.post("/api/v1/geo/routes/compute", json={
        "origin_lat": 17.385, "origin_lon": 78.4867,
        "dest_lat": 13.0827, "dest_lon": 80.2707, "alternatives": True,
    }).json()["distance_km"] == 629.4
    assert rdata["travel_time_min"] == 690.0
    assert rdata["source"] == "google_routes"
    assert len(rdata["alternatives"]) == 1
    assert "commercial truck" in rdata["disclaimer"].lower()

    # /api/maps/route-matrix
    matrix = client.post(
        prefix + "/route-matrix",
        json={
            "origins": [{"latitude": 17.385, "longitude": 78.4867}],
            "destinations": [{"latitude": 13.0827, "longitude": 80.2707}],
        },
    )
    assert matrix.status_code == 200
    assert matrix.json()["elements"][0]["distance_km"] == 629.4


@pytest.mark.parametrize("base", ["/api/maps", "/api/v1/maps"])
def test_role_isolation_rate_limit_and_daily_quota(client, monkeypatch, base):
    google_maps.clear_caches()
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "AIzaMOCKKEY1234567890")
    monkeypatch.setattr(
        google_maps,
        "_http_json",
        lambda *a, **k: {
            "places": [
                {
                    "id": "p-rate-1",
                    "displayName": {"text": "Rate Hub"},
                    "formattedAddress": "Hyderabad, India",
                    "location": {"latitude": 17.38, "longitude": 78.48},
                }
            ]
        },
    )

    # Supplier must be rejected from properties & location recommendations
    sign_in(client, _supplier_payload())
    assert client.get("/api/maps/properties").status_code == 403
    assert client.get("/api/maps/recommendations").status_code == 403

    # Warehouse user can access properties & register an internal logistics service
    sign_in(client, _warehouse_payload())
    svc = client.post(
        base + "/services",
        json={
            "service_name": "Kukatpally Cold Chain",
            "service_category": "Cold storage facilities",
            "city": "Hyderabad",
            "latitude": 17.4849,
            "longitude": 78.4138,
            "is_demo": True,
        },
    )
    assert svc.status_code == 201
    assert svc.json()["data_source"] == "DEMO DATA"
    for prefix in ("/api/maps/", "/api/v1/maps/"):
        for resource in ("services", "properties", "warehouses", "recommendations"):
            assert client.get(prefix + resource).status_code == 200

    # Rate limit enforcement (429)
    monkeypatch.setattr(settings, "GOOGLE_MAPS_RATE_LIMIT_PER_MINUTE", 2)
    assert client.post("/api/maps/places/search", json={"query": "hub one"}).status_code == 200
    assert client.post("/api/maps/places/search", json={"query": "hub two"}).status_code == 200
    assert client.post("/api/maps/places/search", json={"query": "hub three"}).status_code == 429

    # Daily usage quota counter persisted in MySQL & enforced cleanly
    google_maps.clear_caches()
    monkeypatch.setattr(settings, "GOOGLE_MAPS_RATE_LIMIT_PER_MINUTE", 30)
    usage_before = client.get(base + "/usage")
    assert usage_before.status_code == 200
    used_today = usage_before.json()["places_requests"]
    assert usage_before.json()["date"] == datetime.now(UTC).date().isoformat()
    assert used_today >= 2
    monkeypatch.setattr(settings, "GOOGLE_MAPS_DAILY_PLACES_LIMIT", used_today)
    capped = client.post("/api/maps/places/search", json={"query": "blocked hub"})
    assert capped.status_code == 429


def test_friendly_error_mapping():
    billing_msg = google_maps._friendly_google_error(
        403,
        b'{"error": {"status": "PERMISSION_DENIED", "message": "You must enable Billing on the Google Cloud Project"}}',
    )
    assert "billing" in billing_msg.lower()

    key_msg = google_maps._friendly_google_error(
        400,
        b'{"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}}',
    )
    assert "invalid" in key_msg.lower()


def test_agents_enrich_with_google_maps(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "AIzaMOCKKEY1234567890")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    google_maps.clear_caches()

    monkeypatch.setattr(
        google_maps,
        "find_place",
        lambda addr, **k: {
            "query": addr,
            "formatted_address": "Hyderabad, Telangana, India",
            "latitude": 17.385,
            "longitude": 78.4867,
            "place_id": "hyd-id",
            "source": "google_places",
        },
    )
    monkeypatch.setattr(
        google_maps,
        "compute_route_matrix",
        lambda origins, dests, **k: [
            {
                "origin_index": 0,
                "destination_index": 0,
                "distance_km": 42.5,
                "travel_time_min": 58.0,
                "source": "google_routes",
            }
        ],
    )
    monkeypatch.setattr(
        google_maps,
        "compute_route",
        lambda orig, dest, **k: {
            "distance_km": 42.5,
            "travel_time_min": 58.0,
            "path": [[17.385, 78.4867], [17.24, 78.43]],
            "source": "google_routes",
        },
    )
    monkeypatch.setattr(
        google_maps,
        "search_nearby_places",
        lambda *a, **k: [
            {
                "place_id": "lp-1",
                "name": "GMR Logistics Park",
                "address": "Shamshabad, Hyderabad",
                "latitude": 17.24,
                "longitude": 78.43,
                "rating": 4.5,
                "source": "google_places",
            }
        ],
    )

    acc = accessibility.analyze(
        candidates=[
            {
                "id": 1,
                "region_code": "C1",
                "region_name": "Hub A",
                "city": "Hyderabad",
                "latitude": 17.385,
                "longitude": 78.4867,
            }
        ],
        customers=[
            {
                "id": 10,
                "customer_id": "CUST-1",
                "customer_name": "Retail One",
                "customer_location": "Hyderabad",
                "latitude": 17.24,
                "longitude": 78.43,
            }
        ],
        roads=[],
        max_time_min=90,
        use_google_maps=True,
    )
    assert acc["routes"][0]["routing_source"] == "google_routes"
    assert acc["routes"][0]["distance_km"] == 42.5

    rec = location.recommend(
        "Hyderabad",
        60,
        [{"id": 1, "name": "Hub A", "city": "Chennai", "freight_km": 4, "eligible": True}],
        use_google_maps=True,
    )
    assert rec["sites"][0]["google_drive_km"] == 42.5
    assert rec["sites"][0]["routing_source"] == "google_routes"

    coord = coordinator.analyze(
        inputs={
            "candidates": [
                {
                    "id": 1,
                    "region_code": "C1",
                    "region_name": "Hub A",
                    "city": "Hyderabad",
                    "latitude": 17.385,
                    "longitude": 78.4867,
                }
            ],
            "population_rows": [],
            "orders": [],
            "products": [],
            "customers": [],
            "roads": [],
            "land_parcels": [],
        },
        weights=coordinator.DEFAULT_WEIGHTS,
        request_context={"preferred_region": "Hyderabad", "required_capacity_m2": 500},
    )
    assert coord["summary"]["maps_platform"]["enabled"] is True
    assert "routes" in coord["summary"]["maps_platform"]["services_used"]
    assert "places_new" in coord["summary"]["maps_platform"]["services_used"]
    top = coord["recommendations"][0]
    assert top["google_drive_distance_km"] == 42.5
    assert top["nearby_logistics_parks"][0]["name"] == "GMR Logistics Park"
