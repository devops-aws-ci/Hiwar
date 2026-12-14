import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { FullPageSpinner } from "@/components/ui/spinner";

/** Redirects unauthenticated visitors to the login page. */
export function ProtectedRoute() {
  const { isAuthenticated, isLoading, user } = useAuth();

  if (isAuthenticated && (isLoading || !user)) {
    return <FullPageSpinner label="Connexion en cours…" />;
  }
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <Outlet />;
}
