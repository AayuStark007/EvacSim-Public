# Frontend Conventions

## Stack
- Next.js 14 with App Router
- TypeScript in strict mode
- Tailwind CSS for styling
- shadcn/ui for UI components
- HTML5 Canvas for simulation rendering
- Framer Motion for UI animations

## Component Rules
- One component per file in `frontend/src/components/`
- Use functional components with hooks only
- Props interfaces defined above each component
- Canvas rendering logic lives in `useCanvas.ts` hook, not in the component

## Key Components
- `SimulationCanvas.tsx` — The main 2D stadium renderer (Canvas). Renders both crowd agents (small dots) and responder agents (larger distinct icons in cyan).
- `ControlPanel.tsx` — Obstacle injection buttons, play/pause, speed controls
- `MetricsDashboard.tsx` — Evacuation stats, flow rates, bottleneck indicators
- `ResponderLog.tsx` — Live scrolling feed of responder agent decisions with action type, reasoning text, and timestamp. Visually prominent — this is how judges see the AI thinking.
- `GeminiChat.tsx` — Natural language query interface for Gemini
- `VoiceStatus.tsx` — Shows when PA is speaking, audio controls
- `ScenarioSelector.tsx` — Dropdown to pick preset evacuation scenarios

## State Management
- `useSimulation` hook manages WebSocket connection and simulation state
- React Context for global state (simulation config, connection status)
- No Redux, no Zustand — keep it simple

## CRITICAL: Canvas Rendering Architecture
- NEVER put agent positions into useState — it will trigger full VDOM reconciliation at 20fps and kill performance
- Write incoming WebSocket payloads to a mutable `React.useRef` (the "state buffer")
- Run a standalone `requestAnimationFrame` loop that reads from the ref and draws to Canvas
- Lerp (linearly interpolate) agent positions between the previous and current server tick to get smooth 60fps animation from 20fps server data:
  `rendered_pos = prev_pos + (curr_pos - prev_pos) * interpolation_factor`
- The rAF loop and React render cycle must be fully decoupled

## Audio Playback
- ElevenLabs streams chunked binary audio over WebSocket
- Standard `<audio>` tags cannot handle live binary streams
- Use the Web Audio API (`AudioContext` + `AudioBufferSourceNode`) or Media Source Extensions to queue and play chunks without gaps or stuttering

## Design System
- Dark theme: bg-slate-950, text-slate-100
- Accent colors: red-500 (danger/fire), green-500 (safe/evacuated), amber-500 (warning/congestion), blue-500 (crowd agents), cyan-400 (responder agents — must be visually distinct and larger)
- Font: Inter (system) for UI, monospace for metrics
- Canvas takes 60%+ of viewport width
- Minimal chrome — every pixel serves a purpose
