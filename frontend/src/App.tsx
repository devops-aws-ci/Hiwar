import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { AppShell } from "@/components/workspace/AppShell";
import { RealtimeProvider } from "@/hooks/useRealtime";
import { AdminPage } from "@/pages/AdminPage";
import { AuthPage } from "@/pages/AuthPage";
import { ChannelPage } from "@/pages/ChannelPage";
import { ClaimPage } from "@/pages/ClaimPage";
import { HomeRedirect, OnboardingPage, WorkspaceIndex } from "@/pages/HomePages";
import { SavedPage } from "@/pages/SavedPage";
import { SearchPage } from "@/pages/SearchPage";

/** Authenticated area: one realtime connection for the whole session. */
function RealtimeLayout() {
  return (
    <RealtimeProvider>
      <Outlet />
    </RealtimeProvider>
  );
}

/** Route table: /login, /inscription and /reclamer are public, the rest requires a session. */
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/inscription" element={<AuthPage mode="register" />} />
      <Route path="/reclamer" element={<ClaimPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<RealtimeLayout />}>
          <Route path="/" element={<HomeRedirect />} />
          <Route path="/espaces/nouveau" element={<OnboardingPage />} />
          <Route path="/w/:workspaceId" element={<AppShell />}>
            <Route index element={<WorkspaceIndex />} />
            <Route path="c/:channelId" element={<ChannelPage />} />
            <Route path="recherche" element={<SearchPage />} />
            <Route path="enregistres" element={<SavedPage />} />
            <Route path="admin" element={<AdminPage />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
