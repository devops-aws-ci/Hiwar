/** Entry routes: "/" (go to last workspace), onboarding, workspace index. */
import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { FullPageSpinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { lastWorkspaceId } from "@/lib/storage";
import type { Workspace } from "@/types";

/** "/" → last visited workspace, first workspace, or onboarding. */
export function HomeRedirect() {
  const [workspaces, setWorkspaces] = useState<Workspace[] | null>(null);
  useEffect(() => {
    api.fetchWorkspaces().then(setWorkspaces).catch(() => setWorkspaces([]));
  }, []);
  if (workspaces === null) return <FullPageSpinner />;
  if (workspaces.length === 0) return <Navigate to="/espaces/nouveau" replace />;
  const last = lastWorkspaceId();
  const target = workspaces.find((w) => w.id === last) ?? workspaces[0];
  return <Navigate to={`/w/${target?.id ?? ""}`} replace />;
}

/** Create a workspace or join one with an invite code. */
export function OnboardingPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (action: () => Promise<Workspace>) => {
    setBusy(true);
    try {
      const workspace = await action();
      navigate(`/w/${workspace.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    } finally {
      setBusy(false);
    }
  };

  const create = (event: FormEvent) => {
    event.preventDefault();
    void run(() => api.createWorkspace(name.trim()));
  };
  const join = (event: FormEvent) => {
    event.preventDefault();
    void run(() => api.joinWorkspace(code.trim()));
  };

  return (
    <div className="flex min-h-full items-center justify-center bg-muted p-4">
      <div className="w-full max-w-lg space-y-6 rounded-xl border bg-background p-8 shadow-sm">
        <div className="flex flex-col items-center gap-2 text-center">
          <Logo />
          <h1 className="text-xl font-semibold">Bonjour {user?.display_name} 👋</h1>
          <p className="text-sm text-muted-foreground">Créez un espace pour votre équipe ou rejoignez-en un.</p>
        </div>
        <form onSubmit={create} className="space-y-2">
          <Label htmlFor="ws-name">Créer un espace de travail</Label>
          <div className="flex gap-2">
            <Input id="ws-name" required maxLength={80} placeholder="Nom de l'équipe" value={name}
              onChange={(e) => setName(e.target.value)} />
            <Button type="submit" disabled={busy || !name.trim()}>Créer</Button>
          </div>
        </form>
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          <div className="flex-1 border-t" /> ou <div className="flex-1 border-t" />
        </div>
        <form onSubmit={join} className="space-y-2">
          <Label htmlFor="ws-code">Rejoindre avec un code d'invitation</Label>
          <div className="flex gap-2">
            <Input id="ws-code" required placeholder="Code fourni par un administrateur" value={code}
              onChange={(e) => setCode(e.target.value)} />
            <Button type="submit" variant="outline" disabled={busy || !code.trim()}>Rejoindre</Button>
          </div>
        </form>
        <div className="flex justify-between text-sm">
          <Button variant="link" className="px-0" onClick={() => navigate("/")}>Retour</Button>
          <Button variant="link" className="px-0 text-muted-foreground" onClick={logout}>Déconnexion</Button>
        </div>
      </div>
    </div>
  );
}

/** "/w/:id" → its #general (or first) channel. */
export function WorkspaceIndex() {
  const { workspace, channels, isLoading } = useWorkspace();
  if (isLoading || !workspace) return <FullPageSpinner />;
  const target = channels.find((c) => c.is_default) ?? channels[0];
  if (!target) {
    return <p className="p-6 text-sm text-muted-foreground">Aucun canal : créez-en un depuis la barre latérale.</p>;
  }
  return <Navigate to={`/w/${workspace.id}/c/${target.id}`} replace />;
}
