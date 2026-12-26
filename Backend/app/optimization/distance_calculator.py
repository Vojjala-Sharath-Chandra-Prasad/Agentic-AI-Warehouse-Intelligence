"""Dijkstra shortest-path picking distance calculation on warehouse floor grid."""

import heapq
import math


def build_walkable_grid(layout: dict, racks: list[dict], aisles: list[dict]) -> tuple[int, int, set[tuple[int, int]]]:
    """Return (rows, cols, walkable_cells) avoiding blocked cells and rack footprints."""
    rows = int(layout["grid_rows"])
    cols = int(layout["grid_cols"])

    blocked: set[tuple[int, int]] = set()
    for cell in layout.get("blocked_cells") or []:
        if isinstance(cell, (list, tuple)) and len(cell) >= 2:
            blocked.add((int(cell[0]), int(cell[1])))

    rack_cells: set[tuple[int, int]] = set()
    for r in racks:
        rack_cells.add((int(r["x_coord"]), int(r["y_coord"])))

    explicit_walkable: set[tuple[int, int]] = set()
    for cell in layout.get("walkable_paths") or []:
        if isinstance(cell, (list, tuple)) and len(cell) >= 2:
            explicit_walkable.add((int(cell[0]), int(cell[1])))
    for aisle in aisles:
        if not aisle.get("is_walkable", True):
            continue
        x0, x1 = sorted((int(aisle["x_start"]), int(aisle["x_end"])))
        y0, y1 = sorted((int(aisle["y_start"]), int(aisle["y_end"])))
        for x in range(max(0, x0), min(cols - 1, x1) + 1):
            for y in range(max(0, y0), min(rows - 1, y1) + 1):
                explicit_walkable.add((x, y))

    # Include receiving and dispatch cells and any non-blocked, non-rack grid cell
    walkable: set[tuple[int, int]] = set()
    for x in range(cols):
        for y in range(rows):
            pt = (x, y)
            if pt in blocked:
                continue
            if pt in rack_cells and pt not in explicit_walkable:
                continue
            walkable.add(pt)

    walkable.add((int(layout["receiving_x"]), int(layout["receiving_y"])))
    walkable.add((int(layout["dispatch_x"]), int(layout["dispatch_y"])))
    return rows, cols, walkable


def shortest_path_from_dispatch(
    layout: dict,
    racks: list[dict],
    aisles: list[dict],
    target_x: int,
    target_y: int,
) -> dict:
    """Run Dijkstra from dispatch area to (target_x, target_y) using real layout dimensions."""
    rows, cols, walkable = build_walkable_grid(layout, racks, aisles)
    start = (int(layout["dispatch_x"]), int(layout["dispatch_y"]))
    goal = (int(target_x), int(target_y))

    step_x_m = float(layout["length_m"]) / max(1, cols)
    step_y_m = float(layout["width_m"]) / max(1, rows)

    if goal not in walkable:
        # Snap to nearest adjacent walkable aisle cell if target sits directly inside rack coordinate
        candidates = [
            (goal[0] + dx, goal[1] + dy)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if (goal[0] + dx, goal[1] + dy) in walkable
        ]
        if not candidates:
            return {"reachable": False, "distance_m": None, "path": []}
        goal = candidates[0]

    dist: dict[tuple[int, int], float] = {start: 0.0}
    prev: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
    pq: list[tuple[float, tuple[int, int]]] = [(0.0, start)]

    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, math.inf):
            continue
        if u == goal:
            break
        ux, uy = u
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            v = (ux + dx, uy + dy)
            if v not in walkable:
                continue
            cost = step_x_m if dx != 0 else step_y_m
            nd = d + cost
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))

    if goal not in dist:
        return {"reachable": False, "distance_m": None, "path": []}

    path: list[list[int]] = []
    cur: tuple[int, int] | None = goal
    while cur is not None:
        path.append([cur[0], cur[1]])
        cur = prev[cur]
    path.reverse()
    return {
        "reachable": True,
        "distance_m": round(dist[goal], 2),
        "path": path,
    }
