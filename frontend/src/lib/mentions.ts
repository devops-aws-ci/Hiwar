/** Mention encoding: the API stores `<@id>`, people read and type `@Nom`. */
import type { User } from "@/types";

const TOKEN_RE = /<@(\d+)>/g;

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** `<@12>` → `@Alice` (for editing an existing message). */
export function toEditable(content: string, users: Map<number, User>): string {
  return content.replace(TOKEN_RE, (match, id: string) => {
    const user = users.get(Number(id));
    return user ? `@${user.display_name}` : match;
  });
}

/** `@Alice` → `<@12>` for every known member (longest names first). */
export function fromEditable(text: string, users: Iterable<User>): string {
  const sorted = [...users].sort((a, b) => b.display_name.length - a.display_name.length);
  let result = text;
  for (const user of sorted) {
    const pattern = new RegExp(`@${escapeRegExp(user.display_name)}(?![\\p{L}\\p{N}_])`, "gu");
    result = result.replace(pattern, `<@${user.id}>`);
  }
  return result;
}

/** Plain-text preview (notifications, search snippets). */
export function toPlainText(content: string, users: Map<number, User>): string {
  return toEditable(content, users);
}
