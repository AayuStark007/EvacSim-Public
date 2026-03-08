from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any, Dict, Optional, Tuple

try:
    import certifi
    os.environ.setdefault("GRPC_DEFAULT_SSL_ROOTS_FILE_PATH", certifi.where())
except ImportError:
    pass

import google.generativeai as genai

try:
    from simulation.responder import (
        HOLD_POSITION_FALLBACK, BarricadeParams, ExitParams, RedirectParams, ResponderDecision,
    )
except ImportError:
    from backend.simulation.responder import (
        HOLD_POSITION_FALLBACK, BarricadeParams, ExitParams, RedirectParams, ResponderDecision,
    )


MODEL_NAME = "gemini-2.5-flash"
REPORT_MODEL_NAME = "gemini-2.5-pro"
CACHE_TTL_SECONDS = 5
MIN_CALL_INTERVAL_SECONDS = 3
MAX_CACHE_ITEMS = 64

_logger = logging.getLogger(__name__)
_last_gemini_call = 0.0
_rate_limit_lock = asyncio.Lock()
_decision_cache: Dict[str, Tuple[float, ResponderDecision]] = {}
_responder_last_call: Dict[str, float] = {}


def _demo_fallback(observation: Dict[str, Any]) -> Optional[ResponderDecision]:
    exit_status = observation.get("exit_status", {})
    blocked = [eid for eid, s in exit_status.items() if str(s).lower() in ("closed", "blocked")]
    open_exits = [eid for eid, s in exit_status.items() if str(s).lower() == "open"]
    density = observation.get("crowd_density", 0) or 0
    congestion = observation.get("congestion_score", 0) or 0

    if blocked and density > 10 and open_exits:
        return ResponderDecision(
            action="redirect_flow",
            params=RedirectParams(from_exit=blocked[0], to_exit=open_exits[0]),
            reasoning=f"Exit {blocked[0]} blocked with {density} agents nearby; redirecting to {open_exits[0]}.",
        )

    if congestion >= 7 and open_exits:
        emergency = [eid for eid in ("E", "F") if eid not in open_exits]
        if emergency:
            return ResponderDecision(
                action="open_emergency_exit",
                params=ExitParams(exit_id=emergency[0]),
                reasoning=f"Severe congestion (score {congestion}/10); opening emergency exit {emergency[0]}.",
            )

    if congestion >= 5 and density > 25:
        pos = observation.get("position", {})
        bx = max(1, min(98, int(pos.get("x", 50))))
        by = max(1, min(78, int(pos.get("y", 40))))
        return ResponderDecision(
            action="deploy_barricade",
            params=BarricadeParams(x=bx, y=by),
            reasoning=f"High crowd density ({density} agents) with congestion {congestion}/10; deploying barricade to regulate flow.",
        )

    return None


def _configure_gemini() -> bool:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return False
    genai.configure(api_key=api_key)
    return True


def _compact_observation(observation: Dict[str, Any]) -> Dict[str, Any]:
    exit_status = observation.get("exit_status", {})
    blocked_exits = [eid for eid, status in exit_status.items() if str(status).lower() in {"closed", "blocked", "offline"}]
    recent_actions = observation.get("recent_actions", [])
    responder_positions = []
    for item in recent_actions:
        if isinstance(item, dict) and "responderId" in item and "params" in item:
            responder_positions.append({"responderId": item.get("responderId"), "params": item.get("params")})

    return {
        "crowd_density": observation.get("crowd_density"),
        "nearby_hazards": observation.get("nearby_hazards", []),
        "exit_status": exit_status,
        "blocked_exits": blocked_exits,
        "crowd_flow_direction": observation.get("crowd_flow_direction", "unknown"),
        "responder_positions": responder_positions,
        "recent_responder_actions": recent_actions,
        "evacuation_pct": observation.get("evacuation_progress_pct", 0),
        "trapped_count": observation.get("trapped_count", 0),
        "tick": observation.get("tick", 0),
    }


