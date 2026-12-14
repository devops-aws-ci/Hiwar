/** Browser notifications for direct messages and mentions (opt-in). */
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/hooks/useAuth";
import { useRealtimeEvent } from "@/hooks/useRealtime";
import { useWorkspace } from "@/hooks/useWorkspace";
import * as api from "@/lib/api";
import { channelTitle, isConversation } from "@/lib/channels";
import { toPlainText } from "@/lib/mentions";
import type { Channel, Message, User } from "@/types";

const ENABLED_KEY = "hiwar_notifications";

export function notificationsSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}

export function notificationsEnabled(): boolean {
  return (
    notificationsSupported() &&
    Notification.permission === "granted" &&
    localStorage.getItem(ENABLED_KEY) !== "off"
  );
}

/** Ask the permission if needed; returns the resulting state. */
export async function setNotificationsEnabled(enabled: boolean): Promise<boolean> {
  if (!notificationsSupported()) return false;
  if (!enabled) {
    localStorage.setItem(ENABLED_KEY, "off");
    return false;
  }
  localStorage.removeItem(ENABLED_KEY);
  const permission =
    Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
  return permission === "granted";
}

/**
 * Notify on new native messages that are addressed to the user (DM or
 * `<@me>` mention), unless the tab is visible on that very channel.
 */
export function useDesktopNotifications(): void {
  const { user } = useAuth();
  const { workspace, channels, usersById, activeChannelId } = useWorkspace();
  const navigate = useNavigate();

  useRealtimeEvent((event) => {
    if (event.type !== "message.created" || !user || !workspace || event.workspace_id !== workspace.id) return;
    const message = event.message;
    if (message.user.id === user.id || message.source !== "native" || !notificationsEnabled()) return;
    if (document.visibilityState === "visible" && activeChannelId === event.channel_id) return;
    const known = channels.find((c) => c.id === event.channel_id);
    // A brand-new conversation may not be in the sidebar yet: fetch it.
    const lookup = known ? Promise.resolve(known) : api.fetchChannel(event.channel_id);
    void lookup
      .then((channel) => show(channel, message, user, usersById, () => {
        const thread = message.parent_id ? `?fil=${message.parent_id}` : "";
        navigate(`/w/${workspace.id}/c/${event.channel_id}${thread}`);
      }))
      .catch(() => {
        // channel not readable anymore: no notification
      });
  });
}

function show(channel: Channel, message: Message, me: User, usersById: Map<number, User>, open: () => void): void {
  const direct = isConversation(channel);
  if (!direct && !message.mentions.includes(me.id)) return;
  const title = direct
    ? message.user.display_name
    : `${message.user.display_name} dans #${channel.name ?? channelTitle(channel, me.id)}`;
  const notification = new Notification(title, {
    body: toPlainText(message.content, usersById).slice(0, 200) || "📎 Pièce jointe",
    tag: `hiwar-${message.id}`,
  });
  notification.onclick = () => {
    window.focus();
    open();
    notification.close();
  };
}
