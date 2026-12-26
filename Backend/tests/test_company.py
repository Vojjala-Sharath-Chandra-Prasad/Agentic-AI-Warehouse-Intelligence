from secrets import token_hex

import pytest

from tests.test_auth import AUTH, credentials, sign_in
from tests.test_operations import C, W, dashboard, login_admin

pytest_plugins = ["tests.test_auth"]


@pytest.mark.parametrize("space_taken", [False, True])
def test_company_lifecycle(client, warehouse, space_taken):
    owner = login_admin(client, warehouse)
    site = dashboard(client)["facilities"][0]
    new = {
        "name": "Chennai Distribution Centre",
        "city": "Chennai",
        "capacity": 500,
        "used": 20,
    }
    assert client.post(W + "/facilities", json=new).status_code == 204
    second = dashboard(client)["facilities"][0]
    company = {
        k: v
        for k, v in warehouse.items()
        if k != "warehouse_capacity_m2"
    }
    company.update(
        account_type="company",
        email=token_hex(6) + "@gmail.com",
        business_type="Retail",
    )
    sign_in(client, company)

    def switch(profile):
        assert (
            client.post(AUTH + "/login", json=credentials(profile)).status_code == 200
        )

    def workspace():
        return client.get(C).json()

    fields = {
        "provider_id": owner,
        "city": "Greater Chennai",
        "service": "AI location planning",
        "capacity": 240,
        "product_category": "Electronics",
        "expected_units": 250,
        "storage": "Ambient",
        "notes": "Pallet storage",
        "transport": "Heavy trucks",
        "instructions": "Confirm pickup times",
    }
    for key in ("transport", "expected_units", "product_category"):
        assert client.post(C, json={**fields, key: None}).status_code == 422
    assert client.post(C, json=fields).status_code == 204
    req = workspace()["plans"][0]
    assert (
        req["expected_units"] == 250 and req["instructions"] == "Confirm pickup times"
    )
    path = f"{W}/planning-requests/{req['id']}"
    analysis = {
        "origin": "Chennai",
        "distance_weight": 60,
        "terms": "Daytime truck access.",
        "candidates": [
            {"facility_id": site["id"], "city": "Hyderabad", "freight_km": 5},
            {"facility_id": second["id"], "city": "Chennai", "freight_km": 2},
        ],
    }
    assert client.post(path + "/analysis", json=analysis).status_code == 403
    assert client.post(path + "/publish").status_code == 403
    assert client.post(W + "/facilities", json=new).status_code == 403
    switch(warehouse)
    assert client.post(path + "/analysis", json=analysis).status_code == 409
    for status in ["Under review", "Approved"]:
        assert client.patch(path, json={"status": status}).status_code == 204
    assert client.post(path + "/analysis", json=analysis).status_code == 204
    proposal = dashboard(client)["plans"][0]["proposal"]
    assert proposal["status"] == "Draft"
    first, other = proposal["analysis"]["sites"]
    assert first["city"] == "Chennai" and first["distance_km"] == 0
    assert first["score"] == 93.33 and first["score"] > other["score"]
    decision = f"/api/v1/company/proposals/{proposal['id']}"
    accept = {"status": "Accepted"}
    switch(company)
    assert workspace()["proposals"] == []
    assert client.patch(decision, json=accept).status_code == 404
    switch(warehouse)
    assert client.post(path + "/publish?revision=2").status_code == 409
    assert client.post(path + "/publish?revision=1").status_code == 204
    assert client.post(path + "/analysis", json=analysis).status_code == 409
    assert client.patch(decision, json=accept).status_code == 403
    if space_taken:
        assert (
            client.put(
                f"{W}/facilities/{second['id']}?version=1", json={**new, "used": 400}
            ).status_code
            == 204
        )
    switch(company)
    view = workspace()
    assert view["proposals"][0]["status"] == "For review"
    assert "_location" not in view["proposals"][0]["analysis"]
    assert view["plans"][0]["reviewed"] and view["plans"][0]["decided"]
    assert view["facilities"] == []
    if space_taken:
        assert client.patch(decision, json=accept).status_code == 409
        assert client.patch(decision, json={"status": "Declined"}).status_code == 204
        assert client.patch(decision, json=accept).status_code == 409
        assert workspace()["facilities"] == []
        switch(warehouse)
        assert dashboard(client)["facilities"][0]["used"] == 400
        return
    assert client.patch(decision, json=accept).status_code == 204
    assert client.patch(decision, json=accept).status_code == 409
    assert workspace()["facilities"][0]["capacity"] == 240
    switch(warehouse)
    assert dashboard(client)["facilities"][0]["used"] == 260
    item = {
        "facility_id": second["id"],
        "proposal_id": proposal["id"],
        "name": "Scanner",
        "quantity": 10,
        "reorder": 2,
    }
    assert (
        client.post(
            W + "/inventory", json={**item, "facility_id": site["id"]}
        ).status_code
        == 422
    )
    assert client.post(W + "/inventory", json=item).status_code == 204
    assert (
        client.post(
            W + "/inventory",
            json={**item, "name": "Private stock", "proposal_id": None},
        ).status_code
        == 204
    )
    assert (
        client.put(f"{W}/facilities/{second['id']}?version=2", json=new).status_code
        == 409
    )
    switch(company)
    assert [r["name"] for r in workspace()["inventory"]] == ["Scanner"]
    sign_in(client, {**company, "email": token_hex(6) + "@gmail.com"})
    assert client.patch(decision, json=accept).status_code == 404
    assert all(
        not workspace()[k] for k in ("plans", "proposals", "facilities", "inventory")
    )


