/** Admin: imported authors and their claim links (backlog E1-6). */
import { useCallback, useEffect, useState } from "react";
import { Link2 } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { useRealtimeEvent } from "@/hooks/useRealtime";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatDateFR } from "@/lib/format";
import type { ImportedAuthor } from "@/types";

export function ImportedAuthorsPanel() {
  const { workspace } = useWorkspace();
  const [authors, setAuthors] = useState<ImportedAuthor[]>([]);
  const workspaceId = workspace?.id;

  const reload = useCallback(async () => {
    if (workspaceId === undefined) return;
    try {
      setAuthors(await api.fetchImportedAuthors(workspaceId));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Chargement impossible.");
    }
  }, [workspaceId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  // After an import or a claim, the list changes.
  useRealtimeEvent((event) => {
    if (event.type === "workspace.updated" && event.workspace_id === workspaceId) void reload();
  });

  const copyLink = async (author: ImportedAuthor) => {
    if (workspaceId === undefined) return;
    try {
      const link = await api.createClaimLink(workspaceId, author.user.id);
      const url = `${window.location.origin}/reclamer?jeton=${encodeURIComponent(link.token)}`;
      await navigator.clipboard.writeText(url).catch(() => window.prompt("Lien de réclamation :", url));
      toast.success(`Lien copié — à envoyer à ${author.user.display_name} (valable jusqu'au ${formatDateFR(link.expires_at)}).`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  return (
    <section className="rounded-lg border bg-background p-5">
      <h2 className="font-semibold">Auteurs importés ({authors.length})</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Comptes créés par l'import d'historique, sans mot de passe. Envoyez un lien de réclamation à la personne :
        elle crée son compte (ou se connecte) et récupère ses anciens messages. Une inscription avec le même email
        fonctionne aussi.
      </p>
      {authors.length === 0 ? (
        <p className="text-sm text-muted-foreground">Aucun auteur importé à réclamer.</p>
      ) : (
        <ul className="divide-y">
          {authors.map((author) => (
            <li key={author.user.id} className="flex items-center gap-3 py-2">
              <Avatar user={author.user} size="sm" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {author.user.display_name}
                  {author.user.full_name && author.user.full_name !== author.user.display_name && (
                    <span className="font-normal text-muted-foreground"> — {author.user.full_name}</span>
                  )}
                </p>
                <p className="truncate text-xs text-muted-foreground">
                  {author.user.email} · {author.message_count} message{author.message_count > 1 ? "s" : ""}
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => void copyLink(author)}>
                <Link2 /> Lien de réclamation
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
