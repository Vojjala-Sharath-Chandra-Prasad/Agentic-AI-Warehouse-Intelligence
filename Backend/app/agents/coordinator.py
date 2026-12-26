"""LangGraph multi-agent coordinator orchestrating Population, Demand, Accessibility, Cost, and Gemini synthesis."""

import json
import time
from datetime import datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import accessibility, cost_evaluation, population
from app.agents.llm import generate_agent_insight, valid_explanation
from app.config import settings
from app.database.repositories.operations import IST
from app.forecasting.demand import forecast as forecast_demand

DEFAULT_WEIGHTS = {
    "population": 25,
    "demand": 30,
    "accessibility": 20,
    "cost": 15,
    "land_suitability": 10,
}

AGENT_DEFINITIONS = [
    ("population", "Population Analysis Agent"),
    ("demand", "Demand Forecasting Agent"),
    ("accessibility", "Accessibility Analysis Agent"),
    ("cost", "Cost and Location Evaluation Agent"),
    ("coordinator", "Coordinator Agent"),
]


class CoordinatorState(TypedDict, total=False):
    candidates: list[dict]
    population_rows: list[dict]
    orders: list[dict]
    products: list[dict]
    customers: list[dict]
    roads: list[dict]
    land_parcels: list[dict]
    request_context: dict
    weights: dict
    statuses: dict[str, dict]
    population_by_id: dict[int, dict]
    demand_info: dict
    accessibility_by_id: dict[int, dict]
    cost_by_id: dict[int, dict]
    recommendations: list[dict]
    summary: dict
    run_status: str


def _elapsed_ms(start_ns: int) -> int:
    return max(1, int((time.perf_counter_ns() - start_ns) / 1_000_000))


def _init_statuses() -> dict[str, dict]:
    return {
        key: {
            "key": key,
            "name": label,
            "status": "Pending",
            "duration_ms": None,
            "summary": "Waiting in queue",
            "details": None,
        }
        for key, label in AGENT_DEFINITIONS
    }


def run_population_agent(state: CoordinatorState):
    t0 = time.perf_counter_ns()
    statuses = {**state.get("statuses", _init_statuses())}
    candidates = state["candidates"]
    pop_rows = state["population_rows"]
    with_coords = [
        c for c in candidates if c.get("latitude") is not None and c.get("longitude") is not None
    ]
    if not with_coords or not pop_rows:
        statuses["population"] = {
            "key": "population",
            "name": "Population Analysis Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": "No population density records or candidate coordinates to score.",
            "details": {
                "regions_evaluated": len(pop_rows),
                "candidates_scored": 0,
            },
        }
        return {"statuses": statuses, "population_by_id": {}}

    try:
        res = population.analyze(
            {"population": pop_rows, "candidates": with_coords},
            radius_km=30,
            resolution=settings.H3_RESOLUTION,
        )
        by_id = {site["candidate_id"]: site for site in res["sites"]}
        scored_count = sum(1 for s in res["sites"] if s.get("population_score") is not None)
        statuses["population"] = {
            "key": "population",
            "name": "Population Analysis Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": f"Indexed {len(res['cells'])} H3 cells across {len(pop_rows)} population zones; scored {scored_count}/{len(with_coords)} candidates.",
            "details": {
                "h3_cells": len(res["cells"]),
                "regions_evaluated": len(pop_rows),
                "candidates_scored": scored_count,
            },
        }
        return {"statuses": statuses, "population_by_id": by_id}
    except (ValueError, KeyError, TypeError, ZeroDivisionError, RuntimeError) as exc:
        statuses["population"] = {
            "key": "population",
            "name": "Population Analysis Agent",
            "status": "Failed",
            "duration_ms": _elapsed_ms(t0),
            "summary": f"Population agent error: {type(exc).__name__}",
            "details": None,
        }
        return {"statuses": statuses, "population_by_id": {}}


