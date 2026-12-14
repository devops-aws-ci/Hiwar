/** Compact message preview linking to its channel (search, saved items, pins). */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "@/components/Avatar";
import { MessageContent } from "@/components/messages/MessageContent";
import { formatDateTimeFR } from "@/lib/format";
import type { Message } from "@/types";

export function messageLink(workspaceId: number | undefined, message: Message): string {
  const thread = message.parent_id;
  return `/w/${workspaceId ?? ""}/c/${message.channel_id}${thread ? `?fil=${thread}` : ""}`;
}

export function MessageCard({
  message,
  to,
  where,
  extra,
  onNavigate,
}: {
  message: Message;
  to: string;
  /** Channel label ("#general", "Bob"…). */
  where?: string | null;
  /** Trailing actions (kept outside the link). */
  extra?: ReactNode;
  onNavigate?: () => void;
}) {
  return (
    <div className="flex gap-3 rounded-lg border bg-background p-3 hover:border-primary/40">
      <Link to={to} onClick={onNavigate} className="flex min-w-0 flex-1 gap-3">
        <Avatar user={message.user} size="sm" />
        <div className="min-w-0 flex-1">
          <p className="text-xs text-muted-foreground">
            <span className="font-semibold text-foreground">{message.user.display_name}</span>
            {where && ` — ${where}`}
            {" — "}
            {formatDateTimeFR(message.created_at)}
            {message.source === "imported" && " — importé"}
            {message.parent_id && " — dans un fil"}
          </p>
          <MessageContent content={message.content} className="line-clamp-4 text-sm" />
        </div>
      </Link>
      {extra}
    </div>
  );
}
