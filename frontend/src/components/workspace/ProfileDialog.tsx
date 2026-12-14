/** Edit own profile (name, title, status, avatar color) and password. */
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Avatar } from "@/components/Avatar";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import * as api from "@/lib/api";

const COLORS = ["#4f46e5", "#0891b2", "#059669", "#d97706", "#dc2626", "#db2777", "#7c3aed", "#2563eb", "#65a30d", "#ea580c"];

export function ProfileDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const { user, setUser } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [fullName, setFullName] = useState("");
  const [title, setTitle] = useState("");
  const [status, setStatus] = useState("");
  const [color, setColor] = useState(COLORS[0] ?? "#4f46e5");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  useEffect(() => {
    if (!open || !user) return;
    setDisplayName(user.display_name);
    setFullName(user.full_name ?? "");
    setTitle(user.title ?? "");
    setStatus(user.status_text ?? "");
    setColor(user.avatar_color);
  }, [open, user]);

  if (!user) return null;

  const saveProfile = async (event: FormEvent) => {
    event.preventDefault();
    try {
      setUser(
        await api.updateMe({
          display_name: displayName.trim(),
          full_name: fullName.trim() || null,
          title: title.trim() || null,
          status_text: status.trim() || null,
          avatar_color: color,
        }),
      );
      toast.success("Profil mis à jour.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Mise à jour impossible.");
    }
  };

  const savePassword = async (event: FormEvent) => {
    event.preventDefault();
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      toast.success("Mot de passe modifié.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Modification impossible.");
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Mon profil</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveProfile} className="space-y-3">
          <div className="flex items-center gap-3">
            <Avatar user={{ ...user, display_name: displayName || user.display_name, avatar_color: color }} size="lg" />
            <div className="flex flex-wrap gap-1">
              {COLORS.map((c) => (
                <button key={c} type="button" aria-label={`Couleur ${c}`} onClick={() => setColor(c)}
                  className={`h-6 w-6 rounded-full ring-offset-2 ${c === color ? "ring-2 ring-ring" : ""}`}
                  style={{ backgroundColor: c }} />
              ))}
            </div>
          </div>
          <div>
            <Label htmlFor="p-name">Nom affiché</Label>
            <Input id="p-name" className="mt-1" required maxLength={80} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="p-full">Nom complet</Label>
            <Input id="p-full" className="mt-1" maxLength={255} value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="p-title">Fonction</Label>
            <Input id="p-title" className="mt-1" maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div>
            <Label htmlFor="p-status">Statut</Label>
            <Input id="p-status" className="mt-1" maxLength={120} placeholder="ex. En réunion" value={status} onChange={(e) => setStatus(e.target.value)} />
          </div>
          <Button type="submit">Enregistrer</Button>
        </form>
        <form onSubmit={savePassword} className="space-y-3 border-t pt-4">
          <h3 className="text-sm font-semibold">Changer le mot de passe</h3>
          <Input type="password" placeholder="Mot de passe actuel" autoComplete="current-password" required
            value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
          <Input type="password" placeholder="Nouveau mot de passe (8 caractères min.)" autoComplete="new-password"
            minLength={8} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          <Button type="submit" variant="outline">Modifier le mot de passe</Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
