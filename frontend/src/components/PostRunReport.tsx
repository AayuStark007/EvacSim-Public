'use client';

import { useState, useCallback, useEffect } from 'react';
import { postRunReport, fetchRuns } from '@/lib/api';
import type { RunSummary } from '@/lib/api';

interface PostRunReportProps {
  runData: Record<string, unknown> | null;
}

export default function PostRunReport({ runData }: PostRunReportProps) {
  const [report, setReport] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [lastRun, setLastRun] = useState<RunSummary | null>(null);

  useEffect(() => {
    if (!runData) return;
    let cancelled = false;
    fetchRuns(1)
      .then((runs) => {
        if (!cancelled && runs.length > 0) setLastRun(runs[0]);
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [runData]);

  const handleGenerate = useCallback(async () => {
    if (!runData || loading) return;
    setLoading(true);

    try {
      const data = await postRunReport(runData);
      setReport(data.report || 'No report generated.');
      setIsOpen(true);
    } catch {
      setReport('Failed to generate report. Is the server running?');
      setIsOpen(true);
    } finally {
      setLoading(false);
    }
  }, [runData, loading]);

  if (!runData) return null;

  const m = lastRun?.metrics;

  return (
    <div className="space-y-2">
      {m && (
        <div className="rounded-xl border border-slate-700/50 bg-slate-900/60 p-3 space-y-2 animate-fade-in-up">
          <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Last Run Summary</h3>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">Total Agents</span>
              <span className="text-slate-300 font-mono">{m.totalAgents ?? '—'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Evacuated</span>
              <span className="text-green-400 font-mono">{m.totalEvacuated ?? '—'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Trapped</span>
              <span className="text-red-400 font-mono">{m.totalTrapped ?? '—'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Time</span>
              <span className="text-slate-300 font-mono">
                {m.evacuationTimeMs != null ? `${(m.evacuationTimeMs / 1000).toFixed(1)}s` : '—'}
              </span>
            </div>
          </div>
        </div>
      )}
      {!isOpen ? (
        <button
          onClick={handleGenerate}
          disabled={loading}
          className="w-full px-4 py-2 rounded-lg bg-emerald-600/30 border border-emerald-500/40 text-sm text-emerald-200 hover:bg-emerald-600/50 transition-colors disabled:opacity-50"
        >
          {loading ? 'Generating Report...' : 'Generate Post-Run Report'}
        </button>
      ) : (
        <div className="rounded-xl border border-emerald-500/30 bg-slate-900/80 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-emerald-300 uppercase tracking-wider flex items-center gap-2">
              <span className="text-emerald-400">✦</span> Post-Run Report
            </h3>
            <button
              onClick={() => setIsOpen(false)}
              className="text-slate-500 hover:text-slate-300 text-lg leading-none"
            >
              &times;
            </button>
          </div>
          <div className="max-h-60 overflow-y-auto scrollbar-thin text-sm text-slate-300 whitespace-pre-wrap leading-relaxed">
            {report}
          </div>
        </div>
      )}
    </div>
  );
}
