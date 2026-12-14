/** "X est en train d'écrire…" for one channel (or one thread when parentId is set). */
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/hooks/useAuth";
import { useRealtimeEvent, useRealtimeSend } from "@/hooks/useRealtime";

const SEND_THROTTLE_MS = 3_000;
const DISPLAY_MS = 6_000;

interface Typer {
  name: string;
  until: number;
}

export function useTyping(channelId: number | null, parentId: number | null = null) {
  const { user } = useAuth();
  const send = useRealtimeSend();
  const [typers, setTypers] = useState<Map<number, Typer>>(new Map());
  const lastSent = useRef(0);

  useEffect(() => {
    setTypers(new Map());
    lastSent.current = 0;
  }, [channelId, parentId]);

  useRealtimeEvent((event) => {
    if (event.type === "typing") {
      if (event.channel_id !== channelId || event.parent_id !== parentId || event.user.id === user?.id) return;
      setTypers((current) => {
        const next = new Map(current);
        next.set(event.user.id, { name: event.user.display_name, until: Date.now() + DISPLAY_MS });
        return next;
      });
    } else if (event.type === "message.created" && event.channel_id === channelId) {
      // The message arrived: its author stopped typing.
      setTypers((current) => {
        if (!current.has(event.message.user.id)) return current;
        const next = new Map(current);
        next.delete(event.message.user.id);
        return next;
      });
    }
  });

  const hasTypers = typers.size > 0;
  useEffect(() => {
    if (!hasTypers) return;
    const timer = window.setInterval(() => {
      const now = Date.now();
      setTypers((current) => {
        const next = new Map([...current].filter(([, t]) => t.until > now));
        return next.size === current.size ? current : next;
      });
    }, 1_000);
    return () => window.clearInterval(timer);
  }, [hasTypers]);

  /** Call on each keystroke: throttled to one frame every few seconds. */
  const notifyTyping = useCallback(() => {
    if (channelId === null) return;
    const now = Date.now();
    if (now - lastSent.current < SEND_THROTTLE_MS) return;
    lastSent.current = now;
    send({ type: "typing", channel_id: channelId, parent_id: parentId });
  }, [channelId, parentId, send]);

  return { typers: [...typers.values()].map((t) => t.name), notifyTyping };
}

/** French sentence for the typing indicator, or null when nobody types. */
export function typingLabel(names: string[]): string | null {
  if (names.length === 0) return null;
  if (names.length === 1) return `${names[0]} est en train d'écrire…`;
  if (names.length === 2) return `${names[0]} et ${names[1]} sont en train d'écrire…`;
  return "Plusieurs personnes sont en train d'écrire…";
}
