"""Deterministic warehouse cost estimation and multi-factor location suitability agent."""

from typing import TypedDict

import h3
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

ZONING_CAPEX_MULT = {
    "Logistics Park": 0.92,
    "SEZ": 0.95,
    "Industrial": 1.0,
    "Commercial": 1.12,
}
ZONING_OPEX_MULT = {
    "SEZ": 0.88,
    "Logistics Park": 0.90,
    "Industrial": 1.0,
    "Commercial": 1.15,
}
ZONING_SCORES = {
    "Logistics Park": 96.0,
    "SEZ": 92.0,
    "Industrial": 85.0,
    "Commercial": 68.0,
}

FITOUT_COST_PER_SQM = 4500.0
ANNUAL_OPEX_PER_SQM = 600.0
BENCHMARK_ESTABLISHMENT_PER_SQM = 16500.0
BENCHMARK_ANNUAL_OPEX_PER_SQM = 3600.0
MAX_MATCH_DISTANCE_KM = 50.0


class CostEvaluationState(TypedDict, total=False):
    candidates: list[dict]
    land_parcels: list[dict]
    roads: list[dict]
    population: list[dict]
    target_area_m2: int
    matched: list[dict]
    estimated: list[dict]
    sites: list[dict]
    summary: dict


def _dist_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return float(h3.great_circle_distance(a, b, unit="km"))


def _land_unit_cost(parcel: dict) -> float:
    return float(parcel["land_cost_inr_sqm"]) + 60.0 * float(
        parcel["rental_cost_inr_sqm_month"]
    )


@tool
def match_land_parcel(candidate: dict, land_parcels: list[dict]) -> dict | None:
    """Match a candidate site to the closest or city-matched land parcel."""
    c_lat = candidate.get("latitude")
    c_lon = candidate.get("longitude")
    c_city = str(candidate.get("city") or "").strip().lower()

    if c_lat is not None and c_lon is not None:
        coord_matches = []
        for parcel in land_parcels:
            p_lat = parcel.get("latitude")
            p_lon = parcel.get("longitude")
            if p_lat is not None and p_lon is not None:
                dist = _dist_km((float(c_lat), float(c_lon)), (float(p_lat), float(p_lon)))
                if dist <= MAX_MATCH_DISTANCE_KM:
                    coord_matches.append((dist, _land_unit_cost(parcel), parcel))
        if coord_matches:
            coord_matches.sort(key=lambda item: (item[0], item[1], item[2]["id"]))
            return {**coord_matches[0][2], "_match_distance_km": round(coord_matches[0][0], 2)}

    city_matches = [
        parcel
        for parcel in land_parcels
        if str(parcel.get("city") or "").strip().lower() == c_city
    ]
    if city_matches:
        city_matches.sort(key=lambda p: (_land_unit_cost(p), p["id"]))
        return {**city_matches[0], "_match_distance_km": None}
    return None


def _nearest_road_score(candidate: dict, roads: list[dict]) -> float | None:
    if not roads:
        return None
    lat = candidate.get("latitude")
    lon = candidate.get("longitude")
    if lat is None or lon is None:
        c_city = str(candidate.get("city") or "").strip().lower()
        city_roads = [r for r in roads if str(r.get("city") or "").strip().lower() == c_city]
        if not city_roads:
            return None
        return round(
            max(float(r.get("freight_access_score") or 70.0) for r in city_roads), 2
        )

    origin = (float(lat), float(lon))
    best = None
    for road in roads:
        pts = [
            (float(road["start_lat"]), float(road["start_lon"])),
            (float(road["end_lat"]), float(road["end_lon"])),
        ]
        dist = min(_dist_km(origin, pt) for pt in pts)
        score = float(road.get("freight_access_score") or 75.0)
        prox = 100.0 / (1.0 + dist / 15.0)
        combined = round(0.7 * prox + 0.3 * score, 2)
        if best is None or combined > best:
            best = combined
    return best


def _market_proximity_score(candidate: dict, population: list[dict]) -> float | None:
    if not population:
        return None
    total_pop = sum(max(0, int(row.get("population") or 0)) for row in population)
    if total_pop <= 0:
        return None
    lat = candidate.get("latitude")
    lon = candidate.get("longitude")
    if lat is not None and lon is not None:
        origin = (float(lat), float(lon))
        near = sum(
            int(row["population"])
            for row in population
            if row.get("latitude") is not None
            and row.get("longitude") is not None
            and _dist_km(origin, (float(row["latitude"]), float(row["longitude"]))) <= 120.0
        )
        return round(min(100.0, 100.0 * near / total_pop), 2)

    c_city = str(candidate.get("city") or "").strip().lower()
    city_pop = sum(
        int(row["population"])
        for row in population
        if str(row.get("city") or "").strip().lower() == c_city
    )
    return round(min(100.0, 100.0 * city_pop / total_pop), 2)


