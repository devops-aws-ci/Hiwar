/** Workspace sidebar: channels and direct messages with unread badges. */
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { Bookmark, ChevronDown, Compass, Hash, Lock, Plus, Search, Settings } from "lucide-react";
import { Avatar } from "@/components/Avatar";
import {
  BrowseChannelsDialog,
  CreateChannelDialog,
  NewDirectMessageDialog,
} from "@/components/workspace/ChannelDialogs";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuth } from "@/hooks/useAuth";
import { useRealtimeStatus } from "@/hooks/useRealtime";
import { useWorkspace } from "@/hooks/useWorkspace";
import { channelTitle, dmPartners, isConversation, sortChannels } from "@/lib/channels";
import { cn } from "@/lib/utils";
import type { Channel } from "@/types";

interface SidebarLinkProps {
  to: string;
  children: ReactNode;
  unread?: number;
  mentions?: number;
  /** Direct messages: every unread message is addressed to the user. */
  urgent?: boolean;
}

function SidebarLink({ to, children, unread, mentions, urgent }: SidebarLinkProps) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          "flex items-center gap-2 rounded-md px-2 py-1 text-[15px] transition-colors",
          isActive
            ? "bg-sidebar-active text-white"
            : unread
              ? "font-bold text-white hover:bg-sidebar-hover"
              : "text-sidebar-foreground hover:bg-sidebar-hover",
        )
      }
    >
      {children}
      {mentions ? (
        <span className="ml-auto rounded-full bg-rose-600 px-1.5 text-xs font-bold text-white"
          title={`${mentions} mention(s) non lue(s)`}>@{mentions}</span>
      ) : unread ? (
        <span className={cn("ml-auto rounded-full px-1.5 text-xs font-bold text-white",
          urgent ? "bg-rose-600" : "bg-white/20")}>{unread}</span>
      ) : null}
    </NavLink>
  );
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(true);
  return (
    <div className="mt-4">
      <div className="flex items-center justify-between px-2 text-sm text-sidebar-muted">
        <button type="button" className="flex items-center gap-1 hover:text-white" onClick={() => setOpen(!open)}>
          <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", !open && "-rotate-90")} />
          {title}
        </button>
        {action}
      </div>
      {open && <div className="mt-1 space-y-0.5">{children}</div>}
    </div>
  );
}

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user } = useAuth();
  const { workspace, channels, isAdmin, isOnline } = useWorkspace();
  const { state } = useRealtimeStatus();
  const [createOpen, setCreateOpen] = useState(false);
  const [browseOpen, setBrowseOpen] = useState(false);
  const [dmOpen, setDmOpen] = useState(false);

  if (!workspace) return null;
  const base = `/w/${workspace.id}`;
  const rooms = sortChannels(channels.filter((c) => !isConversation(c) && !c.is_archived), user?.id);
  const archived = channels.filter((c) => !isConversation(c) && c.is_archived);
  const conversations = sortChannels(channels.filter(isConversation), user?.id);

  const roomIcon = (c: Channel) =>
    c.kind === "private" ? <Lock className="h-4 w-4 shrink-0 opacity-70" /> : <Hash className="h-4 w-4 shrink-0 opacity-70" />;

  return (
    <nav className="flex h-full w-64 shrink-0 flex-col bg-sidebar text-sidebar-foreground" onClick={onNavigate}>
      <div className="flex h-14 items-center justify-between border-b border-white/10 px-4">
        <div className="min-w-0">
          <h2 className="truncate font-bold text-white">{workspace.name}</h2>
          <p className="flex items-center gap-1 text-xs text-sidebar-muted">
            <span className={cn("h-2 w-2 rounded-full", state === "open" ? "bg-emerald-400" : "bg-amber-400")} />
            {state === "open" ? "Connecté" : "Reconnexion…"}
          </p>
        </div>
        {isAdmin && (
          <NavLink to={`${base}/admin`} title="Administration de l'espace" className="rounded p-1 hover:bg-sidebar-hover">
            <Settings className="h-4 w-4" />
          </NavLink>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-2 pb-4 pt-2">
        <SidebarLink to={`${base}/recherche`}>
          <Search className="h-4 w-4" /> Rechercher
        </SidebarLink>
        <SidebarLink to={`${base}/enregistres`}>
          <Bookmark className="h-4 w-4" /> Éléments enregistrés
        </SidebarLink>

        <Section
          title="Canaux"
          action={
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button type="button" className="rounded p-0.5 hover:bg-sidebar-hover" aria-label="Ajouter un canal">
                  <Plus className="h-4 w-4" />
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setCreateOpen(true)}><Plus /> Créer un canal</DropdownMenuItem>
                <DropdownMenuItem onSelect={() => setBrowseOpen(true)}><Compass /> Parcourir les canaux</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          }
        >
          {rooms.map((c) => (
            <SidebarLink key={c.id} to={`${base}/c/${c.id}`} unread={c.unread_count} mentions={c.mention_count}>
              {roomIcon(c)}
              <span className="truncate">{c.name}</span>
            </SidebarLink>
          ))}
          <button
            type="button"
            onClick={() => setBrowseOpen(true)}
            className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-sm text-sidebar-muted hover:bg-sidebar-hover"
          >
            <Compass className="h-4 w-4" /> Parcourir
          </button>
        </Section>

        <Section
          title="Messages directs"
          action={
            <button type="button" className="rounded p-0.5 hover:bg-sidebar-hover" aria-label="Nouveau message direct"
              onClick={() => setDmOpen(true)}>
              <Plus className="h-4 w-4" />
            </button>
          }
        >
          {conversations.map((c) => {
            const partners = dmPartners(c, user?.id);
            return (
              <SidebarLink key={c.id} to={`${base}/c/${c.id}`} unread={c.unread_count} mentions={c.mention_count} urgent>
                {partners[0] && <Avatar user={partners[0]} size="xs" online={isOnline(partners[0].id)} />}
                <span className="truncate">{channelTitle(c, user?.id)}</span>
              </SidebarLink>
            );
          })}
          {conversations.length === 0 && <p className="px-2 text-xs text-sidebar-muted">Aucune conversation.</p>}
        </Section>

        {archived.length > 0 && (
          <Section title="Archivés">
            {archived.map((c) => (
              <SidebarLink key={c.id} to={`${base}/c/${c.id}`}>
                {roomIcon(c)}
                <span className="truncate opacity-70">{c.name}</span>
              </SidebarLink>
            ))}
          </Section>
        )}
      </div>

      <CreateChannelDialog open={createOpen} onOpenChange={setCreateOpen} />
      <BrowseChannelsDialog open={browseOpen} onOpenChange={setBrowseOpen} />
      <NewDirectMessageDialog open={dmOpen} onOpenChange={setDmOpen} />
    </nav>
  );
}
