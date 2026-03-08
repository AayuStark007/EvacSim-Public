from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from simulation.engine import SCENARIOS
from services.db import get_scenarios, get_scenario, save_scenario, get_runs, log_simulation_run

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


class ScenarioCreate(BaseModel):
    name: str
    stadium: dict[str, Any]
    events: list[dict[str, Any]] = []
    agentCount: int = 200


@router.get("")
async def list_scenarios() -> list[dict[str, Any]]:
    built_in = [
        {
            "id": sid,
            "name": sc["name"],
            "description": sc.get("description", ""),
            "agentCount": sc["agent_count"],
        }
        for sid, sc in SCENARIOS.items()
    ]
    db_scenarios = await get_scenarios()
    for s in db_scenarios:
        s["id"] = str(s.pop("_id"))
    return built_in + db_scenarios


@router.post("", status_code=201)
async def create_scenario(body: ScenarioCreate) -> dict[str, Any]:
    scenario_id = await save_scenario(body.model_dump())
    if scenario_id is None:
        raise HTTPException(503, "Database unavailable")
    return {"id": scenario_id}


@router.get("/{scenario_id}")
async def read_scenario(scenario_id: str) -> dict[str, Any]:
    if scenario_id in SCENARIOS:
        sc = SCENARIOS[scenario_id]
        return {
            "id": scenario_id,
            "name": sc["name"],
            "description": sc.get("description", ""),
            "agentCount": sc["agent_count"],
            "events": sc.get("events", []),
        }
    try:
        scenario = await get_scenario(scenario_id)
    except Exception:
        raise HTTPException(400, "Invalid scenario ID")
    if scenario is None:
        raise HTTPException(404, "Scenario not found")
    scenario["id"] = str(scenario.pop("_id"))
    return scenario


# ── Runs ──────────────────────────────────────────────────────────────────────

runs_router = APIRouter(prefix="/runs", tags=["runs"])


class RunCreate(BaseModel):
    scenarioId: str | None = None
    metrics: dict[str, Any] = {}
    responderLog: list[dict[str, Any]] = []
    geminiAnalysis: str | None = None


@runs_router.get("")
async def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    runs = await get_runs(limit=limit)
    for r in runs:
        r["id"] = str(r.pop("_id"))
        if "scenarioId" in r:
            r["scenarioId"] = str(r["scenarioId"])
    return runs


@runs_router.post("", status_code=201)
async def save_run(body: RunCreate) -> dict[str, Any]:
    run_id = await log_simulation_run(body.model_dump())
    if run_id is None:
        raise HTTPException(503, "Database unavailable")
    return {"id": run_id}
