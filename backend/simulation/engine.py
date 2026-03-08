from __future__ import annotations
import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .agent import (
    SEPARATION_RADIUS,
    Agent,
    check_exit_reached,
    check_if_trapped,
    spawn_agents,
    update_agent,
)
from .events import EventManager
from .grid import Grid
from .pathfinding import astar_to_nearest_exit, generate_all_flow_fields_with_costs

DT = 1.0 / 20.0


# ── Spatial hashing ──────────────────────────────────────────────

class SpatialHash:
    def __init__(self, cell_size: float = 3.0) -> None:
        self.cell_size = cell_size
        self.buckets: dict[tuple[int, int], list[Agent]] = defaultdict(list)

    def insert(self, agent: Agent) -> None:
        bx = int(agent.x / self.cell_size)
        by = int(agent.y / self.cell_size)
        self.buckets[(bx, by)].append(agent)

    def query(self, x: float, y: float, radius: float) -> list[Agent]:
        bx = int(x / self.cell_size)
        by = int(y / self.cell_size)
        r = int(radius / self.cell_size) + 1
        result: list[Agent] = []
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                bucket = self.buckets.get((bx + dx, by + dy))
                if bucket:
                    result.extend(bucket)
        return result


def build_spatial_hash(agents: list[Agent]) -> SpatialHash:
    sh = SpatialHash()
    for a in agents:
        if a.state != "evacuated":
            sh.insert(a)
    return sh


# ── Scenarios ────────────────────────────────────────────────────

SCENARIOS: dict[str, dict[str, Any]] = {
    "default": {
        "name": "Standard Evacuation",
        "agent_count": 300,
        "events": [],
        "description": "Normal evacuation, no incidents. Baseline scenario.",
    },
    "north_fire": {
        "name": "North Stand Fire",
        "agent_count": 400,
        "events": [
            {"tick": 0, "type": "fire", "x": 40, "y": 14},
            {"tick": 100, "type": "fire", "x": 60, "y": 26},
        ],
        "description": "Fire breaks out in the north stand. Two ignition points.",
    },
    "exit_collapse": {
        "name": "Exit B Collapse",
        "agent_count": 500,
        "events": [
            {"tick": 0, "type": "close_exit", "exit_id": "B"},
            {"tick": 60, "type": "fire", "x": 55, "y": 68},
        ],
        "description": "Exit B collapses. Fire starts near south stand.",
    },
}


# ── Simulation state ─────────────────────────────────────────────

@dataclass
class SimulationState:
    grid: Grid
    agents: list[Agent] = field(default_factory=list)
    flow_fields: dict[str, np.ndarray] = field(default_factory=dict)
    cost_fields: dict[str, np.ndarray] = field(default_factory=dict)
    responders: list[Any] = field(default_factory=list)
    responder_log: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    tick: int = 0
    running: bool = False
    speed_multiplier: float = 1.0
    events: EventManager = field(default_factory=EventManager)
    event_queue: list[dict] = field(default_factory=list)
    scenario_id: str = "default"
    _last_evac_milestone: int = field(default=0, repr=False)
    _last_congestion_tick: dict = field(default_factory=dict, repr=False)
    _complete_emitted: bool = field(default=False, repr=False)
    evacuation_triggered: bool = field(default=False, repr=False)
    astar_enabled: bool = True


# ── Tick loop ────────────────────────────────────────────────────

def simulation_tick(state: SimulationState) -> None:
    sim_events = state.events.update(state.grid, state.tick)
    for ev in sim_events:
        emit_event(state, ev["type"], ev)
        if ev.get("type") in ("fire_started", "exit_blocked", "fire_spreading"):
            state.evacuation_triggered = True

    if state.grid.hazards and not state.evacuation_triggered:
        state.evacuation_triggered = True

    if state.grid.dirty:
        state.flow_fields, state.cost_fields = generate_all_flow_fields_with_costs(
            state.grid
        )
        state.grid.dirty = False

    if state.evacuation_triggered:
        spatial = build_spatial_hash(state.agents)

        for agent in state.agents:
            if agent.state in ("evacuated", "trapped"):
                continue
            nearby = spatial.query(agent.x, agent.y, SEPARATION_RADIUS)
            update_agent(agent, state.flow_fields, state.cost_fields, state.grid, nearby, DT)
            if check_exit_reached(agent, state.grid):
                agent.evac_tick = state.tick
            if state.astar_enabled and agent.stuck_ticks == 50 and agent.astar_waypoints is None:
                path = astar_to_nearest_exit(state.grid, int(agent.x), int(agent.y))
                if path:
                    agent.astar_waypoints = path
                    agent.astar_wp_index = 0
            check_if_trapped(agent, state.grid)

    for r in state.responders:
        if hasattr(r, "step"):
            r.step(DT * 5)

    state.metrics = compute_metrics(state)

    _check_milestone_events(state)

    state.tick += 1


