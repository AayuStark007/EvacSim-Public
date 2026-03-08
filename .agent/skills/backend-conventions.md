# Backend Conventions

## Stack
- Python 3.12 with type hints on all function signatures
- FastAPI with async endpoints
- WebSocket for real-time simulation streaming
- numpy for efficient grid/vector math
- motor for async MongoDB Atlas access
- google-generativeai for Gemini API
- elevenlabs for TTS

## Structure
- `backend/main.py` — FastAPI app, CORS, startup/shutdown events, launches simulation + responder loops
- `backend/simulation/` — Pure computational code, no I/O (except responder.py which calls Gemini)
  - `engine.py` — Main simulation loop (tick-based, fixed-timestep) + responder loop launcher
  - `agent.py` — Crowd agent class: position, velocity, state, target exit, steering
  - `responder.py` — Responder agent class: position, observation radius, Gemini decision loop
  - `grid.py` — Stadium grid: walls, exits, obstacles, cell types, flow weight adjustments
  - `pathfinding.py` — Flow field generation (Dijkstra), A* fallback
  - `events.py` — Dynamic events: fire spread, obstacle injection
- `backend/routes/` — FastAPI route handlers with WebSocket
- `backend/services/` — External API wrappers

## Simulation Rules
- The tick loop must be pure computation. No await, no I/O, no API calls inside the tick.
- Use a fixed-timestep asyncio loop: `await asyncio.sleep(1/20)` for exactly 20 ticks/sec. This is a headless game server pattern.
- Flow fields are Dijkstra-based (NOT BFS) to support variable movement costs (fire proximity, congestion penalties). Cached and only regenerated when the grid changes.
- Keep A* as a fallback for edge cases where individual agents get stuck in geometric corners the flow field can't resolve.
- Use spatial hashing for efficient neighbor queries (O(1) per agent instead of O(n)). Divide the stadium into buckets; agents only check collisions in their own + adjacent buckets.
- Agent states: "idle" → "evacuating" → "evacuated" or "trapped"
- Fire spreads to adjacent cells every N ticks.

## Responder Agent Rules
- Responder agents are Gemini-powered AI that observe, decide, and act on the simulation.
- The responder decision loop is a SEPARATE async coroutine: `asyncio.create_task(responder_loop(state))`
- Each responder calls Gemini every ~5 seconds with its local observation.
- Gemini returns structured JSON: `{ "action": "...", "params": {...}, "reasoning": "..." }`
- Available actions: `redirect_flow`, `open_emergency_exit`, `deploy_barricade`, `hold_position`
- Actions mutate the grid directly and set `grid.dirty = True` to trigger flow field recalculation.
- Responders are aware of each other's recent actions (passed as context) to prevent conflicts.
- Responder actions are broadcast to the frontend via `responder_action` WebSocket messages.
- Log all decisions to `state.responder_log` for MongoDB persistence and dashboard display.

## Responder Hardening (CRITICAL for demo stability)
1. **Pydantic validation**: Define `ResponderDecision(BaseModel)` with `action: Literal["redirect_flow", "open_emergency_exit", "deploy_barricade", "hold_position"]`, typed params, and `reasoning: str`. ALL Gemini responses must pass through this model. On `ValidationError` or `JSONDecodeError`, fall back to `hold_position`. NEVER apply raw JSON to the grid.
2. **Parallel decide, sequential apply**: Call all responders via `asyncio.gather` for speed, then apply decisions one by one with a conflict check (e.g., don't redirect crowd TO an exit another responder just barricaded). Conflicting decisions get downgraded to `hold_position`.
3. **numpy flow fields**: Use numpy arrays for cost grids and flow vectors. Keeps Dijkstra under 5ms. Only use `asyncio.to_thread()` if stutter is measured during testing.

## Gemini API Rules
- ALWAYS set `response_mime_type="application/json"` when calling Gemini for structured data (responder decisions, scenario generation). Unstructured markdown responses will break the parser.
- Use `gemini-3-flash` for responder brains and real-time analysis (speed), `gemini-3-pro` for post-run reports (quality).
- 5 responders × 1 call/5s = ~1 Gemini call/second. Well within rate limits.

## ElevenLabs Streaming
- Stream TTS audio as binary chunks over WebSocket to the frontend.
- The frontend CANNOT use `<audio>` tags for this — it must use Web Audio API or MSE.
- Pre-generate common PA announcements at server startup to eliminate latency during demo.

## WebSocket Protocol
- Backend sends `state_update` messages at ~20fps with agent positions and metrics
- Frontend sends `inject_obstacle`, `start_simulation`, `pause_simulation`, `query_gemini`
- All messages are JSON with a "type" field

## API Endpoints
- `GET /scenarios` — List saved scenarios
- `POST /scenarios` — Create new scenario
- `GET /scenarios/{id}` — Load specific scenario
- `POST /runs` — Save a completed run with metrics
- `GET /runs` — List past runs for comparison
- `POST /analyze` — Send state to Gemini for analysis
- `POST /query` — Natural language query to Gemini
- `POST /announce` — Generate ElevenLabs PA announcement
- `POST /generate-scenario` — Ask Gemini to generate a scenario from a text description
