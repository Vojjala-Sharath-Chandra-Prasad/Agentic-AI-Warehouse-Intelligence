"""Simulated before/after utilization and demand-weighted picking distance metrics."""


def compute_simulation_metrics(
    *,
    original_bins: list[dict],
    simulated_bins: list[dict],
    recommendations: list[dict],
) -> dict:
    total_locs = len(original_bins)
    avail_locs = sum(
        1
        for b in original_bins
        if b.get("status") == "Available" and int(b.get("occupied_quantity") or 0) == 0
    )
    occ_locs = sum(1 for b in original_bins if int(b.get("occupied_quantity") or 0) > 0)

    total_cap_vol = sum(float(b.get("max_volume_cm3") or 0.0) for b in original_bins)
    cur_occ_vol = sum(float(b.get("occupied_volume_cm3") or 0.0) for b in original_bins)
    sim_occ_vol = sum(float(b.get("occupied_volume_cm3") or 0.0) for b in simulated_bins)

    cur_util_pct = (cur_occ_vol / total_cap_vol * 100.0) if total_cap_vol > 0 else 0.0
    sim_util_pct = (sim_occ_vol / total_cap_vol * 100.0) if total_cap_vol > 0 else 0.0

    feasible = [r for r in recommendations if r.get("status") != "Unassigned"]
    unassigned = [r for r in recommendations if r.get("status") == "Unassigned"]
    relocated = [
        r
        for r in feasible
        if r.get("recommended_bin_id") and r.get("recommended_bin_id") != r.get("current_bin_id")
    ]

    cur_weighted_dist = 0.0
    prop_weighted_dist = 0.0
    for r in feasible:
        weight = max(1.0, float(r.get("picking_frequency") or 1.0))
        c_d = float(r.get("current_picking_distance") or 0.0)
        p_d = float(r.get("optimized_picking_distance") or 0.0)
        if c_d > 0:
            cur_weighted_dist += c_d * weight
            prop_weighted_dist += p_d * weight
        elif r.get("current_bin_id") is None and p_d > 0:
            # Unslotted item gets assigned an optimized distance
            prop_weighted_dist += p_d * weight

    improvement_pct = 0.0
    if cur_weighted_dist > 0:
        improvement_pct = ((cur_weighted_dist - prop_weighted_dist) / cur_weighted_dist) * 100.0

    return {
        "total_locations": total_locs,
        "available_locations": avail_locs,
        "occupied_locations": occ_locs,
        "current_utilization_pct": round(min(100.0, cur_util_pct), 2),
        "proposed_utilization_pct": round(min(100.0, sim_util_pct), 2),
        "current_picking_distance": round(cur_weighted_dist, 2),
        "proposed_picking_distance": round(prop_weighted_dist, 2),
        "distance_improvement_pct": round(improvement_pct, 2),
        "relocated_products": len(relocated),
        "unassigned_products": len(unassigned),
        "feasible_recommendations": len(feasible),
    }
