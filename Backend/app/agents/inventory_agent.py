"""Deterministic + Gemini-explained Inventory Management LangGraph Agent."""

import json
import math
from datetime import datetime
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm import generate_agent_insight, valid_explanation
from app.config import settings
from app.database.models.data import DataRecord
from app.database.models.inventory import (
    Product,
    PurchaseRequest,
    PurchaseRequestItem,
    StockTransaction,
)
from app.database.models.operations import Facility, Inventory
from app.database.repositories.data import serialize_collection
from app.database.repositories.operations import IST
from app.forecasting.demand import forecast as forecast_demand


class InventoryAgentState(TypedDict, total=False):
    owner_id: int
    inventory_rows: list[dict]
    transactions: list[dict]
    pending_inbound: dict[str, int]
    orders: list[dict]
    products_catalog: list[dict]
    lead_time_by_sku: dict[str, int]
    validated_items: list[dict]
    stock_metrics: dict
    demand_metrics: dict
    problems: list[dict]
    recommendations: list[dict]
    explanation: dict


def retrieve_inventory_data(state: InventoryAgentState):
    # State inputs are already loaded via SQLAlchemy service prior to graph execution
    return {}


def validate_inventory_data(state: InventoryAgentState):
    valid = []
    warnings = []
    for row in state.get("inventory_rows", []):
        q = int(row.get("quantity_on_hand") or 0)
        res = int(row.get("reserved_quantity") or 0)
        reorder = int(row.get("reorder_level") or 0)
        if q < 0 or res < 0 or res > q:
            warnings.append(f"Invalid stock reservation on {row.get('name')}.")
            continue
        valid.append(
            {
                **row,
                "quantity_on_hand": q,
                "reserved_quantity": res,
                "available_quantity": max(0, q - res),
                "reorder_level": reorder,
            }
        )
    return {
        "validated_items": valid,
        "stock_metrics": {"validation_warnings": warnings},
    }


def analyze_stock_levels(state: InventoryAgentState):
    items = state.get("validated_items", [])
    txs = state.get("transactions", [])
    inbound_map = state.get("pending_inbound", {})

    tx_summary: dict[int, dict[str, int]] = {}
    for tx in txs:
        bucket = tx_summary.setdefault(tx["inventory_id"], {"in": 0, "out": 0})
        if tx["quantity"] >= 0:
            bucket["in"] += tx["quantity"]
        else:
            bucket["out"] += abs(tx["quantity"])

    enriched = []
    for item in items:
        inv_id = item["id"]
        sku = item.get("sku") or ""
        pending = inbound_map.get(sku, 0) + inbound_map.get(f"INV:{inv_id}", 0)
        mv = tx_summary.get(inv_id, {"in": 0, "out": 0})
        enriched.append(
            {
                **item,
                "pending_inbound": pending,
                "total_inbound": mv["in"],
                "total_outbound": mv["out"],
            }
        )

    metrics = {
        **(state.get("stock_metrics") or {}),
        "total_items": len(enriched),
        "total_on_hand": sum(i["quantity_on_hand"] for i in enriched),
        "total_reserved": sum(i["reserved_quantity"] for i in enriched),
        "total_available": sum(i["available_quantity"] for i in enriched),
    }
    return {"validated_items": enriched, "stock_metrics": metrics}


def analyze_historical_demand(state: InventoryAgentState):
    orders = state.get("orders", [])
    catalog = state.get("products_catalog", [])
    if not orders:
        return {
            "demand_metrics": {
                "available": False,
                "status": "Unavailable",
                "daily_rate_by_product": {},
                "frequent_products": [],
                "reason": "No historical order records available; demand forecasts are omitted.",
            }
        }

    today = (datetime.now() + IST).date()
    report = forecast_demand(
        orders, catalog=catalog, period="90d", horizon=30, today=today
    )
    if report["orders"] == 0:
        report = forecast_demand(
            orders, catalog=catalog, period="1y", horizon=30, today=today
        )

    daily_by_name: dict[str, float] = {}
    for prod in report.get("products") or []:
        if prod.get("predicted") is not None:
            daily_by_name[prod["name"].strip().lower()] = round(
                float(prod["predicted"]) / 30.0, 2
            )
        elif prod.get("quantity") and report.get("training_days"):
            daily_by_name[prod["name"].strip().lower()] = round(
                float(prod["quantity"]) / max(1, int(report["training_days"])), 2
            )

    return {
        "demand_metrics": {
            "available": True,
            "status": report["status"],
            "orders": report["orders"],
            "predicted_30d": report.get("predicted"),
            "daily_rate_by_product": daily_by_name,
            "frequent_products": (report.get("products") or [])[:5],
            "reason": report.get("reason"),
        }
    }


