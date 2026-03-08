from __future__ import annotations

import heapq

import numpy as np

from .grid import BARRICADE, FIRE, WALL, Grid

INF = float("inf")

NEIGHBORS = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
DIAG_COST = 1.4142135
FIRE_PENALTY = 500.0


def generate_flow_field(
    grid: Grid, exit_id: str
) -> tuple[np.ndarray, np.ndarray]:
    """Dijkstra from *exit_id* outward.

    Returns ``(flow, cost)`` where:
    * *flow* has shape ``(height, width, 2)`` — normalised ``(dx, dy)`` direction vectors
    * *cost* has shape ``(height, width)`` — shortest-path cost from each cell to the exit
    """
    h, w = grid.height, grid.width
    cost = np.full((h, w), INF, dtype=np.float32)
    flow = np.zeros((h, w, 2), dtype=np.float32)

    exit_cells = grid.get_exit_cells(exit_id)
    if not exit_cells:
        return flow, cost

    base_weight = grid.exit_weights.get(exit_id, 0.0)

    heap: list[tuple[float, int, int]] = []
    for ex, ey in exit_cells:
        cost[ey, ex] = base_weight
        heapq.heappush(heap, (base_weight, ex, ey))

    cells = grid.cells

    while heap:
        c, x, y = heapq.heappop(heap)
        if c > cost[y, x]:
            continue
        for dx, dy in NEIGHBORS:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            cell = int(cells[ny, nx])
            if cell == WALL or cell == BARRICADE:
                continue
            move = DIAG_COST if (dx != 0 and dy != 0) else 1.0
            penalty = FIRE_PENALTY if cell == FIRE else 0.0
            new_cost = c + move + penalty
            if new_cost < cost[ny, nx]:
                cost[ny, nx] = new_cost
                heapq.heappush(heap, (new_cost, nx, ny))

    # Vectorized: convert cost field → direction vectors
    best_neighbor_cost = np.full((h, w), np.float32(INF), dtype=np.float32)
    best_dir_x = np.zeros((h, w), dtype=np.float32)
    best_dir_y = np.zeros((h, w), dtype=np.float32)

    for dx, dy in NEIGHBORS:
        neighbor_cost = np.full((h, w), np.float32(INF), dtype=np.float32)
        sy0 = max(0, dy)
        sy1 = h + min(0, dy)
        sx0 = max(0, dx)
        sx1 = w + min(0, dx)
        dy0 = max(0, -dy)
        dy1 = h - max(0, dy)
        dx0 = max(0, -dx)
        dx1 = w - max(0, dx)
        neighbor_cost[dy0:dy1, dx0:dx1] = cost[sy0:sy1, sx0:sx1]
        better = neighbor_cost < best_neighbor_cost
        best_neighbor_cost = np.where(better, neighbor_cost, best_neighbor_cost)
        best_dir_x = np.where(better, np.float32(dx), best_dir_x)
        best_dir_y = np.where(better, np.float32(dy), best_dir_y)

    has_direction = best_neighbor_cost < cost
    mag = np.sqrt(best_dir_x ** 2 + best_dir_y ** 2)
    valid = has_direction & (mag > 0)
    flow[valid, 0] = best_dir_x[valid] / mag[valid]
    flow[valid, 1] = best_dir_y[valid] / mag[valid]

    return flow, cost


def generate_all_flow_fields(grid: Grid) -> dict[str, np.ndarray]:
    """Return flow fields for every open exit (skip closed and emergency_only)."""
    fields: dict[str, np.ndarray] = {}
    for exit_info in grid.exits:
        if exit_info["status"] == "open":
            flow, _cost = generate_flow_field(grid, exit_info["id"])
            fields[exit_info["id"]] = flow
    return fields


def generate_all_flow_fields_with_costs(
    grid: Grid,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Return ``(flow_fields, cost_fields)`` dicts keyed by exit id.

    Only generates fields for exits with ``status == "open"``.
    Emergency-only exits are excluded until a responder opens them.
    """
    flows: dict[str, np.ndarray] = {}
    costs: dict[str, np.ndarray] = {}
    for exit_info in grid.exits:
        if exit_info["status"] == "open":
            eid = exit_info["id"]
            flow, cost = generate_flow_field(grid, eid)
            flows[eid] = flow
            costs[eid] = cost
    return flows, costs


def astar_to_nearest_exit(
    grid: Grid, start_x: int, start_y: int, max_expansions: int = 150
) -> list[tuple[int, int]]:
    """A* from (start_x, start_y) to the nearest open exit cell.

    Returns a list of (x, y) waypoints (excluding start), or empty list if
    no path found within *max_expansions* node expansions.
    """
    h, w = grid.height, grid.width
    if not (0 <= start_x < w and 0 <= start_y < h):
        return []

    goal_cells: set[tuple[int, int]] = set()
    for exit_info in grid.exits:
        if exit_info["status"] == "open":
            for cx, cy in grid.get_exit_cells(exit_info["id"]):
                goal_cells.add((cx, cy))
    if not goal_cells:
        return []

    def _heuristic(x: int, y: int) -> float:
        return min(abs(x - gx) + abs(y - gy) for gx, gy in goal_cells)

    open_set: list[tuple[float, int, int]] = []
    g_score: dict[tuple[int, int], float] = {(start_x, start_y): 0.0}
    came_from: dict[tuple[int, int], tuple[int, int]] = {}

    heapq.heappush(open_set, (_heuristic(start_x, start_y), start_x, start_y))
    cells = grid.cells
    expansions = 0

    while open_set and expansions < max_expansions:
        _f, x, y = heapq.heappop(open_set)
        expansions += 1

        if (x, y) in goal_cells:
            path: list[tuple[int, int]] = []
            cur = (x, y)
            while cur in came_from:
                path.append(cur)
                cur = came_from[cur]
            path.reverse()
            return path

        current_g = g_score.get((x, y), INF)
        if _f > current_g + _heuristic(x, y) + 1.0:
            continue

        for dx, dy in NEIGHBORS:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            cell = int(cells[ny, nx])
            if cell == WALL or cell == BARRICADE:
                continue
            move_cost = DIAG_COST if (dx != 0 and dy != 0) else 1.0
            if cell == FIRE:
                move_cost += FIRE_PENALTY
            tentative_g = current_g + move_cost
            if tentative_g < g_score.get((nx, ny), INF):
                came_from[(nx, ny)] = (x, y)
                g_score[(nx, ny)] = tentative_g
                f_score = tentative_g + _heuristic(nx, ny)
                heapq.heappush(open_set, (f_score, nx, ny))

    return []
