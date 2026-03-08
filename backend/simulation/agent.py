from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .grid import EXIT, FIRE, SEAT, Grid

FLOW_WEIGHT = 1.0
SEPARATION_WEIGHT = 0.6
SEPARATION_RADIUS = 1.5
JITTER_WEIGHT = 0.1
STEERING_SMOOTHING = 0.3


@dataclass
class Agent:
    id: int
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    state: str = "idle"
    target_exit: str = ""
    speed: float = 1.5
    stuck_ticks: int = 0
    mobility_type: str = "normal"
    astar_waypoints: list | None = field(default=None, repr=False)
    astar_wp_index: int = 0
    evac_tick: int | None = None


def spawn_agents(grid: Grid, count: int) -> list[Agent]:
    seat_ys, seat_xs = np.where(grid.cells == SEAT)
    if len(seat_ys) == 0:
        return []
    rng = np.random.default_rng()
    n = min(count, len(seat_ys))
    indices = rng.choice(len(seat_ys), size=n, replace=False)
    agents: list[Agent] = []
    for i, idx in enumerate(indices):
        y, x = int(seat_ys[idx]), int(seat_xs[idx])
        roll = float(rng.uniform(0, 1))
        if roll < 0.15:
            mobility_type = "elderly"
            speed = float(rng.uniform(0.6, 0.9))
        elif roll < 0.30:
            mobility_type = "child"
            speed = float(rng.uniform(0.8, 1.2))
        else:
            mobility_type = "normal"
            speed = float(rng.uniform(1.3, 2.0))
        agents.append(Agent(
            id=i, x=float(x) + 0.5, y=float(y) + 0.5,
            speed=speed, mobility_type=mobility_type,
        ))
    return agents


def update_agent(
    agent: Agent,
    flow_fields: dict[str, np.ndarray],
    cost_fields: dict[str, np.ndarray],
    grid: Grid,
    nearby_agents: list[Agent],
    dt: float,
) -> None:
    if agent.state in ("evacuated", "trapped"):
        return

    gx = max(0, min(int(agent.x), grid.width - 1))
    gy = max(0, min(int(agent.y), grid.height - 1))

    best_exit: str | None = None
    best_cost = float("inf")
    for eid, cfield in cost_fields.items():
        c = float(cfield[gy, gx])
        if c < best_cost:
            best_cost = c
            best_exit = eid

    if best_exit is None or best_exit not in flow_fields:
        agent.stuck_ticks += 5
        return

    agent.target_exit = best_exit
    if agent.state == "idle":
        agent.state = "evacuating"

    # A* waypoint following: override flow field direction if waypoints active
    wp = agent.astar_waypoints
    if wp is not None and agent.astar_wp_index < len(wp):
        tx, ty = wp[agent.astar_wp_index]
        dx_wp = (float(tx) + 0.5) - agent.x
        dy_wp = (float(ty) + 0.5) - agent.y
        wp_dist = (dx_wp * dx_wp + dy_wp * dy_wp) ** 0.5
        if wp_dist < 0.5:
            agent.astar_wp_index += 1
            if agent.astar_wp_index >= len(wp):
                agent.astar_waypoints = None
                agent.astar_wp_index = 0
        if wp_dist > 0:
            fx = (dx_wp / wp_dist) * FLOW_WEIGHT
            fy = (dy_wp / wp_dist) * FLOW_WEIGHT
        else:
            fx, fy = 0.0, 0.0
    else:
        if wp is not None:
            agent.astar_waypoints = None
            agent.astar_wp_index = 0
        fvec = flow_fields[best_exit][gy, gx]
        fx = float(fvec[0]) * FLOW_WEIGHT
        fy = float(fvec[1]) * FLOW_WEIGHT

    sx, sy = 0.0, 0.0
    for other in nearby_agents:
        if other.id == agent.id or other.state == "evacuated":
            continue
        dx = agent.x - other.x
        dy = agent.y - other.y
        dist_sq = dx * dx + dy * dy
        if dist_sq <= 0 or dist_sq >= SEPARATION_RADIUS * SEPARATION_RADIUS:
            continue
        dist = dist_sq ** 0.5
        strength = (SEPARATION_RADIUS - dist) / SEPARATION_RADIUS
        sx += (dx / dist) * strength
        sy += (dy / dist) * strength
    sx *= SEPARATION_WEIGHT
    sy *= SEPARATION_WEIGHT

    angle = np.random.uniform(0, 2 * np.pi)
    jx = float(np.cos(angle)) * JITTER_WEIGHT
    jy = float(np.sin(angle)) * JITTER_WEIGHT

    desired_vx = fx + sx + jx
    desired_vy = fy + sy + jy

    agent.vx += (desired_vx - agent.vx) * STEERING_SMOOTHING
    agent.vy += (desired_vy - agent.vy) * STEERING_SMOOTHING

    mag = (agent.vx * agent.vx + agent.vy * agent.vy) ** 0.5
    if mag > 0:
        agent.vx = (agent.vx / mag) * agent.speed
        agent.vy = (agent.vy / mag) * agent.speed

    # Stuck-nudge: if wedged in a corner for a while, add a random kick
    if agent.stuck_ticks > 30:
        nudge_angle = np.random.uniform(0, 2 * np.pi)
        agent.vx += float(np.cos(nudge_angle)) * agent.speed * 0.5
        agent.vy += float(np.sin(nudge_angle)) * agent.speed * 0.5

    dx_move = agent.vx * dt
    dy_move = agent.vy * dt
    new_x = agent.x + dx_move
    new_y = agent.y + dy_move

    def _walkable(px: float, py: float) -> bool:
        ix, iy = int(px), int(py)
        return 0 <= ix < grid.width and 0 <= iy < grid.height and grid.is_walkable(ix, iy)

    if _walkable(new_x, new_y):
        agent.x = new_x
        agent.y = new_y
        if agent.stuck_ticks > 0:
            agent.stuck_ticks = 0
    elif _walkable(agent.x + dx_move, agent.y):
        agent.x += dx_move
        if agent.stuck_ticks > 0:
            agent.stuck_ticks = 0
    elif _walkable(agent.x, agent.y + dy_move):
        agent.y += dy_move
        if agent.stuck_ticks > 0:
            agent.stuck_ticks = 0
    else:
        agent.stuck_ticks += 1


def check_exit_reached(agent: Agent, grid: Grid) -> bool:
    gx = int(agent.x)
    gy = int(agent.y)
    if 0 <= gx < grid.width and 0 <= gy < grid.height:
        if int(grid.cells[gy, gx]) == EXIT:
            for e in grid.exits:
                if e["status"] != "open":
                    continue
                ex, ey, w = e["x"], e["y"], e["width"]
                half = w // 2
                if ey == 0 or ey == grid.height - 1:
                    if gy == ey and ex - half <= gx <= ex + half:
                        agent.state = "evacuated"
                        return True
                else:
                    if gx == ex and ey - half <= gy <= ey + half:
                        agent.state = "evacuated"
                        return True
    return False


def check_if_trapped(agent: Agent, grid: Grid, threshold: int = 200) -> None:
    if agent.state in ("evacuated", "trapped"):
        return
    gx = int(agent.x)
    gy = int(agent.y)
    if 0 <= gx < grid.width and 0 <= gy < grid.height and int(grid.cells[gy, gx]) == FIRE:
        agent.state = "trapped"
        return
    if agent.stuck_ticks > threshold:
        agent.state = "trapped"
