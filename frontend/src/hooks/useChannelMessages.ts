/** Channel timeline state: latest page, older pages on demand, live updates. */
import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "@/lib/api";
import { useRealtimeEvent, useRealtimeStatus } from "@/hooks/useRealtime";
import type { Message } from "@/types";

const PAGE_SIZE = 50;

/** Chronological order is (created_at, id) — never id alone (imported history). */
export function compareMessages(a: Message, b: Message): number {
  const byDate = a.created_at.localeCompare(b.created_at);
  return byDate !== 0 ? byDate : a.id - b.id;
}

function upsertSorted(list: Message[], message: Message): Message[] {
  const index = list.findIndex((m) => m.id === message.id);
  if (index !== -1) {
    const next = [...list];
    next[index] = message;
    return next;
  }
  return [...list, message].sort(compareMessages);
}

export function useChannelMessages(channelId: number) {
  const { generation } = useRealtimeStatus();
  const [messages, setMessages] = useState<Message[]>([]);
  const [hasMoreBefore, setHasMoreBefore] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingOlder, setIsLoadingOlder] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const beforeCursor = useRef<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    setError(null);
    api
      .fetchMessages(channelId, { limit: PAGE_SIZE })
      .then((page) => {
        if (cancelled) return;
        setMessages(page.items);
        setHasMoreBefore(page.has_more_before);
        beforeCursor.current = page.before_cursor;
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Chargement impossible.");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [channelId, generation]);

  const loadOlder = useCallback(async () => {
    if (!beforeCursor.current || isLoadingOlder) return;
    setIsLoadingOlder(true);
    try {
      const page = await api.fetchMessages(channelId, { before: beforeCursor.current, limit: PAGE_SIZE });
      setMessages((current) => [...page.items, ...current]);
      setHasMoreBefore(page.has_more_before);
      beforeCursor.current = page.before_cursor;
    } finally {
      setIsLoadingOlder(false);
    }
  }, [channelId, isLoadingOlder]);

  /** Apply a message returned by the API or pushed by the server. */
  const applyMessage = useCallback(
    (message: Message) => {
      if (message.channel_id !== channelId || message.parent_id !== null) return;
      setMessages((current) => upsertSorted(current, message));
    },
    [channelId],
  );

  useRealtimeEvent((event) => {
    if (
      event.type === "message.created" ||
      event.type === "message.updated" ||
      event.type === "message.deleted" ||
      event.type === "reaction.updated"
    ) {
      applyMessage(event.message);
    }
  });

  return { messages, hasMoreBefore, isLoading, isLoadingOlder, error, loadOlder, applyMessage };
}