def run_demand_agent(state: CoordinatorState):
    t0 = time.perf_counter_ns()
    statuses = {**state.get("statuses", _init_statuses())}
    orders = state["orders"]
    products = state["products"]
    if not orders:
        statuses["demand"] = {
            "key": "demand",
            "name": "Demand Forecasting Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": "No order history records available for regional demand scoring.",
            "details": {"orders": 0, "predicted": None},
        }
        return {"statuses": statuses, "demand_info": {"region_scores": {}, "report": None}}

    try:
        today_ist = (datetime.now() + IST).date()
        report = forecast_demand(
            orders, catalog=products, period="90d", horizon=30, today=today_ist
        )
        if report["orders"] == 0:
            report = forecast_demand(
                orders, catalog=products, period="1y", horizon=30, today=today_ist
            )

        regions = report.get("regions") or []
        use_pred = report["predicted"] is not None
        peak = max(
            (
                float(r["predicted"] if use_pred and r.get("predicted") is not None else r["quantity"])
                for r in regions
            ),
            default=0.0,
        )
        region_scores = {}
        for r in regions:
            val = float(
                r["predicted"] if use_pred and r.get("predicted") is not None else r["quantity"]
            )
            region_scores[r["name"].strip().lower()] = round(
                100.0 * val / peak, 2
            ) if peak > 0 else 0.0

        statuses["demand"] = {
            "key": "demand",
            "name": "Demand Forecasting Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": (
                f"Evaluated {report['orders']} orders ({report['status']}); "
                + (
                    f"predicted {report['predicted']} units over 30d."
                    if report["predicted"] is not None
                    else f"ranked {len(regions)} delivery regions by historical demand."
                )
            ),
            "details": {
                "orders": report["orders"],
                "forecast_status": report["status"],
                "predicted_30d": report["predicted"],
                "top_region": report["highest"]["name"] if report.get("highest") else None,
            },
        }
        return {
            "statuses": statuses,
            "demand_info": {"region_scores": region_scores, "report": report},
        }
    except (ValueError, KeyError, TypeError, ZeroDivisionError, RuntimeError) as exc:
        statuses["demand"] = {
            "key": "demand",
            "name": "Demand Forecasting Agent",
            "status": "Failed",
            "duration_ms": _elapsed_ms(t0),
            "summary": f"Demand agent error: {type(exc).__name__}",
            "details": None,
        }
        return {"statuses": statuses, "demand_info": {"region_scores": {}, "report": None}}


def run_accessibility_agent(state: CoordinatorState):
    t0 = time.perf_counter_ns()
    statuses = {**state.get("statuses", _init_statuses())}
    with_coords = [
        c
        for c in state["candidates"]
        if c.get("latitude") is not None and c.get("longitude") is not None
    ]
    customers = state["customers"]
    roads = state["roads"]
    if not with_coords:
        statuses["accessibility"] = {
            "key": "accessibility",
            "name": "Accessibility Analysis Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": "Candidate coordinates missing for road-network routing.",
            "details": {"routes": 0, "roads": len(roads)},
        }
        return {"statuses": statuses, "accessibility_by_id": {}}

    try:
        res = accessibility.analyze(
            with_coords, customers, roads, max_time_min=120
        )
        by_id = {site["candidate_id"]: site for site in res["sites"]}
        statuses["accessibility"] = {
            "key": "accessibility",
            "name": "Accessibility Analysis Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": (
                f"Evaluated {len(with_coords)} candidates across {len(roads)} roads "
                f"and {len(customers)} customer regions ({len(res['routes'])} routes)."
            ),
            "details": {
                "roads": len(roads),
                "customers": len(customers),
                "routes": len(res["routes"]),
            },
        }
        return {"statuses": statuses, "accessibility_by_id": by_id}
    except (ValueError, KeyError, TypeError, ZeroDivisionError, RuntimeError) as exc:
        statuses["accessibility"] = {
            "key": "accessibility",
            "name": "Accessibility Analysis Agent",
            "status": "Failed",
            "duration_ms": _elapsed_ms(t0),
            "summary": f"Accessibility agent error: {type(exc).__name__}",
            "details": None,
        }
        return {"statuses": statuses, "accessibility_by_id": {}}


