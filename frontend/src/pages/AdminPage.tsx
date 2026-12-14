/** Workspace administration: settings, invite code, members & roles, history import. */
import { useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { Copy, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { ImportedAuthorsPanel } from "@/components/admin/ImportedAuthorsPanel";
import { ImportPanel } from "@/components/admin/ImportPanel";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatDateFR } from "@/lib/format";
import type { WorkspaceRole } from "@/types";

const ROLE_LABELS: Record<WorkspaceRole, string> = {
  owner: "Propriétaire",
  admin: "Administrateur",
  member: "Membre",
};

async function guard(action: () => Promise<unknown>, success?: string): Promise<void> {
  try {
    await action();
    if (success) toast.success(success);
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "Action impossible.");
  }
}

export function AdminPage() {
  const { user } = useAuth();
  const { workspace, members, isAdmin, reloadWorkspace, reloadMembers } = useWorkspace();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<WorkspaceRole>("member");

  useEffect(() => {
    setName(workspace?.name ?? "");
    setDescription(workspace?.description ?? "");
  }, [workspace]);

  if (!workspace) return null;
  if (!isAdmin) return <Navigate to={`/w/${workspace.id}`} replace />;
  const isOwner = workspace.role === "owner";

  const saveSettings = (event: FormEvent) => {
    event.preventDefault();
    void guard(async () => {
      await api.updateWorkspace(workspace.id, { name: name.trim(), description: description.trim() || null });
      await reloadWorkspace();
    }, "Espace mis à jour.");
  };

  const addMember = (event: FormEvent) => {
    event.preventDefault();
    void guard(async () => {
      await api.addMember(workspace.id, email.trim(), role);
      setEmail("");
      await reloadMembers();
    }, "Membre ajouté.");
  };

  const inviteCode = workspace.invite_code ?? "";

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-6 p-6">
        <h1 className="text-xl font-semibold">Administration — {workspace.name}</h1>

        <section className="grid gap-6 md:grid-cols-2">
          <form onSubmit={saveSettings} className="space-y-3 rounded-lg border bg-background p-5">
            <h2 className="font-semibold">Paramètres</h2>
            <div>
              <Label htmlFor="ws-name-edit">Nom</Label>
              <Input id="ws-name-edit" className="mt-1" required maxLength={80} value={name}
                onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="ws-desc-edit">Description</Label>
              <Input id="ws-desc-edit" className="mt-1" maxLength={500} value={description}
                onChange={(e) => setDescription(e.target.value)} />
            </div>
            <Button type="submit" size="sm">Enregistrer</Button>
          </form>

          <div className="space-y-3 rounded-lg border bg-background p-5">
            <h2 className="font-semibold">Inviter</h2>
            <p className="text-sm text-muted-foreground">
              Partagez ce code : la personne le saisit après inscription (« Rejoindre avec un code »).
            </p>
            <div className="flex gap-2">
              <Input readOnly value={inviteCode} className="font-mono" aria-label="Code d'invitation" />
              <Button variant="outline" size="icon" title="Copier"
                onClick={() => void guard(() => navigator.clipboard.writeText(inviteCode), "Code copié.")}>
                <Copy />
              </Button>
              <Button variant="outline" size="icon" title="Régénérer (révoque l'ancien code)"
                onClick={() => void guard(async () => {
                  await api.regenerateInviteCode(workspace.id);
                  await reloadWorkspace();
                }, "Nouveau code généré.")}>
                <RefreshCw />
              </Button>
            </div>
            <form onSubmit={addMember} className="space-y-2 border-t pt-3">
              <Label htmlFor="add-member-email">Ajouter un compte existant</Label>
              <div className="flex gap-2">
                <Input id="add-member-email" type="email" required placeholder="email@exemple.fr" value={email}
                  onChange={(e) => setEmail(e.target.value)} />
                <select className="h-9 rounded-md border bg-background px-2 text-sm" value={role}
                  aria-label="Rôle" onChange={(e) => setRole(e.target.value as WorkspaceRole)}>
                  <option value="member">Membre</option>
                  <option value="admin">Admin</option>
                  {isOwner && <option value="owner">Propriétaire</option>}
                </select>
                <Button type="submit" size="sm" className="h-9">Ajouter</Button>
              </div>
            </form>
          </div>
        </section>

        <section className="rounded-lg border bg-background p-5">
          <h2 className="mb-3 font-semibold">Membres ({members.length})</h2>
          <ul className="divide-y">
            {members.map((member) => {
              const self = member.user.id === user?.id;
              const canEditOwner = isOwner || member.role !== "owner";
              return (
                <li key={member.user.id} className="flex flex-wrap items-center gap-3 py-2">
                  <Avatar user={member.user} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {member.user.display_name} {self && <span className="text-muted-foreground">(vous)</span>}
                      {member.user.is_imported && (
                        <span className="ml-2 rounded bg-violet-100 px-1.5 text-[10px] text-violet-800 dark:bg-violet-900/60 dark:text-violet-200">
                          compte importé — en attente d'inscription
                        </span>
                      )}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {member.user.email} — depuis le {formatDateFR(member.joined_at)}
                    </p>
                  </div>
                  <select className="h-8 rounded-md border bg-background px-2 text-sm" value={member.role}
                    disabled={!canEditOwner} aria-label={`Rôle de ${member.user.display_name}`}
                    onChange={(e) => void guard(async () => {
                      await api.updateMemberRole(workspace.id, member.user.id, e.target.value as WorkspaceRole);
                      await reloadMembers();
                    }, "Rôle modifié.")}>
                    {(Object.keys(ROLE_LABELS) as WorkspaceRole[])
                      .filter((r) => r !== "owner" || isOwner || member.role === "owner")
                      .map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                  </select>
                  {!self && canEditOwner && (
                    <Button variant="ghost" size="sm" className="text-destructive"
                      onClick={() => {
                        if (!window.confirm(`Retirer ${member.user.display_name} de l'espace ?`)) return;
                        void guard(async () => {
                          await api.removeMember(workspace.id, member.user.id);
                          await reloadMembers();
                        }, "Membre retiré.");
                      }}>
                      Retirer
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>

        <ImportPanel />
        <ImportedAuthorsPanel />
      </div>
    </div>
  );
}
