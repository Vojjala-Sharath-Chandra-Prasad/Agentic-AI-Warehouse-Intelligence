"""Slotting optimization orchestration, recommendation workflow, movement tasks & sample seed."""

from decimal import Decimal
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.product_slotting_agent import slotting_agent
from app.config import settings
from app.database.models.data import DataRecord
from app.database.models.inventory import Product, StockTransaction
from app.database.models.operations import Facility, Inventory
from app.database.models.slotting_recommendation import (
    OptimizationMetric,
    OptimizationRun,
    ProductMovementTask,
    SlottingRecommendation,
)
from app.database.models.storage_assignment import ProductStorageAssignment
from app.database.models.storage_location import StorageBin
from app.database.models.user import utc_now
from app.database.models.warehouse_layout import (
    RackShelf,
    WarehouseAisle,
    WarehouseLayout,
    WarehouseRack,
    WarehouseZone,
)
from app.database.repositories.data import serialize_collection
from app.database.repositories.operations import activity, stamp
from app.optimization.distance_calculator import shortest_path_from_dispatch
from app.schemas.optimization import (
    CompleteMovementTaskInput,
    RejectRecommendationInput,
    RunSlottingInput,
)
from app.schemas.warehouse_layout import StorageAssignmentCreate
from app.services.agent_tracker import SLOTTING_ERROR, record_agent_execution
from app.services.audit import log_audit
from app.services.layout_service import get_full_layout_view
from app.services.storage_service import assign_product_to_bin, list_storage_locations
from data_generation.config import fake


def _serialize_run(r: OptimizationRun, m: OptimizationMetric | None = None) -> dict:
    return {
        "id": r.id,
        "warehouse_id": r.warehouse_id,
        "layout_id": r.layout_id,
        "status": r.status,
        "abc_thresholds": r.abc_thresholds,
        "weights": r.weights,
        "total_products": r.total_products,
        "feasible_recommendations": r.feasible_recommendations,
        "unassigned_count": r.unassigned_count,
        "summary": r.summary,
        "ai_explanation": r.ai_explanation,
        # Historical rows may contain raw provider diagnostics.
        "error_message": SLOTTING_ERROR if r.error_message else None,
        "started_at": stamp(r.started_at),
        "completed_at": stamp(r.completed_at),
        "created_at": stamp(r.created_at),
        "metrics": (
            {
                "total_locations": m.total_locations,
                "available_locations": m.available_locations,
                "occupied_locations": m.occupied_locations,
                "current_utilization_pct": float(m.current_utilization_pct),
                "proposed_utilization_pct": float(m.proposed_utilization_pct),
                "current_picking_distance": float(m.current_picking_distance),
                "proposed_picking_distance": float(m.proposed_picking_distance),
                "distance_improvement_pct": float(m.distance_improvement_pct),
                "confirmed_distance_saved": float(m.confirmed_distance_saved),
                "relocated_products": m.relocated_products,
                "unassigned_products": m.unassigned_products,
                "feasible_recommendations": m.feasible_recommendations,
            }
            if m
            else None
        ),
    }


def _serialize_rec(
    r: SlottingRecommendation, prod_name: str, sku: str, handling: str, task_id: int | None = None
) -> dict:
    return {
        "id": r.id,
        "optimization_run_id": r.optimization_run_id,
        "warehouse_id": r.warehouse_id,
        "product_id": r.product_id,
        "product_name": prod_name,
        "sku": sku,
        "handling_type": handling,
        "inventory_id": r.inventory_id,
        "abc_class": r.abc_class,
        "current_bin_id": r.current_bin_id,
        "current_location_code": r.current_location_code,
        "recommended_bin_id": r.recommended_bin_id,
        "recommended_location_code": r.recommended_location_code,
        "recommended_quantity": r.recommended_quantity,
        "current_picking_distance": float(r.current_picking_distance),
        "optimized_picking_distance": float(r.optimized_picking_distance),
        "score": float(r.score),
        "reason": r.reason,
        "status": r.status,
        "movement_task_id": task_id,
        "decided_at": stamp(r.decided_at),
        "created_at": stamp(r.created_at),
    }


