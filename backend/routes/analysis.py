from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from routes.simulation import broadcast_event, get_sim_state
from services.gemini import (
    query_simulation,
    analyze_simulation,
    generate_scenario,
    generate_post_run_report,
)
from simulation.engine import to_summary_json, validate_scenario

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analysis"])


class QueryRequest(BaseModel):
    question: str


class AnalyzeRequest(BaseModel):
    context: dict[str, Any] = {}


class GenerateScenarioRequest(BaseModel):
    description: str


class PostRunReportRequest(BaseModel):
    run_data: dict[str, Any]


@router.post("/query")
async def query_gemini(body: QueryRequest) -> dict[str, str]:
    state = get_sim_state()
    if state is None:
        summary = '{"status": "No simulation running"}'
    else:
        summary = to_summary_json(state)

    text = await query_simulation(body.question, summary)
    await broadcast_event("gemini_analysis", {"text": text})
    return {"text": text}


@router.post("/analyze")
async def analyze(body: AnalyzeRequest) -> dict[str, str]:
    state = get_sim_state()
    if state is None:
        return {"text": "No simulation running to analyze."}

    summary = to_summary_json(state)
    text = await analyze_simulation(summary)
    await broadcast_event("gemini_analysis", {"text": text})
    return {"text": text}


@router.post("/generate-scenario")
async def gen_scenario(body: GenerateScenarioRequest) -> dict[str, Any]:
    scenario = await generate_scenario(body.description)
    if scenario is None:
        raise HTTPException(502, "Gemini failed to generate a scenario. Try again.")

    ok, msg = validate_scenario(scenario)
    if not ok:
        raise HTTPException(
            422,
            f"Generated scenario failed validation: {msg}. Try a different description.",
        )

    return {"scenario": scenario}


@router.post("/report")
async def post_run_report(body: PostRunReportRequest) -> dict[str, str]:
    text = await generate_post_run_report(body.run_data)
    return {"report": text}