def match_sites(state: CostEvaluationState):
    land_parcels = state["land_parcels"]
    roads = state["roads"]
    population = state["population"]
    matched = []
    for candidate in state["candidates"]:
        parcel = (
            candidate["_standalone_parcel"]
            if candidate.get("_standalone_parcel") is not None
            else match_land_parcel.invoke(
                {"candidate": candidate, "land_parcels": land_parcels}
            )
        )
        connectivity = candidate.get("connectivity_score")
        if connectivity is None:
            connectivity = _nearest_road_score(candidate, roads)
        market = _market_proximity_score(candidate, population)
        matched.append(
            {
                "candidate": candidate,
                "parcel": parcel,
                "connectivity_score": round(float(connectivity), 2)
                if connectivity is not None
                else None,
                "market_score": market,
            }
        )
    return {"matched": matched}


def estimate_costs(state: CostEvaluationState):
    target_area = max(1, int(state["target_area_m2"]))
    estimated = []
    for entry in state["matched"]:
        parcel = entry["parcel"]
        if parcel is None:
            estimated.append(
                {
                    **entry,
                    "land_availability": "Unavailable",
                    "land_area_m2": None,
                    "zoning": None,
                    "site_code": None,
                    "land_location": None,
                    "land_price_inr_sqm": None,
                    "rental_cost_inr_sqm_month": None,
                    "monthly_rental_cost_inr": None,
                    "establishment_cost_inr": None,
                    "operating_cost_inr": None,
                    "area_score": None,
                }
            )
            continue

        area = float(parcel["available_area_m2"])
        land_rate = float(parcel["land_cost_inr_sqm"])
        rental_rate = float(parcel["rental_cost_inr_sqm_month"])
        zoning = str(parcel.get("zoning") or "Industrial")
        capex_mult = ZONING_CAPEX_MULT.get(zoning, 1.0)
        opex_mult = ZONING_OPEX_MULT.get(zoning, 1.0)

        eval_area = float(target_area)
        monthly_rental = round(rental_rate * eval_area, 2)
        annual_rental = monthly_rental * 12.0
        establishment = round(
            (land_rate + FITOUT_COST_PER_SQM * capex_mult) * eval_area, 2
        )
        operating = round(
            annual_rental + ANNUAL_OPEX_PER_SQM * opex_mult * eval_area, 2
        )

        if area <= 0:
            availability = "Unavailable"
            area_ratio = 0.0
        elif area < target_area:
            availability = "Limited area"
            area_ratio = area / float(target_area)
        else:
            availability = "Available"
            area_ratio = 1.0

        zoning_bonus = ZONING_SCORES.get(zoning, 80.0)
        area_score = round(0.75 * (100.0 * area_ratio) + 0.25 * zoning_bonus, 2)

        estimated.append(
            {
                **entry,
                "land_availability": availability,
                "land_area_m2": round(area, 2),
                "zoning": zoning,
                "site_code": parcel.get("site_code"),
                "land_location": parcel.get("land_location"),
                "land_price_inr_sqm": round(land_rate, 2),
                "rental_cost_inr_sqm_month": round(rental_rate, 2),
                "monthly_rental_cost_inr": monthly_rental,
                "establishment_cost_inr": establishment,
                "operating_cost_inr": operating,
                "area_score": area_score,
            }
        )
    return {"estimated": estimated}


