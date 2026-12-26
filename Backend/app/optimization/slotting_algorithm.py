"""Multi-factor SciPy & heuristic product slotting algorithm with hard constraints."""

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.optimization.capacity_calculator import evaluate_bin_capacity
from app.optimization.compatibility_checker import check_compatibility

DEFAULT_WEIGHTS = {
    "accessibility": 0.35,
    "frequency": 0.30,
    "utilization": 0.20,
    "convenience": 0.15,
}


def normalize_weights(weights: dict | None) -> dict[str, float]:
    raw = {k: max(0.0, float((weights or {}).get(k, v))) for k, v in DEFAULT_WEIGHTS.items()}
    total = sum(raw.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: round(v / total, 4) for k, v in raw.items()}


def _score_pair(
    product: dict,
    bin_row: dict,
    cap_eval: dict,
    abc_class: str,
    bin_distance_m: float,
    max_distance_m: float,
    w: dict[str, float],
) -> float:
    norm_dist = bin_distance_m / max_distance_m if max_distance_m > 0 else 0.0
    accessibility_score = max(0.0, 1.0 - norm_dist)

    storage_type = bin_row.get("storage_type", "Standard")
    if abc_class == "A":
        freq_score = (1.0 - norm_dist * 0.85) + (0.15 if storage_type == "Fast-Moving" else 0.0)
    elif abc_class == "B":
        freq_score = 1.0 - abs(norm_dist - 0.45)
    else:
        freq_score = 0.45 + 0.55 * norm_dist

    util_score = float(cap_eval.get("projected_volume_util_pct", 0.0)) / 100.0

    shelf_level = int(bin_row.get("shelf_level") or 1)
    handling = product.get("handling_type", "Standard")
    convenience = 0.5
    if handling == "Heavy" or float(product.get("weight_kg") or 0) >= 20:
        convenience = 1.0 if shelf_level == 1 else (0.7 if shelf_level == 2 else 0.2)
    elif handling == storage_type:
        convenience = 1.0
    elif abc_class == "A" and shelf_level in (1, 2):
        convenience = 0.9

    raw = (
        w["accessibility"] * min(1.0, accessibility_score)
        + w["frequency"] * min(1.0, max(0.0, freq_score))
        + w["utilization"] * min(1.0, max(0.0, util_score))
        + w["convenience"] * min(1.0, max(0.0, convenience))
    )
    return round(raw * 100.0, 2)


