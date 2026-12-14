/** Channel / conversation view: header, timeline, composer, thread panel. */
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Archive, Hash, Info, Lock, Pin, Users } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Composer } from "@/components/messages/Composer";
import { MessageList } from "@/components/messages/MessageList";
import { PinnedDialog } from "@/components/messages/PinnedDialog";
import { ThreadPanel } from "@/components/messages/ThreadPanel";
import { Button } from "@/components/ui/button";
import { FullPageSpinner } from "@/components/ui/spinner";
import { ChannelDetailsDialog } from "@/components/workspace/ChannelDetailsDialog";
import { useAuth } from "@/hooks/useAuth";
import { useChannelMessages } from "@/hooks/useChannelMessages";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { channelTitle, dmPartners, isConversation } from "@/lib/channels";
import { formatDateFR } from "@/lib/format";
import type { Channel, Message } from "@/types";

function ChannelTimeline({ channel, onChannelChanged }: { channel: Channel; onChannelChanged: (c: Channel) => void }) {
  const { user } = useAuth();
  const { workspace, markRead, upsertChannel } = useWorkspace();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [pinsOpen, setPinsOpen] = useState(false);
  const { messages, hasMoreBefore, isLoading, isLoadingOlder, error, loadOlder, applyMessage } =
    useChannelMessages(channel.id);
  const threadId = Number(searchParams.get("fil")) || null;
  const conversation = isConversation(channel);
  const canWrite = channel.is_member && !channel.is_archived;
  const title = channelTitle(channel, user?.id);
  const lastMessageId = messages[messages.length - 1]?.id;

  // Viewing the channel = reading it (again whenever a new message lands).
  useEffect(() => {
    if (!channel.is_member) return;
    markRead(channel.id);
    api.markChannelRead(channel.id).catch(() => undefined);
  }, [channel.id, channel.is_member, lastMessageId, markRead]);

  const openThread = useCallback(
    (message: Message) => setSearchParams({ fil: String(message.id) }),
    [setSearchParams],
  );

  const join = async () => {
    try {
      const joined = await api.joinChannel(channel.id);
      onChannelChanged(joined);
      upsertChannel(joined);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Impossible de rejoindre le canal.");
    }
  };

  const changeChannel = (next: Channel) => {
    onChannelChanged(next);
    upsertChannel(next);
  };

  return (
    <div className="flex h-full min-w-0">
      <section className={`flex min-w-0 flex-1 flex-col ${threadId ? "hidden md:flex" : "flex"}`}>
        <header className="flex h-14 shrink-0 items-center gap-3 border-b px-5">
          <div className="min-w-0 flex-1">
            <h1 className="flex items-center gap-1.5 truncate font-semibold">
              {conversation ? (
                <Avatar user={dmPartners(channel, user?.id)[0] ?? channel.dm_users[0]!} size="xs" />
              ) : channel.kind === "private" ? (
                <Lock className="h-4 w-4" />
              ) : (
                <Hash className="h-4 w-4" />
              )}
              {title}
              {channel.is_archived && <Archive className="h-4 w-4 text-muted-foreground" aria-label="archivé" />}
            </h1>
            {channel.topic && <p className="truncate text-xs text-muted-foreground">{channel.topic}</p>}
          </div>
          <Button variant="ghost" size="icon" onClick={() => setPinsOpen(true)} title="Messages épinglés"
            aria-label="Messages épinglés">
            <Pin />
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setDetailsOpen(true)} title="Détails du canal">
            <Users /> {channel.member_count}
          </Button>
          <Button variant="ghost" size="icon" onClick={() => setDetailsOpen(true)} aria-label="Détails">
            <Info />
          </Button>
        </header>

        {isLoading ? (
          <div className="flex-1">
            <FullPageSpinner label="Chargement des messages…" />
          </div>
        ) : error ? (
          <p className="flex-1 p-6 text-sm text-destructive">{error}</p>
        ) : (
          <MessageList
            messages={messages}
            hasMoreBefore={hasMoreBefore}
            isLoadingOlder={isLoadingOlder}
            onLoadOlder={loadOlder}
            onOpenThread={openThread}
            onChanged={applyMessage}
            readOnly={!canWrite}
            emptyState={
              <div className="px-5 pt-10">
                <h2 className="text-xl font-bold">
                  {conversation ? `Votre conversation avec ${title}` : `Bienvenue dans #${title}`}
                </h2>
                <p className="mt-1 text-sm text-muted-foreground">
                  {channel.description ?? `Créé le ${formatDateFR(channel.created_at)}. C'est le tout début.`}
                </p>
              </div>
            }
          />
        )}

        <div className="px-5 pb-4">
          {!channel.is_member && !channel.is_archived ? (
            <div className="flex items-center justify-between rounded-lg border bg-muted px-4 py-3 text-sm">
              <span>Vous consultez #{channel.name}.</span>
              <Button size="sm" onClick={() => void join()}>Rejoindre le canal</Button>
            </div>
          ) : (
            <Composer
              key={channel.id}
              autoFocus
              typingChannelId={channel.id}
              placeholder={conversation ? `Écrire à ${title}` : `Écrire dans #${title}`}
              disabled={!canWrite}
              disabledReason="Ce canal est archivé : il est en lecture seule."
              onSend={async (content, attachmentIds) => {
                applyMessage(await api.postMessage(channel.id, content, attachmentIds));
              }}
            />
          )}
        </div>
      </section>

      {threadId && (
        <ThreadPanel
          parentId={threadId}
          channelLabel={conversation ? title : `#${title}`}
          canWrite={canWrite}
          onClose={() => setSearchParams({})}
          onParentChanged={applyMessage}
        />
      )}

      <PinnedDialog
        channelId={channel.id}
        open={pinsOpen}
        canWrite={canWrite}
        onOpenChange={setPinsOpen}
        onChanged={applyMessage}
      />
      <ChannelDetailsDialog
        channel={channel}
        open={detailsOpen}
        onOpenChange={setDetailsOpen}
        onChannelChanged={changeChannel}
        onLeft={() => navigate(`/w/${workspace?.id ?? ""}`)}
      />
    </div>
  );
}

/** Loads the channel from the route and renders its timeline. */
export function ChannelPage() {
  const { channelId } = useParams();
  const id = Number(channelId);
  const { setActiveChannelId, channels } = useWorkspace();
  const [channel, setChannel] = useState<Channel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sidebarVersion = channels.find((c) => c.id === id);

  useEffect(() => {
    setActiveChannelId(id);
    return () => setActiveChannelId(null);
  }, [id, setActiveChannelId]);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    api
      .fetchChannel(id)
      .then((c) => !cancelled && setChannel(c))
      .catch((err: unknown) => !cancelled && setError(err instanceof Error ? err.message : "Canal introuvable."));
    return () => {
      cancelled = true;
    };
    // Re-fetch when the sidebar copy changes (rename, archive, membership…).
  }, [id, sidebarVersion?.is_archived, sidebarVersion?.topic, sidebarVersion?.member_count, sidebarVersion?.name]);

  if (error) return <p className="p-6 text-sm text-destructive">{error}</p>;
  if (!channel || channel.id !== id) return <FullPageSpinner />;
  return <ChannelTimeline key={channel.id} channel={channel} onChannelChanged={setChannel} />;
}
