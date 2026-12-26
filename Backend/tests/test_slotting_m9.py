from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1 import auth as auth_api
from app.core.security import AttemptLimiter
from app.database.models.operations import Inventory
from app.optimization.abc_analysis import classify_abc
from app.optimization.capacity_calculator import max_units_fitting_dimensions
from app.optimization.distance_calculator import shortest_path_from_dispatch
from tests.test_auth import AUTH, credentials, sign_in

pytest_plugins = ["tests.test_auth"]


def test_abc_3d_fit_and_dijkstra_obstacle_avoidance():
    abc = classify_abc(
        [
            {"product_id": 1, "picking_frequency": 80},
            {"product_id": 2, "picking_frequency": 15},
            {"product_id": 3, "picking_frequency": 5},
        ]
    )
    assert abc[1]["abc_class"] == "A"
    assert abc[2]["abc_class"] == "B"
    assert abc[3]["abc_class"] == "C"

    # Box 60x60x60 (216,000 cm3) has smaller volume than 100x100x50 bin (500,000 cm3),
    # yet CANNOT physically fit because 60cm > 50cm bin height on all rotations!
    assert max_units_fitting_dimensions(60, 60, 60, 100, 100, 50) == 0

    # Dijkstra avoids blocked wall between (0, 2) dispatch and (4, 2) aisle target
    layout = {
        "length_m": 10.0,
        "width_m": 10.0,
        "grid_rows": 5,
        "grid_cols": 5,
        "dispatch_x": 0,
        "dispatch_y": 2,
        "receiving_x": 0,
        "receiving_y": 0,
        "blocked_cells": [[2, 2], [2, 1], [2, 3]],
        "walkable_paths": [],
    }
    detour = shortest_path_from_dispatch(layout, [], [], 4, 2)
    assert detour["reachable"] is True
    # Detour must go around wall via row 0 or 4 (>= 8 steps * 2m = 16m vs blocked 8m direct)
    assert detour["distance_m"] >= 16.0
    for pt in detour["path"]:
        assert pt not in ([2, 2], [2, 1], [2, 3])