def run_slotting_optimization(
    *,
    products: list[dict],
    bins: list[dict],
    abc_map: dict[int, dict],
    bin_distances: dict[int, dict],
    weights: dict | None = None,
) -> dict:
    """Compute optimal assignments respecting hard physical, safety, and capacity limits."""
    w = normalize_weights(weights)
    max_dist = max(
        (d["distance_m"] for d in bin_distances.values() if d.get("reachable") and d.get("distance_m") is not None),
        default=1.0,
    )
    max_dist = max(1.0, float(max_dist))

    # Mutable simulation copy of bin occupancies so allocations never exceed remaining capacity
    sim_bins = {b["id"]: dict(b) for b in bins}

    # Filter assignable products (must have positive inventory or unassigned qty + valid dimensions)
    slot_candidates = []
    unassigned_recs = []

    for prod in products:
        pid = int(prod["product_id"])
        abc_cls = abc_map.get(pid, {}).get("abc_class", "C")
        cur_bin_id = prod.get("current_bin_id")
        cur_loc = prod.get("current_location_code")
        cur_dist = (
            float(bin_distances[cur_bin_id]["distance_m"])
            if cur_bin_id and cur_bin_id in bin_distances and bin_distances[cur_bin_id].get("reachable")
            else 0.0
        )

        if any(prod.get(k) is None or float(prod[k]) <= 0 for k in ("length_cm", "width_cm", "height_cm", "weight_kg")):
            unassigned_recs.append(
                {
                    "product_id": pid,
                    "inventory_id": prod.get("inventory_id"),
                    "sku": prod["sku"],
                    "product_name": prod["name"],
                    "abc_class": abc_cls,
                    "current_bin_id": cur_bin_id,
                    "current_location_code": cur_loc,
                    "recommended_bin_id": None,
                    "recommended_location_code": None,
                    "recommended_quantity": 0,
                    "current_picking_distance": round(cur_dist, 2),
                    "optimized_picking_distance": 0.0,
                    "score": 0.0,
                    "reason": "Flagged: missing or zero product dimensions/weight; measurements were not fabricated.",
                    "status": "Unassigned",
                    "picking_frequency": float(prod.get("picking_frequency") or 0),
                }
            )
            continue

        qty = int(prod.get("quantity_to_slot") or prod.get("available_quantity") or prod.get("quantity_on_hand") or 0)
        if qty <= 0:
            continue
        slot_candidates.append({**prod, "abc_class": abc_cls, "qty_needed": qty, "cur_dist": cur_dist})

    # Prioritize Class A -> B -> C, then higher picking frequency
    class_rank = {"A": 0, "B": 1, "C": 2}
    slot_candidates.sort(
        key=lambda p: (class_rank.get(p["abc_class"], 2), -float(p.get("picking_frequency") or 0), p["product_id"])
    )

    # Stage 1: Use SciPy linear_sum_assignment for optimal primary placement on 1-to-1 top choices
    feasible_matrix = []
    available_bin_ids = [
        bid
        for bid, b in sim_bins.items()
        if b.get("status") not in ("Blocked", "Maintenance") and bin_distances.get(bid, {}).get("reachable")
    ]
    primary_matches: dict[int, int] = {}
    if slot_candidates and available_bin_ids:
        n_p, n_b = len(slot_candidates), len(available_bin_ids)
        cost_matrix = np.full((n_p, n_b), 1e6, dtype=float)
        feasible_matrix = [[None] * n_b for _ in range(n_p)]
        for i, prod in enumerate(slot_candidates):
            for j, bid in enumerate(available_bin_ids):
                b = sim_bins[bid]
                ok, _ = check_compatibility(prod, b)
                if not ok:
                    continue
                cap = evaluate_bin_capacity(prod, b, prod["qty_needed"])
                if not cap["feasible"]:
                    continue
                # Prefer full-fit primary bins in linear assignment
                dist_m = float(bin_distances[bid]["distance_m"])
                sc = _score_pair(prod, b, cap, prod["abc_class"], dist_m, max_dist, w)
                if cap["assignable_qty"] == prod["qty_needed"]:
                    sc += 8.0
                feasible_matrix[i][j] = (sc, cap)
                cost_matrix[i, j] = -sc

        row_ind, col_ind = linear_sum_assignment(cost_matrix)
        for i, j in zip(row_ind, col_ind, strict=False):
            if feasible_matrix[i][j] is not None and cost_matrix[i, j] < 0:
                primary_matches[slot_candidates[i]["product_id"]] = available_bin_ids[j]

    recommendations = []

    for prod in slot_candidates:
        pid = int(prod["product_id"])
        remaining = int(prod["qty_needed"])
        abc_cls = prod["abc_class"]
        cur_bin_id = prod.get("current_bin_id")
        cur_loc = prod.get("current_location_code")
        cur_dist = prod["cur_dist"]

        # Gather all currently feasible bins ranked by score (putting SciPy match first if still feasible)
        scored_options = []
        matched_bid = primary_matches.get(pid)
        for bid, b in sim_bins.items():
            if not bin_distances.get(bid, {}).get("reachable"):
                continue
            ok, _ = check_compatibility(prod, b)
            if not ok:
                continue
            cap = evaluate_bin_capacity(prod, b, remaining)
            if not cap["feasible"]:
                continue
            dist_m = float(bin_distances[bid]["distance_m"])
            sc = _score_pair(prod, b, cap, abc_cls, dist_m, max_dist, w)
            # Slight retention bonus to avoid unnecessary relocation if current bin is already optimal
            if cur_bin_id == bid:
                sc = round(min(100.0, sc + 4.0), 2)
            scored_options.append((1 if bid == matched_bid else 0, sc, dist_m, bid, cap))

        scored_options.sort(key=lambda x: (-x[0], -x[1], x[2], x[3]))

        if not scored_options:
            unassigned_recs.append(
                {
                    "product_id": pid,
                    "inventory_id": prod.get("inventory_id"),
                    "sku": prod["sku"],
                    "product_name": prod["name"],
                    "abc_class": abc_cls,
                    "current_bin_id": cur_bin_id,
                    "current_location_code": cur_loc,
                    "recommended_bin_id": None,
                    "recommended_location_code": None,
                    "recommended_quantity": 0,
                    "current_picking_distance": round(cur_dist, 2),
                    "optimized_picking_distance": 0.0,
                    "score": 0.0,
                    "reason": "No feasible compatible bin has sufficient dimensions, volume, or weight capacity.",
                    "status": "Unassigned",
                    "picking_frequency": float(prod.get("picking_frequency") or 0),
                }
            )
            continue

        # Support splitting across multiple storage bins if a single bin holds part of remaining qty
        allocated_any = False
        for _, sc, dist_m, bid, _cap in scored_options:
            if remaining <= 0:
                break
            b = sim_bins[bid]
            recheck = evaluate_bin_capacity(prod, b, remaining)
            if not recheck["feasible"]:
                continue
            take = int(recheck["assignable_qty"])
            if take <= 0:
                continue

            u_vol = float(recheck["unit_volume_cm3"])
            wt = float(prod["weight_kg"])
            b["occupied_quantity"] = int(b.get("occupied_quantity") or 0) + take
            b["occupied_volume_cm3"] = float(b.get("occupied_volume_cm3") or 0.0) + take * u_vol
            b["occupied_weight_kg"] = float(b.get("occupied_weight_kg") or 0.0) + take * wt
            b["status"] = (
                "Full"
                if b["occupied_volume_cm3"] >= float(b["max_volume_cm3"]) * 0.95
                else "Occupied"
            )
            remaining -= take
            allocated_any = True

            reason_parts = [f"Class {abc_cls} ({prod.get('handling_type', 'Standard')})"]
            if cur_loc and cur_bin_id != bid and dist_m < cur_dist:
                reason_parts.append(f"cuts picking route from {cur_dist}m to {dist_m}m")
            elif cur_bin_id == bid:
                reason_parts.append("already in optimal compatible bin")
            else:
                reason_parts.append(f"compatible slot at {dist_m}m from dispatch")
            if remaining > 0:
                reason_parts.append(f"split allocation ({take} assigned here)")

            recommendations.append(
                {
                    "product_id": pid,
                    "inventory_id": prod.get("inventory_id"),
                    "sku": prod["sku"],
                    "product_name": prod["name"],
                    "abc_class": abc_cls,
                    "current_bin_id": cur_bin_id,
                    "current_location_code": cur_loc,
                    "recommended_bin_id": bid,
                    "recommended_location_code": b["location_code"],
                    "recommended_quantity": take,
                    "current_picking_distance": round(cur_dist, 2),
                    "optimized_picking_distance": round(dist_m, 2),
                    "score": sc,
                    "reason": "; ".join(reason_parts).capitalize() + ".",
                    "status": "Pending",
                    "picking_frequency": float(prod.get("picking_frequency") or 0),
                }
            )

        if not allocated_any or remaining > 0:
            unassigned_recs.append(
                {
                    "product_id": pid,
                    "inventory_id": prod.get("inventory_id"),
                    "sku": prod["sku"],
                    "product_name": prod["name"],
                    "abc_class": abc_cls,
                    "current_bin_id": cur_bin_id,
                    "current_location_code": cur_loc,
                    "recommended_bin_id": None,
                    "recommended_location_code": None,
                    "recommended_quantity": remaining,
                    "current_picking_distance": round(cur_dist, 2),
                    "optimized_picking_distance": 0.0,
                    "score": 0.0,
                    "reason": f"{remaining} units could not fit within remaining bin capacities.",
                    "status": "Unassigned",
                    "picking_frequency": float(prod.get("picking_frequency") or 0),
                }
            )

    all_recs = recommendations + unassigned_recs
    return {
        "weights": w,
        "recommendations": all_recs,
        "simulated_bins": list(sim_bins.values()),
        "feasible_count": len(recommendations),
        "unassigned_count": len(unassigned_recs),
    }
