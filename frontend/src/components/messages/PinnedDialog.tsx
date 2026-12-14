/** Channel pins: list of pinned messages, most recently pinned first. */
import { useEffect, useState } from "react";
import { PinOff } from "lucide-react";
import { toast } from "sonner";
import { MessageCard, messageLink } from "@/components/messages/MessageCard";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { formatDateTimeFR } from "@/lib/format";
import type { Message } from "@/types";

export function PinnedDialog({
  channelId,
  open,
  canWrite,
  onOpenChange,
  onChanged,
}: {
  channelId: number;
  open: boolean;
  canWrite: boolean;
  onOpenChange: (open: boolean) => void;
  onChanged: (message: Message) => void;
}) {
  const { workspace } = useWorkspace();
  const [pins, setPins] = useState<Message[] | null>(null);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setPins(null);
    api
      .fetchPins(channelId)
      .then((items) => {
        if (!cancelled) setPins(items);
      })
      .catch((err: unknown) => {
        toast.error(err instanceof Error ? err.message : "Chargement impossible.");
      });
    return () => {
      cancelled = true;
    };
  }, [open, channelId]);

  const unpin = async (message: Message) => {
    try {
      const updated = await api.setPinned(message.id, false);
      setPins((current) => current?.filter((m) => m.id !== message.id) ?? null);
      onChanged(updated);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Action impossible.");
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>Messages épinglés</DialogTitle>
          <DialogDescription>Visibles par tous les membres du canal.</DialogDescription>
        </DialogHeader>
        <div className="max-h-[60vh] space-y-2 overflow-y-auto">
          {pins === null ? (
            <div className="flex justify-center py-6"><Spinner /></div>
          ) : pins.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Aucun message épinglé. Survolez un message puis cliquez sur l'épingle.
            </p>
          ) : (
            pins.map((m) => (
              <MessageCard
                key={m.id}
                message={m}
                to={messageLink(workspace?.id, m)}
                where={m.pinned_at ? `épinglé le ${formatDateTimeFR(m.pinned_at)}` : null}
                onNavigate={() => onOpenChange(false)}
                extra={
                  canWrite && (
                    <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" title="Désépingler"
                      aria-label="Désépingler" onClick={() => void unpin(m)}>
                      <PinOff />
                    </Button>
                  )
                }
              />
            ))
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
