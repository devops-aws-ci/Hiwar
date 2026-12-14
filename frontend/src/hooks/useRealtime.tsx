/** Realtime context: one WebSocket per session, typed event subscription. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "@/hooks/useAuth";
import { RealtimeClient, type ConnectionState } from "@/lib/realtime";
import type { RealtimeEvent } from "@/types";

interface RealtimeContextValue {
  client: RealtimeClient | null;
  state: ConnectionState;
  /** Increments on every (re)connection: data hooks refetch to resync. */
  generation: number;
}

const RealtimeContext = createContext<RealtimeContextValue>({
  client: null,
  state: "closed",
  generation: 0,
});

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { token } = useAuth();
  const [client, setClient] = useState<RealtimeClient | null>(null);
  const [state, setState] = useState<ConnectionState>("closed");
  const [generation, setGeneration] = useState(0);

  useEffect(() => {
    if (!token) return;
    const next = new RealtimeClient(token);
    let first = true;
    const unsubscribe = next.onStateChange((value) => {
      setState(value);
      if (value === "open") {
        if (!first) setGeneration((g) => g + 1);
        first = false;
      }
    });
    next.start();
    setClient(next);
    return () => {
      unsubscribe();
      next.stop();
      setClient(null);
    };
  }, [token]);

  return (
    <RealtimeContext.Provider value={{ client, state, generation }}>{children}</RealtimeContext.Provider>
  );
}

export function useRealtimeStatus(): { state: ConnectionState; generation: number } {
  const { state, generation } = useContext(RealtimeContext);
  return { state, generation };
}

/** Subscribe to realtime events; the latest handler is always used. */
export function useRealtimeEvent(handler: (event: RealtimeEvent) => void): void {
  const { client } = useContext(RealtimeContext);
  const handlerRef = useRef(handler);
  handlerRef.current = handler;

  useEffect(() => {
    if (!client) return;
    return client.subscribe((event) => handlerRef.current(event));
  }, [client]);
}

/** Send a frame on the shared WebSocket (no-op while disconnected). */
export function useRealtimeSend(): (data: Record<string, unknown>) => void {
  const { client } = useContext(RealtimeContext);
  return useCallback((data: Record<string, unknown>) => client?.send(data), [client]);
}
