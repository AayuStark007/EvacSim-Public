'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import SimulationCanvas from '@/components/SimulationCanvas';
import MetricsDashboard from '@/components/MetricsDashboard';
import ControlPanel from '@/components/ControlPanel';
import ResponderLog from '@/components/ResponderLog';
import GeminiChat from '@/components/GeminiChat';
import ScenarioSelector from '@/components/ScenarioSelector';
import ScenarioGenerator from '@/components/ScenarioGenerator';
import PostRunReport from '@/components/PostRunReport';
import VoiceStatus from '@/components/VoiceStatus';
import { useSimulation } from '@/hooks/useSimulation';
import useAudio from '@/hooks/useAudio';
import { postAnalyze } from '@/lib/api';
import type { SimMetrics } from '@/lib/types';

function ObstacleHint() {
  const [visible, setVisible] = useState(true);
  const [fading, setFading] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setFading(true);
      setTimeout(() => setVisible(false), 600);
    }, 6000);
    return () => clearTimeout(timer);
  }, []);

  if (!visible) return null;

  return (
    <div
      className={`absolute bottom-5 left-1/2 -translate-x-1/2 z-20 pointer-events-none transition-opacity duration-500 ${fading ? 'opacity-0' : 'opacity-100'}`}
    >
      <div className="flex items-center gap-3 px-4 py-2 rounded-lg bg-slate-900/90 border border-slate-700/60 backdrop-blur-sm shadow-lg">
        <div className="flex items-center gap-1.5 text-xs text-orange-400">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="10"/></svg>
          Click: fire
        </div>
        <div className="w-px h-3 bg-slate-700" />
        <div className="flex items-center gap-1.5 text-xs text-slate-400">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><rect x="2" y="2" width="20" height="20" rx="3"/></svg>
          Right-click: blockage
        </div>
        <div className="w-px h-3 bg-slate-700" />
        <div className="flex items-center gap-1.5 text-xs text-red-400/70">
          Shift+click: remove
        </div>
      </div>
    </div>
  );
}

