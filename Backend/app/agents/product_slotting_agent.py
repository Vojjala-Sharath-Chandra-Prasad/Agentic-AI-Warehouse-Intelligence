"""LangGraph Product Slotting and Space Optimization Agent (Gemini explanations only)."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.llm import generate_agent_insight
from app.config import settings
from app.optimization.abc_analysis import classify_abc
from app.optimization.capacity_calculator import evaluate_bin_capacity
from app.optimization.compatibility_checker import check_compatibility
from app.optimization.distance_calculator import shortest_path_from_dispatch
from app.optimization.slotting_algorithm import (
    normalize_weights,
    run_slotting_optimization,
)
from app.optimization.warehouse_simulator import compute_simulation_metrics


class SlottingAgentState(TypedDict, total=False):
    warehouse_id: int
    layout: dict
    racks: list[dict]
    aisles: list[dict]
    bins: list[dict]
    inventory_products: list[dict]
    demand_freq: dict[int, float]
    abc_thresholds: dict
    weights: dict
    validated_products: list[dict]
    validation_warnings: list[str]
    abc_map: dict[int, dict]
    feasible_map: dict[int, list[int]]
    bin_distances: dict[int, dict]
    slotting_result: dict
    validated_recommendations: list[dict]
    metrics: dict
    ai_explanation: dict


def retrieve_layout_node(state: SlottingAgentState):
    return {"layout": state.get("layout", {}), "bins": state.get("bins", [])}


def retrieve_inventory_node(state: SlottingAgentState):
    return {"inventory_products": state.get("inventory_products", [])}


def retrieve_demand_node(state: SlottingAgentState):
    freq = state.get("demand_freq") or {}
    merged = []
    for item in state.get("inventory_products", []):
        pid = int(item["product_id"])
        combined_freq = float(item.get("picking_frequency") or 0.0) + float(freq.get(pid, 0.0))
        merged.append({**item, "picking_frequency": round(combined_freq, 2)})
    return {"inventory_products": merged}


def validate_data_node(state: SlottingAgentState):
    warnings = []
    products = state.get("inventory_products", [])
    bins = state.get("bins", [])
    if not state.get("layout"):
        warnings.append("Warehouse floor layout is missing.")
    if not bins:
        warnings.append("No storage bins defined in layout.")
    for p in products:
        if any(p.get(k) is None for k in ("length_cm", "width_cm", "height_cm", "weight_kg")):
            warnings.append(f"Product {p.get('sku')} is missing dimensions/weight and will be flagged.")
    return {"validated_products": products, "validation_warnings": warnings}


def abc_classification_node(state: SlottingAgentState):
    cfg = state.get("abc_thresholds") or {}
    a_cut = float(cfg.get("a", 0.80))
    b_cut = float(cfg.get("b", 0.95))
    abc = classify_abc(state.get("validated_products", []), a_cutoff=a_cut, b_cutoff=b_cut)
    return {"abc_map": abc}


def identify_feasible_locations_node(state: SlottingAgentState):
    feasible_map: dict[int, list[int]] = {}
    bins = state.get("bins", [])
    for prod in state.get("validated_products", []):
        pid = int(prod["product_id"])
        ok_bins = []
        for b in bins:
            ok, _ = check_compatibility(prod, b)
            if not ok:
                continue
            cap = evaluate_bin_capacity(prod, b, 1)
            if cap["feasible"]:
                ok_bins.append(int(b["id"]))
        feasible_map[pid] = ok_bins
    return {"feasible_map": feasible_map}


def calculate_picking_distances_node(state: SlottingAgentState):
    layout = state.get("layout") or {}
    racks = state.get("racks") or []
    aisles = state.get("aisles") or []
    bin_distances: dict[int, dict] = {}
    if layout:
        for b in state.get("bins", []):
            res = shortest_path_from_dispatch(
                layout, racks, aisles, int(b["access_x"]), int(b["access_y"])
            )
            bin_distances[int(b["id"])] = res
    return {"bin_distances": bin_distances}


def run_slot_optimization_node(state: SlottingAgentState):
    result = run_slotting_optimization(
        products=state.get("validated_products", []),
        bins=state.get("bins", []),
        abc_map=state.get("abc_map", {}),
        bin_distances=state.get("bin_distances", {}),
        weights=normalize_weights(state.get("weights")),
    )
    return {"slotting_result": result}


def validate_assignments_node(state: SlottingAgentState):
    slotting = state.get("slotting_result") or {}
    recs = slotting.get("recommendations", [])
    bins_by_id = {int(b["id"]): b for b in state.get("bins", [])}
    prod_by_id = {int(p["product_id"]): p for p in state.get("validated_products", [])}
    validated = []
    for r in recs:
        if r["status"] == "Unassigned" or not r.get("recommended_bin_id"):
            validated.append(r)
            continue
        b = bins_by_id.get(int(r["recommended_bin_id"]))
        p = prod_by_id.get(int(r["product_id"]))
        ok, msg = check_compatibility(p, b) if (p and b) else (False, "Missing product or bin.")
        if not ok:
            validated.append({**r, "status": "Unassigned", "recommended_bin_id": None, "reason": msg})
        else:
            validated.append(r)
    return {"validated_recommendations": validated}


def calculate_metrics_node(state: SlottingAgentState):
    slotting = state.get("slotting_result") or {}
    metrics = compute_simulation_metrics(
        original_bins=state.get("bins", []),
        simulated_bins=slotting.get("simulated_bins", []),
        recommendations=state.get("validated_recommendations", []),
    )
    return {"metrics": metrics}


def generate_recommendations_node(state: SlottingAgentState):
    metrics = state.get("metrics") or {}
    warnings = state.get("validation_warnings") or []
    abc = state.get("abc_map") or {}
    class_counts = {c: sum(1 for v in abc.values() if v.get("abc_class") == c) for c in ("A", "B", "C")}

    fallback = {
        "summary": (
            f"Simulated {metrics.get('feasible_recommendations', 0)} feasible slot assignments "
            f"({metrics.get('relocated_products', 0)} relocations, {metrics.get('unassigned_products', 0)} unassigned). "
            f"Estimated demand-weighted picking distance change: {metrics.get('distance_improvement_pct', 0)}%."
        ),
        "abc_breakdown": f"ABC profile: {class_counts['A']} Class A, {class_counts['B']} Class B, {class_counts['C']} Class C items.",
        "data_limitations": warnings or ["All evaluated SKUs have dimensions, weights, and reachable walkable routes."],
        "ai_provider": "deterministic",
    }

    prompt = (
        "Summarize these warehouse slotting optimization simulation metrics concisely in 2 sentences. "
        "Distinguish simulated estimates from confirmed moves and never invent numbers. "
        f"Metrics: {metrics}. Class distribution: {class_counts}. Warnings: {warnings}."
    )
    ai_text = generate_agent_insight(prompt)
    if isinstance(ai_text, str) and ai_text.strip():
        fallback["summary"] = ai_text.strip()
        fallback["ai_provider"] = "gemini"
        fallback["ai_model"] = settings.GEMINI_MODEL

    return {"ai_explanation": fallback}


graph = StateGraph(SlottingAgentState)
graph.add_node("retrieve_layout", retrieve_layout_node)
graph.add_node("retrieve_inventory", retrieve_inventory_node)
graph.add_node("retrieve_demand", retrieve_demand_node)
graph.add_node("validate_data", validate_data_node)
graph.add_node("abc_classification", abc_classification_node)
graph.add_node("feasible_locations", identify_feasible_locations_node)
graph.add_node("picking_distances", calculate_picking_distances_node)
graph.add_node("slot_optimization", run_slot_optimization_node)
graph.add_node("validate_assignments", validate_assignments_node)
graph.add_node("optimization_metrics", calculate_metrics_node)
graph.add_node("generate_recommendations", generate_recommendations_node)

graph.add_edge(START, "retrieve_layout")
graph.add_edge("retrieve_layout", "retrieve_inventory")
graph.add_edge("retrieve_inventory", "retrieve_demand")
graph.add_edge("retrieve_demand", "validate_data")
graph.add_edge("validate_data", "abc_classification")
graph.add_edge("abc_classification", "feasible_locations")
graph.add_edge("feasible_locations", "picking_distances")
graph.add_edge("picking_distances", "slot_optimization")
graph.add_edge("slot_optimization", "validate_assignments")
graph.add_edge("validate_assignments", "optimization_metrics")
graph.add_edge("optimization_metrics", "generate_recommendations")
graph.add_edge("generate_recommendations", END)

slotting_agent = graph.compile()
