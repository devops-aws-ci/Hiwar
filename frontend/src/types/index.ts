/** TypeScript mirrors of the backend Pydantic schemas (app/schemas/). */

export interface Token {
  access_token: string;
  token_type: string;
}

export interface User {
  id: number;
  email: string;
  display_name: string;
  full_name: string | null;
  title: string | null;
  status_text: string | null;
  avatar_color: string;
  is_imported: boolean;
  created_at: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  display_name: string;
  full_name?: string | null;
  /** Claim link of an imported author: the account takes over its history. */
  claim_token?: string;
}

export interface ClaimPreview {
  display_name: string;
  full_name: string | null;
  message_count: number;
  workspaces: string[];
}

export interface ImportedAuthor {
  user: User;
  message_count: number;
}

export interface ProfileUpdatePayload {
  display_name?: string;
  full_name?: string | null;
  title?: string | null;
  status_text?: string | null;
  avatar_color?: string;
}

export type WorkspaceRole = "owner" | "admin" | "member";
export type ChannelKind = "public" | "private" | "dm" | "group_dm";
export type MessageSource = "native" | "imported";
export type ImportFormat = "hiwar_json" | "csv" | "slack_zip";
export type ImportStatus = "completed" | "failed" | "dry_run";

export interface Workspace {
  id: number;
  name: string;
  slug: string;
  description: string | null;
  created_at: string;
  role: WorkspaceRole;
  member_count: number;
  invite_code: string | null;
}

export interface Member {
  user: User;
  role: WorkspaceRole;
  joined_at: string;
}

export interface Channel {
  id: number;
  workspace_id: number;
  name: string | null;
  kind: ChannelKind;
  topic: string | null;
  description: string | null;
  is_default: boolean;
  is_archived: boolean;
  created_at: string;
  member_count: number;
  is_member: boolean;
  unread_count: number;
  /** Unread messages (thread replies included) that mention the current user. */
  mention_count: number;
  last_read_at: string | null;
  dm_users: User[];
}

export interface ChannelCreatePayload {
  name: string;
  kind: "public" | "private";
  topic?: string | null;
  description?: string | null;
}

export interface ChannelUpdatePayload {
  name?: string;
  topic?: string | null;
  description?: string | null;
}

export interface ReactionSummary {
  emoji: string;
  count: number;
  user_ids: number[];
}

export interface Attachment {
  id: number;
  filename: string;
  content_type: string;
  size: number;
  url: string;
  is_image: boolean;
}

export interface Message {
  id: number;
  channel_id: number;
  parent_id: number | null;
  user: User;
  content: string;
  created_at: string;
  updated_at: string;
  edited_at: string | null;
  is_deleted: boolean;
  reply_count: number;
  last_reply_at: string | null;
  reactions: ReactionSummary[];
  attachments: Attachment[];
  mentions: number[];
  source: MessageSource;
  imported_at: string | null;
  /** Channel pin (shared); null when not pinned. */
  pinned_at: string | null;
  pinned_by_id: number | null;
}

export interface MessagePage {
  items: Message[];
  has_more_before: boolean;
  has_more_after: boolean;
  before_cursor: string | null;
  after_cursor: string | null;
}

export interface Thread {
  parent: Message;
  replies: Message[];
}

export interface SearchHit {
  message: Message;
  channel_id: number;
  channel_name: string | null;
  channel_kind: ChannelKind;
}

export interface SearchResult {
  total: number;
  items: SearchHit[];
}

export interface SearchFilters {
  q: string;
  channel_id?: number;
  author_id?: number;
  date_from?: string;
  date_to?: string;
  limit?: number;
  offset?: number;
}

export interface ImportStats {
  channels_created: number;
  users_created: number;
  messages_created: number;
  replies_created: number;
  messages_skipped: number;
  reactions_created: number;
  orphan_replies: number;
  attachments_created: number;
}

export interface ImportBatch {
  id: number;
  workspace_id: number;
  format: ImportFormat;
  filename: string | null;
  status: ImportStatus;
  stats: ImportStats;
  errors: string[];
  oldest_message_at: string | null;
  newest_message_at: string | null;
  created_at: string;
  finished_at: string | null;
}

/** Events pushed by the server on /api/ws (see backend app/services/events.py). */
export type RealtimeEvent =
  | {
      type: "message.created" | "message.updated" | "message.deleted" | "reaction.updated";
      workspace_id: number;
      channel_id: number;
      message: Message;
    }
  | { type: "channel.updated"; workspace_id: number; channel_id: number }
  | { type: "channel.read"; workspace_id: number; channel_id: number }
  | { type: "workspace.updated"; workspace_id: number }
  | { type: "presence.updated"; user_id: number; online: boolean }
  | {
      type: "typing";
      workspace_id: number;
      channel_id: number;
      parent_id: number | null;
      user: { id: number; display_name: string };
    };

export interface SavedItem {
  saved_at: string;
  channel_name: string | null;
  message: Message;
}
