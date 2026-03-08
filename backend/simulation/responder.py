from __future__ import annotations

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field


class RedirectParams(BaseModel):
    from_exit: str = Field(..., min_length=1)
    to_exit: str = Field(..., min_length=1)


class ExitParams(BaseModel):
    exit_id: str = Field(..., min_length=1)


class BarricadeParams(BaseModel):
    x: int
    y: int


class ResponderDecision(BaseModel):
    action: Literal[
        "redirect_flow",
        "open_emergency_exit",
        "deploy_barricade",
        "hold_position",
    ]
    params: Optional[Union[RedirectParams, ExitParams, BarricadeParams]] = None
    reasoning: str = Field(default="")


HOLD_POSITION_FALLBACK = ResponderDecision(
    action="hold_position",
    params=None,
    reasoning="Fallback: invalid or unavailable responder decision.",
)


class ResponderAgent:
    def __init__(self, responder_id: str, x: int, y: int, sector_radius: int = 10) -> None:
        self.responder_id = responder_id
        self.x: float = float(x)
        self.y: float = float(y)
        self.sector_radius = sector_radius
        self.target_x: float | None = None
        self.target_y: float | None = None
        self.speed: float = 1.5

    def set_move_target(self, tx: float, ty: float) -> None:
        self.target_x = float(tx)
        self.target_y = float(ty)

    def step(self, dt: float) -> None:
        if self.target_x is None or self.target_y is None:
            return
        dx = self.target_x - self.x
        dy = self.target_y - self.y
        dist = (dx * dx + dy * dy) ** 0.5
        if dist < 0.5:
            self.x = self.target_x
            self.y = self.target_y
            self.target_x = None
            self.target_y = None
            return
        move_dist = min(self.speed * dt, dist)
        self.x += dx / dist * move_dist
        self.y += dy / dist * move_dist

    def observe(self, state: Any) -> dict[str, Any]:
        try:
            from simulation.engine import get_sector_info
        except ImportError:
            from backend.simulation.engine import get_sector_info

        sector = get_sector_info(float(self.x), float(self.y), float(self.sector_radius), state)

        exit_status: dict[str, str] = {}
        for e in getattr(getattr(state, "grid", None), "exits", []):
            exit_status[e["id"]] = e.get("status", "open")

        recent_actions = getattr(state, "responder_log", [])[-10:]

        total_agents = len(getattr(state, "agents", []))
        metrics = getattr(state, "metrics", {})
        evacuated = metrics.get("evacuated", 0)
        trapped = metrics.get("trapped", 0)

        return {
            "responder_id": self.responder_id,
            "position": {"x": self.x, "y": self.y},
            "sector_radius": self.sector_radius,
            "crowd_density": sector.get("density", 0),
            "nearby_hazards": sector.get("nearby_hazards", []),
            "exit_status": exit_status,
            "nearest_exit": sector.get("nearest_exit"),
            "trapped_count": sector.get("trapped_count", 0),
            "congestion_score": sector.get("congestion_score", 0),
            "recent_actions": recent_actions,
            "total_agents": total_agents,
            "evacuated": evacuated,
            "trapped_global": trapped,
            "evacuation_progress_pct": round(evacuated / max(total_agents, 1) * 100),
            "tick": getattr(state, "tick", 0),
        }

    async def decide(self, state: Any) -> ResponderDecision:
        try:
            from services.gemini import responder_decide
        except ImportError:
            from backend.services.gemini import responder_decide

        observation = self.observe(state)
        decision = await responder_decide(observation)
        if not isinstance(decision, ResponderDecision):
            return HOLD_POSITION_FALLBACK

        if decision.action == "hold_position":
            hazards = observation.get("nearby_hazards", [])
            crowd_density = observation.get("crowd_density", 0) or 0
            congestion = observation.get("congestion_score", 0) or 0
            if crowd_density > 15 and congestion >= 4:
                bx = int(self.x)
                by = int(self.y)
                if hazards:
                    first = hazards[0]
                    bx = int(first.get("x", self.x)) if isinstance(first, dict) else bx
                    by = int(first.get("y", self.y)) if isinstance(first, dict) else by
                return ResponderDecision(
                    action="deploy_barricade",
                    params=BarricadeParams(x=bx, y=by),
                    reasoning="High congestion; deploying barricade to regulate crowd flow.",
                )

        return decision
