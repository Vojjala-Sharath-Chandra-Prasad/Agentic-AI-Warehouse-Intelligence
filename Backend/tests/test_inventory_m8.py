from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1 import auth as auth_api
from app.core.security import AttemptLimiter
from app.database.models.inventory import InventoryAuditLog, Product
from app.database.models.operations import (
    CompanyRequest,
    Facility,
    Inventory,
    WarehouseProposal,
)
from app.database.models.user import User
from tests.test_auth import AUTH, credentials, sign_in
from tests.warehouse_fixtures import existing_assignment

pytest_plugins = ["tests.test_auth"]


def _make_supplier_payload(suffix: str | None = None):
    tag = suffix or token_hex(4)
    return {
        "account_type": "supplier",
        "organization_name": f"Bharati Supply {tag}",
        "product_categories": ["Packaging", "Handling"],
        "address": "Jeedimetla Industrial Area, Hyderabad",
        "full_name": "Rohan Kulkarni",
        "email": f"sup-{tag}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543210",
    }


def _make_warehouse_payload(suffix: str | None = None):
    tag = suffix or token_hex(4)
    return {
        "account_type": "warehouse",
        "organization_name": f"Deccan Hub {tag}",
        "warehouse_capacity_m2": "3500.00",
        "address": "Shamshabad Logistics Park, Hyderabad",
        "full_name": "Ananya Verma",
        "email": f"wh-{tag}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919811112222",
    }


def _make_company_payload(suffix: str | None = None):
    tag = suffix or token_hex(4)
    return {
        "account_type": "company",
        "organization_name": f"Vanguard FMCG {tag}",
        "business_type": "FMCG",
        "address": "Banjara Hills, Hyderabad",
        "username": f"vanguard_{tag}",
        "full_name": "Siddharth Nair",
        "email": f"co-{tag}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919822223333",
    }


def _login(client, payload):
    auth_api.attempts = AttemptLimiter()
    res = client.post(f"{AUTH}/login", json=credentials(payload))
    assert res.status_code == 200
    return res.json()["user"]


def test_product_crud_and_soft_delete(client, warehouse):
    sign_in(client, warehouse)

    # Create unused product -> hard delete
    p1 = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-DEL-01",
            "name": "Temp Bubble Wrap",
            "category": "Packaging",
            "unit_price_inr": "120.50",
        },
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]
    assert client.get(f"/api/v1/products/{p1_id}").json()["sku"] == "SKU-DEL-01"
    assert client.get("/api/v1/products").status_code == 200
    for stock in ("low-stock", "out-of-stock"):
        assert client.get(f"/api/v1/inventory/{stock}").status_code == 200

    # Update product
    upd = client.patch(
        f"/api/v1/products/{p1_id}",
        json={"name": "Thick Bubble Wrap", "unit_price_inr": "145.00"},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Thick Bubble Wrap"

    # Hard delete since no transactions exist
    deleted = client.delete(f"/api/v1/products/{p1_id}")
    assert deleted.status_code == 200
    assert deleted.json()["mode"] == "deleted"
    assert client.get(f"/api/v1/products/{p1_id}").status_code == 404

    # Create product with transaction history -> soft delete
    p2 = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-KEEP-01",
            "name": "Corrugated Boxes",
            "category": "Packaging",
            "unit_price_inr": "45.00",
        },
    )
    assert p2.status_code == 201
    p2_id = p2.json()["id"]

    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]
    si = client.post(
        "/api/v1/inventory/stock-in",
        json={
            "warehouse_id": fac_id,
            "product_id": p2_id,
            "quantity": 50,
            "reorder_level": 10,
        },
    )
    assert si.status_code == 200

    soft_del = client.delete(f"/api/v1/products/{p2_id}")
    assert soft_del.status_code == 200
    assert soft_del.json()["mode"] == "soft_deleted"
    assert client.get(f"/api/v1/products/{p2_id}").status_code == 404
    with Session(client.connection) as s:
        row = s.get(Product, p2_id)
        assert row is not None and row.status == "Inactive" and row.deleted_at is not None


