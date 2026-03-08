from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

try:
    from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
except ImportError:  # Optional dependency in local/dev runs
    AsyncIOMotorClient = Any  # type: ignore[assignment]
    AsyncIOMotorDatabase = Any  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None

DB_NAME = "evacsim"


async def connect_db() -> None:
    """Call once at app startup."""
    global _client, _db
    if AsyncIOMotorClient is Any:
        logger.warning("motor is not installed — database disabled")
        return
    uri = os.getenv("MONGODB_URI")
    if not uri:
        logger.warning("MONGODB_URI not set — database disabled")
        return
    _client = AsyncIOMotorClient(uri)
    _db = _client[DB_NAME]
    try:
        await _client.admin.command("ping")
        logger.info("MongoDB Atlas connected (%s)", DB_NAME)
    except Exception:
        logger.exception("MongoDB connection failed")
        _client = None
        _db = None


async def close_db() -> None:
    """Call once at app shutdown."""
    global _client, _db
    if _client:
        _client.close()
        _client = None
        _db = None
        logger.info("MongoDB connection closed")


def get_db() -> AsyncIOMotorDatabase | None:
    """Returns the database handle, or None if not connected."""
    return _db


# ── Runs ──────────────────────────────────────────────────────────────────────

async def log_simulation_run(run_data: dict[str, Any]) -> str | None:
    """Insert a completed simulation run. Returns the inserted ID or None."""
    if _db is None:
        logger.warning("DB not connected — skipping run log")
        return None
    run_data.setdefault("completedAt", datetime.now(timezone.utc))
    result = await _db.runs.insert_one(run_data)
    logger.info("Logged run %s", result.inserted_id)
    return str(result.inserted_id)


async def log_responder_decision(decision: dict[str, Any]) -> None:
    if _db is None:
        return
    decision.setdefault("timestamp", datetime.now(timezone.utc))
    await _db.responder_decisions.insert_one(decision)


async def get_runs(limit: int = 20) -> list[dict[str, Any]]:
    if _db is None:
        return []
    cursor = _db.runs.find().sort("completedAt", -1).limit(limit)
    return await cursor.to_list(length=limit)


# ── Trajectories ──────────────────────────────────────────────────────────────

async def log_trajectory(tick: int, agents: list[dict[str, Any]]) -> None:
    """Snapshot agent positions for replay/analysis. Called every ~100 ticks."""
    if _db is None:
        return
    await _db.trajectories.insert_one({
        "tick": tick,
        "timestamp": datetime.now(timezone.utc),
        "agents": agents,
    })


# ── Scenarios ─────────────────────────────────────────────────────────────────

async def save_scenario(scenario: dict[str, Any]) -> str | None:
    if _db is None:
        return None
    scenario.setdefault("createdAt", datetime.now(timezone.utc))
    result = await _db.scenarios.insert_one(scenario)
    return str(result.inserted_id)


async def get_scenarios() -> list[dict[str, Any]]:
    if _db is None:
        return []
    cursor = _db.scenarios.find().sort("createdAt", -1)
    return await cursor.to_list(length=100)


async def get_scenario(scenario_id: str) -> dict[str, Any] | None:
    if _db is None:
        return None
    try:
        from bson import ObjectId
    except ImportError:
        logger.warning("bson is not installed — scenario lookup by ObjectId disabled")
        return None
    return await _db.scenarios.find_one({"_id": ObjectId(scenario_id)})