def run_cost_agent(state: CoordinatorState):
    t0 = time.perf_counter_ns()
    statuses = {**state.get("statuses", _init_statuses())}
    req = state["request_context"]
    target_area = max(1, round(float(req.get("required_capacity_m2") or 5000)))
    candidates = state["candidates"]
    if not candidates:
        statuses["cost"] = {
            "key": "cost",
            "name": "Cost and Location Evaluation Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": "No candidate locations available for cost & land suitability scoring.",
            "details": {"evaluated_count": 0},
        }
        return {"statuses": statuses, "cost_by_id": {}}

    try:
        res = cost_evaluation.analyze(
            candidates,
            state["land_parcels"],
            state["roads"],
            state["population_rows"],
            target_area_m2=target_area,
        )
        by_id = {site["candidate_id"]: site for site in res["sites"]}
        summary = res["summary"]
        statuses["cost"] = {
            "key": "cost",
            "name": "Cost and Location Evaluation Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": (
                f"Evaluated {summary['evaluated_count']}/{summary['total_candidates']} "
                f"candidates for {target_area:,} m² target footprint (INR ₹)."
            ),
            "details": {
                "evaluated_count": summary["evaluated_count"],
                "target_area_m2": target_area,
                "avg_land_cost_inr_sqm": summary["avg_land_cost_inr_sqm"],
            },
        }
        return {"statuses": statuses, "cost_by_id": by_id}
    except (ValueError, KeyError, TypeError, ZeroDivisionError, RuntimeError) as exc:
        statuses["cost"] = {
            "key": "cost",
            "name": "Cost and Location Evaluation Agent",
            "status": "Failed",
            "duration_ms": _elapsed_ms(t0),
            "summary": f"Cost evaluation agent error: {type(exc).__name__}",
            "details": None,
        }
        return {"statuses": statuses, "cost_by_id": {}}


def _match_demand_score(city: str, region_scores: dict[str, float]) -> float | None:
    if not region_scores:
        return None
    target = (city or "").strip().lower()
    if target in region_scores:
        return region_scores[target]
    for name, score in region_scores.items():
        if target and (target in name or name in target):
            return score
    # Non-matching cities receive bounded baseline regional demand signal if network orders exist
    return round(min(40.0, sum(region_scores.values()) / max(1, len(region_scores)) * 0.5), 2)


def _inr_str(amount: float | None) -> str:
    if amount is None:
        return "Unavailable"
    if amount >= 1e7:
        return f"₹{amount / 1e7:.2f} Cr"
    if amount >= 1e5:
        return f"₹{amount / 1e5:.2f} L"
    return f"₹{round(amount):,}"