def test_location_eligibility_and_weighting():
    from app.agents.location import recommend

    sites = [
        {"id": 1, "city": "Chennai", "freight_km": 26, "eligible": True},
        {"id": 2, "city": "Hyderabad", "freight_km": 1, "eligible": True},
    ]

    def winner(weight):
        result = recommend("Chennai", weight, sites)
        return result["sites"][result["winner"]]["id"]

    assert winner(100) == 1
    assert winner(0) == 2
    sites[0]["eligible"] = False
    assert winner(100) == 2
    sites[1]["eligible"] = False
    assert recommend("Chennai", 60, sites)["winner"] == -1


def test_warehouse_dashboard_and_company_nearby_services_rbac(client, warehouse):
    login_admin(client, warehouse)
    wh_dash = dashboard(client)
    assert "land_parcels" in wh_dash
    assert isinstance(wh_dash["land_parcels"], list)

    # Warehouse Owner cannot hit Company endpoints
    assert client.get("/api/v1/company/nearby-services").status_code == 403
    assert client.get(C).status_code == 403

    # Add a new warehouse facility and verify it appears in Company Nearby Services
    assert (
        client.post(
            W + "/facilities",
            json={
                "name": "Hyderabad Cold Hub",
                "city": "Hyderabad",
                "capacity": 650,
                "used": 100,
            },
        ).status_code
        == 204
    )

    supplier = {
        "account_type": "supplier",
        "organization_name": "Supply Co",
        "address": "HITEC City, Hyderabad",
        "full_name": "Supplier Rep",
        "email": token_hex(6) + "@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543211",
        "product_categories": ["Packaging"],
    }
    sign_in(client, supplier)
    assert client.get("/api/v1/company/nearby-services").status_code == 403
    assert client.get(W + "/dashboard").status_code == 403

    company = {
        k: v
        for k, v in warehouse.items()
        if k != "warehouse_capacity_m2"
    }
    company.update(
        account_type="company",
        email=token_hex(6) + "@gmail.com",
        business_type="Retail",
    )
    sign_in(client, company)
    assert client.get(W + "/dashboard").status_code == 403
    nearby = client.get("/api/v1/company/nearby-services")
    assert nearby.status_code == 200
    payload = nearby.json()
    assert {"facilities", "layers", "land_benchmarks", "centres"} <= set(payload)
    assert any(f["name"] == "Hyderabad Cold Hub" for f in payload["facilities"])
    assert payload["layers"].get("customers", []) == []

