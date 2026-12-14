/** Message search across readable channels, with channel/author/date filters. */
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { MessageContent } from "@/components/messages/MessageContent";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { channelTitle, isConversation } from "@/lib/channels";
import { formatDateTimeFR } from "@/lib/format";
import type { SearchResult } from "@/types";

const PAGE_SIZE = 30;

export function SearchPage() {
  const { user } = useAuth();
  const { workspace, channels, members } = useWorkspace();
  const [q, setQ] = useState("");
  const [channelId, setChannelId] = useState("");
  const [authorId, setAuthorId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [offset, setOffset] = useState(0);
  const [busy, setBusy] = useState(false);

  const run = async (nextOffset: number) => {
    if (!workspace || !q.trim()) return;
    setBusy(true);
    try {
      const page = await api.searchMessages(workspace.id, {
        q: q.trim(),
        channel_id: channelId ? Number(channelId) : undefined,
        author_id: authorId ? Number(authorId) : undefined,
        date_from: dateFrom ? `${dateFrom}T00:00:00` : undefined,
        date_to: dateTo ? `${dateTo}T23:59:59` : undefined,
        limit: PAGE_SIZE,
        offset: nextOffset,
      });
      setResult((current) =>
        nextOffset === 0 || !current ? page : { ...page, items: [...current.items, ...page.items] },
      );
      setOffset(nextOffset);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Recherche impossible.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(0);
  };

  const channelLabel = (id: number) => {
    const channel = channels.find((c) => c.id === id);
    if (!channel) return null;
    return isConversation(channel) ? channelTitle(channel, user?.id) : `#${channel.name}`;
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-4 p-6">
        <h1 className="text-xl font-semibold">Rechercher</h1>
        <form onSubmit={submit} className="space-y-3 rounded-lg border bg-background p-4">
          <div className="flex gap-2">
            <Input autoFocus placeholder="Mots à rechercher (tous doivent apparaître)" value={q}
              onChange={(e) => setQ(e.target.value)} />
            <Button type="submit" disabled={busy || !q.trim()}>
              {busy ? <Spinner className="text-primary-foreground" /> : <Search />} Rechercher
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <Label htmlFor="s-channel">Canal</Label>
              <select id="s-channel" className="mt-1 h-9 w-full rounded-md border bg-background px-2 text-sm"
                value={channelId} onChange={(e) => setChannelId(e.target.value)}>
                <option value="">Tous</option>
                {channels.map((c) => (
                  <option key={c.id} value={c.id}>{channelLabel(c.id)}</option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="s-author">Auteur</Label>
              <select id="s-author" className="mt-1 h-9 w-full rounded-md border bg-background px-2 text-sm"
                value={authorId} onChange={(e) => setAuthorId(e.target.value)}>
                <option value="">Tous</option>
                {members.map((m) => (
                  <option key={m.user.id} value={m.user.id}>{m.user.display_name}</option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="s-from">Du</Label>
              <Input id="s-from" type="date" className="mt-1" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="s-to">Au</Label>
              <Input id="s-to" type="date" className="mt-1" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
            </div>
          </div>
        </form>

        {result && (
          <div className="space-y-2">
            <p className="text-sm text-muted-foreground">
              {result.total} résultat{result.total > 1 ? "s" : ""}
            </p>
            {result.items.map((hit) => {
              const thread = hit.message.parent_id;
              const target = `/w/${workspace?.id ?? ""}/c/${hit.channel_id}${thread ? `?fil=${thread}` : ""}`;
              return (
                <Link key={hit.message.id} to={target}
                  className="flex gap-3 rounded-lg border bg-background p-3 hover:border-primary/40">
                  <Avatar user={hit.message.user} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="text-xs text-muted-foreground">
                      <span className="font-semibold text-foreground">{hit.message.user.display_name}</span>
                      {" — "}
                      {channelLabel(hit.channel_id) ?? (hit.channel_name ? `#${hit.channel_name}` : "conversation")}
                      {" — "}
                      {formatDateTimeFR(hit.message.created_at)}
                      {hit.message.source === "imported" && " — importé"}
                      {thread && " — dans un fil"}
                    </p>
                    <MessageContent content={hit.message.content} className="line-clamp-4 text-sm" />
                  </div>
                </Link>
              );
            })}
            {result.items.length < result.total && (
              <Button variant="outline" disabled={busy} onClick={() => void run(offset + PAGE_SIZE)}>
                Plus de résultats
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
