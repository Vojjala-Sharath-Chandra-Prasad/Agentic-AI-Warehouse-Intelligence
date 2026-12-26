"""Module 10 System Integration, End-to-End Scenarios A-H, Reports & Measured Performance."""

from secrets import token_hex
from time import perf_counter

from sqlalchemy.orm import Session

from app.api.v1 import auth as auth_api
from app.core.security import AttemptLimiter
from tests.test_auth import AUTH, credentials
from tests.warehouse_fixtures import existing_assignment

pytest_plugins = ["tests.test_auth"]


def _make_user(role: str, suffix: str):
    base = {
        "account_type": role,
        "organization_name": f"{role.title()} Org {suffix}",
        "address": "HITEC City, Hyderabad",
        "full_name": f"{role.title()} User",
        "email": f"{role}-{suffix}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919876543210",
    }
    if role == "warehouse":
        base["warehouse_capacity_m2"] = "5000.00"
    elif role == "company":
        base["business_type"] = "Retail"
        base["username"] = f"co_{suffix}"
    else:
        base["product_categories"] = ["Packaging", "Cold"]
    return base


def _login(client, payload):
    auth_api.attempts = AttemptLimiter()
    res = client.post(f"{AUTH}/login", json=credentials(payload))
    assert res.status_code == 200
    return res.json()["user"]


