from secrets import token_hex

import pytest

from tests.test_auth import sign_in
from tests.test_operations import login_admin
from tests.warehouse_fixtures import import_input

pytest_plugins = ["tests.test_auth"]
PATH = "/api/v1/warehouse/population-analysis"
DATA = "/api/v1/warehouse/data/"


def add(client, dataset, payload):
    response = import_input(client, dataset, payload)
    assert response.status_code == 201
    return response.json()


def region(name, count, lon):
    return {
        "area_name": name,
        "city": "Chennai",
        "population": count,
        "density_per_km2": 5000,
        "latitude": 13.08,
        "longitude": lon,
    }


def candidate(name, lon):
    return {
        "region_code": name,
        "region_name": name,
        "region_type": "Candidate location",
        "city": "Chennai",
        "latitude": 13.08,
        "longitude": lon,
    }


def get(client):
    response = client.get(PATH)
    assert response.status_code == 200
    return response.json()["population_analysis"]


def run(client, radius=10, revision=None, status=201):
    response = client.post(
        PATH,
        json={
            "radius_km": radius,
            "source_revision": revision or get(client)["source_revision"],
        },
    )
    assert response.status_code == status
    return response.json().get("population_analysis")


@pytest.mark.parametrize("role", ["company", "supplier"])
def test_role_checks(client, registration, role):
    if role == "supplier":
        registration.pop("business_type")
        registration.update(account_type=role, product_categories=["Electronics"])
    for status in (401, 403):
        if status == 403:
            sign_in(client, registration)
        assert client.get(PATH).status_code == status
        assert (
            client.post(PATH, json={"source_revision": "0" * 64}).status_code == status
        )


def test_missing_inputs_validation_and_conflict(client, warehouse):
    login_admin(client, warehouse)
    assert get(client)["status"] == "Needs data"
    run(client, status=422)
    add(client, "population", region("Central", 0, 80.27))
    previous = get(client)["source_revision"]
    add(client, "geographic", candidate("SITE-001", 80.27))
    run(client, revision=previous, status=409)
    run(client, status=422)
    add(client, "population", region("West", 100, 80.06))
    for radius in (0, -2, 201, True, 3.5):
        run(client, radius, status=422)
    assert get(client)["history"] == []
    measured = run(client)
    assert measured["sites"][0]["population_score"] == 0
    assert measured["sites"][0]["covered_population"] == 0


def test_h3_coverage_history_invalidation_and_owner_isolation(client, warehouse):
    login_admin(client, warehouse)
    add(client, "population", region("Central", 300, 80.27))
    add(client, "population", region("Central East", 200, 80.27))
    add(client, "population", region("West", 1500, 80.06))
    add(client, "geographic", candidate("SITE-001", 80.27))
    add(client, "geographic", candidate("SITE-002", 80.06))
    add(client, "geographic", candidate("SITE-003", 79.5))
    result = run(client)
    assert result["current"] and result["processing_status"] == "Partial coverage"
    assert [row["population_score"] for row in result["sites"]] == [75, 25, None]
    west, east, distant = result["sites"]
    assert isinstance(west["h3_cell"], str)
    assert east["covered_cells"] == 1 and len(east["region_ids"]) == 2
    assert east["covered_population"] == 500
    assert distant["covered_population"] is None
    assert get(client) == result
    second = run(client, 100)
    assert [s["population_score"] for s in second["sites"]] == [100, 100, 100]
    assert second["analyzed_regions"] == 3 and len(second["results"]) == 9
    assert [h["radius_km"] for h in get(client)["history"]] == [100, 10]
    # Even a new input invalidates a previous denominator.
    add(client, "population", region("South", 200, 80.24))
    stale = get(client)
    assert stale["processing_status"] == "Inputs changed"
    assert not stale["results"] and not stale["sites"] and len(stale["history"]) == 2
    client.cookies.clear()
    login_admin(
        client,
        {
            **warehouse,
            "email": token_hex(6) + "@gmail.com",
        },
    )
    assert not get(client)["history"]
    assert client.get(PATH).json()["layers"] == {"geographic": [], "population": []}


def test_failed_run_is_audited_and_retryable(client, warehouse, monkeypatch):
    from app.agents import population

    login_admin(client, warehouse)
    add(client, "population", region("Central", 300, 80.27))
    add(client, "geographic", candidate("SITE-001", 79.5))

    def fail(*args):
        raise RuntimeError("internal diagnostic")

    with monkeypatch.context() as context:
        context.setattr(population, "analyze", fail)
        failed = run(client)
        assert failed["processing_status"] == "Failed"
        assert failed["errors"] and "internal diagnostic" not in str(failed)
        assert not failed["results"]
    recovered = run(client)
    assert recovered["processing_status"] == "No coverage"
    assert recovered["history"][1]["status"] == "Failed"
    assert recovered["sites"][0]["population_score"] is None
