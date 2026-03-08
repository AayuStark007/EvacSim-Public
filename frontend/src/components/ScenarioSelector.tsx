'use client';

import { useState, useEffect } from 'react';
import { fetchScenarios, type ScenarioSummary } from '@/lib/api';

interface Scenario {
  id: string;
  name: string;
  description: string;
  agentCount: number;
}

interface ScenarioSelectorProps {
  onSelect: (scenarioId: string) => void;
}

const FALLBACK_SCENARIOS: Scenario[] = [
  { id: 'default', name: 'Standard Evacuation', description: 'Normal evacuation, no incidents', agentCount: 300 },
  { id: 'north_fire', name: 'North Stand Fire', description: 'Fire breaks out in the north stand', agentCount: 400 },
  { id: 'exit_collapse', name: 'Exit B Collapse', description: 'Exit B collapses, fire near south', agentCount: 500 },
];

function normalizeScenario(s: ScenarioSummary): Scenario {
  return {
    id: s.id ?? s._id,
    name: s.name,
    description: s.description ?? '',
    agentCount: s.agentCount ?? 200,
  };
}

export default function ScenarioSelector({ onSelect }: ScenarioSelectorProps) {
  const [scenarios, setScenarios] = useState<Scenario[]>(FALLBACK_SCENARIOS);
  const [selected, setSelected] = useState('default');

  useEffect(() => {
    fetchScenarios()
      .then(data => {
        if (Array.isArray(data) && data.length > 0) {
          const normalized = data.map(normalizeScenario);
          setScenarios(normalized);
          if (!normalized.some(s => s.id === selected)) {
            setSelected(normalized[0].id);
          }
        }
      })
      .catch(() => {
        // Use fallback scenarios
      });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <select
      className="px-3 py-1.5 rounded-lg bg-slate-800 border border-slate-700/50 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-blue-500/50 cursor-pointer"
      value={selected}
      onChange={(e) => {
        setSelected(e.target.value);
        onSelect(e.target.value);
      }}
    >
      {scenarios.map(s => (
        <option key={s.id} value={s.id} title={s.description}>
          {s.name} ({s.agentCount} agents)
        </option>
      ))}
    </select>
  );
}
