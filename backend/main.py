from __future__ import annotations

import os
try:
    import certifi
    os.environ["GRPC_DEFAULT_SSL_ROOTS_FILE_PATH"] = certifi.where()
    os.environ["SSL_CERT_FILE"] = certifi.where()
except ImportError:
    pass

import logging
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.analysis import router as analysis_router
from routes.scenarios import router as scenarios_router, runs_router
from routes.simulation import router as simulation_router
from routes.voice import router as voice_router
from services.db import connect_db, close_db, get_db
from services.elevenlabs import init_elevenlabs, pregenerate_pa_cache

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_elevenlabs()
    await connect_db()
    await pregenerate_pa_cache()
    yield
    await close_db()


app = FastAPI(title="EvacSim", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(simulation_router)
app.include_router(scenarios_router)
app.include_router(runs_router)
app.include_router(voice_router)
app.include_router(analysis_router)


@app.get("/")
async def root_health() -> dict:
    return {"status": "EvacSim backend running"}


@app.get("/health")
async def health() -> dict:
    db = get_db()
    return {"status": "ok", "db": "connected" if db is not None else "disconnected"}
