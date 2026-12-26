"""Deterministic population coverage. All coordinates and counts stay local."""

from typing import TypedDict

import h3
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph


class PopulationState(TypedDict, total=False):
    population: list[dict]
    candidates: list[dict]
    resolution: int
    radius_km: int
    cells: dict
    sites: list[dict]


@tool
def aggregate_cells(population: list[dict], resolution: int) -> dict:
    """Assign each population record once to its H3 cell and sum its residents."""
    cells = {}
    for region in population:
        key = h3.latlng_to_cell(region["latitude"], region["longitude"], resolution)
        cell = cells.setdefault(key, {"population": 0, "region_ids": []})
        cell["population"] += region["population"]
        cell["region_ids"].append(region["id"])
    return cells


def index_regions(state: PopulationState):
    return {
        "cells": aggregate_cells.invoke(
            {"population": state["population"], "resolution": state["resolution"]}
        )
    }


def measure_coverage(state: PopulationState):
    cells = state["cells"]
    centres = {key: h3.cell_to_latlng(key) for key in cells}
    sites = []
    for candidate in state["candidates"]:
        origin = candidate["latitude"], candidate["longitude"]
        covered = [
            key
            for key, point in centres.items()
            if h3.great_circle_distance(origin, point, unit="km") <= state["radius_km"]
        ]
        sites.append(
            {
                "candidate_id": candidate["id"],
                "h3_cell": h3.latlng_to_cell(*origin, state["resolution"]),
                "covered_cells": len(covered),
                "region_ids": [
                    rid for key in covered for rid in cells[key]["region_ids"]
                ],
                "covered_population": sum(cells[key]["population"] for key in covered)
                if covered
                else None,
            }
        )
    return {"sites": sites}


def score_coverage(state: PopulationState):
    total = sum(cell["population"] for cell in state["cells"].values())
    sites = []
    for site in state["sites"]:
        people = site["covered_population"]
        score = round(100 * people / total, 2) if people is not None and total else None
        sites.append({**site, "population_score": score})
    return {
        "sites": sorted(
            sites,
            key=lambda s: (
                s["population_score"] is None,
                -(s["population_score"] or 0),
                s["candidate_id"],
            ),
        )
    }


graph = StateGraph(PopulationState)
graph.add_node("aggregate", index_regions)
graph.add_node("coverage", measure_coverage)
graph.add_node("score", score_coverage)
graph.add_edge(START, "aggregate")
graph.add_edge("aggregate", "coverage")
graph.add_edge("coverage", "score")
graph.add_edge("score", END)
agent = graph.compile()


def analyze(inputs: dict, radius_km: int, resolution: int) -> dict:
    state = agent.invoke({**inputs, "resolution": resolution, "radius_km": radius_km})
    return {"cells": state["cells"], "sites": state["sites"]}