# ── Metrics ──────────────────────────────────────────────────────

def compute_metrics(state: SimulationState) -> dict:
    evacuated = 0
    trapped = 0
    for a in state.agents:
        if a.state == "evacuated":
            evacuated += 1
        elif a.state == "trapped":
            trapped += 1
    active = len(state.agents) - evacuated - trapped

    exit_throughput: dict[str, int] = {}
    for exit_info in state.grid.exits:
        eid = exit_info["id"]
        exit_throughput[eid] = sum(
            1 for a in state.agents if a.state == "evacuated" and a.target_exit == eid
        )

    bottlenecks = detect_bottlenecks(state)

    return {
        "evacuated": evacuated,
        "trapped": trapped,
        "active": active,
        "total": len(state.agents),
        "tick": state.tick,
        "exitThroughput": exit_throughput,
        "bottlenecks": bottlenecks,
    }


def detect_bottlenecks(state: SimulationState) -> list[dict]:
    bottlenecks: list[dict] = []
    for exit_info in state.grid.exits:
        if exit_info["status"] == "closed":
            continue
        ex, ey = exit_info["x"], exit_info["y"]
        nearby = sum(
            1
            for a in state.agents
            if a.state == "evacuating"
            and ((a.x - ex) ** 2 + (a.y - ey) ** 2) < 100
        )
        severity = min(nearby / 50.0, 1.0)
        if severity > 0.3:
            bottlenecks.append(
                {
                    "exitId": exit_info["id"],
                    "position": {"x": ex, "y": ey},
                    "severity": round(severity, 2),
                    "agentCount": nearby,
                }
            )
    return bottlenecks


# ── Serialization — WebSocket contract ───────────────────────────

def state_to_json(state: SimulationState) -> dict:
    agents_data = []
    for a in state.agents:
        if a.state == "evacuated":
            continue
        agents_data.append(
            {"id": a.id, "x": round(a.x, 2), "y": round(a.y, 2), "state": a.state, "mobilityType": a.mobility_type}
        )

    responders_data = []
    for r in state.responders:
        last = getattr(r, "last_action", None)
        responders_data.append(
            {
                "id": getattr(r, "responder_id", getattr(r, "id", "")),
                "x": round(float(getattr(r, "x", 0)), 2),
                "y": round(float(getattr(r, "y", 0)), 2),
                "lastAction": last.action if last and hasattr(last, "action") else (last if isinstance(last, str) else None),
                "lastReasoning": last.reasoning if last and hasattr(last, "reasoning") else None,
            }
        )

    return {
        "type": "state_update",
        "data": {
            "tick": state.tick,
            "agents": agents_data,
            "responders": responders_data,
            "metrics": state.metrics,
            "responderLog": state.responder_log[-20:],
            "hazards": [
                {"x": h["x"], "y": h["y"], "type": h["type"]}
                for h in state.grid.hazards
            ],
            "exits": [
                {
                    "id": e["id"],
                    "x": e["x"],
                    "y": e["y"],
                    "width": e["width"],
                    "type": e.get("type", "main"),
                    "status": e["status"],
                }
                for e in state.grid.exits
            ],
            "layout": state.grid.get_layout_rects(),
        },
    }
def to_summary_json(state: SimulationState) -> str:
    return json.dumps(
        {
            "tick": state.tick,
            "elapsed_seconds": round(state.tick / 20.0, 1),
            "agents": {
                "total": len(state.agents),
                "evacuated": state.metrics.get("evacuated", 0),
                "trapped": state.metrics.get("trapped", 0),
                "active": state.metrics.get("active", 0),
            },
            "exits": [
                {
                    "id": e["id"],
                    "status": e["status"],
                    "throughput": state.metrics.get("exitThroughput", {}).get(
                        e["id"], 0
                    ),
                }
                for e in state.grid.exits
            ],
            "hazards": [
                {"x": h["x"], "y": h["y"], "type": h["type"]}
                for h in state.grid.hazards
            ],
            "responder_log": state.responder_log[-10:],
        }
    )


# ── Event emission ───────────────────────────────────────────────

