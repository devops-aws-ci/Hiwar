import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";

interface AuthPageProps {
  mode: "login" | "register";
}

/** Login and registration screens (same card, two modes). */
export function AuthPage({ mode }: AuthPageProps) {
  const { login, register, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  // Internal path to return to after signing in (e.g. a claim link).
  const suiteParam = params.get("suite");
  const suite = suiteParam?.startsWith("/") && !suiteParam.startsWith("//") ? suiteParam : "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const isLogin = mode === "login";

  if (isAuthenticated) return <Navigate to={suite} replace />;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const normalized = email.trim().toLowerCase();
      if (isLogin) {
        await login(normalized, password);
      } else {
        await register({ email: normalized, password, display_name: displayName.trim() });
      }
      navigate(suite, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opération impossible.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-full items-center justify-center bg-muted p-4">
      <div className="w-full max-w-sm rounded-xl border bg-background p-8 shadow-sm">
        <div className="mb-6 flex flex-col items-center gap-2">
          <Logo />
          <h1 className="text-xl font-semibold tracking-tight">Hiwar</h1>
          <p className="text-sm text-muted-foreground">
            {isLogin ? "Connectez-vous à votre espace" : "Créez votre compte"}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {!isLogin && (
            <div>
              <Label htmlFor="auth-name">Nom affiché</Label>
              <Input
                id="auth-name"
                required
                maxLength={80}
                className="mt-1"
                value={displayName}
                onChange={(event) => setDisplayName(event.target.value)}
              />
            </div>
          )}
          <div>
            <Label htmlFor="auth-email">Email</Label>
            <Input
              id="auth-email"
              type="email"
              required
              autoComplete="username"
              className="mt-1"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="auth-password">Mot de passe</Label>
            <Input
              id="auth-password"
              type="password"
              required
              minLength={isLogin ? undefined : 8}
              autoComplete={isLogin ? "current-password" : "new-password"}
              className="mt-1"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </div>

          {error && (
            <p className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
          )}

          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting && <Spinner className="text-primary-foreground" />}
            {isLogin ? "Se connecter" : "Créer mon compte"}
          </Button>
        </form>

        <p className="mt-6 text-center text-sm text-muted-foreground">
          {isLogin ? (
            <>
              Pas encore de compte ?{" "}
              <Link to="/inscription" className="font-medium text-primary hover:underline">
                Inscription
              </Link>
            </>
          ) : (
            <>
              Déjà inscrit ?{" "}
              <Link to="/login" className="font-medium text-primary hover:underline">
                Connexion
              </Link>
            </>
          )}
        </p>
      </div>
    </div>
  );
}