def test_layout_boundaries_overlaps_and_occupied_bin_protection(client, warehouse):
    sign_in(client, warehouse)
    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]

    # Create floor layout 20x10m (10 cols x 5 rows)
    lay = client.post(
        f"/api/v1/warehouses/{fac_id}/layout",
        json={
            "name": "Hyderabad Primary",
            "length_m": "20.00",
            "width_m": "10.00",
            "height_m": "8.00",
            "grid_rows": 5,
            "grid_cols": 10,
            "receiving_x": 0,
            "receiving_y": 0,
            "dispatch_x": 0,
            "dispatch_y": 4,
        },
    )
    assert lay.status_code == 201
    site = f"/api/v1/warehouses/{fac_id}"
    assert client.get(site + "/layout").status_code == 200
    assert client.patch(site + "/layout", json={"name": "Primary Site"}).status_code == 200

    # Out-of-bounds zone rejected (422)
    assert (
        client.post(
            f"/api/v1/warehouses/{fac_id}/zones",
            json={"code": "BAD", "name": "Bad", "x_start": 0, "y_start": 0, "x_end": 12, "y_end": 4},
        ).status_code
        == 422
    )

    # Create Zone A
    za = client.post(
        f"/api/v1/warehouses/{fac_id}/zones",
        json={"code": "A", "name": "Zone A", "zone_type": "Heavy", "x_start": 1, "y_start": 1, "x_end": 4, "y_end": 4},
    )
    assert za.status_code == 201
    za_id = za.json()["id"]

    # Overlapping zone rejected (409)
    assert (
        client.post(
            f"/api/v1/warehouses/{fac_id}/zones",
            json={"code": "B", "name": "Overlap", "x_start": 3, "y_start": 2, "x_end": 6, "y_end": 4},
        ).status_code
        == 409
    )

    aisle_id = client.post(
        f"/api/v1/warehouses/{fac_id}/aisles",
        json={"zone_id": za_id, "code": "A01", "name": "Aisle A01", "x_start": 1, "y_start": 1, "x_end": 1, "y_end": 4},
    ).json()["id"]

    rack_id = client.post(
        f"/api/v1/warehouses/{fac_id}/racks",
        json={"aisle_id": aisle_id, "code": "R03", "x_coord": 2, "y_coord": 2, "allowed_storage_type": "Heavy"},
    ).json()["id"]

    # High shelf level 3 for safety test
    shelf_hi = client.post(
        f"/api/v1/warehouses/{fac_id}/shelves",
        json={"rack_id": rack_id, "code": "S03", "level_number": 3},
    ).json()["id"]

    shelf_lo = client.post(
        f"/api/v1/warehouses/{fac_id}/shelves",
        json={"rack_id": rack_id, "code": "S01", "level_number": 1},
    ).json()["id"]

    bin_hi = client.post(
        "/api/v1/storage-locations",
        json={
            "shelf_id": shelf_hi,
            "bin_code": "B01",
            "length_cm": "100.00",
            "width_cm": "100.00",
            "height_cm": "50.00",
            "max_weight_kg": "200.00",
            "storage_type": "Fragile",
        },
    )
    assert bin_hi.status_code == 201
    assert bin_hi.json()["location_code"] == "A-A01-R03-S03-B01"

    bin_lo = client.post(
        "/api/v1/storage-locations",
        json={
            "shelf_id": shelf_lo,
            "bin_code": "B04",
            "length_cm": "100.00",
            "width_cm": "100.00",
            "height_cm": "100.00",
            "max_weight_kg": "400.00",
            "storage_type": "Heavy",
        },
    ).json()

    # Heavy product rejected from Fragile shelf (422) and overweight rejected (409)
    heavy_prod = client.post(
        "/api/v1/products",
        json={
            "sku": "HVY-01",
            "name": "Steel Roller",
            "category": "Hardware",
            "handling_type": "Heavy",
            "length_cm": "40.00",
            "width_cm": "40.00",
            "height_cm": "40.00",
            "weight_kg": "30.00",
        },
    ).json()

    assert (
        client.post(
            "/api/v1/storage-assignments",
            json={"product_id": heavy_prod["id"], "bin_id": bin_hi.json()["id"], "assigned_quantity": 2},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/storage-assignments",
            json={"product_id": heavy_prod["id"], "bin_id": bin_lo["id"], "assigned_quantity": 20},  # 600kg > 400kg
        ).status_code
        == 409
    )

    ok_assign = client.post(
        "/api/v1/storage-assignments",
        json={"product_id": heavy_prod["id"], "bin_id": bin_lo["id"], "assigned_quantity": 5},
    )
    assert ok_assign.status_code == 201
    assert client.get(site + "/zones").json()["items"]
    assert client.get(site + "/storage-locations").json()["items"]
    assert client.get("/api/v1/storage-assignments").json()["items"]
    unused = f"/api/v1/storage-locations/{bin_hi.json()['id']}"
    assert client.get(unused).status_code == 200
    assert client.patch(unused, json={"status": "Blocked"}).status_code == 200
    assert client.delete(unused).status_code == 200

    # Cannot delete or block occupied bin without reassignment (409)
    assert client.delete(f"/api/v1/storage-locations/{bin_lo['id']}").status_code == 409
    assert (
        client.patch(
            f"/api/v1/storage-locations/{bin_lo['id']}", json={"status": "Blocked"}
        ).status_code
        == 409
    )


def test_slotting_failure_keeps_provider_diagnostics_private(client, warehouse, monkeypatch):
    sign_in(client, warehouse)
    facility = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]
    base = "/api/v1/optimization"
    assert client.post(f"{base}/slotting/seed-sample?warehouse_id={facility}").status_code == 200
    marker = token_hex(16)

    def provider_failure(*args, **kwargs):
        raise RuntimeError(marker)

    monkeypatch.setattr("app.services.optimization_service.slotting_agent.invoke", provider_failure)
    response = client.post(f"{base}/slotting/run", json={"warehouse_id": facility})
    assert response.status_code == 500
    assert marker not in response.text
    for path in [f"{base}/runs", "/api/v1/agents/runs"]:
        history = client.get(path)
        assert history.status_code == 200
        assert "Failed" in history.text and marker not in history.text


