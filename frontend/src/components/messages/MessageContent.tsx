/** Safe rich-text rendering: mentions, links, `code`, ```blocks```, *bold*, _italic_, ~strike~. */
import { Fragment, type ReactNode } from "react";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import { cn } from "@/lib/utils";

// Order matters: the first alternative that matches at a position wins.
const INLINE_RE =
  /(<@\d+>)|(`[^`\n]+`)|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])|(\*[^*\n]+\*)|(_[^_\n]+_)|(~[^~\n]+~)/g;

type MentionRenderer = (id: number, key: string) => ReactNode;

function renderInline(text: string, keyPrefix: string, renderMention: MentionRenderer): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let index = 0;
  for (const match of text.matchAll(INLINE_RE)) {
    const start = match.index ?? 0;
    if (start > last) nodes.push(text.slice(last, start));
    const [token, mention, code, url, bold, italic, strike] = match;
    const key = `${keyPrefix}-${index++}`;
    if (mention) {
      nodes.push(renderMention(Number(mention.slice(2, -1)), key));
    } else if (code) {
      nodes.push(
        <code key={key} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em] text-rose-700">
          {code.slice(1, -1)}
        </code>,
      );
    } else if (url) {
      nodes.push(
        <a
          key={key}
          href={url}
          target="_blank"
          rel="noreferrer noopener"
          className="text-sky-700 hover:underline dark:text-sky-400"
        >
          {url}
        </a>,
      );
    } else if (bold) {
      nodes.push(<strong key={key}>{bold.slice(1, -1)}</strong>);
    } else if (italic) {
      nodes.push(<em key={key}>{italic.slice(1, -1)}</em>);
    } else if (strike) {
      nodes.push(<s key={key}>{strike.slice(1, -1)}</s>);
    } else {
      nodes.push(token);
    }
    last = start + token.length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

/** Renders message text as React nodes (never as raw HTML). */
export function MessageContent({ content, className }: { content: string; className?: string }) {
  const { user } = useAuth();
  const { usersById } = useWorkspace();

  const renderMention: MentionRenderer = (id, key) => {
    const target = usersById.get(id);
    return (
      <span key={key} className={cn("mention", id === user?.id && "mention-self")}>
        @{target?.display_name ?? "inconnu"}
      </span>
    );
  };

  // Split on fenced code blocks first; the rest is inline-formatted text.
  const parts = content.split("```");
  return (
    <div className={cn("whitespace-pre-wrap break-words text-[15px] leading-relaxed", className)}>
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <pre key={i} className="my-1 overflow-x-auto rounded-md border bg-muted p-2 font-mono text-sm">
            {part.replace(/^\n/, "")}
          </pre>
        ) : (
          <Fragment key={i}>{renderInline(part, String(i), renderMention)}</Fragment>
        ),
      )}
    </div>
  );
}