def test_stock_transactions_reserved_guard_and_idempotency(client, warehouse):
    sign_in(client, warehouse)
    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]
    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-STK-100",
            "name": "RFID Smart Tags",
            "category": "Electronics",
            "unit_price_inr": "190.00",
        },
    ).json()

    # Stock-in 100 units with 20 reserved and reorder 30
    r1 = client.post(
        "/api/v1/inventory/stock-in",
        json={
            "warehouse_id": fac_id,
            "product_id": prod["id"],
            "quantity": 100,
            "reserved_quantity": 20,
            "reorder_level": 30,
            "reorder_quantity": 60,
            "idempotency_key": "idem-in-1",
            "reason": "Opening stock",
        },
    )
    assert r1.status_code == 200
    inv = r1.json()["inventory"]
    assert inv["quantity_on_hand"] == 100
    assert inv["reserved_quantity"] == 20
    assert inv["available_quantity"] == 80
    assert inv["status"] == "Healthy"

    # Duplicate idempotency key does NOT double-credit stock
    dup = client.post(
        "/api/v1/inventory/stock-in",
        json={
            "warehouse_id": fac_id,
            "product_id": prod["id"],
            "quantity": 100,
            "idempotency_key": "idem-in-1",
        },
    )
    assert dup.status_code == 200
    assert dup.json()["duplicate"] is True
    assert dup.json()["inventory"]["quantity_on_hand"] == 100

    # Stock-in +50 -> 150
    r2 = client.post(
        "/api/v1/inventory/stock-in",
        json={"inventory_id": inv["id"], "quantity": 50, "reason": "Add batch"},
    )
    assert r2.status_code == 200
    assert r2.json()["inventory"]["quantity_on_hand"] == 150
    assert r2.json()["inventory"]["available_quantity"] == 130

    # Stock-out > available (130) must be rejected (409) even though on-hand is 150
    too_much = client.post(
        "/api/v1/inventory/stock-out",
        json={"inventory_id": inv["id"], "quantity": 135, "reason": "Dispatch"},
    )
    assert too_much.status_code == 409

    # Negative/zero quantity rejected
    assert (
        client.post(
            "/api/v1/inventory/stock-out",
            json={"inventory_id": inv["id"], "quantity": 0},
        ).status_code
        == 422
    )

    # Stock-out 105 -> on_hand=45, available=25 <= reorder(30) -> Low stock + Open alert
    r3 = client.post(
        "/api/v1/inventory/stock-out",
        json={"inventory_id": inv["id"], "quantity": 105, "reason": "Customer order"},
    )
    assert r3.status_code == 200
    assert r3.json()["inventory"]["quantity_on_hand"] == 45
    assert r3.json()["inventory"]["available_quantity"] == 25
    assert r3.json()["inventory"]["status"] == "Low stock"

    alerts = client.get("/api/v1/inventory/alerts").json()["items"]
    assert any(a["inventory_id"] == inv["id"] and a["alert_type"] == "LOW_STOCK" for a in alerts)

    # Adjustment requires valid reason (>= 3 chars)
    assert (
        client.post(
            "/api/v1/inventory/adjustments",
            json={"inventory_id": inv["id"], "new_quantity": 60, "reason": "ab"},
        ).status_code
        == 422
    )
    adj = client.post(
        "/api/v1/inventory/adjustments",
        json={
            "inventory_id": inv["id"],
            "new_quantity": 60,
            "reason": "Cycle count reconciliation",
        },
    )
    assert adj.status_code == 200
    assert adj.json()["inventory"]["quantity_on_hand"] == 60
    assert adj.json()["inventory"]["status"] == "Healthy"

    # Audit & transaction trail persisted
    txs = client.get("/api/v1/inventory/transactions").json()["items"]
    assert len(txs) >= 4
    assert txs[0]["transaction_type"] == "ADJUSTMENT"