def _deterministic_explanation(site: dict, req: dict) -> dict:
    preferred_city = (req.get("preferred_region") or "").strip().lower()
    city_match = preferred_city and (
        preferred_city in site["city"].lower() or site["city"].lower() in preferred_city
    )
    advantages = []
    if city_match:
        advantages.append(f"Located in requested region ({req['preferred_region']}).")
    if site["population_score"] is not None and site["population_score"] >= 60:
        advantages.append(
            f"Strong local catchment coverage (Population score {site['population_score']}/100)."
        )
    if site["accessibility_score"] is not None and site["accessibility_score"] >= 60:
        advantages.append(
            f"Strong freight access ({site['accessibility_score']}/100 accessibility score)."
        )
    if site["land_availability"] == "Available":
        advantages.append(
            f"Meets required area ({site['land_area_m2']:,.0f} m² available, {site['zoning'] or 'Industrial'})."
        )
    if not advantages:
        advantages.append(
            f"Achieved overall composite score {site['overall_score']}/100 under configured weights."
        )

    budget = req.get("preferred_budget_inr")
    est = site["estimated_establishment_cost_inr"]
    opex = site["estimated_operating_cost_inr"]
    if est is not None and budget is not None:
        within = est <= float(budget)
        cost_text = (
            f"Estimated CapEx {_inr_str(est)} and annual OpEx {_inr_str(opex)} — "
            + (
                f"within preferred budget of {_inr_str(float(budget))}."
                if within
                else f"exceeds preferred budget of {_inr_str(float(budget))}."
            )
        )
    elif est is not None:
        cost_text = f"Estimated CapEx {_inr_str(est)}, annual OpEx {_inr_str(opex)}, cost score {site['cost_score']}/100."
    else:
        cost_text = "Matching land and rental cost records were not found for this city."

    if site.get("google_drive_distance_km") is not None:
        acc_text = (
            f"Google Routes API v2 estimates {site['google_drive_distance_km']} km driving distance "
            f"({site['google_drive_duration_min']} min) from the target region"
            + (
                f", nearest highway corridor {site['nearest_highway']}."
                if site.get("nearest_highway")
                else "."
            )
        )
    elif site["avg_distance_km"] is not None:
        acc_text = (
            f"Average customer distance {site['avg_distance_km']} km "
            f"({site['avg_travel_time_min']} min avg travel time)"
            + (
                f", nearest corridor {site['nearest_highway']}."
                if site.get("nearest_highway")
                else "."
            )
        )
    elif site["accessibility_score"] is not None:
        acc_text = f"Accessibility score {site['accessibility_score']}/100 based on uploaded road network."
    else:
        acc_text = "Customer routes or road network records are incomplete for this site."

    if site.get("nearby_logistics_parks"):
        advantages.append(
            f"{len(site['nearby_logistics_parks'])} nearby logistics parks verified via Google Places."
        )

    if site["demand_score"] is not None:
        dem_text = f"Regional demand index scored {site['demand_score']}/100 from historical and forecasted order flows."
    else:
        dem_text = "Order history is insufficient to compute regional demand elasticity."

    limitations = []
    for label, val in (
        ("Population coverage", site["population_score"]),
        ("Customer demand forecast", site["demand_score"]),
        ("Road accessibility", site["accessibility_score"]),
        ("Land/cost records", site["cost_score"]),
    ):
        if val is None:
            limitations.append(f"Missing {label} input data (scored as 0 in composite).")
    if site["land_availability"] == "Limited area":
        limitations.append(
            f"Available land ({site['land_area_m2']:,.0f} m²) is below requested capacity ({req.get('required_capacity_m2') or 5000:,.0f} m²)."
        )
    if est is not None and budget is not None and est > float(budget):
        limitations.append("Estimated establishment CapEx exceeds preferred budget.")
    if not limitations:
        limitations.append("Verify final on-site lease terms and utility hookups prior to signing.")

    why = (
        f"Ranked #{site['rank']} with {site['overall_score']}/100 overall weighted score across "
        f"Population ({site['population_score'] or 0}), Demand ({site['demand_score'] or 0}), "
        f"Accessibility ({site['accessibility_score'] or 0}), Cost ({site['cost_score'] or 0}), "
        f"and Land Suitability ({site['land_suitability_score'] or 0})."
    )
    return {
        "why_recommended": why,
        "advantages": advantages,
        "cost_considerations": cost_text,
        "accessibility_advantages": acc_text,
        "demand_potential": dem_text,
        "limitations": limitations,
        "ai_powered": False,
        "ai_provider": "deterministic",
        "ai_model": None,
    }


