/** History import (admins): upload, dry run, result, import log. */
import { useCallback, useEffect, useRef, useState } from "react";
import { History, Upload } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatDateFR, formatDateTimeFR, formatFileSize } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { ImportBatch, ImportFormat, ImportStats, ImportStatus } from "@/types";

const FORMAT_LABELS: Record<ImportFormat, string> = {
  hiwar_json: "JSON Hiwar",
  csv: "CSV",
  slack_zip: "Export Slack (.zip)",
};

const STATUS_LABELS: Record<ImportStatus, string> = {
  completed: "Importé",
  dry_run: "Simulation",
  failed: "Échec",
};

const STATUS_CLASSES: Record<ImportStatus, string> = {
  completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-200",
  dry_run: "bg-sky-100 text-sky-800 dark:bg-sky-900/60 dark:text-sky-200",
  failed: "bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200",
};

const STAT_LABELS: Record<keyof ImportStats, string> = {
  messages_created: "Messages créés",
  replies_created: "Réponses de fil",
  messages_skipped: "Déjà présents (ignorés)",
  channels_created: "Canaux créés",
  users_created: "Auteurs créés",
  reactions_created: "Réactions",
  orphan_replies: "Réponses orphelines",
  attachments_created: "Pièces jointes",
};

function StatsGrid({ stats }: { stats: ImportStats }) {
  return (
    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {(Object.keys(STAT_LABELS) as (keyof ImportStats)[]).map((key) => (
        <div key={key} className="rounded-md border bg-background p-2">
          <dt className="text-xs text-muted-foreground">{STAT_LABELS[key]}</dt>
          <dd className="text-lg font-semibold">{stats[key]}</dd>
        </div>
      ))}
    </dl>
  );
}

function BatchSummary({ batch }: { batch: ImportBatch }) {
  return (
    <div className="space-y-3 rounded-lg border bg-muted/50 p-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className={cn("rounded px-2 py-0.5 text-xs font-medium", STATUS_CLASSES[batch.status])}>
          {STATUS_LABELS[batch.status]}
        </span>
        <span className="font-medium">{batch.filename}</span>
        <span className="text-muted-foreground">({FORMAT_LABELS[batch.format]})</span>
        {batch.oldest_message_at && (
          <span className="text-muted-foreground">
            Messages du {formatDateFR(batch.oldest_message_at)} au {formatDateFR(batch.newest_message_at)}
          </span>
        )}
      </div>
      {batch.status !== "failed" && <StatsGrid stats={batch.stats} />}
      {batch.errors.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-amber-800">
            {batch.errors.length} avertissement{batch.errors.length > 1 ? "s" : ""}
          </summary>
          <ul className="mt-2 max-h-48 list-disc space-y-0.5 overflow-y-auto pl-5 text-xs text-muted-foreground">
            {batch.errors.map((error, i) => (
              <li key={i}>{error}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export function ImportPanel() {
  const { workspace, reloadChannels, reloadMembers } = useWorkspace();
  const [file, setFile] = useState<File | null>(null);
  const [format, setFormat] = useState<ImportFormat | "">("");
  const [dryRun, setDryRun] = useState(true);
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState<ImportBatch | null>(null);
  const [history, setHistory] = useState<ImportBatch[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadHistory = useCallback(async () => {
    if (workspace) setHistory(await api.fetchImports(workspace.id));
  }, [workspace]);

  useEffect(() => {
    loadHistory().catch(() => setHistory([]));
  }, [loadHistory]);

  const submit = async (simulate: boolean) => {
    if (!workspace || !file) return;
    setBusy(true);
    try {
      const batch = await api.runImport(workspace.id, file, { format: format || undefined, dryRun: simulate });
      setLast(batch);
      if (batch.status === "completed") {
        toast.success(`${batch.stats.messages_created + batch.stats.replies_created} messages importés.`);
        await Promise.all([reloadChannels(), reloadMembers()]);
      } else {
        toast.info("Simulation terminée : rien n'a été enregistré.");
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Import impossible.");
    } finally {
      setBusy(false);
      void loadHistory();
    }
  };

  return (
    <section className="space-y-4 rounded-lg border bg-background p-5">
      <div>
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <History className="h-5 w-5" /> Import d'historique
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Importez d'anciens messages (JSON Hiwar, CSV ou export Slack). Les dates de création et de
          modification d'origine sont conservées ; réimporter le même fichier ne crée aucun doublon.
          Formats détaillés dans <code>docs/IMPORT.md</code>.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-[1fr_200px]">
        <div>
          <Label>Fichier</Label>
          <input ref={inputRef} type="file" accept=".json,.csv,.tsv,.zip" className="hidden"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setLast(null);
            }} />
          <button type="button" onClick={() => inputRef.current?.click()}
            className="mt-1 flex w-full items-center gap-2 rounded-md border border-dashed px-3 py-3 text-left text-sm hover:bg-muted">
            <Upload className="h-4 w-4" />
            {file ? `${file.name} — ${formatFileSize(file.size)}` : "Choisir un fichier .json, .csv ou .zip"}
          </button>
        </div>
        <div>
          <Label htmlFor="import-format">Format</Label>
          <select id="import-format" className="mt-1 h-[46px] w-full rounded-md border bg-background px-2 text-sm"
            value={format} onChange={(e) => setFormat(e.target.value as ImportFormat | "")}>
            <option value="">Détection automatique</option>
            {(Object.keys(FORMAT_LABELS) as ImportFormat[]).map((f) => (
              <option key={f} value={f}>{FORMAT_LABELS[f]}</option>
            ))}
          </select>
        </div>
      </div>

      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={dryRun} onCheckedChange={(v) => setDryRun(v === true)} />
        Simulation (vérifier le fichier et compter sans rien enregistrer)
      </label>

      <Button onClick={() => void submit(dryRun)} disabled={!file || busy}>
        {busy && <Spinner className="text-primary-foreground" />}
        {dryRun ? "Lancer la simulation" : "Importer"}
      </Button>

      {last && <BatchSummary batch={last} />}
      {last?.status === "dry_run" && (
        <Button variant="outline" disabled={busy} onClick={() => void submit(false)}>
          Confirmer l'import réel
        </Button>
      )}

      <div>
        <h3 className="mb-2 text-sm font-semibold">Journal des imports</h3>
        {history.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucun import pour l'instant.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-1 pr-3">Date</th>
                  <th className="py-1 pr-3">Fichier</th>
                  <th className="py-1 pr-3">Statut</th>
                  <th className="py-1 pr-3 text-right">Créés</th>
                  <th className="py-1 pr-3 text-right">Ignorés</th>
                  <th className="py-1 text-right">Avert.</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {history.map((batch) => (
                  <tr key={batch.id}>
                    <td className="py-1.5 pr-3 whitespace-nowrap">{formatDateTimeFR(batch.created_at)}</td>
                    <td className="max-w-[220px] truncate py-1.5 pr-3">{batch.filename}</td>
                    <td className="py-1.5 pr-3">
                      <span className={cn("rounded px-2 py-0.5 text-xs", STATUS_CLASSES[batch.status])}>
                        {STATUS_LABELS[batch.status]}
                      </span>
                    </td>
                    <td className="py-1.5 pr-3 text-right">
                      {(batch.stats.messages_created ?? 0) + (batch.stats.replies_created ?? 0)}
                    </td>
                    <td className="py-1.5 pr-3 text-right">{batch.stats.messages_skipped ?? 0}</td>
                    <td className="py-1.5 text-right">{batch.errors.length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