def evaluate_suitability(state: CostEvaluationState):
    target_area = max(1, int(state["target_area_m2"]))
    est_rows = state["estimated"]
    valid_costs = [
        r for r in est_rows if r["establishment_cost_inr"] is not None
    ]
    min_est = (
        min(r["establishment_cost_inr"] for r in valid_costs) if valid_costs else None
    )
    min_opex = (
        min(r["operating_cost_inr"] for r in valid_costs) if valid_costs else None
    )

    sites = []
    for r in est_rows:
        cand = r["candidate"]
        est = r["establishment_cost_inr"]
        opex = r["operating_cost_inr"]

        if est is not None and opex is not None:
            est_per_sqm = est / float(target_area)
            opex_per_sqm = opex / float(target_area)
            bench_est_score = 100.0 / (
                1.0 + max(0.0, est_per_sqm) / BENCHMARK_ESTABLISHMENT_PER_SQM
            )
            bench_opex_score = 100.0 / (
                1.0 + max(0.0, opex_per_sqm) / BENCHMARK_ANNUAL_OPEX_PER_SQM
            )
            rel_est_score = (
                100.0 * (min_est / est) if min_est and est > 0 else 100.0
            )
            rel_opex_score = (
                100.0 * (min_opex / opex) if min_opex and opex > 0 else 100.0
            )
            capex_score = 0.5 * bench_est_score + 0.5 * rel_est_score
            opex_score = 0.5 * bench_opex_score + 0.5 * rel_opex_score
            cost_score = round(0.55 * capex_score + 0.45 * opex_score, 2)
        else:
            cost_score = None

        weighted_parts = []
        if cost_score is not None:
            weighted_parts.append((0.45, cost_score))
        if r["area_score"] is not None:
            weighted_parts.append((0.20, r["area_score"]))
        if r["connectivity_score"] is not None:
            weighted_parts.append((0.20, r["connectivity_score"]))
        if r["market_score"] is not None:
            weighted_parts.append((0.15, r["market_score"]))

        total_w = sum(w for w, _ in weighted_parts)
        suitability_score = (
            round(sum(w * val for w, val in weighted_parts) / total_w, 2)
            if total_w > 0
            else None
        )

        if cost_score is None or suitability_score is None:
            eval_status = "Needs land data"
        elif r["land_availability"] == "Limited area":
            eval_status = "Constrained"
        elif suitability_score >= 78:
            eval_status = "Recommended"
        elif suitability_score >= 62:
            eval_status = "Suitable"
        elif suitability_score >= 45:
            eval_status = "Moderate"
        else:
            eval_status = "High cost"

        sites.append(
            {
                "candidate_id": cand["id"],
                "candidate_name": cand["region_name"],
                "region_code": cand["region_code"],
                "city": cand["city"],
                "latitude": cand.get("latitude"),
                "longitude": cand.get("longitude"),
                "site_code": r["site_code"],
                "land_location": r["land_location"],
                "zoning": r["zoning"],
                "land_availability": r["land_availability"],
                "land_area_m2": r["land_area_m2"],
                "land_price_inr_sqm": r["land_price_inr_sqm"],
                "rental_cost_inr_sqm_month": r["rental_cost_inr_sqm_month"],
                "monthly_rental_cost_inr": r["monthly_rental_cost_inr"],
                "establishment_cost_inr": est,
                "operating_cost_inr": opex,
                "cost_score": cost_score,
                "area_score": r["area_score"],
                "connectivity_score": r["connectivity_score"],
                "market_score": r["market_score"],
                "suitability_score": suitability_score,
                "evaluation_status": eval_status,
            }
        )

    sites.sort(
        key=lambda s: (
            s["suitability_score"] is None,
            -(s["suitability_score"] or 0.0),
            s["establishment_cost_inr"]
            if s["establishment_cost_inr"] is not None
            else 1e15,
            s["candidate_id"],
        )
    )

    evaluated = [s for s in sites if s["establishment_cost_inr"] is not None]
    avg_land = (
        round(
            sum(s["land_price_inr_sqm"] for s in evaluated) / len(evaluated),
            2,
        )
        if evaluated
        else None
    )
    avg_rental = (
        round(
            sum(s["rental_cost_inr_sqm_month"] for s in evaluated) / len(evaluated),
            2,
        )
        if evaluated
        else None
    )
    lowest_site = (
        min(
            evaluated,
            key=lambda s: (
                s["establishment_cost_inr"] + s["operating_cost_inr"],
                s["candidate_id"],
            ),
        )
        if evaluated
        else None
    )
    best_site = (
        max(
            [s for s in sites if s["suitability_score"] is not None],
            key=lambda s: (s["suitability_score"], -s["candidate_id"]),
        )
        if any(s["suitability_score"] is not None for s in sites)
        else None
    )

    summary = {
        "evaluated_count": len(evaluated),
        "total_candidates": len(sites),
        "avg_land_cost_inr_sqm": avg_land,
        "avg_rental_cost_inr_sqm_month": avg_rental,
        "lowest_cost_location": (
            {
                "candidate_id": lowest_site["candidate_id"],
                "candidate_name": lowest_site["candidate_name"],
                "city": lowest_site["city"],
                "establishment_cost_inr": lowest_site["establishment_cost_inr"],
                "operating_cost_inr": lowest_site["operating_cost_inr"],
            }
            if lowest_site
            else None
        ),
        "highest_suitability_location": (
            {
                "candidate_id": best_site["candidate_id"],
                "candidate_name": best_site["candidate_name"],
                "city": best_site["city"],
                "suitability_score": best_site["suitability_score"],
                "evaluation_status": best_site["evaluation_status"],
            }
            if best_site
            else None
        ),
    }
    return {"sites": sites, "summary": summary}


graph = StateGraph(CostEvaluationState)
graph.add_node("match", match_sites)
graph.add_node("costs", estimate_costs)
graph.add_node("score", evaluate_suitability)
graph.add_edge(START, "match")
graph.add_edge("match", "costs")
graph.add_edge("costs", "score")
graph.add_edge("score", END)
agent = graph.compile()


def analyze(
    candidates: list[dict],
    land_parcels: list[dict],
    roads: list[dict],
    population: list[dict],
    target_area_m2: int,
) -> dict:
    state = agent.invoke(
        {
            "candidates": candidates,
            "land_parcels": land_parcels,
            "roads": roads,
            "population": population,
            "target_area_m2": target_area_m2,
        }
    )
    return {"sites": state["sites"], "summary": state["summary"]}