def _enrich_top_with_gemini(
    top: dict, runners: list[dict], req: dict, fallback: dict
) -> dict:
    payload = {
        "requirements": {
            "preferred_region": req.get("preferred_region"),
            "required_capacity_m2": req.get("required_capacity_m2"),
            "product_category": req.get("product_category"),
            "preferred_budget_inr": req.get("preferred_budget_inr"),
        },
        "top_candidate": {
            "location": top["location_name"],
            "city": top["city"],
            "overall_score": top["overall_score"],
            "population_score": top["population_score"],
            "demand_score": top["demand_score"],
            "accessibility_score": top["accessibility_score"],
            "cost_score": top["cost_score"],
            "land_suitability_score": top["land_suitability_score"],
            "establishment_cost_inr": top["estimated_establishment_cost_inr"],
            "operating_cost_inr": top["estimated_operating_cost_inr"],
            "land_availability": top["land_availability"],
            "google_drive_distance_km": top.get("google_drive_distance_km"),
            "google_drive_duration_min": top.get("google_drive_duration_min"),
            "nearby_logistics_parks_count": len(top.get("nearby_logistics_parks") or []),
        },
        "alternatives": [
            {
                "rank": r["rank"],
                "location": r["location_name"],
                "city": r["city"],
                "overall_score": r["overall_score"],
            }
            for r in runners[:3]
        ],
    }
    prompt = (
        "You are a warehouse supply-chain coordinator agent. Using ONLY the verified quantitative metrics below "
        "(do not invent any numbers or claims), return strict JSON with keys: "
        '"why_recommended" (1-2 sentences), "advantages" (list of 2-3 short strings), '
        '"cost_considerations" (1 sentence), "accessibility_advantages" (1 sentence), '
        '"demand_potential" (1 sentence), "limitations" (list of 1-2 short strings). '
        f"Data: {json.dumps(payload)}"
    )
    raw = generate_agent_insight(prompt)
    if not raw:
        return fallback
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = "\n".join(
            line for line in cleaned.splitlines() if not line.strip().startswith("```")
        ).strip()
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        return fallback
    if not valid_explanation(parsed, "why_recommended", ("advantages", "limitations")):
        return fallback
    return {
        "why_recommended": parsed["why_recommended"].strip() or fallback["why_recommended"],
        "advantages": [
            str(x).strip() for x in parsed.get("advantages", []) if str(x).strip()
        ]
        or fallback["advantages"],
        "cost_considerations": str(
            parsed.get("cost_considerations") or fallback["cost_considerations"]
        ).strip(),
        "accessibility_advantages": str(
            parsed.get("accessibility_advantages")
            or fallback["accessibility_advantages"]
        ).strip(),
        "demand_potential": str(
            parsed.get("demand_potential") or fallback["demand_potential"]
        ).strip(),
        "limitations": [
            str(x).strip() for x in parsed.get("limitations", []) if str(x).strip()
        ]
        or fallback["limitations"],
        "ai_powered": True,
        "ai_provider": "gemini",
        "ai_model": settings.GEMINI_MODEL,
    }


def _enrich_with_google_maps(rows: list[dict], req: dict) -> dict:
    """Enrich top candidates using Google Places API (New) and Google Routes API."""
    from app.services import google_maps

    if not rows or not google_maps.is_configured():
        return {"enabled": False, "provider": "google_maps", "origin": None, "services_used": []}

    services_used: set[str] = set()
    origin_info = None
    region = str(req.get("preferred_region") or "").strip()
    if region:
        origin_info = google_maps.find_place(f"{region}, India")
        if origin_info:
            services_used.add("places_new")

    for row in rows[:3]:
        if row.get("latitude") is None or row.get("longitude") is None:
            continue
        dest = (float(row["latitude"]), float(row["longitude"]))
        if origin_info:
            route = google_maps.compute_route(
                (origin_info["latitude"], origin_info["longitude"]), dest
            )
            if route:
                row["google_drive_distance_km"] = route["distance_km"]
                row["google_drive_duration_min"] = route["travel_time_min"]
                row["route_path"] = route["path"]
                row["routing_source"] = route["source"]
                services_used.add("routes")
        query_city = row.get("city") or region or "India"
        parks = google_maps.search_nearby_places(
            f"warehouse logistics park {query_city}",
            latitude=dest[0],
            longitude=dest[1],
            radius_m=20000.0,
            max_results=5,
        )
        if parks:
            row["nearby_logistics_parks"] = parks
            services_used.add("places_new")

    return {
        "enabled": True,
        "provider": "google_maps",
        "origin": origin_info,
        "services_used": sorted(services_used),
    }


