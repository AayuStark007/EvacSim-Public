# EvacSim — HackCU 12 Project Context

## What We're Building
A real-time digital twin of a World Cup stadium that simulates crowd evacuation during emergencies using a **two-tier agent system**:
- **200-500 Crowd Agents** (algorithmic): Follow Dijkstra-based flow fields + steering behaviors
- **5-10 Responder Agents** (Gemini-powered AI): Autonomously observe their sector, call Gemini to decide actions (redirect crowd flow, open emergency exits, deploy barricades), and directly mutate the simulation grid

Judges can dynamically inject disasters. Responder agents react autonomously. ElevenLabs voices the stadium PA and narrates responder decisions. MongoDB Atlas stores scenarios, runs, and responder decision logs.

## Architecture
- **Frontend** (Next.js + Canvas + Framer Motion): Renders stadium, crowd agents (small dots), responder agents (large cyan icons), heat maps, responder activity log, and controls
- **Backend** (Python FastAPI): Runs the simulation tick loop (crowd agents) + responder decision loop (Gemini calls) as separate async coroutines, streams state via WebSocket
- **Gemini API**: Powers responder agent brains, tactical analysis, NL queries, scenario generation, post-run reports (5 integration points)
- **ElevenLabs**: PA announcements and live narration of evacuation events + responder decisions
- **MongoDB Atlas**: Stores scenarios, run history, responder decision logs, and agent trajectories

## Directory Structure
```
frontend/src/components/  — React UI components (includes ResponderLog.tsx)
frontend/src/hooks/        — useSimulation, useCanvas, useAudio
frontend/src/lib/          — api.ts, ws.ts, types.ts
backend/simulation/        — engine.py, agent.py, responder.py, grid.py, pathfinding.py, events.py
backend/routes/            — simulation.py, scenarios.py, analysis.py, voice.py
backend/services/          — gemini.py, elevenlabs.py, db.py
```

## Key Constraints
- This is a 24-hour hackathon. Shipping > perfection.
- The simulation must handle 200-500 crowd agents at 20+ ticks/sec.
- The Canvas rendering must be smooth at 60fps (lerp between 20fps server ticks via requestAnimationFrame).
- Responder Gemini calls happen in a separate async loop every ~5 seconds, NEVER inside the tick.
- WebSocket streams JSON state updates from backend to frontend.
- All backend code is async Python. All frontend code is TypeScript.
