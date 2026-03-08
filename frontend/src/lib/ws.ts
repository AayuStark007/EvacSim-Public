import type { ClientMessageType, ServerMessage } from "./types";

const WS_URL = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000/ws";
const RECONNECT_BASE_MS = 1000;
const RECONNECT_MAX_MS = 8000;

export type MessageHandler = (msg: ServerMessage) => void;
export type ConnectionHandler = (connected: boolean) => void;

interface WSClientOptions {
  onMessage: MessageHandler;
  onConnectionChange?: ConnectionHandler;
}

export class WSClient {
  private ws: WebSocket | null = null;
  private reconnectDelay = RECONNECT_BASE_MS;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private intentionallyClosed = false;
  private onMessage: MessageHandler;
  private onConnectionChange?: ConnectionHandler;

  constructor(opts: WSClientOptions) {
    this.onMessage = opts.onMessage;
    this.onConnectionChange = opts.onConnectionChange;
  }

  connect(): void {
    this.intentionallyClosed = false;
    this.createSocket();
  }

  disconnect(): void {
    this.intentionallyClosed = true;
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  send(type: ClientMessageType, data?: Record<string, unknown>): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const payload = data !== undefined ? { type, data } : { type };
    this.ws.send(JSON.stringify(payload));
  }

  get connected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  private createSocket(): void {
    try {
      this.ws = new WebSocket(WS_URL);
    } catch {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.reconnectDelay = RECONNECT_BASE_MS;
      this.onConnectionChange?.(true);
    };

    this.ws.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(event.data as string) as ServerMessage;
        this.onMessage(msg);
      } catch {
        // ignore malformed messages
      }
    };

    this.ws.onclose = () => {
      this.onConnectionChange?.(false);
      if (!this.intentionallyClosed) {
        this.scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.reconnectDelay = Math.min(this.reconnectDelay * 2, RECONNECT_MAX_MS);
      this.createSocket();
    }, this.reconnectDelay);
  }
}