def score_recommendations(
    candidates: list[dict],
    weights: dict,
    req: dict,
    pop_map: dict,
    region_scores: dict,
    acc_map: dict,
    cost_map: dict,
    *,
    allow_gemini: bool = True,
    allow_google_maps: bool = False,
) -> list[dict]:
    rows = []
    preferred = (req.get("preferred_region") or "").strip().lower()
    for cand in candidates:
        cid = cand["id"]
        city = str(cand.get("city") or "")
        pop_entry = pop_map.get(cid)
        acc_entry = acc_map.get(cid)
        cost_entry = cost_map.get(cid)

        pop_score = pop_entry.get("population_score") if pop_entry else None
        dem_score = _match_demand_score(city, region_scores)
        acc_score = acc_entry.get("accessibility_score") if acc_entry else None
        cost_score = cost_entry.get("cost_score") if cost_entry else None
        land_score = cost_entry.get("area_score") if cost_entry else None

        overall = round(
            (
                weights["population"] * (pop_score or 0.0)
                + weights["demand"] * (dem_score or 0.0)
                + weights["accessibility"] * (acc_score or 0.0)
                + weights["cost"] * (cost_score or 0.0)
                + weights["land_suitability"] * (land_score or 0.0)
            )
            / 100.0,
            2,
        )
        city_match = bool(
            preferred and (preferred in city.lower() or city.lower() in preferred)
        )
        rows.append(
            {
                "candidate_id": cid,
                "location_name": cand.get("region_name") or cand.get("name") or f"Site #{cid}",
                "region_code": cand.get("region_code") or f"SITE-{cid}",
                "city": city,
                "latitude": cand.get("latitude"),
                "longitude": cand.get("longitude"),
                "population_score": pop_score,
                "demand_score": dem_score,
                "accessibility_score": acc_score,
                "cost_score": cost_score,
                "land_suitability_score": land_score,
                "overall_score": overall,
                "covered_population": pop_entry.get("covered_population") if pop_entry else None,
                "avg_distance_km": acc_entry.get("avg_distance_km") if acc_entry else None,
                "avg_travel_time_min": acc_entry.get("avg_travel_time_min") if acc_entry else None,
                "nearest_highway": (
                    acc_entry["nearest_highway"]["road_name"]
                    if acc_entry and acc_entry.get("nearest_highway")
                    else None
                ),
                "land_availability": cost_entry.get("land_availability") if cost_entry else "Unavailable",
                "land_area_m2": cost_entry.get("land_area_m2") if cost_entry else None,
                "zoning": cost_entry.get("zoning") if cost_entry else None,
                "estimated_establishment_cost_inr": (
                    cost_entry.get("establishment_cost_inr") if cost_entry else None
                ),
                "estimated_operating_cost_inr": (
                    cost_entry.get("operating_cost_inr") if cost_entry else None
                ),
                "evaluation_status": cost_entry.get("evaluation_status") if cost_entry else "Partial",
                "_city_match": city_match,
            }
        )

    rows.sort(
        key=lambda r: (
            -r["overall_score"],
            not r["_city_match"],
            -(r["cost_score"] or 0.0),
            r["candidate_id"],
        )
    )
    for idx, row in enumerate(rows, start=1):
        row["rank"] = idx
        row.pop("_city_match", None)

    if allow_google_maps:
        _enrich_with_google_maps(rows, req)

    for row in rows:
        row["explanation"] = _deterministic_explanation(row, req)

    if rows and allow_gemini:
        rows[0]["explanation"] = _enrich_top_with_gemini(
            rows[0], rows[1:], req, rows[0]["explanation"]
        )
    return rows


def run_coordinator_agent(state: CoordinatorState):
    t0 = time.perf_counter_ns()
    statuses = {**state.get("statuses", _init_statuses())}
    candidates = state["candidates"]
    weights = state["weights"]
    req = state["request_context"]

    if not candidates:
        statuses["coordinator"] = {
            "key": "coordinator",
            "name": "Coordinator Agent",
            "status": "Completed",
            "duration_ms": _elapsed_ms(t0),
            "summary": "No candidate locations or provider facilities found to rank.",
            "details": {"ranked_count": 0},
        }
        return {
            "statuses": statuses,
            "recommendations": [],
            "run_status": "Needs data",
            "summary": {
                **req,
                "total_candidates": 0,
                "top_location": None,
                "ai_provider": "gemini" if settings.gemini_key else "deterministic",
                "ai_model": settings.GEMINI_MODEL if settings.gemini_key else None,
            },
        }

    ranked = score_recommendations(
        candidates,
        weights,
        req,
        state.get("population_by_id") or {},
        (state.get("demand_info") or {}).get("region_scores") or {},
        state.get("accessibility_by_id") or {},
        state.get("cost_by_id") or {},
        allow_gemini=False,
        allow_google_maps=False,
    )
    maps_platform = _enrich_with_google_maps(ranked, req)
    if ranked:
        for row in ranked:
            row["explanation"] = _deterministic_explanation(row, req)
        ranked[0]["explanation"] = _enrich_top_with_gemini(
            ranked[0], ranked[1:], req, ranked[0]["explanation"]
        )
    top = ranked[0]
    ai_used = bool(top["explanation"].get("ai_powered"))
    statuses["coordinator"] = {
        "key": "coordinator",
        "name": "Coordinator Agent",
        "status": "Completed",
        "duration_ms": _elapsed_ms(t0),
        "summary": (
            f"Ranked {len(ranked)} locations. Top choice: {top['location_name']} "
            f"({top['city']}) with {top['overall_score']}/100 overall score"
            + (
                f" · Google Maps ({', '.join(maps_platform['services_used'])})"
                if maps_platform.get("services_used")
                else ""
            )
            + (" · Gemini explanation generated." if ai_used else ".")
        ),
        "details": {
            "ranked_count": len(ranked),
            "top_location": top["location_name"],
            "top_score": top["overall_score"],
            "ai_powered": ai_used,
            "maps_platform": maps_platform["provider"],
        },
    }
    return {
        "statuses": statuses,
        "recommendations": ranked,
        "run_status": "Completed",
        "summary": {
            **req,
            "total_candidates": len(ranked),
            "top_location": {
                "candidate_id": top["candidate_id"],
                "location_name": top["location_name"],
                "city": top["city"],
                "overall_score": top["overall_score"],
            },
            "ai_provider": top["explanation"]["ai_provider"],
            "ai_model": top["explanation"]["ai_model"],
            "maps_platform": maps_platform,
        },
    }