def emit_event(state: SimulationState, event_type: str, data: dict | None = None) -> None:
    event = {"type": event_type, "tick": state.tick}
    if data:
        event.update(data)
    state.event_queue.append(event)


def _check_milestone_events(state: SimulationState) -> None:
    total = len(state.agents)
    if total == 0:
        return
    evacuated = state.metrics.get("evacuated", 0)
    active = state.metrics.get("active", 0)
    trapped = state.metrics.get("trapped", 0)

    pct = int(evacuated / total * 100)
    for milestone in (25, 50, 75, 100):
        if pct >= milestone and state._last_evac_milestone < milestone:
            state._last_evac_milestone = milestone
            emit_event(state, "evacuation_progress", {"percent": milestone, "evacuated": evacuated})

    CONGESTION_COOLDOWN = 100
    bottlenecks = state.metrics.get("bottlenecks", [])
    for bn in bottlenecks:
        if bn["severity"] >= 0.7:
            eid = bn["exitId"]
            last = state._last_congestion_tick.get(eid, -CONGESTION_COOLDOWN)
            if state.tick - last >= CONGESTION_COOLDOWN:
                state._last_congestion_tick[eid] = state.tick
                emit_event(
                    state,
                    "mass_congestion",
                    {"exit_id": eid, "severity": bn["severity"], "agentCount": bn["agentCount"]},
                )

    if active == 0 and (evacuated + trapped) == total and total > 0 and not state._complete_emitted:
        state._complete_emitted = True
        emit_event(
            state,
            "simulation_complete",
            {"evacuated": evacuated, "trapped": trapped, "ticks": state.tick},
        )


# ── Control handlers ─────────────────────────────────────────────

def handle_pause(state: SimulationState) -> None:
    state.running = False


def handle_resume(state: SimulationState) -> None:
    state.running = True


def handle_reset(state: SimulationState, agent_count: int = 200) -> None:
    state.grid.build_default_stadium()
    state.agents = spawn_agents(state.grid, agent_count)
    state.flow_fields = {}
    state.cost_fields = {}
    state.tick = 0
    state.running = False
    state.events = EventManager()
    state.responder_log = []
    state.responders = []
    state.metrics = {}
    state.event_queue = []
    state._last_evac_milestone = 0
    state._last_congestion_tick = {}
    state._complete_emitted = False
    state.evacuation_triggered = False


def handle_speed(state: SimulationState, multiplier: float) -> None:
    state.speed_multiplier = max(0.5, min(float(multiplier), 4.0))


def handle_toggle_astar(state: SimulationState, enabled: bool) -> None:
    state.astar_enabled = bool(enabled)


def handle_inject_obstacle(state: SimulationState, data: dict) -> None:
    pos = data.get("position", data)
    x = int(pos.get("x", 0))
    y = int(pos.get("y", 0))
    obstacle_type = data.get("obstacleType", "fire")
    if obstacle_type == "fire":
        state.events.add_fire(state.grid, x, y, state.tick)
        emit_event(state, "fire_started", {"x": x, "y": y})
        state.evacuation_triggered = True
    else:
        state.grid.inject_obstacle(x, y, obstacle_type)


def handle_remove_obstacle(state: SimulationState, data: dict) -> None:
    pos = data.get("position", data)
    x = int(pos.get("x", 0))
    y = int(pos.get("y", 0))
    state.events.remove_fire(x, y)
    state.grid.remove_obstacle(x, y)


# ── Scenario loading ─────────────────────────────────────────────

def load_scenario(state: SimulationState, scenario_id: str) -> bool:
    sc = SCENARIOS.get(scenario_id)
    if sc is None:
        return False
    handle_reset(state, sc["agent_count"])
    state.scenario_id = scenario_id
    for evt in sc.get("events", []):
        state.events.schedule_event(dict(evt))
    return True


def load_scenario_from_dict(state: SimulationState, scenario: dict) -> bool:
    ok, msg = validate_scenario(scenario)
    if not ok:
        return False
    agent_count = scenario.get("agentCount", 200)
    handle_reset(state, agent_count)
    state.scenario_id = scenario.get("name", "custom")
    for evt in scenario.get("events", []):
        mapped = _map_scenario_event(evt)
        if mapped:
            state.events.schedule_event(mapped)
    return True


