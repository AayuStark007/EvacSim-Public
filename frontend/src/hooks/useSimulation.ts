"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { WSClient } from "@/lib/ws";
import type {
  ClientMessageType,
  ResponderActionMessage,
  SimulationState,
  ServerMessage,
} from "@/lib/types";

export interface UseSimulationReturn {
  stateRef: React.RefObject<SimulationState | null>;
  prevStateRef: React.RefObject<SimulationState | null>;
  isConnected: boolean;
  sendMessage: (type: ClientMessageType, data?: Record<string, unknown>) => void;
  responderActions: ResponderActionMessage["data"][];
  geminiAnalysis: string | null;
  simulationComplete: { evacuated: number; trapped: number; ticks: number } | null;
  clearSimulationComplete: () => void;
  onAudioChunk: React.RefObject<((base64: string) => void) | null>;
  onPaAnnouncement: React.RefObject<((text: string) => void) | null>;
  lastRunData: Record<string, unknown> | null;
}

export function useSimulation(): UseSimulationReturn {
  const stateRef = useRef<SimulationState | null>(null);
  const prevStateRef = useRef<SimulationState | null>(null);
  const clientRef = useRef<WSClient | null>(null);

  const [isConnected, setIsConnected] = useState(false);
  const [responderActions, setResponderActions] = useState<ResponderActionMessage["data"][]>([]);
  const [geminiAnalysis, setGeminiAnalysis] = useState<string | null>(null);
  const [simulationComplete, setSimulationComplete] = useState<{ evacuated: number; trapped: number; ticks: number } | null>(null);
  const [lastRunData, setLastRunData] = useState<Record<string, unknown> | null>(null);

  const onAudioChunk = useRef<((base64: string) => void) | null>(null);
  const onPaAnnouncement = useRef<((text: string) => void) | null>(null);

  useEffect(() => {
    const client = new WSClient({
      onMessage: (msg: ServerMessage) => {
        switch (msg.type) {
          case "state_update":
            prevStateRef.current = stateRef.current;
            stateRef.current = msg.data;
            break;
          case "responder_action":
            setResponderActions((prev) => [msg.data, ...prev].slice(0, 50));
            break;
          case "audio_chunk":
            onAudioChunk.current?.(msg.data.base64);
            break;
          case "pa_announcement":
            onPaAnnouncement.current?.(msg.data.text);
            break;
          case "gemini_analysis":
            setGeminiAnalysis(msg.data.text);
            break;
          case "simulation_complete":
            if ("evacuated" in msg.data && "trapped" in msg.data && "ticks" in msg.data) {
              setSimulationComplete(msg.data as { evacuated: number; trapped: number; ticks: number });
            }
            setLastRunData((prev) => ({ ...(prev ?? {}), ...msg.data }) as Record<string, unknown>);
            break;
          case "run_saved":
            setLastRunData((prev) => ({ ...(prev ?? {}), ...msg.data }) as Record<string, unknown>);
            break;
          case "error":
            console.error("[Server Error]", msg.data.message);
            break;
        }
      },
      onConnectionChange: setIsConnected,
    });

    client.connect();
    clientRef.current = client;

    return () => {
      client.disconnect();
      clientRef.current = null;
    };
  }, []);

  const sendMessage = useCallback(
    (type: ClientMessageType, data?: Record<string, unknown>) => {
      if (type === "start_simulation" || type === "reset_simulation") {
        setResponderActions([]);
        setSimulationComplete(null);
        setGeminiAnalysis(null);
        setLastRunData(null);
      }
      clientRef.current?.send(type, data);
    },
    [],
  );

  const clearSimulationComplete = useCallback(() => setSimulationComplete(null), []);

  return {
    stateRef, prevStateRef, isConnected, sendMessage,
    responderActions, geminiAnalysis, simulationComplete,
    clearSimulationComplete, onAudioChunk, onPaAnnouncement,
    lastRunData,
  };
}