def test_supplier_replenishment_partial_and_full_delivery_workflow(client):
    wh_user = _make_warehouse_payload()
    sup_user = _make_supplier_payload()
    other_sup = _make_supplier_payload("other")

    assert client.post(f"{AUTH}/register", json=wh_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=sup_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=other_sup).status_code == 201

    # 1. Supplier builds catalog
    _login(client, sup_user)
    cat = client.post(
        "/api/v1/supplier/catalog",
        json={
            "sku": "SKU-SUP-400",
            "product_name": "Heavy Duty Steel Racks",
            "category": "Storage",
            "unit_price_inr": "4250.00",
            "available_quantity": 100,
            "lead_time_days": 4,
        },
    )
    assert cat.status_code == 201
    cat_item = cat.json()
    for page in ("dashboard", "transactions", "catalog"):
        assert client.get(f"/api/v1/supplier/{page}").status_code == 200
    edited = client.patch(
        f"/api/v1/supplier/catalog/{cat_item['id']}", json={"available_quantity": 105}
    )
    assert edited.json()["available_quantity"] == 105

    # 2. Existing low-stock inventory and a pending supplier assignment
    _login(client, wh_user)
    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]
    prod = client.post(
        "/api/v1/products",
        json={
            "sku": "SKU-SUP-400",
            "name": "Heavy Duty Steel Racks",
            "category": "Storage",
            "unit_price_inr": "4250.00",
        },
    ).json()
    inv = client.post(
        "/api/v1/inventory/stock-in",
        json={
            "warehouse_id": fac_id,
            "product_id": prod["id"],
            "quantity": 5,
            "reorder_level": 20,
            "reorder_quantity": 40,
        },
    ).json()["inventory"]

    suppliers = client.get("/api/v1/suppliers").json()["items"]
    sup_prof = next(s for s in suppliers if s["name"] == sup_user["organization_name"])
    assert client.get(f"/api/v1/suppliers/{sup_prof['id']}/products").status_code == 200

    with Session(client.connection) as db:
        pr_id, pr_item_id = existing_assignment(db, inv["id"], sup_prof["id"], 40, cat_item["id"])
        db.commit()

    # Stock In only lists shipments actually dispatched by the supplier.
    stock_in = "/api/v1/inventory/summary?include_deliveries=true"
    assert not client.get(stock_in).json()["inbound_deliveries"]

    # Warehouse cannot confirm receipt before supplier dispatches
    assert client.post(f"/api/v1/purchase-requests/{pr_id}/receive", json={}).status_code == 409

    # 3. Cross-supplier isolation: another supplier cannot see or accept
    _login(client, other_sup)
    assert client.get(f"/api/v1/purchase-requests/{pr_id}").status_code in (403, 404)
    assert client.post(f"/api/v1/purchase-requests/{pr_id}/accept").status_code in (403, 404)

    # 4. Target supplier accepts & dispatches PARTIAL batch (15 of 40)
    _login(client, sup_user)
    assert client.get("/api/v1/purchase-requests").json()["items"]
    assert client.get(f"/api/v1/purchase-requests/{pr_id}").json()["id"] == pr_id
    acc = client.post(f"/api/v1/purchase-requests/{pr_id}/accept")
    assert acc.status_code == 200
    assert acc.json()["status"] == "Accepted"
    line = {"purchase_request_item_id": pr_item_id, "quantity": 15}
    assert client.post(
        f"/api/v1/purchase-requests/{pr_id}/dispatch", json={"items": [line, line]}
    ).status_code == 422

    disp1 = client.post(
        f"/api/v1/purchase-requests/{pr_id}/dispatch",
        json={
            "dispatch_reference": "LR-PART-1",
            "items": [{"purchase_request_item_id": pr_item_id, "quantity": 15}],
        },
    )
    assert disp1.status_code == 200
    assert disp1.json()["status"] == "Dispatched"

    # Stock MUST NOT have changed before warehouse confirms receipt
    _login(client, wh_user)
    assert client.get(f"/api/v1/inventory/{inv['id']}").json()["quantity_on_hand"] == 5

    assert "inbound_deliveries" not in client.get("/api/v1/inventory/summary").json()
    deliveries = client.get(stock_in).json()["inbound_deliveries"]
    assert len(deliveries) == 1
    assert deliveries[0]["request_id"] == pr_id
    assert deliveries[0]["reference"] == "LR-PART-1"
    assert deliveries[0]["items"] == ["Heavy Duty Steel Racks × 15"]

    # 5. Warehouse receives first partial batch (15 units) -> stock becomes 20
    assert client.post(
        f"/api/v1/purchase-requests/{pr_id}/receive",
        json={"items": [{**line, "quantity": 16}]},
    ).status_code == 409
    rec1 = client.post(
        f"/api/v1/purchase-requests/{pr_id}/receive",
        json={"idempotency_key": "rec-batch-1", "notes": "Received first 15"},
    )
    assert rec1.status_code == 200
    assert rec1.json()["status"] == "Partially Received"
    assert client.get(f"/api/v1/inventory/{inv['id']}").json()["quantity_on_hand"] == 20

    assert not client.get(stock_in).json()["inbound_deliveries"]

    # Duplicate receipt confirmation blocked
    assert (
        client.post(
            f"/api/v1/purchase-requests/{pr_id}/receive",
            json={"delivery_id": rec1.json()["deliveries"][0]["id"]},
        ).status_code
        == 409
    )

    # 6. Supplier dispatches remaining 25 units -> Warehouse receives -> Received (stock = 45)
    _login(client, sup_user)
    disp2 = client.post(
        f"/api/v1/purchase-requests/{pr_id}/dispatch",
        json={"dispatch_reference": "LR-PART-2"},
    )
    assert disp2.status_code == 200

    _login(client, wh_user)
    rec2 = client.post(
        f"/api/v1/purchase-requests/{pr_id}/receive",
        json={"notes": "Remaining 25 intact"},
    )
    assert rec2.status_code == 200
    assert rec2.json()["status"] == "Received"
    assert client.get(f"/api/v1/inventory/{inv['id']}").json()["quantity_on_hand"] == 45

    with Session(client.connection) as s:
        logs = s.scalars(select(InventoryAuditLog)).all()
        assert len(logs) >= 4


