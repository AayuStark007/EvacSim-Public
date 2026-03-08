const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    throw new Error(`API ${res.status}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

// ── Scenarios ────────────────────────────────────────────────────────────────

export interface ScenarioSummary {
  _id: string;
  id?: string;
  name: string;
  agentCount: number;
  description?: string;
  createdAt?: string;
}

export interface Scenario extends ScenarioSummary {
  stadium: Record<string, unknown>;
  events: Record<string, unknown>[];
}

export function fetchScenarios(): Promise<ScenarioSummary[]> {
  return request("/scenarios");
}

export function fetchScenario(id: string): Promise<Scenario> {
  return request(`/scenarios/${id}`);
}

export const loadScenario = fetchScenario;

export function createScenario(data: {
  name: string;
  stadium: Record<string, unknown>;
  events?: Record<string, unknown>[];
  agentCount?: number;
}): Promise<{ id: string }> {
  return request("/scenarios", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// ── Runs ─────────────────────────────────────────────────────────────────────

export interface RunSummary {
  id: string;
  scenarioId?: string;
  metrics: {
    totalAgents?: number;
    totalEvacuated?: number;
    totalTrapped?: number;
    evacuationTimeMs?: number;
  };
  completedAt: string;
}

export function fetchRuns(limit = 20): Promise<RunSummary[]> {
  return request(`/runs?limit=${limit}`);
}

export function saveRun(data: Record<string, unknown>): Promise<{ id: string }> {
  return request("/runs", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// ── Analysis ─────────────────────────────────────────────────────────────────

export function postQuery(question: string): Promise<{ text: string }> {
  return request("/query", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export const queryGemini = postQuery;

export function postAnalyze(
  context: Record<string, unknown> = {},
): Promise<{ text: string }> {
  return request("/analyze", {
    method: "POST",
    body: JSON.stringify({ context }),
  });
}

export function generateScenario(
  description: string,
): Promise<{ scenario: Record<string, unknown> }> {
  return request("/generate-scenario", {
    method: "POST",
    body: JSON.stringify({ description }),
  });
}

export function postRunReport(
  runData: Record<string, unknown>,
): Promise<{ report: string }> {
  return request("/report", {
    method: "POST",
    body: JSON.stringify({ run_data: runData }),
  });
}

// ── Voice ────────────────────────────────────────────────────────────────────

export function postAnnounce(
  text: string,
  voice: "pa" | "narrator" = "pa",
  broadcast = true,
): Promise<{ ok: boolean; text: string; audioLength: number }> {
  return request("/announce", {
    method: "POST",
    body: JSON.stringify({ text, voice, broadcast }),
  });
}
