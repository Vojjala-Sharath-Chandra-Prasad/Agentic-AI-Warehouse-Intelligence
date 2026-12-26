from tests.test_auth import sign_in
from tests.test_operations import login_admin

pytest_plugins = ["tests.test_auth"]

C = "/api/v1/warehouse/cost-evaluation"
D = "/api/v1/warehouse/data"


def test_cost_evaluation_requires_warehouse_role(client, registration):
    assert client.get(C).status_code == 401
    sign_in(client, registration)
    assert client.get(C).status_code == 403


def test_cost_evaluation_empty_and_partial_states(client, warehouse):
    login_admin(client, warehouse)

    empty = client.get(C)
    assert empty.status_code == 200
    body = empty.json()
    assert body["status"] == "Needs data"
    assert body["currency"] == "INR"
    assert body["sites"] == []

    # Candidate without land record -> Partial with null cost metrics
    assert (
        client.post(
            f"{D}/geographic",
            json={
                "region_code": "CAND-1",
                "region_name": "Sriperumbudur Hub",
                "region_type": "Candidate location",
                "city": "Chennai",
                "latitude": 12.9675,
                "longitude": 79.9419,
            },
        ).status_code
        == 201
    )
    partial = client.get(C).json()
    assert partial["status"] == "Partial"
    assert len(partial["sites"]) == 1
    assert partial["sites"][0]["land_availability"] == "Unavailable"
    assert partial["sites"][0]["establishment_cost_inr"] is None
    assert partial["sites"][0]["evaluation_status"] == "Needs land data"


def test_cost_evaluation_multi_candidate_ranking_and_thresholds(client, warehouse):
    login_admin(client, warehouse)

    for code, name, city, lat, lon, conn in (
        ("CAND-EXP", "Mumbai BKC Hub", "Mumbai", 19.065, 72.868, 92),
        ("CAND-VAL", "Coimbatore Logistics Park", "Coimbatore", 11.0168, 76.9558, 86),
    ):
        assert (
            client.post(
                f"{D}/geographic",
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

    assert (
        client.post(
            f"{D}/land",
            json={
                "site_code": "LND-MUM",
                "land_location": "BKC Commercial Plot",
                "city": "Mumbai",
                "available_area_m2": 6000,
                "land_cost_inr_sqm": 32000,
                "rental_cost_inr_sqm_month": 650,
                "zoning": "Commercial",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"{D}/land",
            json={
                "site_code": "LND-CBE",
                "land_location": "Avinashi Park",
                "city": "Coimbatore",
                "available_area_m2": 12000,
                "land_cost_inr_sqm": 7500,
                "rental_cost_inr_sqm_month": 160,
                "zoning": "Logistics Park",
            },
        ).status_code
        == 201
    )

    res = client.get(C, params={"target_area_m2": "5000"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "Ready"
    assert body["currency"] == "INR"
    assert body["target_area_m2"] == 5000
    assert body["summary"]["evaluated_count"] == 2
    assert body["summary"]["avg_land_cost_inr_sqm"] == 19750.0
    assert body["summary"]["avg_rental_cost_inr_sqm_month"] == 405.0
    assert (
        body["summary"]["lowest_cost_location"]["candidate_name"]
        == "Coimbatore Logistics Park"
    )
    assert (
        body["summary"]["highest_suitability_location"]["candidate_name"]
        == "Coimbatore Logistics Park"
    )

    sites = body["sites"]
    assert sites[0]["candidate_name"] == "Coimbatore Logistics Park"
    assert sites[0]["land_availability"] == "Available"
    assert sites[0]["cost_score"] > sites[1]["cost_score"]
    assert sites[0]["suitability_score"] > sites[1]["suitability_score"]
    assert sites[0]["establishment_cost_inr"] < sites[1]["establishment_cost_inr"]
    assert sites[0]["operating_cost_inr"] < sites[1]["operating_cost_inr"]

    # Increasing target area above 6000 m² marks Mumbai parcel as Limited area / Constrained
    large = client.get(C, params={"target_area_m2": "10000"}).json()
    mumbai = next(s for s in large["sites"] if s["city"] == "Mumbai")
    assert mumbai["land_availability"] == "Limited area"
    assert mumbai["evaluation_status"] == "Constrained"

    # Owner isolation check
    other = dict(
        warehouse,
        email="other-" + warehouse["email"],
    )
    login_admin(client, other)
    isolated = client.get(C).json()
    assert isolated["status"] == "Needs data"
    assert isolated["sites"] == []
