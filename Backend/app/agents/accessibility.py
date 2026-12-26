"""Deterministic road-network accessibility and routing analysis."""

import heapq
import math
from typing import TypedDict

import h3
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

ROAD_SPEEDS_KMH = {
    "Expressway": 80.0,
    "National Highway": 65.0,
    "State Highway": 50.0,
    "Arterial Freight Road": 38.0,
}
MAJOR_TYPES = {"Expressway", "National Highway"}
LOCAL_SPEED_KMH = 35.0
CONNECTOR_CIRCUITY = 1.25
LINK_RADIUS_KM = 15.0


class AccessibilityState(TypedDict, total=False):
    candidates: list[dict]
    customers: list[dict]
    roads: list[dict]
    max_time_min: int
    use_google_maps: bool
    graph: dict
    routes: list[dict]
    sites: list[dict]


def _dist_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return float(h3.great_circle_distance(a, b, unit="km"))


def _project_point_to_segment(
    pt: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> tuple[tuple[float, float], float]:
    """Return closest point on segment AB and geodesic distance in km."""
    cos_lat = max(0.1, math.cos(math.radians(pt[0])))
    ax, ay = a[1] * cos_lat, a[0]
    bx, by = b[1] * cos_lat, b[0]
    px, py = pt[1] * cos_lat, pt[0]
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        return a, _dist_km(pt, a)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    proj = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return proj, _dist_km(pt, proj)


def _road_segments(road: dict) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    geom = road.get("geometry")
    if isinstance(geom, dict) and geom.get("type") in ("LineString", "MultiLineString"):
        lines = (
            [geom["coordinates"]]
            if geom["type"] == "LineString"
            else geom["coordinates"]
        )
        segs = []
        for line in lines:
            if not isinstance(line, list):
                continue
            for idx in range(len(line) - 1):
                p1, p2 = line[idx], line[idx + 1]
                if len(p1) >= 2 and len(p2) >= 2:
                    segs.append(((float(p1[1]), float(p1[0])), (float(p2[1]), float(p2[0]))))
        if segs:
            return segs
    return [
        (
            (float(road["start_lat"]), float(road["start_lon"])),
            (float(road["end_lat"]), float(road["end_lon"])),
        )
    ]


@tool
def build_road_graph(roads: list[dict]) -> dict:
    """Build a weighted road graph from uploaded corridors and highways."""
    nodes: dict[str, tuple[float, float]] = {}
    edges: dict[str, list[tuple[str, float, float]]] = {}
    segments: list[dict] = []

    def add_node(pt: tuple[float, float]) -> str:
        key = f"{round(pt[0], 4)},{round(pt[1], 4)}"
        if key not in nodes:
            nodes[key] = pt
            edges[key] = []
        return key

    def link(u: str, v: str, km: float, minutes: float):
        if u == v:
            return
        edges[u].append((v, km, minutes))
        edges[v].append((u, km, minutes))

    for road in roads:
        speed = ROAD_SPEEDS_KMH.get(road.get("road_type", ""), 45.0)
        for p1, p2 in _road_segments(road):
            u, v = add_node(p1), add_node(p2)
            km = max(0.05, _dist_km(nodes[u], nodes[v]))
            minutes = (km / speed) * 60.0
            link(u, v, km, minutes)
            segments.append(
                {
                    "road": road,
                    "a": p1,
                    "b": p2,
                    "u": u,
                    "v": v,
                    "speed": speed,
                }
            )

    # Connect nearby road endpoints (interchanges) within 15 km
    keys = list(nodes)
    for i, u in enumerate(keys):
        for v in keys[i + 1 :]:
            km = _dist_km(nodes[u], nodes[v])
            if 0.05 < km <= LINK_RADIUS_KM:
                adj_km = km * CONNECTOR_CIRCUITY
                link(u, v, adj_km, (adj_km / LOCAL_SPEED_KMH) * 60.0)

    return {"nodes": nodes, "edges": edges, "segments": segments}


def prepare_network(state: AccessibilityState):
    return {"graph": build_road_graph.invoke({"roads": state["roads"]})}


def _nearest_highway(
    point: tuple[float, float], segments: list[dict]
) -> dict | None:
    best = None
    for seg in segments:
        proj, dist = _project_point_to_segment(point, seg["a"], seg["b"])
        if best is None or dist < best["distance_km"]:
            road = seg["road"]
            best = {
                "road_id": road["id"],
                "road_name": road["road_name"],
                "road_type": road["road_type"],
                "corridor": road["corridor"],
                "freight_access_score": float(road.get("freight_access_score", 75)),
                "distance_km": round(dist, 2),
                "snap_point": proj,
                "seg": seg,
            }
    return best


def _shortest_route(
    origin: tuple[float, float],
    dest: tuple[float, float],
    graph: dict,
) -> dict:
    """Compute shortest travel-time route using the road graph plus local connectors."""
    nodes = dict(graph["nodes"])
    edges: dict[str, list[tuple[str, float, float]]] = {
        k: list(v) for k, v in graph["edges"].items()
    }
    segments = graph["segments"]

    def attach(label: str, pt: tuple[float, float]):
        nodes[label] = pt
        edges[label] = []
        nearest = _nearest_highway(pt, segments)
        if nearest is not None:
            seg = nearest["seg"]
            snap_key = f"{label}_snap"
            nodes[snap_key] = nearest["snap_point"]
            edges[snap_key] = []
            access_km = max(0.05, nearest["distance_km"] * CONNECTOR_CIRCUITY)
            access_min = (access_km / LOCAL_SPEED_KMH) * 60.0
            edges[label].append((snap_key, access_km, access_min))
            edges[snap_key].append((label, access_km, access_min))
            for end_key, end_pt in ((seg["u"], seg["a"]), (seg["v"], seg["b"])):
                seg_km = max(0.05, _dist_km(nearest["snap_point"], end_pt))
                seg_min = (seg_km / seg["speed"]) * 60.0
                edges[snap_key].append((end_key, seg_km, seg_min))
                edges[end_key].append((snap_key, seg_km, seg_min))

    attach("__orig__", origin)
    attach("__dest__", dest)

    # Local fallback road edge if road network is disconnected between origin and dest
    direct_km = max(0.1, _dist_km(origin, dest) * CONNECTOR_CIRCUITY)
    direct_min = (direct_km / LOCAL_SPEED_KMH) * 60.0
    edges["__orig__"].append(("__dest__", direct_km, direct_min))

    best_time = {"__orig__": 0.0}
    best_dist = {"__orig__": 0.0}
    prev: dict[str, str | None] = {"__orig__": None}
    heap: list[tuple[float, str]] = [(0.0, "__orig__")]

    while heap:
        cur_t, u = heapq.heappop(heap)
        if cur_t > best_time.get(u, float("inf")):
            continue
        if u == "__dest__":
            break
        for v, km, minutes in edges.get(u, ()):
            nt = cur_t + minutes
            if nt < best_time.get(v, float("inf")):
                best_time[v] = nt
                best_dist[v] = best_dist[u] + km
                prev[v] = u
                heapq.heappush(heap, (nt, v))

    path: list[list[float]] = []
    cur: str | None = "__dest__"
    while cur is not None:
        pt = nodes[cur]
        path.append([round(pt[0], 5), round(pt[1], 5)])
        cur = prev.get(cur)
    path.reverse()

    return {
        "distance_km": round(best_dist["__dest__"], 2),
        "travel_time_min": round(best_time["__dest__"], 1),
        "used_road_network": len(path) > 2,
        "path": path,
    }


def compute_routes(state: AccessibilityState):
    from app.services import google_maps

    graph = state["graph"]
    segments = graph["segments"]
    max_time = state["max_time_min"]
    candidates = state["candidates"]
    customers = state["customers"]
    use_gmaps = bool(state.get("use_google_maps", True)) and google_maps.routes_enabled()

    matrix_lookup: dict[tuple[int, int], dict] = {}
    if (
        use_gmaps
        and candidates
        and customers
        and len(candidates) * len(customers) <= 25
    ):
        origins = [(float(c["latitude"]), float(c["longitude"])) for c in candidates]
        dests = [(float(cu["latitude"]), float(cu["longitude"])) for cu in customers]
        matrix_rows = google_maps.compute_route_matrix(origins, dests) or []
        for entry in matrix_rows:
            matrix_lookup[(entry["origin_index"], entry["destination_index"])] = entry

    polyline_budget = 8
    sites = []
    routes = []

    for ci, candidate in enumerate(candidates):
        origin = (float(candidate["latitude"]), float(candidate["longitude"]))
        highway = _nearest_highway(origin, segments)
        c_routes = []
        for cui, customer in enumerate(customers):
            dest = (float(customer["latitude"]), float(customer["longitude"]))
            routed = _shortest_route(origin, dest, graph)
            routing_source = "road_network_dijkstra"
            g_entry = matrix_lookup.get((ci, cui))
            if g_entry is not None:
                routed["distance_km"] = g_entry["distance_km"]
                routed["travel_time_min"] = g_entry["travel_time_min"]
                routed["used_road_network"] = True
                routing_source = "google_routes"
                if polyline_budget > 0:
                    polyline_budget -= 1
                    detailed = google_maps.compute_route(origin, dest)
                    if detailed and len(detailed.get("path") or []) >= 2:
                        routed["path"] = detailed["path"]
                        routed["distance_km"] = detailed["distance_km"]
                        routed["travel_time_min"] = detailed["travel_time_min"]
            within = routed["travel_time_min"] <= max_time
            item = {
                "candidate_id": candidate["id"],
                "candidate_name": candidate["region_name"],
                "customer_id": customer["id"],
                "customer_code": customer["customer_id"],
                "customer_name": customer["customer_name"],
                "customer_location": customer["customer_location"],
                "distance_km": routed["distance_km"],
                "travel_time_min": routed["travel_time_min"],
                "within_threshold": within,
                "used_road_network": routed["used_road_network"],
                "routing_source": routing_source,
                "path": routed["path"],
            }
            c_routes.append(item)
            routes.append(item)

        sites.append(
            {
                "candidate": candidate,
                "highway": highway,
                "routes": c_routes,
            }
        )

    return {"sites": sites, "routes": routes}


def score_accessibility(state: AccessibilityState):
    total_customers = len(state["customers"])
    scored = []
    for entry in state["sites"]:
        cand = entry["candidate"]
        hw = entry["highway"]
        c_routes = entry["routes"]

        if hw is not None:
            hw_prox = 100.0 / (1.0 + hw["distance_km"] / 15.0)
            hw_score = round(0.7 * hw_prox + 0.3 * hw["freight_access_score"], 2)
        else:
            hw_score = None

        if c_routes:
            avg_dist = round(sum(r["distance_km"] for r in c_routes) / len(c_routes), 2)
            avg_time = round(
                sum(r["travel_time_min"] for r in c_routes) / len(c_routes), 1
            )
            covered = sum(1 for r in c_routes if r["within_threshold"])
            coverage_pct = round(100.0 * covered / total_customers, 2)
            time_score = 100.0 / (1.0 + avg_time / 90.0)
        else:
            avg_dist = None
            avg_time = None
            covered = 0
            coverage_pct = None
            time_score = None

        if hw_score is not None and time_score is not None and coverage_pct is not None:
            score = round(0.4 * hw_score + 0.4 * time_score + 0.2 * coverage_pct, 2)
        elif hw_score is not None:
            score = round(hw_score, 2)
        elif time_score is not None and coverage_pct is not None:
            score = round(0.65 * time_score + 0.35 * coverage_pct, 2)
        else:
            score = None

        if score is None:
            status = "Needs data"
        elif hw_score is None or time_score is None:
            status = "Partial"
        elif score >= 75:
            status = "Optimal"
        elif score >= 55:
            status = "Good"
        elif score >= 35:
            status = "Moderate"
        else:
            status = "Limited"

        scored.append(
            {
                "candidate_id": cand["id"],
                "candidate_name": cand["region_name"],
                "region_code": cand["region_code"],
                "city": cand["city"],
                "latitude": cand["latitude"],
                "longitude": cand["longitude"],
                "nearest_highway": (
                    {
                        "road_id": hw["road_id"],
                        "road_name": hw["road_name"],
                        "road_type": hw["road_type"],
                        "corridor": hw["corridor"],
                        "distance_km": hw["distance_km"],
                        "freight_access_score": hw["freight_access_score"],
                    }
                    if hw is not None
                    else None
                ),
                "highway_connectivity_score": hw_score,
                "avg_distance_km": avg_dist,
                "avg_travel_time_min": avg_time,
                "covered_customers": covered,
                "total_customers": total_customers,
                "coverage_pct": coverage_pct,
                "accessibility_score": score,
                "status": status,
            }
        )

    scored.sort(
        key=lambda s: (
            s["accessibility_score"] is None,
            -(s["accessibility_score"] or 0.0),
            s["avg_travel_time_min"] if s["avg_travel_time_min"] is not None else 1e9,
            s["candidate_id"],
        )
    )
    return {"sites": scored}


graph = StateGraph(AccessibilityState)
graph.add_node("network", prepare_network)
graph.add_node("routes", compute_routes)
graph.add_node("score", score_accessibility)
graph.add_edge(START, "network")
graph.add_edge("network", "routes")
graph.add_edge("routes", "score")
graph.add_edge("score", END)
agent = graph.compile()


def analyze(
    candidates: list[dict],
    customers: list[dict],
    roads: list[dict],
    max_time_min: int,
    *,
    use_google_maps: bool = True,
) -> dict:
    state = agent.invoke(
        {
            "candidates": candidates,
            "customers": customers,
            "roads": roads,
            "max_time_min": max_time_min,
            "use_google_maps": use_google_maps,
        }
    )
    return {"sites": state["sites"], "routes": state["routes"]}
