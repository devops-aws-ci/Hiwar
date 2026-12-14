import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { useAuth } from "@/hooks/useAuth";
import { AuthPage } from "@/pages/AuthPage";

/** Temporary home until the workspace shell lands (backlog E2). */
function Home() {
  const { user } = useAuth();
  return <p className="p-8">Bienvenue {user?.display_name} 👋</p>;
}

/** Route table: /login and /inscription are public, the rest requires a session. */
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/inscription" element={<AuthPage mode="register" />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<Home />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
