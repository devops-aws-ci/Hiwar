/** "Éléments enregistrés": the user's personal bookmarks in this workspace. */
import { useEffect, useState } from "react";
import { BookmarkX } from "lucide-react";
import { toast } from "sonner";
import { MessageCard, messageLink } from "@/components/messages/MessageCard";
import { Button } from "@/components/ui/button";
import { FullPageSpinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { channelTitle, isConversation } from "@/lib/channels";
import { formatDateTimeFR } from "@/lib/format";
import type { SavedItem } from "@/types";

export function SavedPage() {
  const { user } = useAuth();
  const { workspace, channels, toggleSaved } = useWorkspace();
  const [items, setItems] = useState<SavedItem[] | null>(null);

  useEffect(() => {
    if (!workspace) return;
    let cancelled = false;
    api
      .fetchSaved(workspace.id)
      .then((data) => {
        if (!cancelled) setItems(data);
      })
      .catch((err: unknown) => {
        if (!cancelled) toast.error(err instanceof Error ? err.message : "Chargement impossible.");
      });
    return () => {
      cancelled = true;
    };
  }, [workspace]);

  const where = (item: SavedItem) => {
    const channel = channels.find((c) => c.id === item.message.channel_id);
    if (channel && isConversation(channel)) return channelTitle(channel, user?.id);
    return item.channel_name ? `#${item.channel_name}` : "conversation";
  };

  const remove = async (item: SavedItem) => {
    try {
      await toggleSaved(item.message.id);
      setItems((current) => current?.filter((i) => i.message.id !== item.message.id) ?? null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  if (items === null) return <FullPageSpinner label="Chargement…" />;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-4 p-6">
        <div>
          <h1 className="text-xl font-semibold">Éléments enregistrés</h1>
          <p className="text-sm text-muted-foreground">
            Visibles par vous seul. Survolez un message puis cliquez sur le marque-page pour l'ajouter.
          </p>
        </div>
        {items.length === 0 ? (
          <p className="rounded-lg border bg-background p-6 text-center text-sm text-muted-foreground">
            Aucun élément enregistré pour l'instant.
          </p>
        ) : (
          <div className="space-y-2">
            {items.map((item) => (
              <div key={item.message.id}>
                <p className="mb-1 text-xs text-muted-foreground">Enregistré le {formatDateTimeFR(item.saved_at)}</p>
                <MessageCard
                  message={item.message}
                  to={messageLink(workspace?.id, item.message)}
                  where={where(item)}
                  extra={
                    <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" title="Retirer"
                      aria-label="Retirer des éléments enregistrés" onClick={() => void remove(item)}>
                      <BookmarkX />
                    </Button>
                  }
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
