from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import google.generativeai as genai


MODEL_NAME = "gemini-2.5-flash"


def _configure_gemini() -> bool:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return False
    genai.configure(api_key=api_key)
    return True


def _build_prompt(state_summary: dict[str, Any]) -> str:
    return (
        "Analyze evacuation performance and suggest improvements. "
        "Return JSON with keys: risk_level, summary, recommendations (array of strings).\n\n"
        f"State summary:\n{json.dumps(state_summary, ensure_ascii=True)}"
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


def _generate_sync(prompt: str) -> dict[str, Any]:
    model = genai.GenerativeModel(MODEL_NAME)
    response = model.generate_content(
        prompt,
        generation_config={"response_mime_type": "application/json"},
    )
    raw = _extract_text(response)
    parsed = json.loads(raw) if raw else {}
    if isinstance(parsed, dict):
        return parsed
    return {}


async def analyze_simulation_structured(state_summary: dict[str, Any]) -> dict[str, Any]:
    fallback = {
        "risk_level": "unknown",
        "summary": "Analysis unavailable.",
        "recommendations": ["Use hold position fallback when AI is unavailable."],
    }

    try:
        if not _configure_gemini():
            return fallback

        prompt = _build_prompt(state_summary)
        result = await asyncio.wait_for(asyncio.to_thread(_generate_sync, prompt), timeout=3)
        if not isinstance(result, dict):
            return fallback
        result.setdefault("risk_level", "unknown")
        result.setdefault("summary", "No summary provided.")
        result.setdefault("recommendations", [])
        return result
    except Exception:
        return fallback
