"""Offline regression cases using the shipped examples and controlled agent inputs."""

from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from app.agents import coordinator, llm
from app.api.v1 import health
from app.services import google_maps
from app.services.data import MAX_UPLOAD_BYTES
from tests.test_operations import login_admin

pytest_plugins = ["tests.test_auth"]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
DATA = "/api/v1/warehouse/data"


@pytest.mark.parametrize(("dataset", "filename", "count"), [
    ("land", "land_properties_demo.csv", 5),
    ("warehouses", "warehouses_demo.csv", 5),
    ("customers", "customers_demand_demo.csv", 5),
    ("products", "product-import-example.xlsx", 7),
])
def test_shipped_uploads(client, warehouse, dataset, filename, count):
    login_admin(client, warehouse)
    path = FIXTURES / filename
    url = f"{DATA}/{dataset}"
    response = client.post(url + "/preview", files={"file": (path.name, path.read_bytes())})
    assert response.status_code == 200
    preview = response.json()
    assert preview["valid_count"] == count
    assert preview["error_count"] == 0
    rows = [row["data"] for row in preview["rows"]]
    if dataset == "customers":
        assert all(row["is_demo"] for row in rows)
    payload = {"rows": rows, "filename": path.name, "size": path.stat().st_size}
    imported = client.post(url + "/import", json=payload)
    assert imported.status_code == 201
    assert client.post(url + "/import", json=payload).status_code == 409


@pytest.mark.parametrize(("name", "content"), [
    ("data.bin", b"binary"),
    ("empty.csv", b""),
    ("corrupt.xlsx", b"broken workbook"),
    ("large.csv", b"A" * (MAX_UPLOAD_BYTES + 1)),
], ids=["unsupported", "empty", "corrupt", "oversize"])
def test_invalid_file(client, warehouse, name, content):
    login_admin(client, warehouse)
    res = client.post(DATA + "/customers/preview", files={"file": (name, content)})
    assert res.status_code == 422 and res.json()["detail"]


@pytest.mark.parametrize("row", [
    {"latitude": 91}, {"longitude": -181}, {"order_frequency": -1},
    {"order_frequency": "invalid"}, {"customer_name": None}, {"wrong_header": 1},
])
def test_bad_customer_rejected(client, warehouse, row):
    login_admin(client, warehouse)
    values = {"customer_id": "IN-01", "customer_location": "Warangal",
              "customer_name": "Avenstra & Co.", **row}
    res = client.post(DATA + "/customers/import", json={
        "filename": "input.csv", "size": 100, "rows": [values],
    })
    assert res.status_code == 422


def test_rank_changes_and_malformed_ai_falls_back(monkeypatch):
    candidates = [
        {"id": 1, "city": "Hyderabad"}, {"id": 2, "city": "Warangal"},
        {"id": 3, "city": "Khammam"},
    ]
    demand = {"hyderabad": 100, "warangal": 60, "khammam": 10}
    costs = {1: {"cost_score": 10}, 2: {"cost_score": 95}, 3: {"cost_score": 10}}
    monkeypatch.setattr(coordinator, "generate_agent_insight", lambda *_:
                        '{"why_recommended":"Invalid provider shape","advantages":null}')
    for weight, winner, expected in [(80, 1, 82), (20, 2, 88)]:
        weights = {"population": 0, "demand": weight, "accessibility": 0,
                   "cost": 100 - weight, "land_suitability": 0}
        rows = coordinator.score_recommendations(candidates, weights, {}, {}, demand, {}, costs)
        assert rows[0]["candidate_id"] == winner
        assert rows[0]["overall_score"] == expected
        assert rows[0]["explanation"]["ai_powered"] is False


@pytest.mark.parametrize("failure", [TimeoutError, ValueError, RuntimeError])
def test_provider_setup_failure(monkeypatch, failure):
    def unavailable(**kwargs):
        raise failure("Provider unavailable")

    monkeypatch.setattr(llm, "get_gemini_llm", unavailable)
    assert llm.generate_agent_insight("Synthetic totals") is None


def test_no_category_leakage(monkeypatch):
    cached = [{"name": "Test depot"}]
    monkeypatch.setattr(google_maps, "places_enabled", lambda: True)
    monkeypatch.setattr(google_maps, "search_places_text", lambda *a, **kw: cached)
    result = google_maps.search_nearby_places("depot", category="Industrial facilities")
    assert result[0]["category"] == "Industrial facilities"
    assert "category" not in cached[0]


def test_health_during_database_outage(client, monkeypatch):
    def unavailable():
        raise OperationalError(None, None, TimeoutError("private connection details"))

    monkeypatch.setattr(health.engine, "connect", unavailable)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["database_status"] == "disconnected"
    assert "private connection details" not in response.text
