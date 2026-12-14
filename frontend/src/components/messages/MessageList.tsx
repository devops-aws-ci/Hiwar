/** Scrollable timeline with day separators, author grouping and infinite scroll up. */
import { Fragment, useLayoutEffect, useRef, type ReactNode } from "react";
import { MessageItem } from "@/components/messages/MessageItem";
import { Spinner } from "@/components/ui/spinner";
import { dayKey, formatDaySeparator } from "@/lib/format";
import type { Message } from "@/types";

const GROUP_WINDOW_MS = 5 * 60 * 1000;

interface MessageListProps {
  messages: Message[];
  hasMoreBefore: boolean;
  isLoadingOlder: boolean;
  onLoadOlder: () => Promise<void>;
  onOpenThread?: (message: Message) => void;
  onChanged: (message: Message) => void;
  readOnly?: boolean;
  emptyState: ReactNode;
}

function isGrouped(previous: Message | undefined, current: Message): boolean {
  if (!previous || previous.user.id !== current.user.id || previous.is_deleted) return false;
  if (dayKey(previous.created_at) !== dayKey(current.created_at)) return false;
  if (previous.reply_count > 0 || previous.source !== current.source) return false;
  return new Date(current.created_at).getTime() - new Date(previous.created_at).getTime() < GROUP_WINDOW_MS;
}

export function MessageList({
  messages,
  hasMoreBefore,
  isLoadingOlder,
  onLoadOlder,
  onOpenThread,
  onChanged,
  readOnly,
  emptyState,
}: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const previousHeight = useRef(0);
  const prependPending = useRef(false);

  // Keep the viewport anchored: bottom for new messages, same spot after prepending.
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (prependPending.current) {
      el.scrollTop = el.scrollHeight - previousHeight.current;
      prependPending.current = false;
    } else if (stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages]);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
    if (el.scrollTop < 200 && hasMoreBefore && !isLoadingOlder) {
      previousHeight.current = el.scrollHeight;
      prependPending.current = true;
      void onLoadOlder();
    }
  };

  return (
    <div ref={scrollRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto pb-4">
      {isLoadingOlder && (
        <div className="flex justify-center py-3">
          <Spinner />
        </div>
      )}
      {!hasMoreBefore && messages.length > 0 && (
        <p className="px-5 pb-2 pt-6 text-center text-xs text-muted-foreground">Début de la conversation</p>
      )}
      {messages.length === 0 && emptyState}
      {messages.map((message, index) => {
        const previous = messages[index - 1];
        const newDay = !previous || dayKey(previous.created_at) !== dayKey(message.created_at);
        return (
          <Fragment key={message.id}>
            {newDay && (
              <div className="relative my-3 flex items-center px-5">
                <div className="flex-1 border-t" />
                <span className="mx-3 rounded-full border bg-background px-3 py-0.5 text-xs font-medium">
                  {formatDaySeparator(message.created_at)}
                </span>
                <div className="flex-1 border-t" />
              </div>
            )}
            <MessageItem
              message={message}
              compact={!newDay && isGrouped(previous, message)}
              onOpenThread={onOpenThread}
              onChanged={onChanged}
              readOnly={readOnly}
            />
          </Fragment>
        );
      })}
    </div>
  );
}
