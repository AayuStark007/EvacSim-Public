'use client';

import type { ResponderActionMessage } from '@/lib/types';

interface ResponderLogProps {
  actions: ResponderActionMessage["data"][];
}

const ACTION_STYLE: Record<string, { icon: string; color: string; border: string; label: string }> = {
  redirect_flow: { icon: '↻', color: 'text-amber-400', border: 'border-amber-500/50', label: 'Redirect' },
  open_emergency_exit: { icon: '🚪', color: 'text-green-400', border: 'border-green-500/50', label: 'Open Exit' },
  deploy_barricade: { icon: '🛡', color: 'text-red-400', border: 'border-red-500/50', label: 'Barricade' },
  hold_position: { icon: '✋', color: 'text-slate-400', border: 'border-slate-500/40', label: 'Hold' },
};

const DEFAULT_STYLE = { icon: '⚡', color: 'text-cyan-400', border: 'border-cyan-500/50', label: '' };

export default function ResponderLog({ actions }: ResponderLogProps) {
  return (
    <div className="space-y-3">
      <h2 className="text-sm font-semibold tracking-wider uppercase text-slate-400 flex items-center gap-2">
        <span className="w-2 h-2 rounded-full bg-cyan-500 animate-pulse" />
        Responder Activity
      </h2>
      <div className="space-y-2 max-h-48 overflow-y-auto scrollbar-thin">
        {actions.length === 0 ? (
          <p className="text-xs text-slate-600 italic">No responder actions yet. Start a simulation to see AI decisions.</p>
        ) : (
          actions.slice(0, 10).map((entry, i) => {
            const style = ACTION_STYLE[entry.action] ?? DEFAULT_STYLE;
            return (
              <div key={`${entry.responderId}-${entry.action}-${i}`} className={`p-3 rounded-lg bg-slate-800/50 border-l-2 ${style.border} border-t border-r border-b border-t-slate-700/30 border-r-slate-700/30 border-b-slate-700/30 animate-fade-in-up`}>
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-cyan-400">{entry.responderId}</span>
                    <span className="text-slate-600">→</span>
                    <span className="text-base leading-none">{style.icon}</span>
                    <span className={`${style.color} font-mono text-sm font-medium`}>{style.label || entry.action}</span>
                  </div>
                </div>
                {entry.params && Object.keys(entry.params).length > 0 && (
                  <div className="text-xs text-slate-500 font-mono mb-1">
                    {JSON.stringify(entry.params)}
                  </div>
                )}
                <p className="text-xs text-slate-500 leading-relaxed">
                  <span className="text-slate-400 font-medium">Reasoning: </span>
                  {entry.reasoning}
                </p>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
