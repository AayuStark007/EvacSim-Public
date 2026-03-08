'use client';

interface ControlPanelProps {
  hasStarted: boolean;
  isPaused: boolean;
  isConnected: boolean;
  onTogglePause: () => void;
  onReset: () => void;
  onStart: () => void;
  speed: number;
  onSpeedChange: (speed: number) => void;
  astarEnabled: boolean;
  onToggleAstar: (enabled: boolean) => void;
}

export default function ControlPanel({ hasStarted, isPaused, isConnected, onTogglePause, onReset, onStart, speed, onSpeedChange, astarEnabled, onToggleAstar }: ControlPanelProps) {
  return (
    <div className="flex items-center gap-2">
      {/* Start (only if not started yet) */}
      {!hasStarted && (
        <button
          onClick={onStart}
          className="px-3 py-1.5 rounded-lg bg-green-600 hover:bg-green-500 text-white text-sm font-medium transition-colors disabled:opacity-50"
          disabled={!isConnected}
          title="Start Simulation"
        >
          ▶ Start
        </button>
      )}

      {/* Play/Pause toggle (visible once started) */}
      {hasStarted && (
        <button
          onClick={onTogglePause}
          className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700/50 transition-colors text-slate-200"
          title={isPaused ? 'Resume' : 'Pause'}
        >
          {isPaused ? (
            /* Play icon */
            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
              <polygon points="5,3 19,12 5,21" />
            </svg>
          ) : (
            /* Pause icon */
            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
              <rect x="6" y="4" width="4" height="16" rx="1" />
              <rect x="14" y="4" width="4" height="16" rx="1" />
            </svg>
          )}
        </button>
      )}

      {/* Reset */}
      <button
        onClick={onReset}
        className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700/50 transition-colors text-slate-200 disabled:opacity-50"
        title="Reset"
        disabled={!isConnected}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <polyline points="1,4 1,10 7,10" />
          <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10" />
        </svg>
      </button>

      {/* Speed selector */}
      <div className="flex items-center gap-1 ml-2">
        <span className="text-xs text-slate-500 mr-1">Speed:</span>
        {[1, 2, 4].map(s => (
          <button
            key={s}
            onClick={() => onSpeedChange(s)}
            className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
              speed === s
                ? 'bg-blue-600 text-white'
                : 'bg-slate-800 text-slate-400 hover:bg-slate-700 border border-slate-700/50'
            }`}
          >
            {s}x
          </button>
        ))}
      </div>

      <div className="w-px h-5 bg-slate-700 ml-1" />

      {/* A* toggle */}
      <button
        onClick={() => onToggleAstar(!astarEnabled)}
        className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium transition-colors ml-1 ${
          astarEnabled
            ? 'bg-emerald-600/30 text-emerald-300 border border-emerald-500/40'
            : 'bg-slate-800 text-slate-500 border border-slate-700/50 hover:bg-slate-700'
        }`}
        title={astarEnabled ? 'A* pathfinding fallback enabled' : 'A* pathfinding fallback disabled'}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${astarEnabled ? 'bg-emerald-400' : 'bg-slate-600'}`} />
        A*
      </button>
    </div>
  );
}
