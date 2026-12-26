from datetime import UTC, date, datetime, timedelta
from secrets import token_hex

import pytest

from app.database.repositories.operations import IST
from app.forecasting.demand import forecast, window_start
from tests.test_auth import sign_in
from tests.test_operations import login_admin

pytest_plugins = ["tests.test_auth"]
PATH = "/api/v1/warehouse/demand-forecast"
TODAY = date(2026, 12, 17)


def order(index, units=10, region="Chennai", product="Cartons", end=TODAY):
    return {
        "order_id": f"ORD-{index:06}",
        "customer_id": "CUS-0001",
        "customer_location": "Chennai",
        "delivery_location": region,
        "product": product,
        "quantity": units,
        "status": "Delivered",
        "order_date": (end - timedelta(days=index)).isoformat(),
    }


def test_empty_sparse_stale_cancelled_and_future():
    for records in ([], [order(0)], [order(3), order(0)], [order(35), order(30)]):
        result = forecast(records, [], "90d", 7, TODAY)
        assert result["status"] == "Insufficient history"
        assert result["predicted"] is None and result["future"] == []
        assert all(r["score"] is None for r in result["regions"])
    excluded = [order(-1), {**order(0), "status": "Cancelled"}]
    result = forecast(excluded, [], "7d", 7, TODAY)
    assert result["orders"] == 0 and not result["history"]


def test_forecast_series_rollups_categories_trends_and_backtest():
    records = [order(i) for i in range(42)]
    records.append(order(0, 30, "Pune", "Tape"))
    catalog = [{"sku": "SKU-001", "product_name": "cartons", "category": "Packaging"}]
    result = forecast(records, catalog, "30d", 7, TODAY)
    assert result["status"] == "Ready" and result["orders"] == 31
    assert result["quantity"] == 330 and result["predicted"] == 76
    assert result["previous_quantity"] == 100
    assert result["frequent"]["name"] == "cartons"
    assert result["highest"]["name"] == "Chennai"
    assert (
        result["history"][-1]["actual"] == 40
        and result["history"][-1]["predicted"] == 10
    )
    assert result["future"][-1]["predicted"] == 16
    assert result["interval"] and all(
        r["lower"] <= r["predicted"] <= r["upper"] for r in result["future"]
    )
    assert [r["score"] for r in result["regions"]] == [100, 8.57]
    assert [r["category"] for r in result["regions"]] == ["High", "Low"]
    assert result["rows"][0]["category"] == "Packaging"
    assert (
        result["rows"][1]["category"] is None and result["rows"][1]["trend"] == "Rising"
    )
    for key in ["products", "regions", "rows", "future"]:
        assert sum(x["predicted"] for x in result[key]) == pytest.approx(
            result["predicted"]
        )


def test_product_aliases_and_empirical_band():
    catalog = [{"sku": "PKG1", "product_name": "Cartons", "category": "Packaging"}]
    orders = [
        order(i, i + 1, product="PKG1" if i % 2 else "Cartons") for i in range(42)
    ]
    result = forecast(orders, catalog, "30d", 30, TODAY)
    assert len(result["products"]) == 1
    assert result["rows"][0]["category"] == "Packaging"
    assert result["future"][0]["upper"] > result["future"][0]["lower"] >= 0


def test_calendar_windows_and_zero_fill():
    assert window_start(date(2024, 8, 31), "6m") == date(2024, 3, 1)
    assert window_start(date(2024, 2, 29), "1y") == date(2023, 3, 1)
    report = forecast([order(6), order(0)], [], "7d", 7, TODAY)
    assert report["predicted"] == 20 and report["interval"] is None
    assert [row["actual"] for row in report["history"]] == [10, 0, 0, 0, 0, 0, 10]
    assert all(row["predicted"] is None for row in report["history"])


@pytest.mark.parametrize("role", ["company", "supplier"])
def test_restricted_to_warehouse(client, registration, role):
    assert client.get(PATH).status_code == 401
    if role == "supplier":
        registration.pop("business_type")
        registration.update(account_type=role, product_categories=["Packaging"])
    sign_in(client, registration)
    assert client.get(PATH).status_code == 403


def test_api_periods_validation_and_ownership(client, warehouse):
    login_admin(client, warehouse)
    today = (datetime.now(UTC) + IST).date()
    for i in range(8):
        response = client.post(
            "/api/v1/warehouse/data/orders", json=order(i, end=today)
        )
        assert response.status_code == 201
    for period in ("7d", "30d", "90d", "6m", "1y"):
        for horizon in (7, 30, 90):
            response = client.get(PATH, params={"period": period, "horizon": horizon})
            assert response.status_code == 200
            data = response.json()
            assert data["orders"] == (7 if period == "7d" else 8)
            assert data["predicted"] == horizon * 10 and len(data["future"]) == horizon
            assert "customer_id" not in response.text
    for params in ({"period": "all"}, {"horizon": -1}):
        assert client.get(PATH, params=params).status_code == 422
    client.cookies.clear()
    login_admin(
        client,
        {
            **warehouse,
            "email": token_hex(6) + "@gmail.com",
        },
    )
    assert client.get(PATH).json()["orders"] == 0
