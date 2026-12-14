/** Dialogs opened from the sidebar: create channel, browse channels, new DM. */
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Hash, Lock } from "lucide-react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/hooks/useAuth";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import type { Channel } from "@/types";

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateChannelDialog({ open, onOpenChange }: DialogProps) {
  const { workspace, upsertChannel } = useWorkspace();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [topic, setTopic] = useState("");
  const [isPrivate, setIsPrivate] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!workspace) return;
    setBusy(true);
    try {
      const channel = await api.createChannel(workspace.id, {
        name,
        kind: isPrivate ? "private" : "public",
        topic: topic || null,
      });
      upsertChannel(channel);
      onOpenChange(false);
      setName("");
      setTopic("");
      setIsPrivate(false);
      navigate(`/w/${workspace.id}/c/${channel.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Création impossible.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Créer un canal</DialogTitle>
          <DialogDescription>Les canaux organisent les conversations par sujet.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="new-channel-name">Nom</Label>
            <Input id="new-channel-name" className="mt-1" required maxLength={80} placeholder="ex. projet-phoenix"
              value={name} onChange={(e) => setName(e.target.value)} />
            <p className="mt-1 text-xs text-muted-foreground">Minuscules, chiffres, tirets : le nom est normalisé.</p>
          </div>
          <div>
            <Label htmlFor="new-channel-topic">Sujet (facultatif)</Label>
            <Input id="new-channel-topic" className="mt-1" maxLength={250}
              value={topic} onChange={(e) => setTopic(e.target.value)} />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <Checkbox checked={isPrivate} onCheckedChange={(v) => setIsPrivate(v === true)} />
            Canal privé (visible uniquement par ses membres)
          </label>
          <DialogFooter>
            <Button type="submit" disabled={busy || !name.trim()}>
              {busy && <Spinner className="text-primary-foreground" />} Créer
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function BrowseChannelsDialog({ open, onOpenChange }: DialogProps) {
  const { workspace } = useWorkspace();
  const navigate = useNavigate();
  const [channels, setChannels] = useState<Channel[] | null>(null);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    if (!open || !workspace) return;
    setChannels(null);
    api.browseChannels(workspace.id).then(setChannels).catch(() => setChannels([]));
  }, [open, workspace]);

  const visible = (channels ?? []).filter((c) => (c.name ?? "").includes(filter.toLowerCase().trim()));

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Parcourir les canaux</DialogTitle>
        </DialogHeader>
        <Input placeholder="Rechercher un canal" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <ul className="max-h-[50vh] divide-y overflow-y-auto">
          {channels === null && <li className="p-4"><Spinner /></li>}
          {visible.map((channel) => (
            <li key={channel.id}>
              <button
                type="button"
                className="flex w-full items-start gap-3 px-2 py-3 text-left hover:bg-muted"
                onClick={() => {
                  onOpenChange(false);
                  navigate(`/w/${channel.workspace_id}/c/${channel.id}`);
                }}
              >
                {channel.kind === "private" ? <Lock className="mt-0.5 h-4 w-4" /> : <Hash className="mt-0.5 h-4 w-4" />}
                <div className="min-w-0 flex-1">
                  <p className="font-medium">
                    {channel.name}
                    {channel.is_member && <span className="ml-2 text-xs text-emerald-700">✓ membre</span>}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {channel.member_count} membre{channel.member_count > 1 ? "s" : ""}
                    {channel.topic ? ` — ${channel.topic}` : ""}
                  </p>
                </div>
              </button>
            </li>
          ))}
          {channels !== null && visible.length === 0 && (
            <li className="p-4 text-sm text-muted-foreground">Aucun canal.</li>
          )}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

export function NewDirectMessageDialog({ open, onOpenChange }: DialogProps) {
  const { user } = useAuth();
  const { workspace, members, upsertChannel } = useWorkspace();
  const navigate = useNavigate();
  const [selected, setSelected] = useState<number[]>([]);
  const [filter, setFilter] = useState("");

  const candidates = members.filter(
    (m) =>
      m.user.id !== user?.id &&
      !m.user.is_imported &&
      m.user.display_name.toLocaleLowerCase("fr").includes(filter.toLocaleLowerCase("fr")),
  );

  const toggle = (id: number) =>
    setSelected((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));

  const open_ = async () => {
    if (!workspace || selected.length === 0) return;
    try {
      const channel = await api.openDirectMessage(workspace.id, selected);
      upsertChannel(channel);
      onOpenChange(false);
      setSelected([]);
      navigate(`/w/${workspace.id}/c/${channel.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Conversation impossible.");
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nouveau message direct</DialogTitle>
          <DialogDescription>Choisissez une ou plusieurs personnes (7 au plus).</DialogDescription>
        </DialogHeader>
        <Input placeholder="Rechercher un membre" value={filter} onChange={(e) => setFilter(e.target.value)} />
        <ul className="max-h-72 overflow-y-auto">
          {candidates.map((m) => (
            <li key={m.user.id}>
              <label className="flex cursor-pointer items-center gap-3 rounded px-2 py-2 hover:bg-muted">
                <Checkbox checked={selected.includes(m.user.id)} onCheckedChange={() => toggle(m.user.id)} />
                <Avatar user={m.user} size="sm" />
                <span className="font-medium">{m.user.display_name}</span>
                {m.user.title && <span className="text-xs text-muted-foreground">{m.user.title}</span>}
              </label>
            </li>
          ))}
          {candidates.length === 0 && <li className="p-2 text-sm text-muted-foreground">Aucun membre.</li>}
        </ul>
        <DialogFooter>
          <Button disabled={selected.length === 0 || selected.length > 7} onClick={() => void open_()}>
            Ouvrir la conversation
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
