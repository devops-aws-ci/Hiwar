/** Public page behind a claim link: take over an imported author's history. */
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { History } from "lucide-react";
import { toast } from "sonner";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import * as api from "@/lib/api";
import type { ClaimPreview } from "@/types";

export function ClaimPage() {
  const [params] = useSearchParams();
  const token = params.get("jeton") ?? "";
  const { isAuthenticated, user, register } = useAuth();
  const navigate = useNavigate();
  const [preview, setPreview] = useState<ClaimPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) {
      setError("Lien incomplet : le jeton est manquant.");
      return;
    }
    api
      .previewClaim(token)
      .then((data) => {
        setPreview(data);
        setDisplayName(data.full_name ?? data.display_name);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Lien invalide."));
  }, [token]);

  const run = async (action: () => Promise<void>, success: string) => {
    setBusy(true);
    try {
      await action();
      toast.success(success);
      navigate("/", { replace: true });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Réclamation impossible.");
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(
      () => register({
        email: email.trim().toLowerCase(), password, display_name: displayName.trim(), claim_token: token,
      }),
      "Compte créé : votre historique est rattaché.",
    );
  };

  const suite = `/reclamer?jeton=${encodeURIComponent(token)}`;

  return (
    <div className="flex min-h-full items-center justify-center bg-muted p-4">
      <div className="w-full max-w-md rounded-xl border bg-background p-8 shadow-sm">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <Logo />
          <h1 className="text-xl font-semibold tracking-tight">Récupérer votre historique</h1>
        </div>
        {error ? (
          <p className="text-center text-sm text-destructive">{error}</p>
        ) : !preview ? (
          <div className="flex justify-center"><Spinner /></div>
        ) : (
          <div className="space-y-5">
            <div className="flex items-start gap-3 rounded-lg bg-muted p-3 text-sm">
              <History className="mt-0.5 h-4 w-4 shrink-0 text-violet-600" />
              <p>
                <strong>{preview.display_name}</strong>
                {preview.full_name && preview.full_name !== preview.display_name && ` (${preview.full_name})`} —{" "}
                {preview.message_count} message{preview.message_count > 1 ? "s" : ""} importé
                {preview.message_count > 1 ? "s" : ""}
                {preview.workspaces.length > 0 && ` dans ${preview.workspaces.join(", ")}`}.
              </p>
            </div>
            {isAuthenticated ? (
              <div className="space-y-3">
                <p className="text-sm">
                  Rattacher cet historique à votre compte <strong>{user?.display_name}</strong> ({user?.email}) ?
                  Les messages, réactions et conversations vous seront attribués.
                </p>
                <Button className="w-full" disabled={busy}
                  onClick={() => void run(() => api.claimIntoMyAccount(token), "Historique rattaché à votre compte.")}>
                  {busy && <Spinner className="h-4 w-4" />} Rattacher à mon compte
                </Button>
              </div>
            ) : (
              <form onSubmit={submit} className="space-y-4">
                <div>
                  <Label htmlFor="claim-name">Nom affiché</Label>
                  <Input id="claim-name" className="mt-1" required value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)} />
                </div>
                <div>
                  <Label htmlFor="claim-email">Email</Label>
                  <Input id="claim-email" type="email" className="mt-1" required value={email}
                    onChange={(e) => setEmail(e.target.value)} />
                </div>
                <div>
                  <Label htmlFor="claim-password">Mot de passe (8 caractères min.)</Label>
                  <Input id="claim-password" type="password" className="mt-1" required minLength={8} value={password}
                    onChange={(e) => setPassword(e.target.value)} />
                </div>
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy && <Spinner className="h-4 w-4" />} Créer mon compte
                </Button>
                <p className="text-center text-sm text-muted-foreground">
                  Déjà un compte ?{" "}
                  <Link to={`/login?suite=${encodeURIComponent(suite)}`} className="font-medium text-primary hover:underline">
                    Se connecter
                  </Link>
                </p>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