def detect_stock_problems(state: InventoryAgentState):
    items = state.get("validated_items", [])
    demand = state.get("demand_metrics") or {}
    rates = demand.get("daily_rate_by_product") or {}
    problems = []

    for item in items:
        avail = item["available_quantity"]
        reorder = item["reorder_level"]
        pending = item["pending_inbound"]
        daily_rate = rates.get(item["name"].strip().lower())

        if avail == 0:
            problems.append(
                {
                    "inventory_id": item["id"],
                    "warehouse_id": item["warehouse_id"],
                    "warehouse_name": item["warehouse_name"],
                    "sku": item["sku"],
                    "product_name": item["name"],
                    "problem_type": "OUT_OF_STOCK",
                    "severity": "critical",
                    "available_quantity": avail,
                    "reorder_level": reorder,
                    "pending_inbound": pending,
                    "message": f"{item['name']} in {item['warehouse_name']} is out of stock (0 available).",
                }
            )
        elif avail <= reorder:
            problems.append(
                {
                    "inventory_id": item["id"],
                    "warehouse_id": item["warehouse_id"],
                    "warehouse_name": item["warehouse_name"],
                    "sku": item["sku"],
                    "product_name": item["name"],
                    "problem_type": "LOW_STOCK",
                    "severity": "warning",
                    "available_quantity": avail,
                    "reorder_level": reorder,
                    "pending_inbound": pending,
                    "message": f"{item['name']} in {item['warehouse_name']} is at {avail} available (reorder level {reorder}).",
                }
            )
        elif avail > max(reorder * 4, int(item.get("reorder_quantity") or 50) * 3) and (
            daily_rate is None or daily_rate * 60 < avail
        ):
            problems.append(
                {
                    "inventory_id": item["id"],
                    "warehouse_id": item["warehouse_id"],
                    "warehouse_name": item["warehouse_name"],
                    "sku": item["sku"],
                    "product_name": item["name"],
                    "problem_type": "OVERSTOCK",
                    "severity": "info",
                    "available_quantity": avail,
                    "reorder_level": reorder,
                    "pending_inbound": pending,
                    "message": f"{item['name']} in {item['warehouse_name']} may be overstocked ({avail} available vs reorder {reorder}).",
                }
            )
    return {"problems": problems}


