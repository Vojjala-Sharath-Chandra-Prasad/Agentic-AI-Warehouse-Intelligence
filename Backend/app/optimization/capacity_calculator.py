"""Deterministic 3D fit, orientation, volume, and weight capacity checks."""

import itertools
import math


def unit_volume_cm3(length_cm: float, width_cm: float, height_cm: float) -> float:
    return round(float(length_cm) * float(width_cm) * float(height_cm), 4)


def max_units_fitting_dimensions(
    prod_l: float,
    prod_w: float,
    prod_h: float,
    bin_l: float,
    bin_w: float,
    bin_h: float,
    *,
    allow_rotation: bool = True,
) -> int:
    """Return max discrete boxes packing orthogonally into bin dimensions."""
    if min(prod_l, prod_w, prod_h, bin_l, bin_w, bin_h) <= 0:
        return 0

    orientations = (
        set(itertools.permutations((prod_l, prod_w, prod_h)))
        if allow_rotation
        else {(prod_l, prod_w, prod_h), (prod_w, prod_l, prod_h)}
    )
    best = 0
    for ol, ow, oh in orientations:
        nx = math.floor(bin_l / ol)
        ny = math.floor(bin_w / ow)
        nz = math.floor(bin_h / oh)
        best = max(best, nx * ny * nz)
    return int(best)


def evaluate_bin_capacity(
    product: dict,
    bin_row: dict,
    desired_qty: int,
) -> dict:
    """Evaluate conservative dimensional, volume, and weight capacity for a candidate bin."""
    pl = product.get("length_cm")
    pw = product.get("width_cm")
    ph = product.get("height_cm")
    wt = product.get("weight_kg")
    if any(v is None or float(v) <= 0 for v in (pl, pw, ph, wt)):
        return {
            "feasible": False,
            "max_assignable": 0,
            "reason": "Missing product dimensions or weight.",
        }

    pl, pw, ph, wt = float(pl), float(pw), float(ph), float(wt)
    bl = float(bin_row["length_cm"])
    bw = float(bin_row["width_cm"])
    bh = float(bin_row["height_cm"])
    max_weight = float(bin_row["max_weight_kg"])
    max_vol = float(bin_row["max_volume_cm3"])
    occ_weight = float(bin_row.get("occupied_weight_kg") or 0.0)
    occ_vol = float(bin_row.get("occupied_volume_cm3") or 0.0)

    allow_rot = product.get("handling_type", "Standard") not in ("Fragile", "Cold", "Hazardous")
    geom_cap = max_units_fitting_dimensions(pl, pw, ph, bl, bw, bh, allow_rotation=allow_rot)
    if geom_cap <= 0:
        return {
            "feasible": False,
            "max_assignable": 0,
            "reason": "Product dimensions exceed bin geometry.",
        }

    u_vol = unit_volume_cm3(pl, pw, ph)
    rem_vol = max(0.0, max_vol - occ_vol)
    rem_weight = max(0.0, max_weight - occ_weight)

    max_by_vol = min(geom_cap, math.floor(rem_vol / u_vol)) if u_vol > 0 else 0
    max_by_wt = math.floor(rem_weight / wt) if wt > 0 else geom_cap
    max_assignable = max(0, min(geom_cap, max_by_vol, max_by_wt))

    if max_assignable <= 0:
        reason = (
            "Insufficient remaining weight capacity."
            if max_by_wt <= 0
            else "Insufficient remaining storage volume."
        )
        return {"feasible": False, "max_assignable": 0, "reason": reason}

    assign_qty = min(desired_qty, max_assignable)
    new_vol_pct = ((occ_vol + assign_qty * u_vol) / max_vol * 100.0) if max_vol > 0 else 0.0
    new_wt_pct = ((occ_weight + assign_qty * wt) / max_weight * 100.0) if max_weight > 0 else 0.0
    return {
        "feasible": True,
        "max_assignable": max_assignable,
        "assignable_qty": assign_qty,
        "unit_volume_cm3": u_vol,
        "projected_volume_util_pct": round(min(100.0, new_vol_pct), 2),
        "projected_weight_util_pct": round(min(100.0, new_wt_pct), 2),
        "reason": "Feasible physical and capacity fit.",
    }
