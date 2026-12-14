/** Channel display helpers (names, sorting, DM labels). */
import type { Channel, User } from "@/types";

export function isConversation(channel: Channel): boolean {
  return channel.kind === "dm" || channel.kind === "group_dm";
}

/** Other participants of a conversation (self-DM → just me). */
export function dmPartners(channel: Channel, meId: number | undefined): User[] {
  const others = channel.dm_users.filter((u) => u.id !== meId);
  return others.length > 0 ? others : channel.dm_users;
}

/** "general" for channels, "Alice, Bob" for conversations. */
export function channelTitle(channel: Channel, meId: number | undefined): string {
  if (!isConversation(channel)) return channel.name ?? "canal";
  return dmPartners(channel, meId)
    .map((u) => u.display_name)
    .join(", ");
}

export function sortChannels(channels: Channel[], meId: number | undefined): Channel[] {
  return [...channels].sort((a, b) =>
    channelTitle(a, meId).localeCompare(channelTitle(b, meId), "fr", { sensitivity: "base" }),
  );
}
