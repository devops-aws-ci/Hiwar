/** Current workspace context: workspace, sidebar channels, members, live unread counts. */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import * as api from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useRealtimeEvent, useRealtimeStatus } from "@/hooks/useRealtime";
import type { Channel, Member, User, Workspace } from "@/types";

interface WorkspaceContextValue {
  workspace: Workspace | null;
  channels: Channel[];
  members: Member[];
  usersById: Map<number, User>;
  isLoading: boolean;
  error: string | null;
  isAdmin: boolean;
  activeChannelId: number | null;
  setActiveChannelId: (id: number | null) => void;
  reloadWorkspace: () => Promise<void>;
  reloadChannels: () => Promise<void>;
  reloadMembers: () => Promise<void>;
  upsertChannel: (channel: Channel) => void;
  markRead: (channelId: number) => void;
  /** Live presence: at least one open WebSocket. */
  isOnline: (userId: number) => boolean;
  /** Ids of the messages the user saved ("Éléments enregistrés"). */
  savedIds: ReadonlySet<number>;
  toggleSaved: (messageId: number) => Promise<void>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({
  workspaceId,
  children,
}: {
  workspaceId: number;
  children: ReactNode;
}) {
  const { user } = useAuth();
  const { generation } = useRealtimeStatus();
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeChannelId, setActiveChannelId] = useState<number | null>(null);
  const [savedIds, setSavedIds] = useState<ReadonlySet<number>>(new Set());
  const [onlineIds, setOnlineIds] = useState<ReadonlySet<number>>(new Set());
  const activeRef = useRef<number | null>(null);
  activeRef.current = activeChannelId;

  const reloadWorkspace = useCallback(async () => {
    setWorkspace(await api.fetchWorkspaces().then((all) => all.find((w) => w.id === workspaceId) ?? null));
  }, [workspaceId]);

  const reloadChannels = useCallback(async () => {
    setChannels(await api.fetchMyChannels(workspaceId));
  }, [workspaceId]);

  const reloadMembers = useCallback(async () => {
    setMembers(await api.fetchMembers(workspaceId));
  }, [workspaceId]);

  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    setError(null);
    Promise.all([api.fetchWorkspaces(), api.fetchMyChannels(workspaceId), api.fetchMembers(workspaceId)])
      .then(([all, chans, mems]) => {
        if (cancelled) return;
        const current = all.find((w) => w.id === workspaceId) ?? null;
        setWorkspace(current);
        if (!current) setError("Espace de travail introuvable.");
        setChannels(chans);
        setMembers(mems);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Chargement impossible.");
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // `generation` changes after a WebSocket reconnection: full resync.
  }, [workspaceId, generation]);

  useEffect(() => {
    let cancelled = false;
    api
      .fetchSaved(workspaceId)
      .then((items) => {
        if (!cancelled) setSavedIds(new Set(items.map((item) => item.message.id)));
      })
      .catch(() => {
        // saved markers are secondary: ignore failures
      });
    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  const toggleSaved = useCallback(
    async (messageId: number) => {
      const saved = !savedIds.has(messageId);
      await api.setSaved(messageId, saved);
      setSavedIds((current) => {
        const next = new Set(current);
        if (saved) next.add(messageId);
        else next.delete(messageId);
        return next;
      });
    },
    [savedIds],
  );

  useEffect(() => {
    let cancelled = false;
    api
      .fetchPresence(workspaceId)
      .then((presence) => {
        if (!cancelled) setOnlineIds(new Set(presence.online_user_ids));
      })
      .catch(() => {
        // presence is cosmetic: ignore failures
      });
    return () => {
      cancelled = true;
    };
  }, [workspaceId, generation]);

  const upsertChannel = useCallback((channel: Channel) => {
    setChannels((current) => {
      const index = current.findIndex((c) => c.id === channel.id);
      if (!channel.is_member) return current.filter((c) => c.id !== channel.id);
      if (index === -1) return [...current, channel];
      const next = [...current];
      next[index] = channel;
      return next;
    });
  }, []);

  const markRead = useCallback((channelId: number) => {
    setChannels((current) =>
      current.map((c) => (c.id === channelId ? { ...c, unread_count: 0, mention_count: 0 } : c)),
    );
  }, []);

  useRealtimeEvent((event) => {
    if (event.type === "presence.updated") {
      setOnlineIds((current) => {
        const next = new Set(current);
        if (event.online) next.add(event.user_id);
        else next.delete(event.user_id);
        return next;
      });
      return;
    }
    if (event.workspace_id !== workspaceId) return;
    switch (event.type) {
      case "message.created": {
        const message = event.message;
        const isOwn = message.user.id === user?.id;
        const isActive = activeRef.current === event.channel_id;
        if (isOwn || isActive || message.source !== "native") break;
        const countsAsUnread = message.parent_id === null;
        const mentionsMe = user !== null && message.content.includes(`<@${user.id}>`);
        if (countsAsUnread || mentionsMe) {
          setChannels((current) =>
            current.map((c) =>
              c.id === event.channel_id
                ? {
                    ...c,
                    unread_count: c.unread_count + (countsAsUnread ? 1 : 0),
                    mention_count: c.mention_count + (mentionsMe ? 1 : 0),
                  }
                : c,
            ),
          );
        }
        break;
      }
      case "channel.read":
        markRead(event.channel_id);
        break;
      case "channel.updated":
        void reloadChannels();
        break;
      case "workspace.updated":
        void reloadChannels();
        void reloadMembers();
        void reloadWorkspace();
        break;
      default:
        break;
    }
  });

  const isOnline = useCallback(
    (userId: number) => onlineIds.has(userId) || userId === user?.id,
    [onlineIds, user],
  );

  const usersById = useMemo(() => new Map(members.map((m) => [m.user.id, m.user])), [members]);

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      workspace,
      channels,
      members,
      usersById,
      isLoading,
      error,
      isAdmin: workspace?.role === "owner" || workspace?.role === "admin",
      activeChannelId,
      setActiveChannelId,
      reloadWorkspace,
      reloadChannels,
      reloadMembers,
      upsertChannel,
      markRead,
      isOnline,
      savedIds,
      toggleSaved,
    }),
    [
      workspace, channels, members, usersById, isLoading, error, activeChannelId,
      reloadWorkspace, reloadChannels, reloadMembers, upsertChannel, markRead, isOnline,
      savedIds, toggleSaved,
    ],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (!context) throw new Error("useWorkspace doit être utilisé sous <WorkspaceProvider>.");
  return context;
}
