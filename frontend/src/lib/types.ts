// ── Agent & Simulation Types ─────────────────────────────────────────────────

export enum CellType {
  EMPTY = 0,
  WALL = 1,
  EXIT = 2,
  OBSTACLE = 3,
  SEAT = 4,
}

export type AgentState = "evacuating" | "evacuated" | "trapped" | "idle";

export interface Agent {
  id: number;
  x: number;
  y: number;
  state: AgentState;
  mobilityType?: "normal" | "elderly" | "child";
}

export interface Responder {
  id: string;
  x: number;
  y: number;
  lastAction: string;
}

export interface SimMetrics {
  evacuated: number;
  trapped: number;
  active: number;
}

export interface Hazard {
  x: number;
  y: number;
  type: "fire" | "blockage";
}

export interface ExitInfo {
  id: string;
  x: number;
  y: number;
  width: number;
  type: "main" | "emergency";
  status: "open" | "closed" | "emergency_only";
}

// Alias for backward compatibility with Person B's components
export type Metrics = SimMetrics;

export interface SimulationState {
  tick: number;
  agents: Agent[];
  responders: Responder[];
  metrics: SimMetrics;
  hazards: Hazard[];
  exits: ExitInfo[];
  layout?: LayoutData;
}

// ── WebSocket Messages: Backend → Frontend ───────────────────────────────────

export interface StateUpdateMessage {
  type: "state_update";
  data: SimulationState;
}

export interface ResponderActionMessage {
  type: "responder_action";
  data: {
    responderId: string;
    action: string;
    params: Record<string, unknown>;
    reasoning: string;
  };
}

export interface GeminiAnalysisMessage {
  type: "gemini_analysis";
  data: { text: string };
}

export interface AudioChunkMessage {
  type: "audio_chunk";
  data: { base64: string };
}

export interface SimulationCompleteMessage {
  type: "simulation_complete";
  data: { evacuated: number; trapped: number; ticks: number };
}

export interface ErrorMessage {
  type: "error";
  data: { message: string };
}

export interface PaAnnouncementMessage {
  type: "pa_announcement";
  data: { text: string };
}

export type ServerMessage =
  | StateUpdateMessage
  | ResponderActionMessage
  | GeminiAnalysisMessage
  | AudioChunkMessage
  | SimulationCompleteMessage
  | ErrorMessage
  | PaAnnouncementMessage;

// ── WebSocket Messages: Frontend → Backend ───────────────────────────────────

export type ClientMessageType =
  | "start_simulation"
  | "pause_simulation"
  | "resume_simulation"
  | "inject_obstacle"
  | "remove_obstacle"
  | "set_speed"
  | "reset_simulation"
  | "load_scenario"
  | "load_custom_scenario"
  | "query_gemini"
  | "toggle_astar";

export interface Position {
  x: number;
  y: number;
}

export interface InjectObstacleData {
  position: Position;
  obstacleType: "fire" | "blockage";
}

// Legacy message interfaces (Person B's components still use these)
export interface InjectObstacleMessage {
  type: "inject_obstacle";
  data: { x: number; y: number; obstacleType: string };
}

export interface StartSimulationMessage {
  type: "start_simulation";
  data: { scenarioId: string };
}

export interface PauseSimulationMessage {
  type: "pause_simulation";
}

export interface ResumeSimulationMessage {
  type: "resume_simulation";
}

export type ClientMessage =
  | InjectObstacleMessage
  | StartSimulationMessage
  | PauseSimulationMessage
  | ResumeSimulationMessage;

// ── Stadium Layout for Canvas Rendering ──────────────────────────────────────

export interface LayoutRect {
  x: number;
  y: number;
  w: number;
  h: number;
  section?: string;
}

export interface LayoutData {
  walls: LayoutRect[];
  seats: LayoutRect[];
  pitch: LayoutRect;
  concourse: LayoutRect[];
  aisles: LayoutRect[];
}
