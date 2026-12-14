/** Message input: Enter sends, Shift+Enter = new line, @mention autocomplete, files. */
import { useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { Paperclip, SendHorizontal, X } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { typingLabel, useTyping } from "@/hooks/useTyping";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatFileSize } from "@/lib/format";
import { fromEditable } from "@/lib/mentions";
import { cn } from "@/lib/utils";
import type { Attachment, User } from "@/types";

interface ComposerProps {
  placeholder: string;
  disabled?: boolean;
  disabledReason?: string;
  /** Receives the API-ready content (`<@id>` mentions) and uploaded attachment ids. */
  onSend: (content: string, attachmentIds: number[]) => Promise<void>;
  autoFocus?: boolean;
  /** Where "is typing" signals go (and are shown); omit to disable. */
  typingChannelId?: number;
  typingParentId?: number | null;
}

const MENTION_QUERY_RE = /(^|\s)@([\p{L}\p{N}_.-]*)$/u;
const MAX_SUGGESTIONS = 6;

export function Composer({
  placeholder, disabled, disabledReason, onSend, autoFocus, typingChannelId, typingParentId = null,
}: ComposerProps) {
  const { workspace, members } = useWorkspace();
  const { typers, notifyTyping } = useTyping(typingChannelId ?? null, typingParentId);
  const typingText = typingLabel(typers);
  const [text, setText] = useState("");
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [mentionQuery, setMentionQuery] = useState<string | null>(null);
  const [highlight, setHighlight] = useState(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const users = useMemo(() => members.map((m) => m.user), [members]);
  const suggestions = useMemo<User[]>(() => {
    if (mentionQuery === null) return [];
    const q = mentionQuery.toLocaleLowerCase("fr");
    return users
      .filter(
        (u) =>
          !u.is_imported &&
          (u.display_name.toLocaleLowerCase("fr").includes(q) ||
            (u.full_name ?? "").toLocaleLowerCase("fr").includes(q)),
      )
      .slice(0, MAX_SUGGESTIONS);
  }, [mentionQuery, users]);

  const resize = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  };

  const updateMentionQuery = (value: string, caret: number) => {
    const match = MENTION_QUERY_RE.exec(value.slice(0, caret));
    setMentionQuery(match ? (match[2] ?? "") : null);
    setHighlight(0);
  };

  const handleChange = (event: ChangeEvent<HTMLTextAreaElement>) => {
    setText(event.target.value);
    if (event.target.value.trim()) notifyTyping();
    updateMentionQuery(event.target.value, event.target.selectionStart);
    resize();
  };

  const insertMention = (user: User) => {
    const el = textareaRef.current;
    const caret = el?.selectionStart ?? text.length;
    const before = text.slice(0, caret).replace(MENTION_QUERY_RE, (_m, lead: string) => `${lead}@${user.display_name} `);
    const next = before + text.slice(caret);
    setText(next);
    setMentionQuery(null);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(before.length, before.length);
      resize();
    });
  };

  const send = async () => {
    const content = text.trim();
    if ((!content && attachments.length === 0) || isSending || isUploading) return;
    setIsSending(true);
    try {
      await onSend(fromEditable(content, users), attachments.map((a) => a.id));
      setText("");
      setAttachments([]);
      requestAnimationFrame(resize);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Envoi impossible.");
    } finally {
      setIsSending(false);
      textareaRef.current?.focus();
    }
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (suggestions.length > 0) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const delta = event.key === "ArrowDown" ? 1 : -1;
        setHighlight((h) => (h + delta + suggestions.length) % suggestions.length);
        return;
      }
      if (event.key === "Enter" || event.key === "Tab") {
        event.preventDefault();
        const chosen = suggestions[highlight];
        if (chosen) insertMention(chosen);
        return;
      }
      if (event.key === "Escape") {
        setMentionQuery(null);
        return;
      }
    }
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void send();
    }
  };

  const handleFiles = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    if (!workspace || files.length === 0) return;
    setIsUploading(true);
    try {
      for (const file of files) {
        const uploaded = await api.uploadAttachment(workspace.id, file);
        setAttachments((current) => [...current, uploaded]);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Téléversement impossible.");
    } finally {
      setIsUploading(false);
    }
  };

  if (disabled) {
    return (
      <div className="rounded-lg border bg-muted px-4 py-3 text-center text-sm text-muted-foreground">
        {disabledReason}
      </div>
    );
  }

  return (
    <div>
      <div className="relative rounded-lg border bg-background shadow-sm focus-within:ring-2 focus-within:ring-ring">
        {suggestions.length > 0 && (
          <ul className="absolute bottom-full left-0 mb-1 w-72 overflow-hidden rounded-md border bg-background py-1 shadow-lg">
            {suggestions.map((user, index) => (
              <li key={user.id}>
                <button
                  type="button"
                  className={cn(
                    "flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm",
                    index === highlight ? "bg-accent text-accent-foreground" : "hover:bg-muted",
                  )}
                  onMouseDown={(event) => {
                    event.preventDefault();
                    insertMention(user);
                  }}
                >
                  <Avatar user={user} size="xs" />
                  <span className="font-medium">{user.display_name}</span>
                  {user.full_name && <span className="truncate text-muted-foreground">{user.full_name}</span>}
                </button>
              </li>
            ))}
          </ul>
        )}

        <textarea
          ref={textareaRef}
          rows={1}
          value={text}
          autoFocus={autoFocus}
          placeholder={placeholder}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          onClick={(event) => updateMentionQuery(text, event.currentTarget.selectionStart)}
          className="block max-h-60 w-full resize-none bg-transparent px-3 pt-3 text-[15px] outline-none placeholder:text-muted-foreground"
        />

        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 px-3 pt-2">
            {attachments.map((att) => (
              <span key={att.id} className="flex items-center gap-1 rounded-md border bg-muted px-2 py-1 text-xs">
                <Paperclip className="h-3 w-3" />
                <span className="max-w-[180px] truncate">{att.filename}</span>
                <span className="text-muted-foreground">{formatFileSize(att.size)}</span>
                <button
                  type="button"
                  aria-label={`Retirer ${att.filename}`}
                  onClick={() => setAttachments((current) => current.filter((a) => a.id !== att.id))}
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between px-2 pb-2 pt-1">
          <div className="flex items-center gap-1">
            <input ref={fileRef} type="file" multiple className="hidden" onChange={handleFiles} />
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              title="Joindre un fichier"
              onClick={() => fileRef.current?.click()}
              disabled={isUploading}
            >
              {isUploading ? <Spinner className="h-4 w-4" /> : <Paperclip />}
            </Button>
            <span className="hidden text-xs text-muted-foreground sm:inline">
              *gras* _italique_ `code` — Maj+Entrée : nouvelle ligne
            </span>
          </div>
          <Button
            size="icon"
            className="h-8 w-8"
            title="Envoyer"
            onClick={() => void send()}
            disabled={isSending || isUploading || (!text.trim() && attachments.length === 0)}
          >
            {isSending ? <Spinner className="h-4 w-4 text-primary-foreground" /> : <SendHorizontal />}
          </Button>
        </div>
      </div>
      <p className="h-5 truncate px-1 pt-0.5 text-xs text-muted-foreground" aria-live="polite">
        {typingText ?? ""}
      </p>
    </div>
  );
}