export default function Home() {
  const {
    stateRef,
    prevStateRef,
    isConnected,
    sendMessage,
    responderActions,
    geminiAnalysis,
    simulationComplete,
    clearSimulationComplete,
    onAudioChunk,
    onPaAnnouncement,
    lastRunData,
  } = useSimulation();

  const { playAudioChunk, speakText, isMuted, toggleMute, stopAll } = useAudio();

  // Wire audio playback to WebSocket messages
  useEffect(() => {
    onAudioChunk.current = playAudioChunk;
    onPaAnnouncement.current = speakText;
  }, [playAudioChunk, speakText, onAudioChunk, onPaAnnouncement]);

  const [speed, setSpeed] = useState(1);
  const [hasStarted, setHasStarted] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [metrics, setMetrics] = useState<SimMetrics>({ evacuated: 0, trapped: 0, active: 0 });
  const [tick, setTick] = useState(0);
  const [astarEnabled, setAstarEnabled] = useState(true);
  const [analyzeLoading, setAnalyzeLoading] = useState(false);
  const [errorToast, setErrorToast] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(true);
  const metricsRafRef = useRef<number>(0);
  const selectedScenarioRef = useRef<string>("default");

  // Poll stateRef for metrics + tick to display in React UI (~4fps to avoid excessive re-renders)
  useEffect(() => {
    let lastTick = -1;
    let lastUpdateTime = 0;
    const THROTTLE_MS = 250;
    const poll = () => {
      const state = stateRef.current;
      const now = performance.now();
      if (state && state.tick !== lastTick && now - lastUpdateTime >= THROTTLE_MS) {
        lastTick = state.tick;
        lastUpdateTime = now;
        setTick(state.tick);
        const safe = {
          evacuated: Number.isFinite(state.metrics?.evacuated) ? state.metrics.evacuated : 0,
          trapped: Number.isFinite(state.metrics?.trapped) ? state.metrics.trapped : 0,
          active: Number.isFinite(state.metrics?.active) ? state.metrics.active : 0,
        };
        setMetrics(safe);
      }
      metricsRafRef.current = requestAnimationFrame(poll);
    };
    metricsRafRef.current = requestAnimationFrame(poll);
    return () => cancelAnimationFrame(metricsRafRef.current);
  }, [stateRef]);

  const handleInjectObstacle = useCallback((gridX: number, gridY: number, obstacleType: string = "fire") => {
    sendMessage("inject_obstacle", {
      position: { x: gridX, y: gridY },
      obstacleType,
    });
  }, [sendMessage]);

  const handleRemoveObstacle = useCallback((gridX: number, gridY: number) => {
    sendMessage("remove_obstacle", { position: { x: gridX, y: gridY } });
  }, [sendMessage]);

  const handleTogglePause = useCallback(() => {
    if (!isPaused) {
      sendMessage("pause_simulation");
      stopAll();
      setIsPaused(true);
    } else {
      sendMessage("resume_simulation");
      setIsPaused(false);
    }
  }, [isPaused, sendMessage, stopAll]);

  const handleReset = useCallback(() => {
    sendMessage("start_simulation", { scenarioId: selectedScenarioRef.current });
    setHasStarted(true);
    setIsPaused(false);
  }, [sendMessage]);

  const handleStart = useCallback(() => {
    sendMessage("start_simulation", { scenarioId: selectedScenarioRef.current });
    setHasStarted(true);
    setIsPaused(false);
  }, [sendMessage]);

  const handleSpeedChange = useCallback((s: number) => {
    setSpeed(s);
    sendMessage("set_speed", { multiplier: s });
  }, [sendMessage]);

  const handleSelectScenario = useCallback((scenarioId: string) => {
    selectedScenarioRef.current = scenarioId;
    sendMessage("load_scenario", { scenarioId });
    setHasStarted(false);
    setIsPaused(false);
  }, [sendMessage]);

  const handleGeneratedScenario = useCallback((scenario: Record<string, unknown>) => {
    sendMessage("load_custom_scenario", scenario);
    setHasStarted(false);
    setIsPaused(false);
  }, [sendMessage]);

  const handleToggleAstar = useCallback((enabled: boolean) => {
    setAstarEnabled(enabled);
    sendMessage("toggle_astar", { enabled });
  }, [sendMessage]);

  const showError = useCallback((msg: string) => {
    setErrorToast(msg);
    setTimeout(() => setErrorToast(null), 4000);
  }, []);

  const handleAnalyze = useCallback(async () => {
    setAnalyzeLoading(true);
    try {
      await postAnalyze();
    } catch {
      showError('Analysis request failed');
    } finally {
      setAnalyzeLoading(false);
    }
  }, [showError]);

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden">
      {/* Top toolbar */}
      <header className="flex items-center justify-between px-4 py-2 bg-slate-900/80 border-b border-slate-800/50 backdrop-blur-sm z-10 flex-wrap gap-y-2">
        <div className="flex items-center gap-4 flex-wrap">
          {/* Logo */}
          <div className="flex items-center gap-2 relative">
            <div className="absolute -inset-2 bg-blue-500/10 blur-xl rounded-full" />
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" className="text-blue-400 relative">
              <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z" fill="currentColor" opacity="0.2"/>
              <path d="M12 6v6l4 2" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
              <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.5" fill="none"/>
              <path d="M8 16l-3 3M16 16l3 3M12 18v3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
            </svg>
            <div className="relative">
              <h1 className="text-lg font-bold tracking-tight text-slate-100">
                Evac<span className="text-blue-400">Sim</span>
              </h1>
              <span className="text-[9px] text-slate-600 tracking-widest uppercase absolute -bottom-2.5 left-0">HackCU 12</span>
            </div>
          </div>

          <div className="w-px h-6 bg-slate-700" />

          {/* Controls */}
          <ControlPanel
            hasStarted={hasStarted}
            isPaused={isPaused}
            onTogglePause={handleTogglePause}
            onReset={handleReset}
            onStart={handleStart}
            speed={speed}
            onSpeedChange={handleSpeedChange}
            isConnected={isConnected}
            astarEnabled={astarEnabled}
            onToggleAstar={handleToggleAstar}
          />
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <span className="text-xs text-slate-500 hidden sm:inline">Scenario:</span>
          <ScenarioSelector onSelect={handleSelectScenario} />
          <ScenarioGenerator onScenarioGenerated={handleGeneratedScenario} />
          <div className="w-px h-6 bg-slate-700 hidden sm:block" />
          <VoiceStatus isMuted={isMuted} onToggleMute={toggleMute} />
        </div>
      </header>

      {/* Error toast */}
      {errorToast && (
        <div className="fixed top-16 right-4 z-50 px-4 py-2 rounded-lg bg-red-950/90 border border-red-500/50 text-sm text-red-300 shadow-lg animate-slide-in-right">
          {errorToast}
        </div>
      )}

      {/* Main content */}
      <div className="flex-1 flex flex-col lg:flex-row min-h-0">
        {/* Canvas area */}
        <div className={`${panelOpen ? 'flex-1 lg:flex-65' : 'flex-1'} p-3 min-w-0 relative transition-all duration-300`}>
          <SimulationCanvas
            stateRef={stateRef}
            prevStateRef={prevStateRef}
            onInjectObstacle={handleInjectObstacle}
            onRemoveObstacle={handleRemoveObstacle}
          />

          {/* Obstacle injection hint overlay */}
          {hasStarted && isConnected && !simulationComplete && (
            <ObstacleHint />
          )}

          {/* WS disconnection overlay */}
          {!isConnected && (
            <div className="absolute inset-3 flex items-center justify-center bg-slate-950/70 z-10 rounded-lg">
              <div className="text-center space-y-2 animate-fade-in-up">
                <div className="w-6 h-6 border-2 border-blue-400 border-t-transparent rounded-full animate-spin mx-auto" />
                <p className="text-sm text-slate-400">Reconnecting to server...</p>
              </div>
            </div>
          )}

          {/* Simulation complete overlay */}
          {simulationComplete && (() => {
            const total = simulationComplete.evacuated + simulationComplete.trapped;
            const pct = total > 0 ? Math.round((simulationComplete.evacuated / total) * 100) : 0;
            const borderColor = pct > 90 ? 'border-green-500/60' : pct > 70 ? 'border-amber-500/60' : 'border-red-500/60';
            const accentColor = pct > 90 ? 'text-green-400' : pct > 70 ? 'text-amber-400' : 'text-red-400';
            return (
              <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                <div className={`bg-slate-900/95 border-2 ${borderColor} rounded-2xl px-10 py-8 text-center pointer-events-auto backdrop-blur-md shadow-2xl animate-fade-in-up`}>
                  <h2 className={`text-xl font-bold ${accentColor} mb-1`}>Evacuation Complete</h2>
                  <p className="text-sm text-slate-500 mb-4">
                    Success rate: <span className={`font-bold ${accentColor}`}>{pct}%</span>
                  </p>
                  <div className="flex gap-8 text-sm mb-6">
                    <div>
                      <span className="text-green-400 font-mono text-3xl font-bold">{simulationComplete.evacuated}</span>
                      <p className="text-slate-500 mt-1">Evacuated</p>
                    </div>
                    <div>
                      <span className="text-red-400 font-mono text-3xl font-bold">{simulationComplete.trapped}</span>
                      <p className="text-slate-500 mt-1">Trapped</p>
                    </div>
                    <div>
                      <span className="text-slate-300 font-mono text-3xl font-bold">{simulationComplete.ticks}</span>
                      <p className="text-slate-500 mt-1">Ticks</p>
                    </div>
                  </div>
                  <div className="flex gap-3 justify-center">
                    <button
                      onClick={() => { clearSimulationComplete(); handleStart(); }}
                      className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium transition-colors"
                    >
                      New Simulation
                    </button>
                    <button
                      onClick={clearSimulationComplete}
                      className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-400 text-sm transition-colors border border-slate-700/50"
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              </div>
            );
          })()}

          {/* Panel toggle */}
          <button
            onClick={() => setPanelOpen(!panelOpen)}
            className="absolute top-1/2 -translate-y-1/2 right-0 z-20 w-5 h-12 bg-slate-800/80 border border-slate-700/50 rounded-l-md items-center justify-center text-slate-500 hover:text-slate-300 hover:bg-slate-700/80 transition-colors hidden lg:flex!"
            title={panelOpen ? 'Collapse panel' : 'Expand panel'}
          >
            <svg width="10" height="10" viewBox="0 0 10 10" fill="currentColor">
              {panelOpen
                ? <path d="M3 1l4 4-4 4" />
                : <path d="M7 1l-4 4 4 4" />
              }
            </svg>
          </button>
        </div>

        {/* Right panel */}
        <aside className={`${panelOpen ? 'lg:flex-35 lg:max-w-md' : 'lg:w-0 lg:overflow-hidden lg:p-0 lg:border-0'} border-l border-slate-800/50 p-4 flex flex-col gap-4 overflow-y-auto scrollbar-thin bg-slate-900/30 transition-all duration-300 max-h-[40vh] lg:max-h-none`}>
          <MetricsDashboard
            metrics={metrics}
            tick={tick}
            isConnected={isConnected}
          />
          <div className="w-full h-px bg-slate-800/50" />
          <ResponderLog actions={responderActions} />
          <div className="w-full h-px bg-slate-800/50" />

          {/* Analyze button + analysis display */}
          <div className="space-y-2">
            <button
              onClick={handleAnalyze}
              disabled={!isConnected || !hasStarted || analyzeLoading}
              className="w-full px-3 py-2 rounded-lg bg-indigo-600/30 border border-indigo-500/30 text-sm text-indigo-200 hover:bg-indigo-600/50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {analyzeLoading ? (
                <span className="flex items-center justify-center gap-2">
                  <span className="w-3 h-3 border border-indigo-400 border-t-transparent rounded-full animate-spin" />
                  Analyzing...
                </span>
              ) : (
                'Request Tactical Analysis'
              )}
            </button>
            {geminiAnalysis && (
              <div className="p-3 rounded-lg bg-indigo-950/40 border border-indigo-500/20 animate-slide-in-right">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-400 mb-1">Gemini Analysis</h3>
                <p className="text-xs text-slate-400 leading-relaxed">{geminiAnalysis}</p>
              </div>
            )}
          </div>

          <PostRunReport runData={lastRunData} />
          <div className="w-full h-px bg-slate-800/50" />
          <div className="flex-1 min-h-0">
            <GeminiChat />
          </div>
        </aside>
      </div>

      {/* Bottom status bar */}
      <footer className="flex items-center gap-4 px-4 py-1.5 bg-slate-900/80 border-t border-slate-800/50 text-[13px] text-slate-500">
        <span>Tick: <span className="text-slate-400 font-mono">{tick}</span></span>
        <span className="text-slate-700">|</span>
        <span>Agents: <span className="text-slate-400 font-mono">{metrics.active + metrics.evacuated + metrics.trapped}</span></span>
        <span className="text-slate-700">|</span>
        <span>Speed: <span className="text-slate-400 font-mono">{speed}x</span></span>
        <span className="text-slate-700">|</span>
        <span className="flex items-center gap-1">
          <span className={`w-1.5 h-1.5 rounded-full ${isConnected ? 'bg-green-500' : 'bg-red-500'}`} />
          WS: {isConnected ? 'Connected' : 'Disconnected'}
        </span>
        <span className="text-slate-700">|</span>
        <span className="text-slate-600 text-[11px] sm:text-[13px]">Click: fire · Right-click: blockage · Shift+click: remove</span>
      </footer>
    </div>
  );
}