def test_full_slotting_agent_optimization_approval_movement_and_rbac(client, warehouse, monkeypatch):
    monkeypatch.setattr(
        "app.agents.product_slotting_agent.generate_agent_insight",
        lambda *args, **kwargs: "Simulated Gemini slotting insight: move Class A near dispatch.",
    )
    sign_in(client, warehouse)
    fac_id = client.get("/api/v1/warehouse/dashboard").json()["facilities"][0]["id"]

    # Seed realistic development multi-zone warehouse & scenarios
    seed = client.post(f"/api/v1/optimization/slotting/seed-sample?warehouse_id={fac_id}")
    assert seed.status_code == 200
    assert seed.json()["synthetic"] is True
    assert seed.json()["bins_created"] >= 12

    # Verify inventory total before slotting
    inv_before = sum(
        row.quantity
        for row in Session(client.connection).scalars(
            select(Inventory).where(Inventory.facility_id == fac_id)
        )
    )

    # Run Slotting Optimization Agent
    run_res = client.post(
        "/api/v1/optimization/slotting/run",
        json={
            "warehouse_id": fac_id,
            "weights": {"accessibility": 0.4, "frequency": 0.3, "utilization": 0.2, "convenience": 0.1},
        },
    )
    assert run_res.status_code == 200
    run = run_res.json()
    run_id = run["id"]
    assert client.get("/api/v1/optimization/runs").json()["items"]
    assert client.get(f"/api/v1/optimization/runs/{run_id}").status_code == 200
    assert run["status"] == "Completed"
    assert run["feasible_recommendations"] >= 1
    assert run["unassigned_count"] >= 2  # Missing dimensions + Oversized item flagged cleanly!
    assert run["ai_explanation"]["ai_provider"] == "gemini"

    recs = client.get(f"/api/v1/optimization/runs/{run_id}/recommendations").json()["items"]
    assert any(r["sku"] == "SLOT-NODIM-05" and r["status"] == "Unassigned" for r in recs)
    assert any(r["sku"] == "SLOT-BIG-04" and r["status"] == "Unassigned" for r in recs)

    # Cold product must ONLY be recommended a Cold bin (Zone C)!
    cold_rec = next(r for r in recs if r["sku"] == "SLOT-COLD-03" and r["status"] == "Pending")
    assert cold_rec["recommended_location_code"].startswith("C-")

    # Pick a Pending relocation recommendation & reject another
    pending_recs = [r for r in recs if r["status"] == "Pending"]
    reloc_rec = next((r for r in pending_recs if r["sku"] == "SLOT-A-01"), pending_recs[0])
    other_rec = next(r for r in pending_recs if r["id"] != reloc_rec["id"])

    # Reject other_rec
    rej = client.post(
        f"/api/v1/optimization/recommendations/{other_rec['id']}/reject",
        json={"reason": "Reserved for scheduled stocktake"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "Rejected"

    # Accept reloc_rec -> creates Pending movement task
    acc = client.post(f"/api/v1/optimization/recommendations/{reloc_rec['id']}/accept")
    assert acc.status_code == 200
    task_id = acc.json()["movement_task_id"]
    assert client.get("/api/v1/optimization/movement-tasks").json()["items"]
    assert acc.json()["task_status"] == "Pending"

    # Double accept blocked (409)
    assert client.post(f"/api/v1/optimization/recommendations/{reloc_rec['id']}/accept").status_code == 409

    # Confirm physical movement completion with idempotency key
    comp = client.post(
        f"/api/v1/optimization/movement-tasks/{task_id}/complete",
        json={"notes": "Relocated via pallet jack", "idempotency_key": "move-1"},
    )
    assert comp.status_code == 200
    assert comp.json()["status"] == "Completed"
    assert comp.json()["duplicate"] is False

    # Idempotent replay returns duplicate=True safely; non-idempotent second complete blocked (409)
    dup = client.post(
        f"/api/v1/optimization/movement-tasks/{task_id}/complete",
        json={"idempotency_key": "move-1"},
    )
    assert dup.status_code == 200 and dup.json()["duplicate"] is True
    assert client.post(f"/api/v1/optimization/movement-tasks/{task_id}/complete", json={}).status_code == 409

    # Relocating products MUST NEVER change total Inventory quantity
    inv_after = sum(
        row.quantity
        for row in Session(client.connection).scalars(
            select(Inventory).where(Inventory.facility_id == fac_id)
        )
    )
    assert inv_after == inv_before

    # Run metrics endpoint returns zone chart + ABC breakdown + routes
    metrics = client.get(f"/api/v1/optimization/runs/{run_id}/metrics").json()
    assert len(metrics["zone_utilization"]) == 3
    assert len(metrics["abc_distribution"]) == 3

    # RBAC: Company user and another Warehouse owner are blocked from slotting endpoints
    co_payload = {
        "account_type": "company",
        "organization_name": "Blocked Co " + token_hex(3),
        "business_type": "Retail",
        "address": "HITEC City, Hyderabad",
        "full_name": "Co Tester",
        "username": "co_" + token_hex(4),
        "email": f"co-{token_hex(4)}@gmail.com",
        "password": "Password1!",
        "confirm_password": "Password1!",
        "phone": "+919800001111",
    }
    assert client.post(f"{AUTH}/register", json=co_payload).status_code == 201
    auth_api.attempts = AttemptLimiter()
    client.post(f"{AUTH}/login", json=credentials(co_payload))
    assert client.get(f"/api/v1/warehouses/{fac_id}/layout").status_code == 403
    assert client.post("/api/v1/optimization/slotting/run", json={"warehouse_id": fac_id}).status_code == 403