def run_slotting_optimization(
    db: Session, owner_id: int, payload: RunSlottingInput
) -> dict:
    layout_view = get_full_layout_view(db, owner_id, payload.warehouse_id)
    layout = layout_view["layout"]
    if not layout:
        raise HTTPException(404, "No active floor layout exists for this warehouse.")
    bins = list_storage_locations(db, owner_id, payload.warehouse_id)

    run = OptimizationRun(
        owner_id=owner_id,
        warehouse_id=payload.warehouse_id,
        layout_id=layout["id"],
        status="Running",
        abc_thresholds=payload.abc_thresholds.model_dump(),
        weights=payload.weights.model_dump(),
        started_at=utc_now(),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        # Gather inventory & products + current bin assignments
        inv_rows = db.execute(
            select(Inventory, Product)
            .join(Product, Product.id == Inventory.product_id)
            .where(
                Inventory.facility_id == payload.warehouse_id,
                Inventory.archived_at.is_(None),
                Product.owner_id == owner_id,
                Product.deleted_at.is_(None),
            )
            .order_by(Product.id)
        ).all()

        # Also include active catalog products with unassigned quantity or missing dimensions
        seen_pids = set()
        products_input = []

        # Outbound movement frequency per product
        tx_rows = list(
            db.scalars(
                select(StockTransaction).where(
                    StockTransaction.owner_id == owner_id,
                    StockTransaction.warehouse_id == payload.warehouse_id,
                    StockTransaction.transaction_type == "STOCK_OUT",
                )
            )
        )
        tx_freq: dict[int, float] = {}
        for tx in tx_rows:
            if tx.product_id:
                tx_freq[tx.product_id] = tx_freq.get(tx.product_id, 0.0) + float(abs(tx.quantity))

        order_freq_by_name: dict[str, float] = {}
        for rec in db.scalars(
            select(DataRecord).where(
                DataRecord.owner_id == owner_id, DataRecord.dataset == "orders"
            )
        ):
            d = serialize_collection(rec)
            pname = str(d.get("product") or "").strip().lower()
            if pname:
                order_freq_by_name[pname] = order_freq_by_name.get(pname, 0.0) + float(
                    d.get("quantity") or 1.0
                )

        # Current active assignments by product
        active_assigns: dict[int, list[tuple[int, str, int]]] = {}
        for a, loc in db.execute(
            select(ProductStorageAssignment, StorageBin.location_code)
            .join(StorageBin, StorageBin.id == ProductStorageAssignment.bin_id)
            .where(
                ProductStorageAssignment.warehouse_id == payload.warehouse_id,
                ProductStorageAssignment.status == "Active",
            )
        ).all():
            active_assigns.setdefault(a.product_id, []).append(
                (a.bin_id, loc, a.assigned_quantity)
            )

        demand_freq: dict[int, float] = {}
        for inv, prod in inv_rows:
            seen_pids.add(prod.id)
            assigns = active_assigns.get(prod.id, [])
            cur_bin_id = assigns[0][0] if assigns else None
            cur_loc = assigns[0][1] if assigns else None
            freq = tx_freq.get(prod.id, 0.0) + order_freq_by_name.get(prod.name.strip().lower(), 0.0)
            demand_freq[prod.id] = freq
            products_input.append(
                {
                    "product_id": prod.id,
                    "inventory_id": inv.id,
                    "sku": prod.sku,
                    "name": prod.name,
                    "category": prod.category,
                    "handling_type": prod.handling_type,
                    "length_cm": float(prod.length_cm) if prod.length_cm is not None else None,
                    "width_cm": float(prod.width_cm) if prod.width_cm is not None else None,
                    "height_cm": float(prod.height_cm) if prod.height_cm is not None else None,
                    "weight_kg": float(prod.weight_kg) if prod.weight_kg is not None else None,
                    "quantity_to_slot": inv.quantity,
                    "picking_frequency": freq,
                    "current_bin_id": cur_bin_id,
                    "current_location_code": cur_loc,
                }
            )

        t0 = perf_counter()
        result = slotting_agent.invoke(
            {
                "warehouse_id": payload.warehouse_id,
                "layout": layout,
                "racks": layout_view["racks"],
                "aisles": layout_view["aisles"],
                "bins": bins,
                "inventory_products": products_input,
                "demand_freq": demand_freq,
                "abc_thresholds": payload.abc_thresholds.model_dump(),
                "weights": payload.weights.model_dump(),
            }
        )
        elapsed_ms = int((perf_counter() - t0) * 1000)

        recs = result.get("validated_recommendations", [])
        for rec in recs:
            db.add(
                SlottingRecommendation(
                    owner_id=owner_id,
                    optimization_run_id=run.id,
                    warehouse_id=payload.warehouse_id,
                    product_id=rec["product_id"],
                    inventory_id=rec.get("inventory_id"),
                    abc_class=rec["abc_class"],
                    current_bin_id=rec.get("current_bin_id"),
                    current_location_code=rec.get("current_location_code"),
                    recommended_bin_id=rec.get("recommended_bin_id"),
                    recommended_location_code=rec.get("recommended_location_code"),
                    recommended_quantity=rec.get("recommended_quantity") or 0,
                    current_picking_distance=Decimal(str(rec["current_picking_distance"])),
                    optimized_picking_distance=Decimal(str(rec["optimized_picking_distance"])),
                    score=Decimal(str(rec["score"])),
                    reason=rec["reason"][:495],
                    status=rec["status"],
                )
            )

        m = result["metrics"]
        metric_row = OptimizationMetric(
            owner_id=owner_id,
            optimization_run_id=run.id,
            warehouse_id=payload.warehouse_id,
            total_locations=m["total_locations"],
            available_locations=m["available_locations"],
            occupied_locations=m["occupied_locations"],
            current_utilization_pct=Decimal(str(m["current_utilization_pct"])),
            proposed_utilization_pct=Decimal(str(m["proposed_utilization_pct"])),
            current_picking_distance=Decimal(str(m["current_picking_distance"])),
            proposed_picking_distance=Decimal(str(m["proposed_picking_distance"])),
            distance_improvement_pct=Decimal(str(m["distance_improvement_pct"])),
            confirmed_distance_saved=Decimal("0.00"),
            relocated_products=m["relocated_products"],
            unassigned_products=m["unassigned_products"],
            feasible_recommendations=m["feasible_recommendations"],
        )
        db.add(metric_row)

        run.status = "Completed"
        run.total_products = len(products_input)
        run.feasible_recommendations = m["feasible_recommendations"]
        run.unassigned_count = m["unassigned_products"]
        run.summary = m
        run.ai_explanation = result.get("ai_explanation", {})
        run.completed_at = utc_now()
        db.add(
            activity(
                owner_id,
                "inventory",
                f"Slotting optimization run #{run.id}",
                f"{m['feasible_recommendations']} feasible recommendations ({m['distance_improvement_pct']}% est. distance reduction)",
            )
        )
        record_agent_execution(
            db,
            owner_id=owner_id,
            initiating_user_id=owner_id,
            agent_name="Product Slotting Optimization Agent",
            workflow_type="slotting",
            status="Completed",
            input_reference=f"warehouse={payload.warehouse_id},bins={len(bins)}",
            output_reference=f"optimization_run:{run.id}",
            model_version=(result.get("ai_explanation") or {}).get("ai_provider", "deterministic"),
            duration_ms=elapsed_ms,
            steps=[
                {"step_name": "ABC Classification & Compatibility", "status": "Completed", "detail": f"{len(products_input)} products"},
                {"step_name": "Dijkstra Walkable Routing & SciPy Solve", "status": "Completed", "detail": f"{m['feasible_recommendations']} feasible"},
                {"step_name": "Simulation Metrics & Insight", "status": "Completed", "detail": f"{m['distance_improvement_pct']}% est. gain"},
            ],
        )
        db.commit()
        db.refresh(run)
        db.refresh(metric_row)
        return _serialize_run(run, metric_row)
    except (ValueError, TypeError, KeyError, RuntimeError):
        db.rollback()
        run.status = "Failed"
        run.error_message = SLOTTING_ERROR
        run.completed_at = utc_now()
        db.add(run)
        record_agent_execution(
            db,
            owner_id=owner_id,
            initiating_user_id=owner_id,
            agent_name="Product Slotting Optimization Agent",
            workflow_type="slotting",
            status="Failed",
            input_reference=f"warehouse={payload.warehouse_id}",
            error_details=SLOTTING_ERROR,
        )
        db.commit()
        raise HTTPException(500, SLOTTING_ERROR) from None


def list_runs(db: Session, owner_id: int, *, warehouse_id: int | None = None) -> list[dict]:
    q = select(OptimizationRun).where(OptimizationRun.owner_id == owner_id)
    if warehouse_id:
        q = q.where(OptimizationRun.warehouse_id == warehouse_id)
    runs = list(db.scalars(q.order_by(OptimizationRun.id.desc())))
    out = []
    for r in runs:
        m = db.scalar(
            select(OptimizationMetric).where(OptimizationMetric.optimization_run_id == r.id)
        )
        out.append(_serialize_run(r, m))
    return out


def get_run(db: Session, owner_id: int, run_id: int) -> dict:
    r = db.scalar(
        select(OptimizationRun).where(OptimizationRun.id == run_id, OptimizationRun.owner_id == owner_id)
    )
    if not r:
        raise HTTPException(404, "Optimization run not found.")
    m = db.scalar(
        select(OptimizationMetric).where(OptimizationMetric.optimization_run_id == r.id)
    )
    return _serialize_run(r, m)


def list_run_recommendations(
    db: Session, owner_id: int, run_id: int, *, status: str = ""
) -> list[dict]:
    get_run(db, owner_id, run_id)
    q = (
        select(SlottingRecommendation, Product.name, Product.sku, Product.handling_type)
        .join(Product, Product.id == SlottingRecommendation.product_id)
        .where(
            SlottingRecommendation.optimization_run_id == run_id,
            SlottingRecommendation.owner_id == owner_id,
        )
    )
    if status.strip():
        q = q.where(SlottingRecommendation.status == status.strip())
    rows = db.execute(q.order_by(SlottingRecommendation.score.desc(), SlottingRecommendation.id)).all()

    tasks_by_rec = {
        t.recommendation_id: t.id
        for t in db.scalars(
            select(ProductMovementTask).where(ProductMovementTask.optimization_run_id == run_id)
        )
    }
    return [
        _serialize_rec(r, pname, psku, phand, tasks_by_rec.get(r.id))
        for r, pname, psku, phand in rows
    ]


def get_run_metrics(db: Session, owner_id: int, run_id: int) -> dict:
    r = get_run(db, owner_id, run_id)
    layout_view = get_full_layout_view(db, owner_id, r["warehouse_id"])
    bins = list_storage_locations(db, owner_id, r["warehouse_id"])
    recs = list_run_recommendations(db, owner_id, run_id)

    zone_stats: dict[str, dict] = {}
    for b in bins:
        zc = b["zone_code"]
        bucket = zone_stats.setdefault(zc, {"zone": f"Zone {zc}", "bins": 0, "occupied_bins": 0, "util_sum": 0.0})
        bucket["bins"] += 1
        if b["occupied_quantity"] > 0:
            bucket["occupied_bins"] += 1
        bucket["util_sum"] += b["volume_utilization_pct"]
    zone_chart = [
        {
            "zone": v["zone"],
            "bins": v["bins"],
            "occupied_bins": v["occupied_bins"],
            "utilization_pct": round(v["util_sum"] / max(1, v["bins"]), 2),
        }
        for v in zone_stats.values()
    ]

    abc_chart = []
    for cls in ("A", "B", "C"):
        abc_chart.append(
            {
                "abc_class": f"Class {cls}",
                "count": sum(1 for item in recs if item["abc_class"] == cls),
            }
        )

    routes = {}
    for b in bins[:20]:
        res = shortest_path_from_dispatch(
            layout_view["layout"], layout_view["racks"], layout_view["aisles"], b["access_x"], b["access_y"]
        )
        routes[b["id"]] = res

    return {
        "run": r,
        "zone_utilization": zone_chart,
        "abc_distribution": abc_chart,
        "bin_routes": routes,
    }


def accept_recommendation(db: Session, owner_id: int, rec_id: int) -> dict:
    rec = db.scalar(
        select(SlottingRecommendation)
        .where(
            SlottingRecommendation.id == rec_id,
            SlottingRecommendation.owner_id == owner_id,
        )
        .with_for_update()
    )
    if not rec:
        raise HTTPException(404, "Recommendation not found.")
    if rec.status != "Pending" or not rec.recommended_bin_id or rec.recommended_quantity <= 0:
        raise HTTPException(
            409, f"Recommendation is {rec.status} and cannot be accepted."
        )

    # Revalidate current destination capacity before creating movement task
    target_bin = db.scalar(
        select(StorageBin).where(StorageBin.id == rec.recommended_bin_id).with_for_update()
    )
    if not target_bin or target_bin.status in ("Blocked", "Maintenance"):
        raise HTTPException(409, "Recommended destination bin is no longer available.")

    prod = db.get(Product, rec.product_id)
    if prod and prod.weight_kg and prod.length_cm and prod.width_cm and prod.height_cm:
        unit_v = float(prod.length_cm) * float(prod.width_cm) * float(prod.height_cm)
        rem_v = float(target_bin.max_volume_cm3) - float(target_bin.occupied_volume_cm3)
        rem_w = float(target_bin.max_weight_kg) - float(target_bin.occupied_weight_kg)
        # Allow re-validation cleanly even if same bin already owns part of this product
        if rec.current_bin_id != target_bin.id and (
            unit_v * rec.recommended_quantity > rem_v + 1e-3
            or float(prod.weight_kg) * rec.recommended_quantity > rem_w + 1e-3
        ):
            raise HTTPException(
                409,
                f"Destination bin {target_bin.location_code} capacity changed since analysis; rerun optimization.",
            )

    rec.status = "Accepted"
    rec.decided_at = utc_now()
    task = ProductMovementTask(
        owner_id=owner_id,
        optimization_run_id=rec.optimization_run_id,
        recommendation_id=rec.id,
        warehouse_id=rec.warehouse_id,
        product_id=rec.product_id,
        inventory_id=rec.inventory_id,
        from_bin_id=rec.current_bin_id,
        to_bin_id=rec.recommended_bin_id,
        quantity=rec.recommended_quantity,
        status="Pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return {
        "recommendation_id": rec.id,
        "status": rec.status,
        "movement_task_id": task.id,
        "task_status": task.status,
    }


def reject_recommendation(
    db: Session, owner_id: int, rec_id: int, payload: RejectRecommendationInput
) -> dict:
    rec = db.scalar(
        select(SlottingRecommendation).where(
            SlottingRecommendation.id == rec_id,
            SlottingRecommendation.owner_id == owner_id,
        )
    )
    if not rec:
        raise HTTPException(404, "Recommendation not found.")
    if rec.status != "Pending":
        raise HTTPException(409, f"Cannot reject recommendation in status {rec.status}.")
    rec.status = "Rejected"
    rec.decided_at = utc_now()
    if payload.reason:
        rec.reason = f"{rec.reason} [Rejected: {payload.reason}]"[:495]
    db.commit()
    return {"recommendation_id": rec.id, "status": rec.status}


def list_movement_tasks(
    db: Session, owner_id: int, *, status: str = "", warehouse_id: int | None = None
) -> list[dict]:
    q = (
        select(ProductMovementTask, Product.name, Product.sku)
        .join(Product, Product.id == ProductMovementTask.product_id)
        .where(ProductMovementTask.owner_id == owner_id)
    )
    if status.strip():
        q = q.where(ProductMovementTask.status == status.strip())
    if warehouse_id:
        q = q.where(ProductMovementTask.warehouse_id == warehouse_id)
    rows = db.execute(q.order_by(ProductMovementTask.id.desc())).all()
    bins_map = {
        b.id: b.location_code
        for b in db.scalars(select(StorageBin).where(StorageBin.owner_id == owner_id))
    }
    return [
        {
            "id": t.id,
            "optimization_run_id": t.optimization_run_id,
            "recommendation_id": t.recommendation_id,
            "warehouse_id": t.warehouse_id,
            "product_id": t.product_id,
            "product_name": pname,
            "sku": psku,
            "from_bin_id": t.from_bin_id,
            "from_location_code": bins_map.get(t.from_bin_id, "Staging / Unassigned"),
            "to_bin_id": t.to_bin_id,
            "to_location_code": bins_map.get(t.to_bin_id, "—"),
            "quantity": t.quantity,
            "status": t.status,
            "notes": t.notes,
            "completed_at": stamp(t.completed_at),
            "created_at": stamp(t.created_at),
        }
        for t, pname, psku in rows
    ]


def complete_movement_task(
    db: Session,
    owner_id: int,
    actor_id: int,
    task_id: int,
    payload: CompleteMovementTaskInput,
) -> dict:
    if payload.idempotency_key:
        dup = db.scalar(
            select(ProductMovementTask).where(
                ProductMovementTask.owner_id == owner_id,
                ProductMovementTask.idempotency_key == payload.idempotency_key,
            )
        )
        if dup:
            return {"id": dup.id, "status": dup.status, "duplicate": True}

    task = db.scalar(
        select(ProductMovementTask)
        .where(ProductMovementTask.id == task_id, ProductMovementTask.owner_id == owner_id)
        .with_for_update()
    )
    if not task:
        raise HTTPException(404, "Movement task not found.")
    if task.status != "Pending":
        raise HTTPException(409, f"Movement task already {task.status}.")

    rec = db.get(SlottingRecommendation, task.recommendation_id)
    prod = db.get(Product, task.product_id)

    # 1. Release occupancy from source bin if relocating from existing bin
    if task.from_bin_id and task.from_bin_id != task.to_bin_id:
        from_bin = db.scalar(
            select(StorageBin).where(StorageBin.id == task.from_bin_id).with_for_update()
        )
        src_assign = db.scalar(
            select(ProductStorageAssignment)
            .where(
                ProductStorageAssignment.bin_id == task.from_bin_id,
                ProductStorageAssignment.product_id == task.product_id,
                ProductStorageAssignment.status == "Active",
            )
            .with_for_update()
        )
        if src_assign and from_bin:
            move_qty = min(task.quantity, src_assign.assigned_quantity)
            unit_v = Decimal(str(float(prod.length_cm) * float(prod.width_cm) * float(prod.height_cm)))
            unit_w = Decimal(prod.weight_kg or 0)
            src_assign.assigned_quantity -= move_qty
            src_assign.assigned_volume_cm3 = max(
                Decimal("0.00"), Decimal(src_assign.assigned_volume_cm3) - unit_v * move_qty
            )
            src_assign.assigned_weight_kg = max(
                Decimal("0.00"), Decimal(src_assign.assigned_weight_kg) - unit_w * move_qty
            )
            if src_assign.assigned_quantity <= 0:
                src_assign.status = "Relocated"
                src_assign.assigned_quantity = 0

            from_bin.occupied_quantity = max(0, from_bin.occupied_quantity - move_qty)
            from_bin.occupied_volume_cm3 = max(
                Decimal("0.00"), Decimal(from_bin.occupied_volume_cm3) - unit_v * move_qty
            )
            from_bin.occupied_weight_kg = max(
                Decimal("0.00"), Decimal(from_bin.occupied_weight_kg) - unit_w * move_qty
            )
            from_bin.status = "Available" if from_bin.occupied_quantity == 0 else "Occupied"
            from_bin.version += 1

    # 2. Assign to destination bin unless source == destination (already placed there)
    if task.from_bin_id != task.to_bin_id:
        assign_product_to_bin(
            db,
            owner_id,
            StorageAssignmentCreate(
                product_id=task.product_id,
                inventory_id=task.inventory_id,
                bin_id=task.to_bin_id,
                assigned_quantity=task.quantity,
            ),
            auto_commit=False,
        )

    # 3. Complete task & record confirmed distance improvement (without touching Inventory.quantity)
    task.status = "Completed"
    task.idempotency_key = payload.idempotency_key
    task.notes = payload.notes
    task.completed_by = actor_id
    task.completed_at = utc_now()
    if rec:
        rec.status = "Executed"
        metric = db.scalar(
            select(OptimizationMetric).where(
                OptimizationMetric.optimization_run_id == rec.optimization_run_id
            )
        )
        if metric:
            saved = max(
                Decimal("0.00"),
                Decimal(rec.current_picking_distance) - Decimal(rec.optimized_picking_distance),
            )
            metric.confirmed_distance_saved = Decimal(metric.confirmed_distance_saved) + saved

    log_audit(
        db,
        owner_id=owner_id,
        actor_id=actor_id,
        entity_type="movement_task",
        entity_id=task.id,
        action="completed",
        details={"to_bin_id": task.to_bin_id, "qty": task.quantity},
    )
    db.add(
        activity(
            owner_id,
            "inventory",
            f"Slotting move #{task.id} confirmed",
            f"Relocated {task.quantity} units of {prod.name if prod else 'SKU'}",
        )
    )
    db.commit()
    return {"id": task.id, "status": task.status, "duplicate": False}


def seed_slotting_sample(db: Session, owner_id: int, warehouse_id: int | None = None) -> dict:
    if settings.APP_ENV != "development":
        raise HTTPException(403, "Sample layout seeding is only allowed in development mode.")

    fac = (
        db.scalar(select(Facility).where(Facility.id == warehouse_id, Facility.owner_id == owner_id))
        if warehouse_id
        else db.scalar(select(Facility).where(Facility.owner_id == owner_id).order_by(Facility.id))
    )
    if not fac:
        fac = Facility(
            owner_id=owner_id,
            name=fake.corporate_warehouse("Hyderabad"),
            city="Hyderabad",
            capacity=Decimal("4000.00"),
            used=Decimal("1200.00"),
        )
        db.add(fac)
        db.flush()

    existing_layout = db.scalar(
        select(WarehouseLayout).where(
            WarehouseLayout.warehouse_id == fac.id, WarehouseLayout.status == "Active"
        )
    )
    if existing_layout and db.scalar(select(StorageBin.id).where(StorageBin.warehouse_id == fac.id)):
        return {"synthetic": True, "warehouse_id": fac.id, "already_seeded": True}

    layout = existing_layout or WarehouseLayout(
        owner_id=owner_id,
        warehouse_id=fac.id,
        layout_version=1,
        name=f"{fac.city} Multi-Zone Layout",
        length_m=Decimal("48.00"),
        width_m=Decimal("32.00"),
        height_m=Decimal("9.00"),
        total_floor_area_m2=Decimal("1536.00"),
        grid_rows=12,
        grid_cols=16,
        receiving_x=1,
        receiving_y=1,
        dispatch_x=1,
        dispatch_y=10,
        blocked_cells=[[7, 5], [7, 6]],
        walkable_paths=[[x, 2] for x in range(1, 15)] + [[1, y] for y in range(1, 11)],
        status="Active",
    )
    if not existing_layout:
        db.add(layout)
        db.flush()

    zones_spec = [
        ("A", "Fast-Moving Zone A", "Fast-Moving", 2, 1, 5, 10, "#10b981"),
        ("B", "Heavy & Bulk Zone B", "Heavy", 6, 1, 10, 10, "#0891b2"),
        ("C", "Cold & Reserve Zone C", "Cold", 11, 1, 14, 10, "#6366f1"),
    ]
    created_bins = []
    for zcode, zname, ztype, x0, y0, x1, y1, col in zones_spec:
        z = WarehouseZone(
            owner_id=owner_id,
            layout_id=layout.id,
            warehouse_id=fac.id,
            code=zcode,
            name=zname,
            zone_type=ztype,
            x_start=x0,
            y_start=y0,
            x_end=x1,
            y_end=y1,
            color_hex=col,
        )
        db.add(z)
        db.flush()

        aisle_x = x0 + 1
        aisle = WarehouseAisle(
            owner_id=owner_id,
            zone_id=z.id,
            warehouse_id=fac.id,
            code="A01",
            name=f"Aisle {zcode}01",
            x_start=aisle_x,
            y_start=y0 + 1,
            x_end=aisle_x,
            y_end=y1 - 1,
            width_m=Decimal("3.00"),
            is_walkable=True,
        )
        db.add(aisle)
        db.flush()

        for r_idx, ry in enumerate((3, 7), start=1):
            rx = x0 + 2
            rack = WarehouseRack(
                owner_id=owner_id,
                aisle_id=aisle.id,
                zone_id=z.id,
                warehouse_id=fac.id,
                code=f"R0{r_idx}",
                x_coord=rx,
                y_coord=ry,
                max_weight_kg=Decimal("3000.00"),
                allowed_storage_type=ztype,
            )
            db.add(rack)
            db.flush()

            for s_lvl in (1, 2):
                shelf = RackShelf(
                    owner_id=owner_id,
                    rack_id=rack.id,
                    warehouse_id=fac.id,
                    code=f"S0{s_lvl}",
                    level_number=s_lvl,
                    z_coord_m=Decimal(str((s_lvl - 1) * 1.5)),
                    max_weight_kg=Decimal("1200.00"),
                    height_cm=Decimal("140.00"),
                )
                db.add(shelf)
                db.flush()

                loc_code = f"{zcode}-A01-R0{r_idx}-S0{s_lvl}-B01"
                b = StorageBin(
                    owner_id=owner_id,
                    warehouse_id=fac.id,
                    layout_id=layout.id,
                    zone_id=z.id,
                    aisle_id=aisle.id,
                    rack_id=rack.id,
                    shelf_id=shelf.id,
                    bin_code="B01",
                    location_code=loc_code,
                    length_cm=Decimal("150.00"),
                    width_cm=Decimal("120.00"),
                    height_cm=Decimal("130.00"),
                    max_weight_kg=Decimal("1000.00"),
                    max_volume_cm3=Decimal("2340000.00"),
                    x_coord=rx,
                    y_coord=ry,
                    z_coord=shelf.z_coord_m,
                    access_x=aisle_x,
                    access_y=ry,
                    storage_type=ztype if ztype != "Fast-Moving" or s_lvl == 1 else "Standard",
                    status="Blocked" if (zcode == "B" and r_idx == 2 and s_lvl == 2) else "Available",
                )
                db.add(b)
                db.flush()
                created_bins.append(b)

    # Seed realistic test scenario products + inventory + suboptimal initial bin placements
    sample_products = [
        ("SLOT-A-01", "Fast-Move Barcode Scanner Kit", "Electronics", "Standard", 25, 20, 15, 2.5, 80, 140),
        ("SLOT-HVY-02", "Industrial Steel Bearing Crate", "Hardware", "Heavy", 40, 35, 30, 32.0, 20, 35),
        ("SLOT-COLD-03", "Chilled Pharma Vial Pack", "Pharma", "Cold", 30, 25, 20, 4.0, 30, 60),
        ("SLOT-BIG-04", "Oversized Turbine Frame", "Machinery", "Heavy", 220, 160, 150, 900.0, 2, 5),
        ("SLOT-NODIM-05", "Unmeasured Sample Kit", "General", "Standard", None, None, None, None, 15, 10),
        ("SLOT-FULL-06", "Stretch Pack Bulk Case", "Packaging", "Standard", 70, 55, 60, 12.0, 8, 18),
    ]

    bins_by_code = {b.location_code: b for b in created_bins}
    created_prods = {}
    created_invs = {}
    for sku, name, cat, hand, l_cm, w_cm, h_cm, wt, qty, freq in sample_products:
        prod = db.scalar(select(Product).where(Product.owner_id == owner_id, Product.sku == sku))
        if not prod:
            prod = Product(
                owner_id=owner_id,
                sku=sku,
                name=name,
                category=cat,
                handling_type=hand,
                length_cm=Decimal(str(l_cm)) if l_cm is not None else None,
                width_cm=Decimal(str(w_cm)) if w_cm is not None else None,
                height_cm=Decimal(str(h_cm)) if h_cm is not None else None,
                weight_kg=Decimal(str(wt)) if wt is not None else None,
                unit_price_inr=Decimal("480.00"),
                status="Active",
            )
            db.add(prod)
            db.flush()
        created_prods[sku] = prod

        inv = db.scalar(
            select(Inventory).where(Inventory.facility_id == fac.id, Inventory.name == name)
        )
        if not inv:
            inv = Inventory(
                facility_id=fac.id,
                product_id=prod.id,
                name=name,
                quantity=qty,
                reserved_quantity=0,
                min_stock_level=5,
                reorder=15,
                reorder_quantity=30,
            )
            db.add(inv)
            db.flush()
        created_invs[sku] = inv

        db.add(
            StockTransaction(
                owner_id=owner_id,
                inventory_id=inv.id,
                product_id=prod.id,
                warehouse_id=fac.id,
                transaction_type="STOCK_IN",
                quantity=qty,
                previous_stock=0,
                updated_stock=qty,
                reason="Synthetic slotting opening stock",
                performed_by=owner_id,
            )
        )
        db.add(
            StockTransaction(
                owner_id=owner_id,
                inventory_id=inv.id,
                product_id=prod.id,
                warehouse_id=fac.id,
                transaction_type="STOCK_OUT",
                quantity=freq,
                previous_stock=qty + freq,
                updated_stock=qty,
                reason="Synthetic picking activity history",
                performed_by=owner_id,
            )
        )

    # Deliberately place fast-moving Class A item far away (A-A01-R01-S02-B01 instead of closest R02-S01)
    # and fill one bin to demonstrate "Full storage bin" scenario
    far_bin = bins_by_code.get("A-A01-R01-S02-B01")
    full_bin = bins_by_code.get("A-A01-R02-S02-B01")
    if far_bin and "SLOT-A-01" in created_prods:
        assign_product_to_bin(
            db,
            owner_id,
            StorageAssignmentCreate(
                product_id=created_prods["SLOT-A-01"].id,
                inventory_id=created_invs["SLOT-A-01"].id,
                bin_id=far_bin.id,
                assigned_quantity=80,
            ),
            auto_commit=False,
        )
    if full_bin and "SLOT-FULL-06" in created_prods:
        assign_product_to_bin(
            db,
            owner_id,
            StorageAssignmentCreate(
                product_id=created_prods["SLOT-FULL-06"].id,
                inventory_id=created_invs["SLOT-FULL-06"].id,
                bin_id=full_bin.id,
                assigned_quantity=8,
            ),
            auto_commit=False,
        )

    db.commit()
    return {
        "synthetic": True,
        "warehouse_id": fac.id,
        "bins_created": len(created_bins),
        "products_seeded": len(sample_products),
    }
