from secrets import token_hex

import pytest
from faker import Faker

from app.config import settings
from data_generation.providers.corporate_provider import CorporateProvider
from tests.test_auth import AUTH, credentials, sign_in

pytest_plugins = ["tests.test_auth"]

W = "/api/v1/warehouse"
C = "/api/v1/company/planning-requests"


@pytest.fixture
def fake():
    generator = Faker(settings.FAKER_LOCALE)
    generator.seed_instance(settings.FAKER_SEED)
    generator.add_provider(CorporateProvider)
    return generator


def login_admin(client, warehouse):
    return sign_in(client, warehouse).json()["user"]["id"]


def dashboard(client):
    response = client.get(W + "/dashboard")
    assert response.status_code == 200
    return response.json()


def test_stock_and_utilization(client, warehouse, fake):
    login_admin(client, warehouse)
    site = dashboard(client)["facilities"][0]
    assert site["capacity"] == 1200.5 and site["used"] == 0
    fields = {
        "name": fake.corporate_warehouse("Chennai"),
        "city": "Chennai",
        "capacity": 200,
        "used": 201,
    }
    assert client.post(W + "/facilities", json=fields).status_code == 422
    fields["used"] = 100
    assert client.post(W + "/facilities", json=fields).status_code == 204
    assert client.post(W + "/facilities", json=fields).status_code == 409
    stock = {
        "name": "Labels",
        "facility_id": site["id"],
        "quantity": 200,
        "reorder": 25,
    }
    assert client.post(W + "/inventory", json=stock).status_code == 204
    row = dashboard(client)["inventory"][0]
    path = f"{W}/inventory/{row['id']}?version=1"
    assert client.put(path, json={**stock, "quantity": -1}).status_code == 422
    assert client.put(path, json={**stock, "quantity": 18}).status_code == 204
    assert client.put(path, json=stock).status_code == 409
    data = dashboard(client)
    assert (
        data["movement"][-1]["inbound"] == 200
        and data["movement"][-1]["outbound"] == 182
    )
    assert data["inventory"][0]["quantity"] == 18
    assert not data["activity"][0]["seen"]
    assert (
        client.patch(
            W + "/notifications/read", json={"through": data["activity"][0]["id"]}
        ).status_code
        == 204
    )
    assert all(a["seen"] for a in dashboard(client)["activity"])


def test_removed_purchases_and_supplier_isolation(client, warehouse, fake):
    login_admin(client, warehouse)
    supplier = {
        "name": fake.corporate_company(),
        "city": "Pune",
        "category": "Electronics",
    }
    assert client.post(W + "/suppliers", json=supplier).status_code == 204
    data = dashboard(client)
    assert "orders" not in data
    assert "pending_supplier_orders" not in data
    sid = data["suppliers"][0]["id"]
    assert client.put(f"{W}/suppliers/{sid}?version=1", json={**supplier, "city": "Surat"}).status_code == 204
    assert client.post(W + "/planning-requests", json={
        "company": "Avenstra", "city": "Hyderabad", "service": "Warehouse establishment",
        "storage": "Ambient", "notes": "Truck access", "capacity": 500,
    }).status_code == 204
    assert client.post(W + "/supply-requests", json={}).status_code == 404
    assert client.patch(W + "/supply-requests/1", json={}).status_code == 404
    assert client.post("/api/v1/purchase-requests", json={}).status_code == 405
    assert client.get("/api/v1/purchase-requests").status_code == 403
    assert client.get("/api/v1/purchase-requests/1").status_code == 403
    client.cookies.clear()
    login_admin(
        client,
        {
            **warehouse,
            "email": token_hex(6) + "@gmail.com",
        },
    )
    other = dashboard(client)
    assert "orders" not in other and not other["suppliers"]
    assert client.get("/api/v1/purchase-requests").status_code == 403
    key = data["suppliers"][0]["id"]
    assert client.put(f"{W}/suppliers/{key}?version=1", json=supplier).status_code == 404


def test_company_review(client, warehouse, fake):
    assert client.get(W + "/dashboard").status_code == 401
    owner = login_admin(client, warehouse)
    assert client.get(C).status_code == 403
    client.cookies.clear()
    company = {
        k: v
        for k, v in warehouse.items()
        if k != "warehouse_capacity_m2"
    }
    company.update(
        account_type="company",
        email=token_hex(6) + "@gmail.com",
        organization_name=fake.corporate_company(),
        business_type="Retail",
    )
    sign_in(client, company)
    assert client.get(W + "/dashboard").status_code == 403
    fields = {
        "provider_id": owner,
        "storage": "Ambient",
        "city": "Kochi",
        "capacity": 500,
        "service": "Warehouse establishment",
        "notes": "Pallet storage",
        "product_category": "Packaging",
        "expected_units": 300,
        "transport": "Truck access",
        "instructions": "Morning unloading",
    }
    assert client.post(C, json={**fields, "status": "Approved"}).status_code == 422
    assert client.post(C, json=fields).status_code == 204
    key = client.get(C).json()["plans"][0]["id"]
    path = f"{W}/planning-requests/{key}"
    assert client.patch(path, json={"status": "Under review"}).status_code == 403
    assert client.post(AUTH + "/login", json=credentials(warehouse)).status_code == 200
    assert dashboard(client)["plans"][0]["company"] == company["organization_name"]
    assert client.patch(path, json={"status": "Approved"}).status_code == 409
    assert (
        client.patch(
            path,
            json={"status": "Under review"},
            headers={"Origin": "https://foreign.example"},
        ).status_code
        == 403
    )
    assert client.patch(path, json={"status": "Under review"}).status_code == 204
    assert client.patch(path, json={"status": "Approved"}).status_code == 204
    assert client.patch(path, json={"status": "Rejected"}).status_code == 409
    assert client.post(AUTH + "/login", json=credentials(company)).status_code == 200
    assert client.get(C).json()["plans"][0]["status"] == "Approved"