def _map_scenario_event(evt: dict) -> dict | None:
    etype = evt.get("type", "")
    pos = evt.get("position", {})
    tick = int(evt.get("time", evt.get("tick", 0)) * 20) if "time" in evt else int(evt.get("tick", 0))
    if etype == "fire":
        return {"tick": tick, "type": "fire", "x": pos.get("x", 0), "y": pos.get("y", 0)}
    if etype == "blockage":
        return {"tick": tick, "type": "blockage", "x": pos.get("x", 0), "y": pos.get("y", 0)}
    if etype == "collapse":
        return {"tick": tick, "type": "fire", "x": pos.get("x", 0), "y": pos.get("y", 0)}
    if etype == "close_exit":
        return {"tick": tick, "type": "close_exit", "exit_id": evt.get("exit_id", "")}
    return None


# ── Scenario validation ──────────────────────────────────────────

def validate_scenario(scenario: dict) -> tuple[bool, str]:
    agent_count = scenario.get("agentCount", 0)
    if not isinstance(agent_count, (int, float)) or not (50 <= agent_count <= 800):
        return False, f"Agent count {agent_count} out of range [50, 800]"

    events = scenario.get("events", [])
    if not isinstance(events, list):
        return False, "events must be a list"

    valid_types = ("fire", "blockage", "collapse", "close_exit")
    for e in events:
        if not isinstance(e, dict):
            return False, "Each event must be a dict"
        etype = e.get("type", "")
        if etype not in valid_types:
            return False, f"Unknown event type: {etype}"
        pos = e.get("position", {})
        if isinstance(pos, dict) and "x" in pos and "y" in pos:
            if not (0 <= pos["x"] < 100 and 0 <= pos["y"] < 80):
                return False, f"Event position out of bounds: ({pos['x']}, {pos['y']})"

    return True, "OK"


# ── MongoDB-ready serialization ──────────────────────────────────

def scenario_to_document(scenario_id: str) -> dict | None:
    sc = SCENARIOS.get(scenario_id)
    if sc is None:
        return None
    grid = Grid()
    grid.build_default_stadium()
    return {
        "name": sc["name"],
        "stadium": {
            "width": grid.width,
            "height": grid.height,
            "exits": [
                {
                    "id": e["id"],
                    "x": e["x"],
                    "y": e["y"],
                    "width": e["width"],
                    "type": e["type"],
                }
                for e in grid.exits
            ],
        },
        "events": sc["events"],
        "agentCount": sc["agent_count"],
        "description": sc.get("description", ""),
    }


def run_to_document(state: SimulationState) -> dict:
    evac_ticks = [a.evac_tick for a in state.agents if a.state == "evacuated" and a.evac_tick is not None]
    avg_evac_ms = int(sum(evac_ticks) / len(evac_ticks) / 20.0 * 1000) if evac_ticks else 0
    return {
        "scenarioId": state.scenario_id,
        "metrics": {
            "totalAgents": len(state.agents),
            "totalEvacuated": state.metrics.get("evacuated", 0),
            "totalTrapped": state.metrics.get("trapped", 0),
            "evacuationTimeMs": int(state.tick / 20.0 * 1000),
            "avgEvacTimeMs": avg_evac_ms,
            "exitThroughput": state.metrics.get("exitThroughput", {}),
            "bottlenecks": state.metrics.get("bottlenecks", []),
        },
        "responderLog": state.responder_log,
    }


# ── Grid observation helpers (for responder agents) ──────────────

def get_local_density(
    x: float, y: float, radius: float, agents: list[Agent]
) -> int:
    r2 = radius * radius
    return sum(
        1
        for a in agents
        if a.state not in ("evacuated", "trapped")
        and ((a.x - x) ** 2 + (a.y - y) ** 2) < r2
    )


def get_sector_info(
    x: float, y: float, radius: float, state: SimulationState
) -> dict:
    r2 = radius * radius
    nearby = [
        a
        for a in state.agents
        if ((a.x - x) ** 2 + (a.y - y) ** 2) < r2
    ]
    density = sum(1 for a in nearby if a.state not in ("evacuated", "trapped"))
    trapped_count = sum(1 for a in nearby if a.state == "trapped")

    nearby_hazards = [
        h
        for h in state.grid.hazards
        if ((h["x"] - x) ** 2 + (h["y"] - y) ** 2) < r2
    ]

    nearest_exit = None
    nearest_dist = float("inf")
    for e in state.grid.get_exits():
        d = ((e["x"] - x) ** 2 + (e["y"] - y) ** 2) ** 0.5
        if d < nearest_dist:
            nearest_dist = d
            nearest_exit = e

    congestion_score = min(int(density / 5), 10)

    return {
        "density": density,
        "trapped_count": trapped_count,
        "nearby_hazards": nearby_hazards,
        "nearest_exit": nearest_exit,
        "congestion_score": congestion_score,
    }
