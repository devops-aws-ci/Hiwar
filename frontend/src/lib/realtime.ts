/** WebSocket client: auto-reconnect with exponential backoff + keep-alive ping. */
import { API_BASE } from "@/lib/api";
import type { RealtimeEvent } from "@/types";

export type ConnectionState = "connecting" | "open" | "closed";
type EventListener = (event: RealtimeEvent) => void;
type StateListener = (state: ConnectionState) => void;

const PING_INTERVAL_MS = 25_000;
const MAX_BACKOFF_MS = 30_000;

function socketUrl(token: string): string {
  const base = API_BASE || window.location.origin;
  const url = new URL("/api/ws", base);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.searchParams.set("token", token);
  return url.toString();
}

function isRealtimeEvent(value: unknown): value is RealtimeEvent {
  return typeof value === "object" && value !== null && "type" in value;
}

export class RealtimeClient {
  private socket: WebSocket | null = null;
  private listeners = new Set<EventListener>();
  private stateListeners = new Set<StateListener>();
  private attempts = 0;
  private reconnectTimer: number | undefined;
  private pingTimer: number | undefined;
  private stopped = false;

  constructor(private readonly token: string) {}

  start(): void {
    this.stopped = false;
    this.open();
  }

  stop(): void {
    this.stopped = true;
    window.clearTimeout(this.reconnectTimer);
    window.clearInterval(this.pingTimer);
    this.socket?.close();
    this.socket = null;
  }

  /** Send a client → server frame; dropped silently while disconnected. */
  send(data: Record<string, unknown>): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(data));
  }

  subscribe(listener: EventListener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  onStateChange(listener: StateListener): () => void {
    this.stateListeners.add(listener);
    return () => this.stateListeners.delete(listener);
  }

  private emitState(state: ConnectionState): void {
    this.stateListeners.forEach((listener) => listener(state));
  }

  private open(): void {
    this.emitState("connecting");
    const socket = new WebSocket(socketUrl(this.token));
    this.socket = socket;

    socket.onopen = () => {
      // A reconnection may have missed events: listeners resync on "open".
      this.attempts = 0;
      this.emitState("open");
      window.clearInterval(this.pingTimer);
      this.pingTimer = window.setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) socket.send("ping");
      }, PING_INTERVAL_MS);
    };

    socket.onmessage = (message: MessageEvent<string>) => {
      if (message.data === "pong") return;
      try {
        const parsed: unknown = JSON.parse(message.data);
        if (isRealtimeEvent(parsed)) this.listeners.forEach((listener) => listener(parsed));
      } catch {
        // ignore malformed frames
      }
    };

    socket.onclose = () => {
      window.clearInterval(this.pingTimer);
      this.emitState("closed");
      if (this.stopped) return;
      const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** this.attempts);
      this.attempts += 1;
      this.reconnectTimer = window.setTimeout(() => this.open(), delay);
    };
  }
}