def test_end_to_end_scenarios_a_through_h_and_reports(client, monkeypatch):
    monkeypatch.setattr(
        "app.agents.coordinator.generate_agent_insight",
        lambda *args, **kwargs: "Deterministic Coordinator summary.",
    )
    monkeypatch.setattr(
        "app.agents.inventory_agent.generate_agent_insight",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.agents.product_slotting_agent.generate_agent_insight",
        lambda *args, **kwargs: "Deterministic Slotting summary.",
    )

    tag = token_hex(4)
    wh_u = _make_user("warehouse", tag)
    co_u = _make_user("company", tag)
    sup_u = _make_user("supplier", tag)

    assert client.post(f"{AUTH}/register", json=wh_u).status_code == 201
    assert client.post(f"{AUTH}/register", json=co_u).status_code == 201
    assert client.post(f"{AUTH}/register", json=sup_u).status_code == 201

    # Scenario A: Company Registers -> Login -> Submit Warehouse Request -> Track Request
    _login(client, co_u)
    providers = client.get("/api/v1/company/planning-requests").json()["providers"]
    wh_prov = next(p for p in providers if wh_u["organization_name"] in p["name"])
    req_res = client.post(
        "/api/v1/company/planning-requests",
        json={
            "provider_id": wh_prov["id"],
            "city": "Hyderabad",
            "service": "AI location planning",
            "capacity": 800,
            "storage": "Ambient",
            "product_category": "Packaging",
            "expected_units": 5000,
            "preferred_budget_inr": "1200000.00",
            "transport": "NH44 Highway",
            "instructions": "Weekday dock receiving",
            "notes": "Scenario A integration test",
        },
    )
    assert req_res.status_code == 204

    # Scenario B: Warehouse Login -> Review Company Request -> Execute Coordinator -> Send Proposal
    _login(client, wh_u)
    wh_dash = client.get("/api/v1/warehouse/dashboard").json()
    fac_id = wh_dash["facilities"][0]["id"]
    comp_reqs = wh_dash["plans"]
    assert len(comp_reqs) >= 1
    cr_id = comp_reqs[0]["id"]

    # Seed inventory & slotting so all agents have full data & measure timings
    t0 = perf_counter()
    assert client.post("/api/v1/inventory/seed-sample").status_code == 200
    assert client.post(f"/api/v1/optimization/slotting/seed-sample?warehouse_id={fac_id}").status_code == 200

    # Coordinator Run tracked in unified Agent Tracker
    t_coord_0 = perf_counter()
    coord_run = client.post(f"/api/v1/warehouse/coordinator/requests/{cr_id}/run")
    assert coord_run.status_code == 200
    coord_ms = (perf_counter() - t_coord_0) * 1000
    assert coord_run.json()["status"] == "Completed"

    # Warehouse reviews request, runs Coordinator + prepares & publishes proposal
    assert client.patch(f"/api/v1/warehouse/planning-requests/{cr_id}", json={"status": "Under review"}).status_code == 204
    assert client.patch(f"/api/v1/warehouse/planning-requests/{cr_id}", json={"status": "Approved"}).status_code == 204
    assert client.post(
        f"/api/v1/warehouse/planning-requests/{cr_id}/analysis",
        json={
            "origin": "Hyderabad",
            "distance_weight": 50,
            "terms": "12-month lease at INR 320/sqm",
            "candidates": [{"facility_id": fac_id, "city": "Hyderabad", "freight_km": 4}],
        },
    ).status_code == 204
    assert client.post(f"/api/v1/warehouse/planning-requests/{cr_id}/publish?revision=1").status_code == 204

    # Scenario C: Company Login -> View Proposal -> Accept Proposal
    _login(client, co_u)
    co_state = client.get("/api/v1/company/planning-requests").json()
    prop_id = co_state["proposals"][0]["id"]
    assert client.patch(f"/api/v1/company/proposals/{prop_id}", json={"status": "Accepted"}).status_code == 204

    # Scenario D/E/F: Warehouse Inventory Agent -> Low Stock -> Existing assignment -> Supplier Accept & Dispatch -> Warehouse Confirm Receipt
    _login(client, wh_u)
    t_inv_0 = perf_counter()
    inv_analysis = client.post("/api/v1/agents/inventory/analyze")
    assert inv_analysis.status_code == 200
    inv_ms = (perf_counter() - t_inv_0) * 1000

    prod_id = client.post(
        "/api/v1/products",
        json={"sku": f"M10-{tag}", "name": "M10 Stretch Film", "category": "Packaging", "unit_price_inr": "150.00"},
    ).json()["id"]
    inv_id = client.post(
        "/api/v1/inventory/stock-in",
        json={"warehouse_id": fac_id, "product_id": prod_id, "quantity": 10, "reorder_level": 25},
    ).json()["inventory"]["id"]
    sup_prof = next(s for s in client.get("/api/v1/suppliers").json()["items"] if sup_u["organization_name"] in s["name"])
    with Session(client.connection) as db:
        pr_id, _ = existing_assignment(db, inv_id, sup_prof["id"], 30)
        db.commit()

    _login(client, sup_u)
    assert client.post(f"/api/v1/purchase-requests/{pr_id}/accept").status_code == 200
    assert client.post(f"/api/v1/purchase-requests/{pr_id}/dispatch", json={"dispatch_reference": "M10-LR-1"}).status_code == 200

    _login(client, wh_u)
    assert client.post(f"/api/v1/purchase-requests/{pr_id}/receive", json={"idempotency_key": f"m10-rec-{tag}"}).status_code == 200
    assert client.get(f"/api/v1/inventory/{inv_id}").json()["quantity_on_hand"] == 40

    # Scenario G: Warehouse Opens Layout -> Runs Product Slotting Agent -> Accepts -> Confirms Movement
    t_slot_0 = perf_counter()
    slot_run = client.post("/api/v1/optimization/slotting/run", json={"warehouse_id": fac_id})
    assert slot_run.status_code == 200
    slot_ms = (perf_counter() - t_slot_0) * 1000
    s_recs = client.get(f"/api/v1/optimization/runs/{slot_run.json()['id']}/recommendations").json()["items"]
    pending = next(r for r in s_recs if r["status"] == "Pending" and r["recommended_bin_id"])
    mv_task = client.post(f"/api/v1/optimization/recommendations/{pending['id']}/accept").json()["movement_task_id"]
    assert client.post(f"/api/v1/optimization/movement-tasks/{mv_task}/complete", json={}).status_code == 200

    # Unified 7-Agent Tracker verification
    agent_runs = client.get("/api/v1/agents/runs").json()["items"]
    assert client.get(f"/api/v1/agents/runs/{agent_runs[0]['id']}").status_code == 200
    agent_names = {r["agent_name"] for r in agent_runs}
    assert "Coordinator Agent" in agent_names
    assert "Inventory Management Agent" in agent_names
    assert "Product Slotting Optimization Agent" in agent_names
    assert client.get("/api/v1/agents/summary").json()["completed_runs"] >= 3

    # Reports JSON / CSV / PDF verification across all Warehouse reports + RBAC Scopes
    t_rep_0 = perf_counter()
    wh_catalog = client.get("/api/v1/reports/catalog").json()["items"]
    assert len(wh_catalog) == 9
    assert client.get("/api/v1/reports/supplier-requests").status_code == 403
    for item in wh_catalog:
        key = item["key"]
        rep_res = client.get(f"/api/v1/reports/{key}")
        assert rep_res.status_code == 200
        rep_json = rep_res.json()
        for val in (rep_json.get("summary") or {}).values():
            assert not isinstance(val, (dict, list))
        for cell in [c for row in rep_json.get("rows", []) for c in row]:
            assert "{" not in str(cell) or "dict" not in str(cell)
        csv_res = client.get(f"/api/v1/reports/{key}/export?format=csv")
        assert csv_res.status_code == 200 and "text/csv" in csv_res.headers["content-type"]
        pdf_res = client.get(f"/api/v1/reports/{key}/export?format=pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-1.4")
    assert client.get("/api/v1/agents/runs?status=Completed&agent_name=Coordinator%20Agent").status_code == 200
    rep_ms = (perf_counter() - t_rep_0) * 1000

    # Scenario H: Role Isolation across Company & Supplier on internal APIs, Agent Tracker & Reports
    _login(client, co_u)
    assert client.get("/api/v1/reports/slotting-optimization").status_code == 403
    assert client.get("/api/v1/reports/inventory-status").status_code == 200
    assert client.get("/api/v1/optimization/movement-tasks").status_code == 403

    _login(client, sup_u)
    assert client.get("/api/v1/agents/runs").status_code == 403
    assert client.get("/api/v1/reports/inventory-status").status_code == 403
    assert client.get("/api/v1/reports/supplier-requests").status_code == 200

    total_ms = (perf_counter() - t0) * 1000
    print(
        f"\n[M10 BENCHMARK] coordinator={coord_ms:.1f}ms | inventory_agent={inv_ms:.1f}ms "
        f"| slotting_agent={slot_ms:.1f}ms | 9_reports_csv_pdf={rep_ms:.1f}ms | total_flow={total_ms:.1f}ms"
    )

    # Order through the assigned Company account. Only delivered units may be booked.
    _login(client, co_u)
    inventory = "/api/v1/company/inventory"
    assert client.post(f"/api/v1/company/orders/{pr_id}/receive").status_code == 404
    assert all(
        row["order_ref"] != f"PR-{pr_id}"
        for row in client.get("/api/v1/company/orders").json()["items"]
    )
    item = client.post(inventory, json={
        "facility_id": fac_id, "product_name": "Transit sleeves", "quantity": 1,
    })
    assert item.status_code == 201
    item_id = item.json()["id"]
    assert client.patch(f"{inventory}/{item_id}", json={"quantity": 2}).status_code == 200
    order = client.post("/api/v1/company/purchase-requests", json={
        "warehouse_id": fac_id, "supplier_profile_id": sup_prof["id"],
        "items": [{"inventory_id": item_id, "product_name": "Transit sleeves", "quantity": 10}],
    })
    assert order.status_code == 201
    oid = order.json()["id"]
    assert any(
        row["order_ref"] == f"PR-{oid}"
        for row in client.get("/api/v1/company/orders").json()["items"]
    )
    request = f"/api/v1/purchase-requests/{oid}"
    receive = f"/api/v1/company/orders/{oid}/receive"
    _login(client, sup_u)
    accepted = client.post(request + "/accept")
    assert accepted.status_code == 200
    line_id = accepted.json()["items"][0]["id"]
    _login(client, co_u)
    assert client.post(receive).status_code == 409
    for units, expected_qty, status in [(4, 6, "Partially Received"), (6, 12, "Received")]:
        _login(client, sup_u)
        dispatch = {"items": [{"purchase_request_item_id": line_id, "quantity": units}]}
        assert client.post(request + "/dispatch", json=dispatch).status_code == 200
        _login(client, co_u)
        receipt = client.post(receive)
        assert receipt.status_code == 200
        assert receipt.json()["status"] == status
        assert receipt.json()["updated_inventory"][0]["updated_quantity"] == expected_qty
        assert client.post(receive).status_code == 409