def _build_responder_prompt(observation: Dict[str, Any]) -> str:
    compact = _compact_observation(observation)
    responder_id = observation.get("responder_id", "?")
    pos = observation.get("position", {})

    return (
        f"You are Emergency Responder {responder_id} in a World Cup stadium evacuation simulation. "
        f"You are at position ({pos.get('x', 0)}, {pos.get('y', 0)}).\n\n"
        "YOUR OBSERVATION:\n"
        f"- Crowd density in your sector: {compact.get('crowd_density', 0)} agents\n"
        f"- Trapped agents nearby: {compact.get('trapped_count', 0)}\n"
        f"- Evacuation progress: {compact.get('evacuation_pct', 0)}%\n"
        f"- Nearby hazards: {json.dumps(compact.get('nearby_hazards', []), ensure_ascii=True)}\n"
        f"- Exit status: {json.dumps(compact.get('exit_status', {}), ensure_ascii=True)}\n"
        f"- Blocked exits: {json.dumps(compact.get('blocked_exits', []), ensure_ascii=True)}\n"
        f"- Recent responder actions: {json.dumps(compact.get('recent_responder_actions', [])[-3:], ensure_ascii=True)}\n\n"
        "AVAILABLE ACTIONS (pick exactly ONE):\n"
        '1. "redirect_flow" - Redirect crowd from congested exit to less congested one. '
        'params: {"from_exit": "<exit_id>", "to_exit": "<exit_id>"}\n'
        '2. "open_emergency_exit" - Open an emergency-only exit (E or F). '
        'params: {"exit_id": "<exit_id>"}\n'
        '3. "deploy_barricade" - Place a barrier to regulate crowd flow at a bottleneck or near a hazard. '
        'params: {"x": <int>, "y": <int>}\n'
        '4. "hold_position" - No action needed right now. params: null\n\n'
        "Rules:\n"
        "- Never redirect toward a blocked or closed exit.\n"
        "- Prefer exits with lower congestion.\n"
        "- Only open emergency exits (E, F) if main exits are insufficient.\n"
        "- Deploy barricade to break up crowd density at bottlenecks or near hazards.\n"
        "- Avoid conflicting with recent responder actions.\n\n"
        "Return ONLY valid JSON:\n"
        '{"action": "...", "params": {...}, "reasoning": "one sentence explaining why"}'
    )


def _extract_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text.strip():
                return part_text.strip()

    return ""


def _validate_decision(data: Dict[str, Any]) -> ResponderDecision:
    if hasattr(ResponderDecision, "model_validate"):
        return ResponderDecision.model_validate(data)
    return ResponderDecision.parse_obj(data)


def _normalize_action_name(action: Any) -> str:
    if not isinstance(action, str):
        return "hold_position"
    normalized = action.strip().lower()
    action_map = {
        "redirect_flow": "redirect_flow",
        "open_emergency_exit": "open_emergency_exit",
        "deploy_barricade": "deploy_barricade",
        "hold_position": "hold_position",
        "guide_to_exit": "redirect_flow",
        "barricade": "deploy_barricade",
        "redirect": "redirect_flow",
        "open_exit": "open_emergency_exit",
    }
    return action_map.get(normalized, normalized)


def _normalize_decision_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(data, dict):
        return {"action": "hold_position", "params": None, "reasoning": "Invalid decision payload."}

    action = _normalize_action_name(data.get("action"))
    reasoning = data.get("reasoning") or data.get("reason") or ""
    params = data.get("params")
    target = data.get("target")

    if params is None and target is not None:
        if action == "redirect_flow":
            if isinstance(target, dict):
                params = {
                    "from_exit": str(target.get("from_exit", "A")),
                    "to_exit": str(target.get("to_exit", target.get("exit_id", "A"))),
                }
            else:
                params = {"from_exit": "A", "to_exit": str(target)}
        elif action == "open_emergency_exit":
            params = {"exit_id": str(target)}
        elif action == "deploy_barricade":
            if isinstance(target, dict):
                params = {"x": int(target.get("x", 0)), "y": int(target.get("y", 0))}
            elif isinstance(target, str) and "," in target:
                x_str, y_str = target.split(",", 1)
                params = {"x": int(x_str.strip()), "y": int(y_str.strip())}

    if action == "hold_position":
        params = None

    return {"action": action, "params": params, "reasoning": str(reasoning)}


def _generate_decision_sync(prompt: str) -> ResponderDecision:
    model = genai.GenerativeModel(MODEL_NAME)
    response = model.generate_content(
        prompt,
        generation_config={"response_mime_type": "application/json"},
    )
    raw_text = _extract_text(response)
    if not raw_text:
        return HOLD_POSITION_FALLBACK

    parsed = json.loads(raw_text)
    if not isinstance(parsed, dict):
        return HOLD_POSITION_FALLBACK

    normalized = _normalize_decision_payload(parsed)
    return _validate_decision(normalized)


def _cache_key(observation: Dict[str, Any]) -> str:
    compact = _compact_observation(observation)
    return json.dumps(compact, sort_keys=True, ensure_ascii=True)


def _cache_get(key: str, now: float) -> Optional[ResponderDecision]:
    entry = _decision_cache.get(key)
    if not entry:
        return None
    ts, decision = entry
    if now - ts > CACHE_TTL_SECONDS:
        _decision_cache.pop(key, None)
        return None
    return decision


