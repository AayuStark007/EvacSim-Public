'use client';

import { useEffect, useRef, useState } from 'react';
import type { SimMetrics } from '@/lib/types';

interface MetricsDashboardProps {
  metrics: SimMetrics;
  tick: number;
  isConnected: boolean;
}

// Animated counter hook
function useAnimatedValue(target: number, speed: number = 0.15): number {
  const safeTarget = Number.isFinite(target) ? target : 0;
  const [display, setDisplay] = useState(safeTarget);
  const rafRef = useRef<number>(0);
  const currentRef = useRef(safeTarget);

  useEffect(() => {
    if (!Number.isFinite(currentRef.current)) {
      currentRef.current = safeTarget;
      setDisplay(safeTarget);
    }
    const animate = () => {
      const diff = safeTarget - currentRef.current;
      if (Math.abs(diff) < 0.5) {
        currentRef.current = safeTarget;
        setDisplay(safeTarget);
        return;
      }
      currentRef.current += diff * speed;
      setDisplay(Math.round(currentRef.current));
      rafRef.current = requestAnimationFrame(animate);
    };
    rafRef.current = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(rafRef.current);
  }, [safeTarget, speed]);

  return display;
}

export default function MetricsDashboard({ metrics, tick, isConnected }: MetricsDashboardProps) {
  const evacuated = Number.isFinite(metrics.evacuated) ? metrics.evacuated : 0;
  const trapped = Number.isFinite(metrics.trapped) ? metrics.trapped : 0;
  const active = Number.isFinite(metrics.active) ? metrics.active : 0;
  const total = evacuated + trapped + active;
  const evacuatedPct = total > 0 ? (evacuated / total) * 100 : 0;
  const elapsedSec = Math.floor(tick * 0.05);
  const minutes = Math.floor(elapsedSec / 60);
  const seconds = elapsedSec % 60;

  // Animated counters
  const animEvacuated = useAnimatedValue(evacuated);
  const animTrapped = useAnimatedValue(trapped);
  const animActive = useAnimatedValue(active);
  const animPct = useAnimatedValue(Math.round(evacuatedPct));

  // Bottleneck severity (based on trapped ratio)
  const bottleneckSeverity = total > 0 ? trapped / total : 0;
  const severityLabel = bottleneckSeverity > 0.15 ? 'CRITICAL' : bottleneckSeverity > 0.05 ? 'Moderate' : 'Low';
  const severityColor = bottleneckSeverity > 0.15 ? 'text-red-400' : bottleneckSeverity > 0.05 ? 'text-amber-400' : 'text-green-400';

  return (
    <div className="space-y-4">
      <h2 className="text-sm font-semibold tracking-wider uppercase text-slate-400 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
        Metrics Dashboard
      </h2>

      {/* Evacuated progress */}
      <div className="p-3 rounded-xl bg-linear-to-br from-slate-800/60 to-slate-800/30 border border-slate-700/50 backdrop-blur-sm">
        <div className="flex items-baseline justify-between mb-2">
          <span className="text-sm text-slate-400">Evacuated</span>
          <div className="flex items-baseline gap-1.5">
            <span className="text-3xl font-bold text-green-400 tabular-nums transition-all duration-300">
              {animEvacuated}
            </span>
            <span className="text-sm text-slate-500">/ {total}</span>
            <span className="text-xs text-slate-500 bg-slate-700/50 px-1.5 py-0.5 rounded">
              {animPct}%
            </span>
          </div>
        </div>
        <div className="w-full h-2.5 bg-slate-700/80 rounded-full overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-500 ease-out relative overflow-hidden"
            style={{
              width: `${evacuatedPct}%`,
              background: 'linear-gradient(90deg, #22c55e, #4ade80)',
            }}
          >
            {/* Shimmer effect */}
            <div
              className="absolute inset-0 opacity-30"
              style={{
                background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.4), transparent)',
                animation: 'shimmer 2s infinite',
              }}
            />
          </div>
        </div>
      </div>

      {/* Stats grid */}
      <div className="grid grid-cols-2 gap-2">
        <div className="p-3 rounded-xl bg-linear-to-br from-red-950/30 to-slate-800/30 border border-red-900/30 group hover:border-red-700/50 hover:scale-[1.02] transition-all duration-200">
          <div className="text-xs text-slate-500 mb-0.5 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-red-500" />
            Trapped
          </div>
          <div className="text-3xl font-bold text-red-400 tabular-nums">{animTrapped}</div>
        </div>
        <div className="p-3 rounded-xl bg-linear-to-br from-blue-950/30 to-slate-800/30 border border-blue-900/30 group hover:border-blue-700/50 hover:scale-[1.02] transition-all duration-200">
          <div className="text-xs text-slate-500 mb-0.5 flex items-center gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-blue-500" />
            Active
          </div>
          <div className="text-3xl font-bold text-blue-400 tabular-nums">{animActive}</div>
        </div>
        <div className="p-3 rounded-xl bg-linear-to-br from-slate-800/60 to-slate-800/30 border border-slate-700/50">
          <div className="text-xs text-slate-500 mb-0.5">Elapsed</div>
          <div className="text-xl font-bold text-slate-200 tabular-nums">
            {minutes}m {seconds.toString().padStart(2, '0')}s
          </div>
        </div>
        <div className={`p-3 rounded-xl bg-linear-to-br from-amber-950/20 to-slate-800/30 border ${bottleneckSeverity > 0.15 ? 'border-red-500/50 animate-critical-pulse' : 'border-amber-900/20'}`}>
          <div className="text-xs text-slate-500 mb-0.5">Bottleneck</div>
          <div className={`text-lg font-bold ${severityColor}`}>
            {severityLabel}
          </div>
        </div>
      </div>

      {/* Connection status */}
      <div className="flex items-center justify-between text-xs text-slate-500 px-1">
        <div className="flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${isConnected ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`} />
          {isConnected ? 'Connected' : 'Disconnected'}
        </div>
        <span className="text-slate-600 tabular-nums font-mono">tick #{tick}</span>
      </div>
    </div>
  );
}
