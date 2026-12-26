"""Local, reproducible facility selection. No customer text goes to an external model."""

from typing import TypedDict

import h3
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from ortools.sat.python import cp_model

from app.config import settings
from app.geospatial.locations import CENTRES


class Plan(TypedDict):
    origin: str
    distance_weight: int
    sites: list[dict]
    winner: int
    use_google_maps: bool
    origin_coords: list[float] | None


@tool
def measure(origin: str, city: str) -> dict:
    """Measure straight-line distance between two city centres in India."""
    point = CENTRES[city]
    return {
        "coordinates": list(point),
        "cell": h3.latlng_to_cell(*point, settings.H3_RESOLUTION),
        "distance_km": round(
            h3.great_circle_distance(CENTRES[origin], point, unit="km"), 2
        ),
    }


def geo_agent(state: Plan):
    from app.services import google_maps

    use_gmaps = bool(state.get("use_google_maps")) and google_maps.is_configured()
    origin_coords = list(CENTRES[state["origin"]])
    if use_gmaps:
        origin_place = google_maps.find_place(f"{state['origin']}, India")
        if origin_place:
            origin_coords = [origin_place["latitude"], origin_place["longitude"]]

    enriched = []
    for site in state["sites"]:
        base = measure.invoke({"origin": state["origin"], "city": site["city"]})
        extra: dict = {"routing_source": "h3_straight_line"}
        if use_gmaps:
            site_geo = google_maps.find_place(f"{site['city']}, India")
            dest_coords = (
                [site_geo["latitude"], site_geo["longitude"]]
                if site_geo
                else base["coordinates"]
            )
            base["coordinates"] = dest_coords
            route = google_maps.compute_route(
                (origin_coords[0], origin_coords[1]),
                (dest_coords[0], dest_coords[1]),
            )
            if route:
                extra = {
                    "google_drive_km": route["distance_km"],
                    "google_drive_min": route["travel_time_min"],
                    "route_path": route["path"],
                    "routing_source": "google_routes",
                }
        enriched.append({**site, **base, **extra})
    return {"sites": enriched, "origin_coords": origin_coords}


def score_agent(state: Plan):
    # Half scores at 100 km from demand and 10 km from freight access.
    weight = state["distance_weight"] / 100
    sites = []
    for site in state["sites"]:
        proximity = round(100 / (1 + site["distance_km"] / 100), 2)
        access = round(100 / (1 + site["freight_km"] / 10), 2)
        score = round(weight * proximity + (1 - weight) * access, 2)
        sites.append({**site, "proximity": proximity, "access": access, "score": score})
    return {
        "sites": sorted(sites, key=lambda s: (-s["score"], s["distance_km"], s["id"]))
    }


def optimizer(state: Plan):
    model = cp_model.CpModel()
    sites = state["sites"]
    choices = [model.new_bool_var(f"site_{i}") for i in range(len(sites))]
    model.add_exactly_one(choices)
    for i, site in enumerate(sites):
        if not site["eligible"]:
            model.add(choices[i] == 0)
    # The rank breaks equal-score ties by distance and then by facility ID.
    model.maximize(
        sum(
            (round(site["score"] * 100) * len(sites) - i) * choices[i]
            for i, site in enumerate(sites)
        )
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = 2
    if solver.solve(model) != cp_model.OPTIMAL:
        return {"winner": -1}
    return {"winner": next(i for i, v in enumerate(choices) if solver.value(v))}


graph = StateGraph(Plan)
graph.add_node("geo", geo_agent)
graph.add_node("score", score_agent)
graph.add_node("optimize", optimizer)
graph.add_edge(START, "geo")
graph.add_edge("geo", "score")
graph.add_edge("score", "optimize")
graph.add_edge("optimize", END)
planner = graph.compile()


def recommend(origin, weight, sites, *, use_google_maps: bool = False):
    return planner.invoke(
        {
            "origin": origin,
            "distance_weight": weight,
            "sites": sites,
            "winner": -1,
            "use_google_maps": use_google_maps,
            "origin_coords": None,
        }
    )
