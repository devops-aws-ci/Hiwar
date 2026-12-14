/** One message: author line, content, attachments, reactions, hover actions, inline edit. */
import { useState, type KeyboardEvent, type ReactNode } from "react";
import { Bookmark, History, MessageSquareText, Pencil, Pin, SmilePlus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { AttachmentList } from "@/components/messages/AttachmentList";
import { EmojiPicker } from "@/components/messages/EmojiPicker";
import { MessageContent } from "@/components/messages/MessageContent";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatDateTimeFR, formatTimeFR } from "@/lib/format";
import { fromEditable, toEditable } from "@/lib/mentions";
import { cn } from "@/lib/utils";
import type { Message } from "@/types";

interface MessageItemProps {
  message: Message;
  /** Same author within a few minutes: hide avatar and name. */
  compact?: boolean;
  /** Open the thread panel (top-level messages only). */
  onOpenThread?: (message: Message) => void;
  onChanged: (message: Message) => void;
  readOnly?: boolean;
}

function ActionButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick?: () => void;
  children: ReactNode;
}) {
  return (
    <Button variant="ghost" size="icon" className="h-7 w-7" title={label} aria-label={label} onClick={onClick}>
      {children}
    </Button>
  );
}

export function MessageItem({ message, compact, onOpenThread, onChanged, readOnly }: MessageItemProps) {
  const { user } = useAuth();
  const { usersById, members, isAdmin, savedIds, toggleSaved } = useWorkspace();
  const isSaved = savedIds.has(message.id);
  const isPinned = message.pinned_at !== null;
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const isOwn = message.user.id === user?.id;
  const imported = message.source === "imported";

  const run = async (action: () => Promise<Message>) => {
    try {
      onChanged(await action());
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  const startEdit = () => {
    setDraft(toEditable(message.content, usersById));
    setIsEditing(true);
  };

  const saveEdit = async () => {
    const content = fromEditable(draft.trim(), members.map((m) => m.user));
    if (!content) return;
    await run(() => api.editMessage(message.id, content));
    setIsEditing(false);
  };

  const onEditKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Escape") setIsEditing(false);
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void saveEdit();
    }
  };

  const remove = () => {
    if (window.confirm("Supprimer ce message ?")) void run(() => api.deleteMessage(message.id));
  };

  const togglePin = () => void run(() => api.setPinned(message.id, !isPinned));

  const toggleSave = async () => {
    try {
      await toggleSaved(message.id);
      toast.success(isSaved ? "Retiré des éléments enregistrés." : "Message enregistré.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  const react = (emoji: string) => void run(() => api.toggleReaction(message.id, emoji));

  const importTitle = imported
    ? `Message importé — date d'origine : ${formatDateTimeFR(message.created_at)}` +
      (message.imported_at ? ` — importé le ${formatDateTimeFR(message.imported_at)}` : "")
    : undefined;

  return (
    <div
      className={cn(
        "group relative flex gap-3 px-5 py-0.5 hover:bg-muted/60",
        !compact && "mt-2 pt-1.5",
        message.mentions.includes(user?.id ?? -1) && "border-l-2 border-amber-400 bg-amber-50/60 dark:bg-amber-950/40",
        (isPinned || isSaved) && "bg-amber-50/40 dark:bg-amber-950/20",
      )}
    >
      <div className="w-9 shrink-0">
        {compact ? (
          <span
            className="invisible block pt-1 text-right text-[10px] text-muted-foreground group-hover:visible"
            title={formatDateTimeFR(message.created_at)}
          >
            {formatTimeFR(message.created_at)}
          </span>
        ) : (
          <Avatar user={message.user} />
        )}
      </div>

      <div className="min-w-0 flex-1">
        {!message.is_deleted && (isPinned || isSaved) && (
          <div className="flex items-center gap-3 text-xs text-muted-foreground">
            {isPinned && (
              <span className="flex items-center gap-1">
                <Pin className="h-3 w-3 text-amber-600" />
                Épinglé
                {message.pinned_by_id !== null && usersById.get(message.pinned_by_id)
                  ? ` par ${usersById.get(message.pinned_by_id)?.display_name ?? ""}`
                  : ""}
              </span>
            )}
            {isSaved && (
              <span className="flex items-center gap-1">
                <Bookmark className="h-3 w-3 text-rose-600" /> Enregistré
              </span>
            )}
          </div>
        )}
        {!compact && (
          <div className="flex items-baseline gap-2">
            <span className="font-semibold">{message.user.display_name}</span>
            {message.user.is_imported && (
              <span className="rounded bg-muted px-1 text-[10px] uppercase text-muted-foreground">
                compte importé
              </span>
            )}
            <time className="text-xs text-muted-foreground" title={formatDateTimeFR(message.created_at)}>
              {formatTimeFR(message.created_at)}
            </time>
            {imported && (
              <span
                className="inline-flex items-center gap-1 rounded bg-violet-100 px-1.5 text-[10px] font-medium text-violet-800 dark:bg-violet-900/60 dark:text-violet-200"
                title={importTitle}
              >
                <History className="h-3 w-3" /> importé
              </span>
            )}
          </div>
        )}

        {message.is_deleted ? (
          <p className="text-sm italic text-muted-foreground">Ce message a été supprimé.</p>
        ) : isEditing ? (
          <div className="my-1 space-y-1">
            <textarea
              autoFocus
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={onEditKey}
              className="w-full resize-y rounded-md border bg-background p-2 text-[15px] outline-none focus:ring-2 focus:ring-ring"
              rows={Math.min(8, draft.split("\n").length + 1)}
            />
            <div className="flex gap-2">
              <Button size="sm" onClick={() => void saveEdit()}>Enregistrer</Button>
              <Button size="sm" variant="outline" onClick={() => setIsEditing(false)}>Annuler</Button>
              <span className="self-center text-xs text-muted-foreground">Échap pour annuler</span>
            </div>
          </div>
        ) : (
          <>
            {message.content && <MessageContent content={message.content} />}
            {message.edited_at && (
              <span className="text-[11px] text-muted-foreground" title={formatDateTimeFR(message.edited_at)}>
                (modifié)
              </span>
            )}
            <AttachmentList attachments={message.attachments} />
          </>
        )}

        {message.reactions.length > 0 && (
          <div className="mt-1 flex flex-wrap gap-1">
            {message.reactions.map((reaction) => {
              const mine = reaction.user_ids.includes(user?.id ?? -1);
              const names = reaction.user_ids.map((id) => usersById.get(id)?.display_name ?? "?").join(", ");
              return (
                <button
                  key={reaction.emoji}
                  type="button"
                  disabled={readOnly}
                  title={names}
                  onClick={() => react(reaction.emoji)}
                  className={cn(
                    "flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs",
                    mine ? "border-sky-400 bg-sky-50 text-sky-800 dark:bg-sky-950 dark:text-sky-200" : "bg-background hover:border-foreground/30",
                  )}
                >
                  <span className="text-sm">{reaction.emoji}</span>
                  {reaction.count}
                </button>
              );
            })}
          </div>
        )}

        {onOpenThread && message.reply_count > 0 && (
          <button
            type="button"
            onClick={() => onOpenThread(message)}
            className="mt-1 flex items-center gap-2 rounded-md px-1 py-0.5 text-xs font-semibold text-sky-700 hover:bg-background dark:text-sky-400"
          >
            <MessageSquareText className="h-3.5 w-3.5" />
            {message.reply_count} réponse{message.reply_count > 1 ? "s" : ""}
            {message.last_reply_at && (
              <span className="font-normal text-muted-foreground">
                — dernière le {formatDateTimeFR(message.last_reply_at)}
              </span>
            )}
          </button>
        )}
      </div>

      {!message.is_deleted && !isEditing && (
        <div className="absolute -top-3 right-4 hidden items-center rounded-md border bg-background shadow-sm group-hover:flex">
          {!readOnly && (
            <EmojiPicker
              onSelect={react}
              trigger={
                <Button variant="ghost" size="icon" className="h-7 w-7" title="Réagir" aria-label="Réagir">
                  <SmilePlus />
                </Button>
              }
            />
          )}
          <ActionButton label={isSaved ? "Retirer des éléments enregistrés" : "Enregistrer"} onClick={() => void toggleSave()}>
            <Bookmark className={cn(isSaved && "fill-rose-600 text-rose-600")} />
          </ActionButton>
          {!readOnly && (
            <ActionButton label={isPinned ? "Désépingler" : "Épingler au canal"} onClick={togglePin}>
              <Pin className={cn(isPinned && "fill-amber-500 text-amber-600")} />
            </ActionButton>
          )}
          {onOpenThread && !readOnly && (
            <ActionButton label="Répondre dans le fil" onClick={() => onOpenThread(message)}>
              <MessageSquareText />
            </ActionButton>
          )}
          {isOwn && !readOnly && (
            <ActionButton label="Modifier" onClick={startEdit}>
              <Pencil />
            </ActionButton>
          )}
          {(isOwn || isAdmin) && !readOnly && (
            <ActionButton label="Supprimer" onClick={remove}>
              <Trash2 className="text-destructive" />
            </ActionButton>
          )}
        </div>
      )}
    </div>
  );
}
