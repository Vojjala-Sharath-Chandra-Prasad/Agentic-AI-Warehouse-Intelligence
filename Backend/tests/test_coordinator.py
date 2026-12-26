import json
from datetime import date, timedelta
from secrets import token_hex
from types import SimpleNamespace

from tests.test_auth import AUTH, credentials, sign_in
from tests.test_operations import login_admin
from tests.warehouse_fixtures import import_input

pytest_plugins = ["tests.test_auth"]

CO_RUN = "/api/v1/company/coordinator"
CO_REQ = "/api/v1/company/planning-requests"
WH_COORD = "/api/v1/warehouse/coordinator"
WH_DATA = "/api/v1/warehouse/data"


def _seed_provider_workspace(client):
    today = date(2026, 12, 17)
    # 2 Candidate locations (Chennai vs Madurai)
    for code, name, city, lat, lon, conn in (
        ("CAND-CHN", "Sriperumbudur Hub", "Chennai", 12.9675, 79.9419, 92),
        ("CAND-MDU", "Madurai Logistics Park", "Madurai", 9.9252, 78.1198, 70),
    ):
        assert (
            client.post(
                f"{WH_DATA}/geographic",
                json={
                    "region_code": code,
                    "region_name": name,
                    "region_type": "Candidate location",
                    "city": city,
                    "latitude": lat,
                    "longitude": lon,
                    "connectivity_score": conn,
                },
            ).status_code
            == 201
        )
    # Population density near Chennai and smaller in Madurai
    for area, city, pop, lat, lon in (
        ("Ambattur Zone", "Chennai", 850000, 13.05, 80.18),
        ("Madurai Central", "Madurai", 220000, 9.92, 78.12),
    ):
        assert (
            import_input(client, "population", {
                    "area_name": area,
                    "city": city,
                    "population": pop,
                    "density_per_km2": 8000,
                    "growth_rate_pct": 3.0,
                    "latitude": lat,
                    "longitude": lon,
                },
            ).status_code
            == 201
        )
    # Customers & roads
    assert (
        import_input(client, "customers", {
                "customer_id": "CUST-C1",
                "customer_name": "Chennai Retail",
                "customer_location": "Chennai",
                "segment": "Retail",
                "order_frequency": 20,
                "latitude": 13.0827,
                "longitude": 80.2707,
            },
        ).status_code
        == 201
    )
    assert (
        import_input(client, "roads", {
                "road_name": "NH-48",
                "road_type": "National Highway",
                "corridor": "Chennai - Bengaluru",
                "city": "Chennai",
                "lanes": 6,
                "freight_access_score": 94,
                "start_lat": 13.0827,
                "start_lon": 80.2707,
                "end_lat": 12.9675,
                "end_lon": 79.9419,
            },
        ).status_code
        == 201
    )
    # Land parcels: Chennai pricier commercial plot, Madurai affordable logistics park
    for code, loc, city, area, lcost, rcost, zoning in (
        ("LND-CHN", "Oragadam Hub", "Chennai", 8000, 16000, 320, "Industrial"),
        ("LND-MDU", "Kappalur Park", "Madurai", 12000, 6500, 140, "Logistics Park"),
    ):
        assert (
            client.post(
                f"{WH_DATA}/land",
                json={
                    "site_code": code,
                    "land_location": loc,
                    "city": city,
                    "available_area_m2": area,
                    "land_cost_inr_sqm": lcost,
                    "rental_cost_inr_sqm_month": rcost,
                    "zoning": zoning,
                },
            ).status_code
            == 201
        )
    # Order history favouring Chennai demand
    for i in range(10):
        assert (
            client.post(
                f"{WH_DATA}/orders",
                json={
                    "order_id": f"ORD-C-{i}",
                    "customer_id": "CUST-C1",
                    "customer_location": "Chennai",
                    "product": "Packaging",
                    "quantity": 120,
                    "order_date": (today - timedelta(days=i)).isoformat(),
                    "delivery_location": "Chennai",
                    "status": "Delivered",
                },
            ).status_code
            == 201
        )