def _cache_set(key: str, decision: ResponderDecision, now: float) -> None:
    _decision_cache[key] = (now, decision)
    if len(_decision_cache) > MAX_CACHE_ITEMS:
        expired_keys = [k for k, (ts, _) in _decision_cache.items() if now - ts > CACHE_TTL_SECONDS]
        for expired_key in expired_keys:
            _decision_cache.pop(expired_key, None)
        if len(_decision_cache) > MAX_CACHE_ITEMS:
            oldest_key = min(_decision_cache, key=lambda item_key: _decision_cache[item_key][0])
            _decision_cache.pop(oldest_key, None)


async def _wait_for_rate_limit() -> None:
    global _last_gemini_call
    async with _rate_limit_lock:
        now = time.time()
        elapsed = now - _last_gemini_call
        if elapsed < MIN_CALL_INTERVAL_SECONDS:
            await asyncio.sleep(MIN_CALL_INTERVAL_SECONDS - elapsed)
        _last_gemini_call = time.time()


async def responder_decide(observation: Dict[str, Any]) -> ResponderDecision:
    decision = HOLD_POSITION_FALLBACK
    try:
        if not _configure_gemini():
            _logger.debug("Gemini fallback used")
        else:
            now = time.time()
            responder_id = str(observation.get("responder_id", "unknown"))
            last_responder_call = _responder_last_call.get(responder_id, 0.0)
            if now - last_responder_call < MIN_CALL_INTERVAL_SECONDS:
                _logger.debug("Gemini rate-limited, using cache/fallback")
            else:
                _responder_last_call[responder_id] = now

                key = _cache_key(observation)
                cached = _cache_get(key, now)
                if cached is not None:
                    _logger.debug("Gemini decision from cache")
                    decision = cached
                else:
                    _logger.debug("Gemini decision requested")
                    prompt = _build_responder_prompt(observation)
                    decision = await asyncio.wait_for(
                        asyncio.to_thread(_generate_decision_sync, prompt),
                        timeout=10,
                    )
                    _cache_set(key, decision, time.time())
                    _logger.debug("Gemini decision received")
    except Exception as exc:
        _logger.warning("Gemini call failed (%s: %s), using fallback", type(exc).__name__, exc)

    if decision.action == "hold_position":
        demo = _demo_fallback(observation)
        if demo is not None:
            return demo

    return decision


# ── NL Query ──────────────────────────────────────────────────────────────────

async def query_simulation(question: str, state_summary_json: str) -> str:
    if not _configure_gemini():
        return "Gemini API key not configured."

    prompt = (
        "You are an analytics assistant for EvacSim, a World Cup stadium evacuation simulation. "
        "Answer the user's question concisely based on the data below. "
        "Be specific with numbers and cite responder IDs when relevant.\n\n"
        f"Simulation state:\n{state_summary_json}\n\n"
        f"User question: {question}"
    )
    try:
        await _wait_for_rate_limit()
        model = genai.GenerativeModel(MODEL_NAME)
        response = await asyncio.to_thread(model.generate_content, prompt)
        text = _extract_text(response)
        return text or "No response from Gemini."
    except Exception as exc:
        _logger.exception("Gemini query failed")
        return f"Gemini query failed: {exc}"


# ── Tactical Analysis ─────────────────────────────────────────────────────────

async def analyze_simulation(state_summary_json: str) -> str:
    if not _configure_gemini():
        return "Gemini API key not configured."

    prompt = (
        "You are a tactical evacuation analyst for a World Cup stadium simulation called EvacSim. "
        "Provide a concise assessment (3-5 bullet points) covering:\n"
        "1. Current risk level (LOW / MEDIUM / HIGH / CRITICAL)\n"
        "2. Bottleneck severity and affected exits\n"
        "3. AI Responder agent performance — are their decisions helping?\n"
        "4. Recommended next action for responders\n\n"
        "Be specific with numbers. Keep each bullet to one sentence.\n\n"
        f"Current state:\n{state_summary_json}"
    )
    try:
        await _wait_for_rate_limit()
        model = genai.GenerativeModel(MODEL_NAME)
        response = await asyncio.to_thread(model.generate_content, prompt)
        text = _extract_text(response)
        return text or "No analysis available."
    except Exception as exc:
        _logger.exception("Gemini analysis failed")
        return f"Gemini analysis failed: {exc}"


# ── Scenario Generation ───────────────────────────────────────────────────────