def reweight_recommendations(recommendations: list[dict], weights: dict, req: dict) -> dict:
    """Recompute weighted overall scores & ranks cleanly when weights are adjusted."""
    updated = []
    preferred = (req.get("preferred_region") or "").strip().lower()
    for item in recommendations:
        overall = round(
            (
                weights["population"] * (item.get("population_score") or 0.0)
                + weights["demand"] * (item.get("demand_score") or 0.0)
                + weights["accessibility"] * (item.get("accessibility_score") or 0.0)
                + weights["cost"] * (item.get("cost_score") or 0.0)
                + weights["land_suitability"] * (item.get("land_suitability_score") or 0.0)
            )
            / 100.0,
            2,
        )
        city = item.get("city") or ""
        city_match = bool(
            preferred and (preferred in city.lower() or city.lower() in preferred)
        )
        updated.append({**item, "overall_score": overall, "_city_match": city_match})

    updated.sort(
        key=lambda r: (
            -r["overall_score"],
            not r["_city_match"],
            -(r.get("cost_score") or 0.0),
            r["candidate_id"],
        )
    )
    for idx, row in enumerate(updated, start=1):
        row["rank"] = idx
        row.pop("_city_match", None)
        det = _deterministic_explanation(row, req)
        if row.get("explanation", {}).get("ai_powered") and idx == 1:
            row["explanation"] = {
                **row["explanation"],
                "why_recommended": det["why_recommended"],
            }
        else:
            row["explanation"] = det
    top = updated[0] if updated else None
    return {
        "recommendations": updated,
        "top_location": (
            {
                "candidate_id": top["candidate_id"],
                "location_name": top["location_name"],
                "city": top["city"],
                "overall_score": top["overall_score"],
            }
            if top
            else None
        ),
    }


graph = StateGraph(CoordinatorState)
graph.add_node("population", run_population_agent)
graph.add_node("demand", run_demand_agent)
graph.add_node("accessibility", run_accessibility_agent)
graph.add_node("cost", run_cost_agent)
graph.add_node("coordinator", run_coordinator_agent)
graph.add_edge(START, "population")
graph.add_edge("population", "demand")
graph.add_edge("demand", "accessibility")
graph.add_edge("accessibility", "cost")
graph.add_edge("cost", "coordinator")
graph.add_edge("coordinator", END)
agent = graph.compile()


def analyze(inputs: dict, weights: dict, request_context: dict) -> dict:
    state = agent.invoke(
        {
            **inputs,
            "weights": weights,
            "request_context": request_context,
            "statuses": _init_statuses(),
        }
    )
    statuses_list = [state["statuses"][k] for k, _ in AGENT_DEFINITIONS]
    return {
        "status": state["run_status"],
        "weights": weights,
        "agent_statuses": statuses_list,
        "recommendations": state["recommendations"],
        "summary": state["summary"],
    }
