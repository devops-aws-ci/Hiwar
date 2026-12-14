/** Workspace layout: workspace rail, sidebar, routed content (responsive). */
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router-dom";
import { Bell, BellOff, Check, LogOut, Menu, Monitor, Moon, Plus, Sun, UserRound } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { FullPageSpinner } from "@/components/ui/spinner";
import { ProfileDialog } from "@/components/workspace/ProfileDialog";
import { Sidebar } from "@/components/workspace/Sidebar";
import { useAuth } from "@/hooks/useAuth";
import {
  notificationsEnabled,
  notificationsSupported,
  setNotificationsEnabled,
  useDesktopNotifications,
} from "@/hooks/useDesktopNotifications";
import { WorkspaceProvider, useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { getThemePreference, setThemePreference, type ThemePreference } from "@/lib/theme";
import { rememberWorkspace } from "@/lib/storage";
import { cn } from "@/lib/utils";
import type { Workspace } from "@/types";

const THEMES = [
  { value: "light", label: "Clair", icon: Sun },
  { value: "dark", label: "Sombre", icon: Moon },
  { value: "system", label: "Système", icon: Monitor },
] as const satisfies readonly { value: ThemePreference; label: string; icon: typeof Sun }[];

function WorkspaceRail({ current }: { current: number }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { workspace } = useWorkspace();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [profileOpen, setProfileOpen] = useState(false);
  const [theme, setTheme] = useState<ThemePreference>(getThemePreference);
  const [notify, setNotify] = useState(notificationsEnabled);

  const toggleNotifications = async () => {
    const enabled = await setNotificationsEnabled(!notify);
    setNotify(enabled);
    if (!notify && !enabled) toast.error("Notifications refusées par le navigateur.");
    else toast.success(enabled ? "Notifications activées (messages directs et mentions)." : "Notifications désactivées.");
  };

  useEffect(() => {
    api.fetchWorkspaces().then(setWorkspaces).catch(() => setWorkspaces([]));
  }, [workspace?.name]);

  return (
    <div className="flex w-16 shrink-0 flex-col items-center gap-2 bg-[hsl(300_55%_10%)] py-3">
      {workspaces.map((w) => (
        <NavLink
          key={w.id}
          to={`/w/${w.id}`}
          title={w.name}
          className={cn(
            "flex h-10 w-10 items-center justify-center rounded-xl bg-white/10 font-bold text-white transition hover:rounded-lg",
            w.id === current && "ring-2 ring-white",
          )}
        >
          {w.name.slice(0, 1).toUpperCase()}
        </NavLink>
      ))}
      <NavLink to="/espaces/nouveau" title="Créer ou rejoindre un espace"
        className="flex h-10 w-10 items-center justify-center rounded-xl text-white/70 hover:bg-white/10">
        <Plus className="h-5 w-5" />
      </NavLink>
      <div className="flex-1" />
      {user && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button type="button" aria-label="Mon compte" className="rounded-md">
              <Avatar user={user} />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent side="right" align="end">
            <DropdownMenuLabel>
              {user.display_name}
              <p className="text-xs font-normal text-muted-foreground">{user.status_text ?? user.email}</p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={() => setProfileOpen(true)}><UserRound /> Mon profil</DropdownMenuItem>
            {notificationsSupported() && (
              <DropdownMenuItem onSelect={() => void toggleNotifications()}>
                {notify ? <BellOff /> : <Bell />}
                {notify ? "Désactiver les notifications" : "Activer les notifications"}
              </DropdownMenuItem>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="text-xs font-normal text-muted-foreground">Thème</DropdownMenuLabel>
            {THEMES.map(({ value, label, icon: Icon }) => (
              <DropdownMenuItem
                key={value}
                onSelect={() => {
                  setThemePreference(value);
                  setTheme(value);
                }}
              >
                <Icon /> {label}
                {theme === value && <Check className="ml-auto" />}
              </DropdownMenuItem>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem
              className="text-destructive focus:text-destructive"
              onSelect={() => {
                logout();
                navigate("/login");
              }}
            >
              <LogOut /> Déconnexion
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      )}
      <ProfileDialog open={profileOpen} onOpenChange={setProfileOpen} />
    </div>
  );
}

function ShellContent({ workspaceId }: { workspaceId: number }) {
  const { isLoading, error, workspace } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);
  useDesktopNotifications();
  const location = useLocation();

  useEffect(() => setMobileOpen(false), [location.pathname]);
  useEffect(() => {
    if (workspace) rememberWorkspace(workspace.id);
  }, [workspace]);

  return (
    <div className="flex h-full">
      <div className={cn("fixed inset-y-0 left-0 z-40 flex md:static md:flex", mobileOpen ? "flex" : "hidden")}>
        <WorkspaceRail current={workspaceId} />
        <Sidebar />
      </div>
      {mobileOpen && (
        <button type="button" aria-label="Fermer le menu" className="fixed inset-0 z-30 bg-black/40 md:hidden"
          onClick={() => setMobileOpen(false)} />
      )}
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-10 items-center border-b px-2 md:hidden">
          <Button variant="ghost" size="icon" onClick={() => setMobileOpen(true)} aria-label="Ouvrir le menu">
            <Menu />
          </Button>
          <span className="font-semibold">{workspace?.name}</span>
        </div>
        <div className="min-h-0 flex-1">
          {isLoading && !workspace ? (
            <FullPageSpinner />
          ) : error ? (
            <p className="p-6 text-sm text-destructive">{error}</p>
          ) : (
            <Outlet />
          )}
        </div>
      </main>
    </div>
  );
}

export function AppShell() {
  const { workspaceId } = useParams();
  const id = Number(workspaceId);
  return (
    <WorkspaceProvider key={id} workspaceId={id}>
      <ShellContent workspaceId={id} />
    </WorkspaceProvider>
  );
}