def generate_replenishment_recommendations(state: InventoryAgentState):
    items = state.get("validated_items", [])
    demand = state.get("demand_metrics") or {}
    rates = demand.get("daily_rate_by_product") or {}
    lead_times = state.get("lead_time_by_sku") or {}

    recommendations = []
    for item in items:
        avail = item["available_quantity"]
        reorder = item["reorder_level"]
        pending = item["pending_inbound"]
        effective = avail + pending
        daily_rate = rates.get(item["name"].strip().lower())
        lead_days = lead_times.get(item["sku"])

        # Never invent lead times or demand when absent: only apply Reorder Point when both exist
        if daily_rate is not None and lead_days is not None:
            lead_demand = math.ceil(daily_rate * lead_days)
            safety_stock = max(int(item.get("min_stock_level") or 0), reorder // 2)
            reorder_point = lead_demand + safety_stock
        else:
            reorder_point = reorder

        if avail == 0 or effective <= reorder_point:
            moq = max(1, int(item.get("reorder_quantity") or 50))
            shortfall = max(0, (reorder_point * 2 if reorder_point > 0 else moq) - effective)
            rec_qty = max(moq, shortfall) if (avail == 0 or avail <= reorder_point) and pending < moq else max(0, shortfall)
            if rec_qty <= 0:
                continue
            recommendations.append(
                {
                    "inventory_id": item["id"],
                    "product_id": item.get("product_id"),
                    "warehouse_id": item["warehouse_id"],
                    "warehouse_name": item["warehouse_name"],
                    "sku": item["sku"],
                    "product_name": item["name"],
                    "available_quantity": avail,
                    "reserved_quantity": item["reserved_quantity"],
                    "pending_inbound": pending,
                    "reorder_level": reorder,
                    "computed_reorder_point": reorder_point,
                    "recommended_quantity": rec_qty,
                    "priority": "Critical" if avail == 0 else "High",
                    "basis": (
                        f"Demand-aware ROP ({reorder_point} units across {lead_days}d lead time)"
                        if daily_rate is not None and lead_days is not None
                        else f"Policy reorder threshold ({reorder} units) minus available & pending stock"
                    ),
                }
            )
    recommendations.sort(key=lambda r: (0 if r["priority"] == "Critical" else 1, r["available_quantity"]))
    return {"recommendations": recommendations}


def generate_explanation(state: InventoryAgentState):
    metrics = state.get("stock_metrics") or {}
    problems = state.get("problems") or []
    recs = state.get("recommendations") or []
    demand = state.get("demand_metrics") or {}

    limitations = []
    if not demand.get("available"):
        limitations.append("Order history is missing; demand-velocity forecasts were not invented.")
    if not state.get("lead_time_by_sku"):
        limitations.append("Supplier catalog lead times are unlinked; reorder points fall back to warehouse policy levels.")
    if not items_exist(state):
        limitations.append("No active inventory lines exist yet.")

    actions = []
    for r in recs[:4]:
        actions.append(
            f"Review replenishment of {r['recommended_quantity']} units of {r['product_name']} in {r['warehouse_name']} ({r['priority']})."
        )
    if not actions:
        actions.append("All active SKUs are adequately stocked; continue monitoring inbound deliveries.")

    fallback = {
        "summary": (
            f"Audited {metrics.get('total_items', 0)} inventory lines "
            f"({metrics.get('total_available', 0)} available, {metrics.get('total_reserved', 0)} reserved). "
            f"Detected {len(problems)} stock issues and generated {len(recs)} replenishment recommendations."
        ),
        "demand_observations": (
            f"Forecasting status: {demand.get('status')} across {demand.get('orders', 0)} orders."
            if demand.get("available")
            else demand.get("reason", "Historical order data unavailable.")
        ),
        "recommended_actions": actions,
        "limitations": limitations or ["Continue tracking inbound deliveries and receipt confirmations."],
        "ai_powered": False,
        "ai_provider": "deterministic",
        "ai_model": None,
    }

    payload = {
        "metrics": {
            "total_items": metrics.get("total_items"),
            "total_available": metrics.get("total_available"),
            "total_reserved": metrics.get("total_reserved"),
        },
        "problems": [
            {"product": p["product_name"], "type": p["problem_type"], "available": p["available_quantity"]}
            for p in problems[:8]
        ],
        "recommendations": [
            {"product": r["product_name"], "warehouse": r["warehouse_name"], "qty": r["recommended_quantity"], "priority": r["priority"]}
            for r in recs[:6]
        ],
        "demand_available": demand.get("available", False),
    }
    prompt = (
        "You are a warehouse inventory intelligence agent. Summarize ONLY the verified metrics below without inventing numbers. "
        'Return strict JSON with keys: "summary" (1-2 sentences), "demand_observations" (1 sentence), '
        '"recommended_actions" (list of 2-3 concrete actions), "limitations" (list of 1-2 honest limitations). '
        f"Data: {json.dumps(payload)}"
    )
    raw = generate_agent_insight(prompt)
    if not raw:
        return {"explanation": fallback}
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = "\n".join(line for line in cleaned.splitlines() if not line.strip().startswith("```")).strip()
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        return {"explanation": fallback}
    if not valid_explanation(parsed, "summary", ("recommended_actions", "limitations")):
        return {"explanation": fallback}

    return {
        "explanation": {
            "summary": parsed["summary"].strip() or fallback["summary"],
            "demand_observations": str(parsed.get("demand_observations") or fallback["demand_observations"]).strip(),
            "recommended_actions": [str(x).strip() for x in parsed.get("recommended_actions", []) if str(x).strip()] or fallback["recommended_actions"],
            "limitations": [str(x).strip() for x in parsed.get("limitations", []) if str(x).strip()] or fallback["limitations"],
            "ai_powered": True,
            "ai_provider": "gemini",
            "ai_model": settings.GEMINI_MODEL,
        }
    }


def items_exist(state: InventoryAgentState) -> bool:
    return bool(state.get("validated_items"))


graph = StateGraph(InventoryAgentState)
graph.add_node("retrieve", retrieve_inventory_data)
graph.add_node("validate", validate_inventory_data)
graph.add_node("analyze_stock", analyze_stock_levels)
graph.add_node("analyze_demand", analyze_historical_demand)
graph.add_node("detect_problems", detect_stock_problems)
graph.add_node("recommend", generate_replenishment_recommendations)
graph.add_node("explain", generate_explanation)
graph.add_edge(START, "retrieve")
graph.add_edge("retrieve", "validate")
graph.add_edge("validate", "analyze_stock")
graph.add_edge("analyze_stock", "analyze_demand")
graph.add_edge("analyze_demand", "detect_problems")
graph.add_edge("detect_problems", "recommend")
graph.add_edge("recommend", "explain")
graph.add_edge("explain", END)
agent = graph.compile()


def run_inventory_analysis(db: Session, owner_id: int) -> dict:
    from app.database.models.inventory import SupplierCatalogItem
    from app.services.stock_service import serialize_inventory_row

    rows = db.execute(
        select(Inventory, Facility, Product)
        .join(Facility, Facility.id == Inventory.facility_id)
        .outerjoin(Product, Product.id == Inventory.product_id)
        .where(Facility.owner_id == owner_id, Inventory.archived_at.is_(None))
        .order_by(Inventory.id)
    ).all()
    inventory_rows = [serialize_inventory_row(inv, fac, prod) for inv, fac, prod in rows]

    txs = [
        {"inventory_id": tx.inventory_id, "quantity": tx.quantity}
        for tx in db.scalars(
            select(StockTransaction).where(StockTransaction.owner_id == owner_id)
        )
    ]

    pending_inbound: dict[str, int] = {}
    open_items = db.execute(
        select(PurchaseRequestItem)
        .join(PurchaseRequest, PurchaseRequest.id == PurchaseRequestItem.purchase_request_id)
        .where(
            PurchaseRequest.owner_id == owner_id,
            PurchaseRequest.status.in_(
                ["Pending", "Accepted", "Processing", "Dispatched", "Partially Received"]
            ),
        )
    ).scalars()
    for it in open_items:
        rem = max(0, it.requested_quantity - it.received_quantity)
        if rem > 0:
            pending_inbound[it.sku] = pending_inbound.get(it.sku, 0) + rem
            if it.inventory_id:
                k = f"INV:{it.inventory_id}"
                pending_inbound[k] = pending_inbound.get(k, 0) + rem

    orders, catalog = [], []
    for rec in db.scalars(
        select(DataRecord).where(
            DataRecord.owner_id == owner_id,
            DataRecord.dataset.in_(["orders", "products"]),
        )
    ):
        item = serialize_collection(rec)
        if rec.dataset == "orders":
            orders.append(item)
        else:
            catalog.append(item)

    lead_time_by_sku: dict[str, int] = {}
    for cat_item in db.scalars(
        select(SupplierCatalogItem).where(SupplierCatalogItem.is_available.is_(True))
    ):
        lead_time_by_sku[cat_item.sku] = min(
            lead_time_by_sku.get(cat_item.sku, cat_item.lead_time_days),
            cat_item.lead_time_days,
        )

    from app.services.agent_tracker import record_agent_execution

    t0 = perf_counter()
    result = agent.invoke(
        {
            "owner_id": owner_id,
            "inventory_rows": inventory_rows,
            "transactions": txs,
            "pending_inbound": pending_inbound,
            "orders": orders,
            "products_catalog": catalog,
            "lead_time_by_sku": lead_time_by_sku,
        }
    )
    elapsed_ms = int((perf_counter() - t0) * 1000)
    record_agent_execution(
        db,
        owner_id=owner_id,
        initiating_user_id=owner_id,
        agent_name="Inventory Management Agent",
        workflow_type="inventory",
        status="Completed",
        input_reference=f"inventory_lines={len(inventory_rows)}",
        output_reference=f"recommendations={len(result['recommendations'])}",
        model_version=(result.get("explanation") or {}).get("ai_provider", "deterministic"),
        duration_ms=elapsed_ms,
        steps=[
            {"step_name": "Retrieve & Validate Stock", "status": "Completed", "detail": f"{len(inventory_rows)} lines"},
            {"step_name": "Demand & Problem Detection", "status": "Completed", "detail": f"{len(result['problems'])} issues"},
            {"step_name": "Replenishment Recommendation", "status": "Completed", "detail": f"{len(result['recommendations'])} recs"},
        ],
        auto_commit=True,
    )
    return {
        "metrics": result["stock_metrics"],
        "demand": result["demand_metrics"],
        "problems": result["problems"],
        "recommendations": result["recommendations"],
        "explanation": result["explanation"],
    }
