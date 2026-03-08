from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from simulation.agent import spawn_agents
from simulation.engine import (
    SCENARIOS,
    SimulationState,
    handle_inject_obstacle,
    handle_pause,
    handle_remove_obstacle,
    handle_resume,
    handle_reset,
    handle_speed,
    handle_toggle_astar,
    load_scenario,
    load_scenario_from_dict,
    simulation_tick,
    state_to_json,
)
from simulation.grid import Grid
from simulation.responder import HOLD_POSITION_FALLBACK, ResponderAgent, ResponderDecision

try:
    from services.analysis import analyze_simulation_structured
except ImportError:
    from backend.services.analysis import analyze_simulation_structured


logger = logging.getLogger("evacsim")
router = APIRouter()

connected_clients: list[WebSocket] = []
sim_state: SimulationState | None = None
sim_task: asyncio.Task | None = None
responder_task: asyncio.Task | None = None

RESPONDER_INTERVAL_SECONDS = 3.0
_last_narration_tick = 0
NARRATION_COOLDOWN_TICKS = 60  # ~3 seconds at 20fps


# ── Broadcast helpers ────────────────────────────────────────────────────────

async def broadcast(payload: str) -> None:
    disconnected: list[WebSocket] = []
    for ws in list(connected_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        if ws in connected_clients:
            connected_clients.remove(ws)


async def _broadcast_json(payload: dict[str, Any]) -> None:
    await broadcast(json.dumps(payload))


async def broadcast_event(event_type: str, data: dict[str, Any]) -> None:
    """Generic broadcast for analysis results, audio chunks, etc. Used by routes/voice.py."""
    await _broadcast_json({"type": event_type, "data": data})


def get_sim_state() -> SimulationState | None:
    """Returns the current simulation state for external inspection (analysis, responders)."""
    return sim_state


# ── Responder initialization ─────────────────────────────────────────────────

def _ensure_responders(state: SimulationState) -> None:
    if state.responders:
        return

    exits = list(state.grid.exits)
    if not exits:
        return

    desired_count = 5
    responders: list[ResponderAgent] = []

    for i in range(desired_count):
        exit_info = exits[i % len(exits)]
        ex = int(exit_info.get("x", 0))
        ey = int(exit_info.get("y", 0))

        x, y = ex, ey
        if ey <= 0:
            y = min(state.grid.height - 2, ey + 2)
        elif ey >= state.grid.height - 1:
            y = max(1, ey - 2)
        elif ex <= 0:
            x = min(state.grid.width - 2, ex + 2)
        elif ex >= state.grid.width - 1:
            x = max(1, ex - 2)

        x = max(1, min(state.grid.width - 2, x))
        y = max(1, min(state.grid.height - 2, y))

        if not state.grid.is_walkable(x, y):
            found = None
            for radius in range(1, 5):
                for dx in range(-radius, radius + 1):
                    for dy in range(-radius, radius + 1):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < state.grid.width and 0 <= ny < state.grid.height and state.grid.is_walkable(nx, ny):
                            found = (nx, ny)
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                x, y = found

        responders.append(ResponderAgent(f"R{i + 1}", x, y))

    for responder in responders:
        responder.id = responder.responder_id
        responder.last_action = HOLD_POSITION_FALLBACK

    state.responders = responders


# ── Simulation state management ──────────────────────────────────────────────

def _init_state(scenario_id: str = "default") -> SimulationState:
    grid = Grid()
    grid.build_default_stadium()
    sc = SCENARIOS.get(scenario_id, SCENARIOS["default"])
    agents = spawn_agents(grid, sc["agent_count"])
    state = SimulationState(grid=grid, agents=agents, scenario_id=scenario_id)
    state.grid.dirty = True
    for evt in sc.get("events", []):
        state.events.schedule_event(dict(evt))
    _ensure_responders(state)
    return state


def _copy_state(target: SimulationState, source: SimulationState) -> None:
    target.grid = source.grid
    target.agents = source.agents
    target.flow_fields = source.flow_fields
    target.cost_fields = source.cost_fields
    target.tick = source.tick
    target.running = source.running
    target.speed_multiplier = source.speed_multiplier
    target.events = source.events
    target.event_queue = source.event_queue
    target.responder_log = source.responder_log
    target.responders = source.responders
    target.metrics = source.metrics
    target.scenario_id = source.scenario_id
    target._last_evac_milestone = 0
    target._complete_emitted = False
    target._last_congestion_tick = {}


# ── Simulation loop ──────────────────────────────────────────────────────────

async def _sim_loop(state: SimulationState) -> None:
    from services.elevenlabs import generate_announcement
    from services.db import log_simulation_run, log_trajectory
    from simulation.engine import run_to_document

    last_announcement_tick = -100

    state.running = True
    while state.running:
        simulation_tick(state)
        payload = json.dumps(state_to_json(state))
        await broadcast(payload)

        if state.tick > 0 and state.tick % 100 == 0:
            snapshot = [
                {"id": a.id, "x": round(a.x, 1), "y": round(a.y, 1), "state": a.state}
                for a in state.agents[:50]
            ]
            asyncio.create_task(log_trajectory(state.tick, snapshot))

        drained = list(state.event_queue)
        state.event_queue.clear()
        best_announcement: str | None = None
        for ev in drained:
            await _broadcast_json({"type": ev["type"], "data": ev})

            if ev.get("type") == "simulation_complete":
                asyncio.create_task(_save_run(state, log_simulation_run, run_to_document))

            announcement = _event_to_announcement(ev)
            if announcement:
                best_announcement = announcement

        if best_announcement and (state.tick - last_announcement_tick) >= 60:
            last_announcement_tick = state.tick
            try:
                audio = await generate_announcement(best_announcement, voice="pa")
                is_mock = audio.get("mock", False)
                if is_mock:
                    await _broadcast_json({"type": "pa_announcement", "data": {"text": best_announcement}})
                else:
                    await _broadcast_json({"type": "audio_chunk", "data": audio})
            except Exception:
                await _broadcast_json({"type": "pa_announcement", "data": {"text": best_announcement}})

        await asyncio.sleep(1.0 / (20.0 * state.speed_multiplier))


async def _save_run(state: SimulationState, log_fn, doc_fn) -> None:
    try:
        doc = doc_fn(state)
        run_id = await log_fn(doc)
        if run_id:
            await _broadcast_json({
                "type": "run_saved",
                "data": {"runId": run_id, "finalMetrics": state.metrics},
            })
            logger.info("Run saved to MongoDB: %s", run_id)
    except Exception:
        logger.exception("Failed to save run to MongoDB")


def _event_to_announcement(ev: dict) -> str | None:
    """Map simulation events to PA announcement text."""
    evt_type = ev.get("type", "")

    if evt_type == "fire_started":
        return "Attention. A fire has been reported in the stadium. Please remain calm and follow the illuminated exit signs."
    elif evt_type == "exit_blocked":
        exit_id = ev.get("exit_id", "")
        return f"This exit has been blocked. Please reroute to the nearest available exit. Exit {exit_id} is now closed."
    elif evt_type == "mass_congestion":
        exit_id = ev.get("exit_id", "")
        return f"Warning. High congestion detected near Exit {exit_id}. Please use alternate exits to avoid delays."
    elif evt_type == "evacuation_progress":
        pct = ev.get("percent", 0)
        if pct == 100:
            return "The evacuation is now complete. All sections have been cleared. Thank you for your cooperation."
        elif pct == 75:
            return "Attention. Seventy-five percent of spectators have been evacuated. Please continue toward the nearest exit."
    elif evt_type == "simulation_complete":
        return "The evacuation is now complete. All sections have been cleared. Thank you for your cooperation."

    return None


# ── Responder decision helpers ───────────────────────────────────────────────

def _params_dict(params: Any) -> dict[str, Any]:
    if params is None:
        return {}
    if hasattr(params, "model_dump"):
        return params.model_dump()
    if hasattr(params, "dict"):
        return params.dict()
    if isinstance(params, dict):
        return params
    return {}


def _validate_decision(raw: Any) -> ResponderDecision:
    if isinstance(raw, ResponderDecision):
        return raw
    try:
        if hasattr(ResponderDecision, "model_validate"):
            return ResponderDecision.model_validate(raw)
        return ResponderDecision.parse_obj(raw)
    except Exception:
        return HOLD_POSITION_FALLBACK


def _apply_responder_decision(state: SimulationState, responder: ResponderAgent, decision: ResponderDecision) -> None:
    params = _params_dict(decision.params)

    if decision.action == "redirect_flow":
        from_exit = params.get("from_exit")
        to_exit = params.get("to_exit")
        if from_exit:
            state.grid.adjust_exit_weight(str(from_exit), penalty=2.0)
        if to_exit:
            state.grid.adjust_exit_weight(str(to_exit), bonus=2.0)
    elif decision.action == "open_emergency_exit":
        exit_id = params.get("exit_id")
        if exit_id:
            state.grid.open_exit(str(exit_id))
    elif decision.action == "deploy_barricade":
        x = params.get("x")
        y = params.get("y")
        if x is not None and y is not None:
            state.grid.inject_obstacle(int(x), int(y), "barricade")
            if hasattr(responder, "set_move_target"):
                responder.set_move_target(int(x), int(y))

    responder.last_action = decision
    state.responder_log.append(
        {
            "responderId": responder.responder_id,
            "tick": state.tick,
            "action": decision.action,
            "params": params,
            "reasoning": decision.reasoning,
        }
    )


def _is_conflict(state: SimulationState, decision: ResponderDecision, seen_barricades: set[tuple[int, int]], opened_exits: set[str]) -> bool:
    params = _params_dict(decision.params)

    if decision.action == "deploy_barricade":
        try:
            bx, by = int(params.get("x")), int(params.get("y"))
        except Exception:
            return True
        cell = (bx, by)
        if cell in seen_barricades:
            return True
        seen_barricades.add(cell)
        for eid in opened_exits:
            exit_info = state.grid.get_exit(eid)
            if exit_info:
                ex, ey = exit_info.get("x", -1), exit_info.get("y", -1)
                if abs(bx - ex) <= 3 and abs(by - ey) <= 3:
                    return True

    if decision.action == "open_emergency_exit":
        exit_id = str(params.get("exit_id", ""))
        if not exit_id:
            return True
        if exit_id in opened_exits:
            return True
        opened_exits.add(exit_id)

    if decision.action == "redirect_flow":
        to_exit = str(params.get("to_exit", ""))
        for exit_info in state.grid.exits:
            if exit_info["id"] == to_exit and exit_info.get("status") == "closed":
                return True
        if to_exit:
            target_exit = state.grid.get_exit(to_exit)
            if target_exit:
                ex, ey = target_exit.get("x", -1), target_exit.get("y", -1)
                for bx, by in seen_barricades:
                    if abs(bx - ex) <= 3 and abs(by - ey) <= 3:
                        return True

    return False


# ── Live narration pipeline ───────────────────────────────────────────────────

async def _narrate_responder_decision(responder_id: str, action: str, reasoning: str) -> None:
    from services.gemini import generate_narration_text
    from services.elevenlabs import generate_announcement

    event_desc = f"Responder {responder_id} has decided to {action.replace('_', ' ')}. Reason: {reasoning}"
    try:
        narration = await generate_narration_text(event_desc)
        audio = await generate_announcement(narration, voice="narrator")
        is_mock = audio.get("mock", False)
        if is_mock:
            await _broadcast_json({"type": "pa_announcement", "data": {"text": narration}})
        else:
            await _broadcast_json({"type": "audio_chunk", "data": audio})
    except Exception as exc:
        logger.warning("Narration pipeline failed for %s: %s: %s", responder_id, type(exc).__name__, exc)


# ── Responder loop ───────────────────────────────────────────────────────────

async def _responder_loop(state: SimulationState) -> None:
    from services.db import log_responder_decision

    while state.running:
        _ensure_responders(state)

        decisions_raw = await asyncio.gather(
            *(responder.decide(state) for responder in state.responders),
            return_exceptions=True,
        )

        seen_barricades: set[tuple[int, int]] = set()
        opened_exits: set[str] = set()
        claimed_bottlenecks: set[str] = set()

        for responder, raw in zip(state.responders, decisions_raw):
            decision = HOLD_POSITION_FALLBACK if isinstance(raw, Exception) else _validate_decision(raw)
            if _is_conflict(state, decision, seen_barricades, opened_exits):
                logger.info("Responder decision rejected due to conflict: responder=%s action=%s", responder.responder_id, decision.action)
                continue

            _apply_responder_decision(state, responder, decision)
            params = _params_dict(decision.params)
            target = params.get("to_exit") or params.get("exit_id") or (
                f"{params.get('x')},{params.get('y')}" if "x" in params and "y" in params else None
            )
            logger.info(
                "Responder %s decided %s targeting %s",
                responder.responder_id,
                decision.action,
                target,
            )

            if decision.action == "hold_position" and hasattr(responder, "set_move_target"):
                bottlenecks = state.metrics.get("bottlenecks", [])
                available = [b for b in bottlenecks if b.get("exitId") not in claimed_bottlenecks]
                if available:
                    nearest = min(available, key=lambda b: (
                        (b["position"]["x"] - responder.x) ** 2
                        + (b["position"]["y"] - responder.y) ** 2
                    ))
                    claimed_bottlenecks.add(nearest["exitId"])
                    responder.set_move_target(nearest["position"]["x"], nearest["position"]["y"])

            decision_data = {
                "responderId": responder.responder_id,
                "responder_id": responder.responder_id,
                "action": decision.action,
                "params": params,
                "target": target,
                "reasoning": decision.reasoning,
                "tick": state.tick,
                "scenarioId": state.scenario_id,
                "timestamp": time.time(),
            }

            await broadcast_event("responder_action", decision_data)

            if decision.action != "hold_position":
                asyncio.create_task(log_responder_decision(decision_data.copy()))

                global _last_narration_tick
                if state.tick - _last_narration_tick >= NARRATION_COOLDOWN_TICKS:
                    _last_narration_tick = state.tick
                    asyncio.create_task(
                        _narrate_responder_decision(
                            responder.responder_id,
                            decision.action,
                            decision.reasoning,
                        )
                    )

        await asyncio.sleep(RESPONDER_INTERVAL_SECONDS)


# ── Task management ──────────────────────────────────────────────────────────

async def _stop_running_tasks(state: SimulationState) -> None:
    global sim_task, responder_task

    state.running = False
    await asyncio.sleep(0.1)

    for task in (sim_task, responder_task):
        if task and not task.done():
            task.cancel()

    sim_task = None
    responder_task = None


def _start_runtime_tasks(state: SimulationState) -> None:
    global sim_task, responder_task

    state.running = True
    if sim_task is None or sim_task.done():
        sim_task = asyncio.create_task(_sim_loop(state))
    if responder_task is None or responder_task.done():
        responder_task = asyncio.create_task(_responder_loop(state))


# ── Message handler ──────────────────────────────────────────────────────────

async def _handle_message(state: SimulationState, msg: dict[str, Any]) -> None:
    msg_type = msg.get("type", "")
    data = msg.get("data", {})

    if msg_type == "start_simulation":
        scenario_id = data.get("scenarioId", "default")
        if sim_task and not sim_task.done():
            await _stop_running_tasks(state)

        new_state = _init_state(scenario_id)
        _copy_state(state, new_state)
        _start_runtime_tasks(state)

    elif msg_type == "pause_simulation":
        handle_pause(state)

    elif msg_type == "resume_simulation":
        handle_resume(state)
        _start_runtime_tasks(state)

    elif msg_type == "inject_obstacle":
        handle_inject_obstacle(state, data)

    elif msg_type == "remove_obstacle":
        handle_remove_obstacle(state, data)

    elif msg_type == "set_speed":
        handle_speed(state, data.get("multiplier", 1.0))

    elif msg_type == "toggle_astar":
        handle_toggle_astar(state, data.get("enabled", True))

    elif msg_type == "reset_simulation":
        if sim_task and not sim_task.done():
            await _stop_running_tasks(state)
        handle_reset(state, data.get("agentCount", 200))
        _ensure_responders(state)

    elif msg_type == "load_scenario":
        if sim_task and not sim_task.done():
            await _stop_running_tasks(state)
        scenario_id = data.get("scenarioId", "default")
        load_scenario(state, scenario_id)
        _ensure_responders(state)

    elif msg_type == "load_custom_scenario":
        if sim_task and not sim_task.done():
            await _stop_running_tasks(state)
        load_scenario_from_dict(state, data)
        _ensure_responders(state)

    elif msg_type == "query_gemini":
        question = data.get("question", "")
        if question:
            asyncio.create_task(_handle_query(state, question))

    else:
        logger.warning("Unknown WS message type: %s", msg_type)


async def _handle_query(state: SimulationState, question: str) -> None:
    from services.gemini import query_simulation
    try:
        summary = json.dumps(_state_summary(state))
        result = await query_simulation(question, summary)
        await _broadcast_json({"type": "gemini_analysis", "data": {"text": result}})
    except Exception:
        logger.warning("query_gemini failed for: %s", question[:60])


# ── State summary for analysis ───────────────────────────────────────────────

def _state_summary(state: SimulationState | None) -> dict[str, Any]:
    if state is None:
        return {
            "tick": 0,
            "agents": {"total": 0, "evacuated": 0, "trapped": 0, "active": 0},
            "bottlenecks": [],
            "hazards": [],
            "responderLog": [],
        }

    return {
        "tick": state.tick,
        "agents": {
            "total": len(state.agents),
            "evacuated": state.metrics.get("evacuated", 0),
            "trapped": state.metrics.get("trapped", 0),
            "active": state.metrics.get("active", 0),
        },
        "bottlenecks": state.metrics.get("bottlenecks", []),
        "hazards": state.grid.hazards,
        "responderLog": state.responder_log[-10:],
    }


# ── REST endpoints ───────────────────────────────────────────────────────────

@router.get("/analysis")
async def get_analysis() -> dict[str, Any]:
    return await analyze_simulation_structured(_state_summary(sim_state))


# ── WebSocket endpoint ───────────────────────────────────────────────────────

@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    global sim_state
    await ws.accept()
    connected_clients.append(ws)

    if sim_state is None:
        sim_state = _init_state()
    if not sim_state.running:
        _start_runtime_tasks(sim_state)
    await ws.send_text(json.dumps(state_to_json(sim_state)))

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            if sim_state is None:
                continue
            await _handle_message(sim_state, msg)
    except WebSocketDisconnect:
        pass
    finally:
        if ws in connected_clients:
            connected_clients.remove(ws)
