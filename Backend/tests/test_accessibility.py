from tests.test_auth import sign_in
from tests.test_operations import login_admin
from tests.warehouse_fixtures import import_input

pytest_plugins = ["tests.test_auth"]

A = "/api/v1/warehouse/accessibility-analysis"
D = "/api/v1/warehouse/data"


def test_accessibility_requires_warehouse_role(client, registration):
    assert client.get(A).status_code == 401
    sign_in(client, registration)
    assert client.get(A).status_code == 403


def test_accessibility_empty_and_partial_states(client, warehouse):
    login_admin(client, warehouse)

    empty = client.get(A)
    assert empty.status_code == 200
    assert empty.json()["status"] == "Needs data"
    assert empty.json()["sites"] == []

    # Candidate without roads or customers -> Partial with null distance/highway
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
    partial = client.get(A).json()
    assert partial["status"] == "Partial"
    assert len(partial["sites"]) == 1
    assert partial["sites"][0]["nearest_highway"] is None
    assert partial["sites"][0]["avg_distance_km"] is None


def test_accessibility_road_network_scoring_and_thresholds(client, warehouse):
    login_admin(client, warehouse)

    # Candidate A right next to NH-48; Candidate B far away
    assert (
        client.post(
            f"{D}/geographic",
            json={
                "region_code": "CAND-A",
                "region_name": "Chennai West Hub",
                "region_type": "Candidate location",
                "city": "Chennai",
                "latitude": 13.08,
                "longitude": 80.26,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"{D}/geographic",
            json={
                "region_code": "CAND-B",
                "region_name": "Remote Site",
                "region_type": "Candidate location",
                "city": "Madurai",
                "latitude": 9.9252,
                "longitude": 78.1198,
            },
        ).status_code
        == 201
    )

    # Major National Highway + Secondary State Highway
    assert (
        import_input(client, "roads", {
                "road_name": "NH-48",
                "road_type": "National Highway",
                "corridor": "Chennai - Vellore",
                "city": "Chennai",
                "lanes": 6,
                "freight_access_score": 94,
                "start_lat": 13.0827,
                "start_lon": 80.2707,
                "end_lat": 12.9165,
                "end_lon": 79.1325,
            },
        ).status_code
        == 201
    )
    assert (
        import_input(client, "roads", {
                "road_name": "SH-58",
                "road_type": "State Highway",
                "corridor": "Kanchipuram Feeder",
                "city": "Kanchipuram",
                "lanes": 2,
                "freight_access_score": 68,
                "start_lat": 12.9165,
                "start_lon": 79.1325,
                "end_lat": 12.8342,
                "end_lon": 79.7036,
            },
        ).status_code
        == 201
    )

    # Customer in Vellore (on NH-48) and Kanchipuram (on SH-58)
    for cid, cname, loc, lat, lon in (
        ("CUST-V1", "Vellore Depot", "Vellore", 12.9165, 79.1325),
        ("CUST-K1", "Kanchipuram Store", "Kanchipuram", 12.8342, 79.7036),
    ):
        assert (
            import_input(client, "customers", {
                    "customer_id": cid,
                    "customer_name": cname,
                    "customer_location": loc,
                    "segment": "Retail",
                    "order_frequency": 10,
                    "latitude": lat,
                    "longitude": lon,
                },
            ).status_code
            == 201
        )

    res_180 = client.get(A, params={"max_time_min": "180"})
    assert res_180.status_code == 200
    body = res_180.json()
    assert body["status"] == "Ready"
    assert [r["classification"] for r in body["layers"]["roads"]] == [
        "major",
        "secondary",
    ]

    sites = body["sites"]
    assert sites[0]["candidate_name"] == "Chennai West Hub"
    assert sites[0]["nearest_highway"]["road_name"] == "NH-48"
    assert sites[0]["accessibility_score"] > sites[1]["accessibility_score"]
    assert sites[0]["coverage_pct"] == 100.0
    assert len(body["routes"]) == 4

    # Tighter 60-minute threshold reduces customer coverage %
    res_60 = client.get(A, params={"max_time_min": "60"}).json()
    assert res_60["sites"][0]["coverage_pct"] < 100.0

    # Owner isolation check
    other_warehouse = dict(
        warehouse,
        email="other-" + warehouse["email"],
    )
    login_admin(client, other_warehouse)
    isolated = client.get(A).json()
    assert isolated["status"] == "Needs data"
    assert isolated["sites"] == []