def test_coordinator_end_to_end_reweight_gemini_and_rbac(client, warehouse, registration, monkeypatch):
    # Anonymous rejected
    assert client.get(f"{CO_RUN}/runs").status_code == 401

    # Provider setup
    provider_id = login_admin(client, warehouse)
    _seed_provider_workspace(client)
    client.cookies.clear()

    # Company registration & planning request submission with budget
    company_reg = {
        **registration,
        "business_type": "Retail",
        "username": "co-" + token_hex(4),
        "email": "co-" + token_hex(4) + "@gmail.com",
    }
    sign_in(client, company_reg)
    req_payload = {
        "provider_id": provider_id,
        "service": "AI location planning",
        "city": "Chennai",
        "capacity": 5000,
        "storage": "Ambient",
        "product_category": "Electronics",
        "expected_units": 12000,
        "preferred_budget_inr": 150000000,
        "notes": "24x7 dispatch dock",
        "transport": "Container fleet access",
    }
    assert client.post(CO_REQ, json=req_payload).status_code == 204
    ws = client.get(CO_REQ).json()
    req = ws["plans"][0]
    assert req["preferred_budget_inr"] == 150000000.0

    # Invalid weight sum -> 422
    bad_weights = {
        "population": 50,
        "demand": 50,
        "accessibility": 20,
        "cost": 0,
        "land_suitability": 0,
    }
    assert (
        client.post(
            f"{CO_RUN}/run",
            json={"request_id": req["id"], "weights": bad_weights},
        ).status_code
        == 422
    )

    # Mock Gemini response for clean structured verification
    from app.agents import llm

    monkeypatch.setattr(
        llm,
        "get_gemini_llm",
        lambda temperature=None: SimpleNamespace(
            invoke=lambda _prompt: SimpleNamespace(
                content=json.dumps(
                    {
                        "why_recommended": "Sriperumbudur Hub leads with superior population, demand, and highway scores.",
                        "advantages": [
                            "94/100 highway access on NH-48",
                            "Strong Chennai consumer density and order demand",
                        ],
                        "cost_considerations": "Higher INR CapEx than Madurai, justified by lower transit distance.",
                        "accessibility_advantages": "Shortest route distance across uploaded freight corridor.",
                        "demand_potential": "Top historical order region among uploaded destinations.",
                        "limitations": ["Confirm long-term industrial lease escalation terms."],
                    }
                )
            )
        ),
    )

    run_res = client.post(
        f"{CO_RUN}/run",
        json={"request_id": req["id"]},
    )
    assert run_res.status_code == 200
    run = run_res.json()
    assert run["status"] == "Completed"
    assert len(run["agent_statuses"]) == 5
    assert [a["name"] for a in run["agent_statuses"]] == [
        "Population Analysis Agent",
        "Demand Forecasting Agent",
        "Accessibility Analysis Agent",
        "Cost and Location Evaluation Agent",
        "Coordinator Agent",
    ]
    assert all(a["status"] == "Completed" for a in run["agent_statuses"])
    assert run["weights"] == {
        "population": 25,
        "demand": 30,
        "accessibility": 20,
        "cost": 15,
        "land_suitability": 10,
    }
    recs = run["recommendations"]
    assert len(recs) == 2
    assert recs[0]["rank"] == 1
    assert recs[0]["location_name"] == "Sriperumbudur Hub"
    assert recs[0]["explanation"]["ai_powered"] is True
    assert recs[0]["explanation"]["ai_provider"] == "gemini"
    assert "NH-48" in recs[0]["explanation"]["advantages"][0]

    # Reweight heavily toward cost & land suitability -> Madurai moves to rank 1
    assert client.get(f"{CO_RUN}/runs").status_code == 200
    assert client.get(f"{CO_RUN}/runs/{run['id']}").status_code == 200
    rew_res = client.patch(
        f"{CO_RUN}/runs/{run['id']}/reweight",
        json={
            "population": 0,
            "demand": 0,
            "accessibility": 0,
            "cost": 80,
            "land_suitability": 20,
        },
    )
    assert rew_res.status_code == 200
    reweighted = rew_res.json()
    assert reweighted["recommendations"][0]["location_name"] == "Madurai Logistics Park"
    assert reweighted["summary"]["top_location"]["location_name"] == "Madurai Logistics Park"

    # Company cannot access warehouse coordinator route
    assert client.get(f"{WH_COORD}/requests/{req['id']}").status_code == 403

    # Cross-company isolation
    other_co = dict(
        company_reg,
        email="other-" + token_hex(4) + "@gmail.com",
        username="other-" + token_hex(4),
    )
    client.cookies.clear()
    sign_in(client, other_co)
    assert client.get(f"{CO_RUN}/runs/{run['id']}").status_code == 404

    # Warehouse provider inspects request's coordinator run and can trigger run directly
    client.cookies.clear()
    assert (
        client.post(f"{AUTH}/login", json=credentials(warehouse)).status_code == 200
    )
    wh_get = client.get(f"{WH_COORD}/requests/{req['id']}")
    assert wh_get.status_code == 200
    assert wh_get.json()["run"]["id"] == run["id"]
    wh_run = client.post(f"{WH_COORD}/requests/{req['id']}/run")
    assert wh_run.status_code == 200
    assert wh_run.json()["status"] == "Completed"