def test_supplier_reject_flow_and_rbac(client):
    wh_user = _make_warehouse_payload("r")
    sup_user = _make_supplier_payload("r")
    co_user = _make_company_payload("r")

    assert client.post(f"{AUTH}/register", json=wh_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=sup_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=co_user).status_code == 201

    _login(client, wh_user)
    seed_res = client.post("/api/v1/inventory/seed-sample")
    assert seed_res.status_code == 200
    assert seed_res.json()["synthetic"] is True
    assert seed_res.json()["created_products"] >= 1

    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]
    sup_prof = next(
        s
        for s in client.get("/api/v1/suppliers").json()["items"]
        if s["name"] == sup_user["organization_name"]
    )
    first_item = client.get("/api/v1/inventory").json()["items"][0]
    with Session(client.connection) as db:
        pr_id, _ = existing_assignment(db, first_item["id"], sup_prof["id"], 25)
        db.commit()

    # Unassigned Company sees 0 rows and cannot mutate
    _login(client, co_user)
    assert client.get("/api/v1/inventory").json()["total"] == 0
    assert (
        client.post(
            "/api/v1/inventory/stock-in",
            json={"warehouse_id": fac_id, "quantity": 10},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/products").status_code == 403

    # Supplier rejects PR
    _login(client, sup_user)
    rej = client.post(
        f"/api/v1/purchase-requests/{pr_id}/reject",
        json={"remarks": "Out of stock until next month"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "Rejected"


def test_company_scoped_inventory_read_and_agent_recommendations(client, monkeypatch):
    monkeypatch.setattr(
        "app.agents.inventory_agent.generate_agent_insight",
        lambda *args, **kwargs: None,
    )
    wh_user = _make_warehouse_payload("ag")
    co_user = _make_company_payload("ag")
    other_co = _make_company_payload("ag2")

    assert client.post(f"{AUTH}/register", json=wh_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=co_user).status_code == 201
    assert client.post(f"{AUTH}/register", json=other_co).status_code == 201

    wh_prof = _login(client, wh_user)
    seed_res = client.post("/api/v1/inventory/seed-sample")
    assert seed_res.status_code == 200

    # Run Inventory Agent analysis
    analysis = client.post("/api/v1/agents/inventory/analyze")
    assert analysis.status_code == 200
    report = analysis.json()
    assert report["metrics"]["total_items"] >= 4
    assert any(p["problem_type"] == "LOW_STOCK" for p in report["problems"])
    assert any(p["problem_type"] == "OUT_OF_STOCK" for p in report["problems"])
    # Seeding inventory alone must not create incoming supplier stock.
    assert all(not p["pending_inbound"] for p in report["problems"])
    assert len(report["recommendations"]) >= 1
    assert any(r["sku"] == "SKU-IND-102" for r in report["recommendations"])
    assert report["explanation"]["summary"]

    # Recommendations endpoint returns identical structured keys
    rec_get = client.get("/api/v1/agents/inventory/recommendations")
    assert rec_get.status_code == 200
    assert rec_get.json()["metrics"]["total_items"] == report["metrics"]["total_items"]

    # Assign one inventory record to co_user via CompanyRequest + Inventory.company_id
    co_prof = _login(client, co_user)
    with Session(client.connection) as s:
        fac = s.scalar(select(Facility).where(Facility.owner_id == wh_prof["id"]))
        inv = s.scalar(select(Inventory).where(Inventory.facility_id == fac.id))
        co_row = s.get(User, co_prof["id"])
        req = CompanyRequest(
            owner_id=wh_prof["id"],
            company_id=co_row.id,
            company=co_user["organization_name"],
            service="Dedicated Storage",
            city="Hyderabad",
            capacity=500,
            storage="Ambient",
            notes="Cold chain packaging",
            status="Approved",
        )
        s.add(req)
        s.flush()
        prop = WarehouseProposal(
            request_id=req.id,
            facility_id=fac.id,
            analysis={"fit": "High"},
            terms="12 months SLA",
            status="Accepted",
        )
        s.add(prop)
        s.flush()
        inv.company_id = co_row.id
        inv.proposal_id = prop.id
        s.commit()

    # co_user sees their assigned inventory row; other_co sees none
    assert client.get("/api/v1/inventory").json()["total"] == 1
    summary = client.get("/api/v1/inventory/summary?include_deliveries=true").json()
    assert summary["total_products"] == 1
    assert "inbound_deliveries" not in summary
    assert client.get("/api/v1/inventory/analytics").status_code == 200

    _login(client, other_co)
    assert client.get("/api/v1/inventory").json()["total"] == 0
