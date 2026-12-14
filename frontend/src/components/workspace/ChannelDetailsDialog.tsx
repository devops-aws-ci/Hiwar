/** Channel settings: topic/description, members (add), leave, archive. */
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { isConversation } from "@/lib/channels";
import type { Channel, User } from "@/types";

interface ChannelDetailsDialogProps {
  channel: Channel;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onChannelChanged: (channel: Channel) => void;
  onLeft: () => void;
}

export function ChannelDetailsDialog({
  channel,
  open,
  onOpenChange,
  onChannelChanged,
  onLeft,
}: ChannelDetailsDialogProps) {
  const { user } = useAuth();
  const { members, isAdmin } = useWorkspace();
  const [topic, setTopic] = useState(channel.topic ?? "");
  const [description, setDescription] = useState(channel.description ?? "");
  const [channelMembers, setChannelMembers] = useState<User[]>([]);
  const [toAdd, setToAdd] = useState<string>("");
  const conversation = isConversation(channel);
  const canWrite = channel.is_member && !channel.is_archived;

  async function exportHistory(): Promise<void> {
    try {
      await api.downloadChannelExport(channel.id, channel.name ?? `conversation-${channel.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Export impossible.");
    }
  }

  useEffect(() => {
    if (!open) return;
    setTopic(channel.topic ?? "");
    setDescription(channel.description ?? "");
    api.fetchChannelMembers(channel.id).then(setChannelMembers).catch(() => setChannelMembers([]));
  }, [open, channel]);

  const guard = async (action: () => Promise<void>) => {
    try {
      await action();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  const save = () =>
    guard(async () => {
      onChannelChanged(await api.updateChannel(channel.id, { topic: topic || null, description: description || null }));
      toast.success("Canal mis à jour.");
    });

  const addMember = () =>
    guard(async () => {
      if (!toAdd) return;
      onChannelChanged(await api.addChannelMembers(channel.id, [Number(toAdd)]));
      setChannelMembers(await api.fetchChannelMembers(channel.id));
      setToAdd("");
    });

  const leave = () =>
    guard(async () => {
      await api.leaveChannel(channel.id);
      onOpenChange(false);
      onLeft();
    });

  const toggleArchive = () =>
    guard(async () => {
      onChannelChanged(await api.archiveChannel(channel.id, !channel.is_archived));
    });

  const candidates = members.filter(
    (m) => !m.user.is_imported && !channelMembers.some((cm) => cm.id === m.user.id),
  );

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{conversation ? "Conversation" : `#${channel.name}`}</DialogTitle>
          <DialogDescription>
            {channel.kind === "private" ? "Canal privé" : conversation ? "Message direct" : "Canal public"}
            {channel.is_archived && " — archivé"}
          </DialogDescription>
        </DialogHeader>

        {!conversation && (
          <div className="space-y-3">
            <div>
              <Label htmlFor="channel-topic">Sujet</Label>
              <Input id="channel-topic" className="mt-1" value={topic} maxLength={250}
                disabled={!canWrite} onChange={(e) => setTopic(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="channel-description">Description</Label>
              <Textarea id="channel-description" className="mt-1" value={description} maxLength={1000}
                disabled={!canWrite} onChange={(e) => setDescription(e.target.value)} />
            </div>
            {canWrite && <Button size="sm" onClick={() => void save()}>Enregistrer</Button>}
          </div>
        )}

        <div>
          <h3 className="mb-2 text-sm font-semibold">Membres ({channelMembers.length})</h3>
          <ul className="max-h-48 space-y-1 overflow-y-auto">
            {channelMembers.map((member) => (
              <li key={member.id} className="flex items-center gap-2 text-sm">
                <Avatar user={member} size="sm" />
                <span>{member.display_name}</span>
                {member.id === user?.id && <span className="text-muted-foreground">(vous)</span>}
                {member.is_imported && <span className="text-xs text-muted-foreground">compte importé</span>}
              </li>
            ))}
          </ul>
          {!conversation && canWrite && candidates.length > 0 && (
            <div className="mt-3 flex gap-2">
              <select
                className="h-9 flex-1 rounded-md border bg-background px-2 text-sm"
                value={toAdd}
                onChange={(e) => setToAdd(e.target.value)}
                aria-label="Membre à ajouter"
              >
                <option value="">Ajouter un membre…</option>
                {candidates.map((m) => (
                  <option key={m.user.id} value={m.user.id}>{m.user.display_name}</option>
                ))}
              </select>
              <Button size="sm" variant="outline" disabled={!toAdd} onClick={() => void addMember()}>
                Ajouter
              </Button>
            </div>
          )}
        </div>

        {!conversation && (
          <DialogFooter>
            <Button variant="ghost" onClick={() => void exportHistory()}>Exporter (JSON)</Button>
            {(isAdmin || channel.is_member) && !channel.is_default && (
              <Button variant="outline" onClick={() => void toggleArchive()}>
                {channel.is_archived ? "Désarchiver" : "Archiver"}
              </Button>
            )}
            {channel.is_member && !channel.is_default && (
              <Button variant="destructive" onClick={() => void leave()}>Quitter le canal</Button>
            )}
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  );
}
