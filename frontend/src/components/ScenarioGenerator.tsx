'use client';

import { useState, useCallback } from 'react';
import { generateScenario } from '@/lib/api';

interface ScenarioGeneratorProps {
  onScenarioGenerated: (scenario: Record<string, unknown>) => void;
}

export default function ScenarioGenerator({ onScenarioGenerated }: ScenarioGeneratorProps) {
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);

  const handleGenerate = useCallback(async () => {
    if (!description.trim() || loading) return;
    setLoading(true);
    setError(null);

    try {
      const data = await generateScenario(description.trim());
      onScenarioGenerated(data.scenario);
      setDescription('');
      setIsOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Generation failed');
    } finally {
      setLoading(false);
    }
  }, [description, loading, onScenarioGenerated]);

  if (!isOpen) {
    return (
      <button
        onClick={() => setIsOpen(true)}
        className="px-3 py-1.5 rounded-lg bg-purple-600/30 border border-purple-500/40 text-sm text-purple-200 hover:bg-purple-600/50 transition-colors"
      >
        + AI Scenario
      </button>
    );
  }

  return (
    <div className="rounded-xl border border-purple-500/30 bg-slate-900/80 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-purple-300 uppercase tracking-wider flex items-center gap-2">
          <span className="text-purple-400">✦</span> Generate Scenario
        </h3>
        <button
          onClick={() => { setIsOpen(false); setError(null); }}
          className="text-slate-500 hover:text-slate-300 text-lg leading-none"
        >
          &times;
        </button>
      </div>

      <textarea
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="e.g. Multiple fires break out near the south exit during halftime with 500 people..."
        rows={3}
        disabled={loading}
        className="w-full px-3 py-2 rounded-lg bg-slate-800/80 border border-slate-700/50 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:ring-1 focus:ring-purple-500/50 resize-none disabled:opacity-50"
      />

      {error && (
        <p className="text-xs text-red-400">{error}</p>
      )}

      <div className="flex gap-2 justify-end">
        <button
          onClick={() => { setIsOpen(false); setError(null); }}
          className="px-3 py-1.5 rounded-lg text-sm text-slate-400 hover:text-slate-200 transition-colors"
        >
          Cancel
        </button>
        <button
          onClick={handleGenerate}
          disabled={loading || !description.trim()}
          className="px-4 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-white text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {loading ? 'Generating...' : 'Generate'}
        </button>
      </div>
    </div>
  );
}
