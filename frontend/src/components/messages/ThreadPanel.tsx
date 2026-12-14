/** Right-hand thread panel: parent message, replies, reply composer (live). */
import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Composer } from "@/components/messages/Composer";
import { MessageItem } from "@/components/messages/MessageItem";
import { Button } from "@/components/ui/button";
import { FullPageSpinner } from "@/components/ui/spinner";
import { compareMessages } from "@/hooks/useChannelMessages";
import { useRealtimeEvent } from "@/hooks/useRealtime";
import * as api from "@/lib/api";
import type { Message } from "@/types";

interface ThreadPanelProps {
  parentId: number;
  channelLabel: string;
  canWrite: boolean;
  onClose: () => void;
  onParentChanged: (message: Message) => void;
}

export function ThreadPanel({ parentId, channelLabel, canWrite, onClose, onParentChanged }: ThreadPanelProps) {
  const [parent, setParent] = useState<Message | null>(null);
  const [replies, setReplies] = useState<Message[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setParent(null);
    setError(null);
    api
      .fetchThread(parentId)
      .then((thread) => {
        if (cancelled) return;
        setParent(thread.parent);
        setReplies(thread.replies);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Fil introuvable.");
      });
    return () => {
      cancelled = true;
    };
  }, [parentId]);

  const applyReply = (message: Message) => {
    setReplies((current) => {
      const index = current.findIndex((m) => m.id === message.id);
      if (index === -1) return [...current, message].sort(compareMessages);
      const next = [...current];
      next[index] = message;
      return next;
    });
  };

  const applyParent = (message: Message) => {
    setParent(message);
    onParentChanged(message);
  };

  useRealtimeEvent((event) => {
    if (!("message" in event)) return;
    if (event.message.id === parentId) setParent(event.message);
    else if (event.message.parent_id === parentId) applyReply(event.message);
  });

  return (
    <aside className="flex w-full min-w-0 flex-col border-l bg-background md:w-[420px]">
      <header className="flex h-14 shrink-0 items-center justify-between border-b px-4">
        <div>
          <h2 className="font-semibold">Fil de discussion</h2>
          <p className="text-xs text-muted-foreground">{channelLabel}</p>
        </div>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Fermer le fil">
          <X />
        </Button>
      </header>
      {error && <p className="p-4 text-sm text-destructive">{error}</p>}
      {!parent && !error && <FullPageSpinner />}
      {parent && (
        <>
          <div className="min-h-0 flex-1 overflow-y-auto pb-4">
            <MessageItem message={parent} onChanged={applyParent} readOnly={!canWrite} />
            <div className="my-2 flex items-center gap-3 px-5 text-xs text-muted-foreground">
              <span>
                {replies.filter((r) => !r.is_deleted).length} réponse
                {replies.filter((r) => !r.is_deleted).length > 1 ? "s" : ""}
              </span>
              <div className="flex-1 border-t" />
            </div>
            {replies.map((reply) => (
              <MessageItem key={reply.id} message={reply} onChanged={applyReply} readOnly={!canWrite} />
            ))}
          </div>
          <div className="p-3">
            <Composer
              placeholder="Répondre…"
              typingChannelId={parent?.channel_id}
              typingParentId={parentId}
              disabled={!canWrite}
              disabledReason="Rejoignez le canal pour répondre."
              onSend={async (content, attachmentIds) => {
                applyReply(await api.postReply(parentId, content, attachmentIds));
              }}
            />
          </div>
        </>
      )}
    </aside>
  );
}