SCENARIO_GEN_PROMPT = (
    "You are a scenario designer for EvacSim, a stadium evacuation simulation. "
    "Generate a disaster scenario as JSON based on the user's description.\n\n"
    "The stadium is 100 units wide x 80 units tall.\n"
    "Available exit IDs:\n"
    "  Main exits (open by default): A (top center), B (bottom center), C (left center), "
    "D (right center), G (top right), H (bottom left)\n"
    "  Emergency exits (closed by default, can be opened by responders): E (top left), F (bottom right)\n\n"
    "Valid event types: fire, blockage, close_exit.\n"
    "Fire/blockage events need position: {x: 0-99, y: 0-79}.\n"
    "close_exit events need exit_id: one of A, B, C, D, G, H.\n"
    "Events have a 'time' field in seconds (will be converted to ticks at 20fps).\n\n"
    "Be creative and dramatic. Generate 2-4 events that create interesting evacuation dynamics.\n\n"
    "Return ONLY valid JSON with this exact schema:\n"
    "{\n"
    '  "name": "string — short scenario title",\n'
    '  "description": "string — 1-2 sentence description",\n'
    '  "agentCount": number (100-600),\n'
    '  "responderCount": number (3-8),\n'
    '  "events": [\n'
    '    {"time": number, "type": "fire"|"blockage"|"close_exit", "position": {"x": number, "y": number}} or\n'
    '    {"time": number, "type": "close_exit", "exit_id": "A"|"B"|"C"|"D"|"G"|"H"}\n'
    "  ]\n"
    "}\n\n"
)


def _generate_scenario_sync(prompt: str) -> str:
    model = genai.GenerativeModel(MODEL_NAME)
    response = model.generate_content(
        prompt,
        generation_config={"response_mime_type": "application/json"},
    )
    return _extract_text(response)


async def generate_scenario(description: str) -> Dict[str, Any] | None:
    if not _configure_gemini():
        return None

    prompt = SCENARIO_GEN_PROMPT + f"User description: {description}"
    try:
        await _wait_for_rate_limit()
        raw_text = await asyncio.wait_for(
            asyncio.to_thread(_generate_scenario_sync, prompt),
            timeout=10,
        )
        if not raw_text:
            return None
        scenario = json.loads(raw_text)
        if not isinstance(scenario, dict):
            return None
        scenario.setdefault("agentCount", 200)
        scenario.setdefault("events", [])
        scenario.setdefault("name", "Generated Scenario")
        return scenario
    except Exception:
        _logger.exception("Gemini scenario generation failed")
        return None


# ── Live Narration ────────────────────────────────────────────────────────────

NARRATION_PROMPT = (
    "You are a calm, professional stadium announcer narrating an evacuation simulation. "
    "Write ONE short sentence (max 25 words) describing this event for a live broadcast. "
    "Be dramatic but factual. Do not use markdown.\n\n"
    "Event: {event_description}"
)


def _generate_narration_sync(event_description: str) -> str:
    model = genai.GenerativeModel(MODEL_NAME)
    response = model.generate_content(
        NARRATION_PROMPT.format(event_description=event_description),
    )
    return _extract_text(response)


async def generate_narration_text(event_description: str) -> str:
    if not _configure_gemini():
        return event_description

    try:
        text = await asyncio.wait_for(
            asyncio.to_thread(_generate_narration_sync, event_description),
            timeout=5,
        )
        return text or event_description
    except Exception:
        _logger.debug("Narration generation failed, using raw description")
        return event_description


# ── Post-Run Report ───────────────────────────────────────────────────────────

async def generate_post_run_report(run_doc: Dict[str, Any]) -> str:
    if not _configure_gemini():
        return "Gemini API key not configured."

    prompt = (
        "You are writing an after-action report for a World Cup stadium evacuation simulation run (EvacSim). "
        "Provide a concise but thorough analysis covering:\n"
        "1. Overall evacuation performance (time, success rate, agents evacuated vs trapped)\n"
        "2. Exit utilization and bottleneck analysis\n"
        "3. AI Responder agent performance — evaluate each decision and its impact\n"
        "4. Key lessons and recommendations for improving the evacuation plan\n"
        "5. Would the outcome have been different without AI responders?\n\n"
        "Be specific with numbers. Use markdown formatting.\n\n"
        f"Run data:\n{json.dumps(run_doc, default=str, indent=2)}"
    )
    try:
        await _wait_for_rate_limit()
        model = genai.GenerativeModel(REPORT_MODEL_NAME)
        response = await asyncio.to_thread(model.generate_content, prompt)
        text = _extract_text(response)
        return text or "Report generation failed."
    except Exception as exc:
        _logger.exception("Gemini post-run report failed")
        return f"Report generation failed: {exc}"
