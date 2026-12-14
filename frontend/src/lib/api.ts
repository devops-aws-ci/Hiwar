/** Typed API client: token injection, French error messages, JSON/form helpers. */
import type {
  Attachment,
  Channel,
  ChannelCreatePayload,
  ChannelUpdatePayload,
  ClaimPreview,
  ImportBatch,
  ImportFormat,
  ImportedAuthor,
  Member,
  Message,
  MessagePage,
  ProfileUpdatePayload,
  RegisterPayload,
  SavedItem,
  SearchFilters,
  SearchResult,
  Thread,
  Token,
  User,
  Workspace,
  WorkspaceRole,
} from "@/types";

export const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "";
const TOKEN_KEY = "hiwar_token";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const tokenStore = {
  get: (): string | null => localStorage.getItem(TOKEN_KEY),
  set: (token: string): void => localStorage.setItem(TOKEN_KEY, token),
  clear: (): void => localStorage.removeItem(TOKEN_KEY),
};

/** Notifies the app when the session expires (401 outside the login page). */
export const sessionExpiredEvent = "hiwar:session-expired";

async function parseError(response: Response): Promise<ApiError> {
  let message = `Erreur ${response.status}`;
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        const first = detail[0] as { msg?: string };
        message = (first.msg ?? "Requête invalide.").replace(/^Value error, /, "");
      }
    }
  } catch {
    // response body was not JSON — keep the generic message
  }
  return new ApiError(response.status, message);
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Serveur injoignable. Vérifiez que l'API est démarrée.");
  }

  if (response.status === 401 && !path.startsWith("/api/auth/login")) {
    tokenStore.clear();
    window.dispatchEvent(new Event(sessionExpiredEvent));
  }
  if (!response.ok) throw await parseError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export function buildQuery(params: Record<string, unknown>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const encoded = query.toString();
  return encoded ? `?${encoded}` : "";
}

// --- Auth -------------------------------------------------------------------

export function login(email: string, password: string): Promise<Token> {
  const body = new URLSearchParams({ username: email, password });
  return request<Token>("/api/auth/login", { method: "POST", body });
}

export function register(payload: RegisterPayload): Promise<Token> {
  return request<Token>("/api/auth/register", jsonInit("POST", payload));
}

export function fetchMe(): Promise<User> {
  return request<User>("/api/auth/me");
}

export function updateMe(payload: ProfileUpdatePayload): Promise<User> {
  return request<User>("/api/auth/me", jsonInit("PATCH", payload));
}

export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return request<void>(
    "/api/auth/me/password",
    jsonInit("POST", { current_password: currentPassword, new_password: newPassword }),
  );
}

// --- Workspaces ---------------------------------------------------------------

export function fetchWorkspaces(): Promise<Workspace[]> {
  return request<Workspace[]>("/api/workspaces");
}

export function createWorkspace(name: string, description?: string | null): Promise<Workspace> {
  return request<Workspace>("/api/workspaces", jsonInit("POST", { name, description }));
}

export function joinWorkspace(code: string): Promise<Workspace> {
  return request<Workspace>("/api/workspaces/join", jsonInit("POST", { code }));
}

export function updateWorkspace(
  id: number,
  payload: { name?: string; description?: string | null },
): Promise<Workspace> {
  return request<Workspace>(`/api/workspaces/${id}`, jsonInit("PATCH", payload));
}

export function regenerateInviteCode(id: number): Promise<Workspace> {
  return request<Workspace>(`/api/workspaces/${id}/invite-code`, { method: "POST" });
}

export function fetchImportedAuthors(workspaceId: number): Promise<ImportedAuthor[]> {
  return request<ImportedAuthor[]>(`/api/workspaces/${workspaceId}/imported-authors`);
}

export function createClaimLink(workspaceId: number, userId: number): Promise<{ token: string; expires_at: string }> {
  return request<{ token: string; expires_at: string }>(
    `/api/workspaces/${workspaceId}/imported-authors/${userId}/claim-link`,
    { method: "POST" },
  );
}

export function previewClaim(token: string): Promise<ClaimPreview> {
  return request<ClaimPreview>("/api/auth/claim/preview", jsonInit("POST", { token }));
}

export function claimIntoMyAccount(token: string): Promise<void> {
  return request<void>("/api/auth/claim", jsonInit("POST", { token }));
}

export function fetchPresence(workspaceId: number): Promise<{ online_user_ids: number[] }> {
  return request<{ online_user_ids: number[] }>(`/api/workspaces/${workspaceId}/presence`);
}

export function fetchMembers(workspaceId: number): Promise<Member[]> {
  return request<Member[]>(`/api/workspaces/${workspaceId}/members`);
}

export function addMember(workspaceId: number, email: string, role: WorkspaceRole): Promise<Member> {
  return request<Member>(`/api/workspaces/${workspaceId}/members`, jsonInit("POST", { email, role }));
}

export function updateMemberRole(
  workspaceId: number,
  userId: number,
  role: WorkspaceRole,
): Promise<Member> {
  return request<Member>(
    `/api/workspaces/${workspaceId}/members/${userId}`,
    jsonInit("PATCH", { role }),
  );
}

export function removeMember(workspaceId: number, userId: number): Promise<void> {
  return request<void>(`/api/workspaces/${workspaceId}/members/${userId}`, { method: "DELETE" });
}

// --- Channels -------------------------------------------------------------------

export function fetchMyChannels(workspaceId: number): Promise<Channel[]> {
  return request<Channel[]>(`/api/workspaces/${workspaceId}/channels`);
}

export function browseChannels(workspaceId: number): Promise<Channel[]> {
  return request<Channel[]>(`/api/workspaces/${workspaceId}/channels/browse`);
}

export function createChannel(workspaceId: number, payload: ChannelCreatePayload): Promise<Channel> {
  return request<Channel>(`/api/workspaces/${workspaceId}/channels`, jsonInit("POST", payload));
}

export function openDirectMessage(workspaceId: number, userIds: number[]): Promise<Channel> {
  return request<Channel>(`/api/workspaces/${workspaceId}/dms`, jsonInit("POST", { user_ids: userIds }));
}

export function fetchChannel(channelId: number): Promise<Channel> {
  return request<Channel>(`/api/channels/${channelId}`);
}

export function updateChannel(channelId: number, payload: ChannelUpdatePayload): Promise<Channel> {
  return request<Channel>(`/api/channels/${channelId}`, jsonInit("PATCH", payload));
}

/** Download the channel history as native Hiwar JSON (re-importable). */
export async function downloadChannelExport(channelId: number, fallbackName: string): Promise<void> {
  const data = await request<unknown>(`/api/channels/${channelId}/export`);
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `hiwar-${fallbackName}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

export function archiveChannel(channelId: number, archived: boolean): Promise<Channel> {
  return request<Channel>(`/api/channels/${channelId}/archive`, jsonInit("POST", { archived }));
}

export function joinChannel(channelId: number): Promise<Channel> {
  return request<Channel>(`/api/channels/${channelId}/join`, { method: "POST" });
}

export function leaveChannel(channelId: number): Promise<void> {
  return request<void>(`/api/channels/${channelId}/leave`, { method: "POST" });
}

export function fetchChannelMembers(channelId: number): Promise<User[]> {
  return request<User[]>(`/api/channels/${channelId}/members`);
}

export function addChannelMembers(channelId: number, userIds: number[]): Promise<Channel> {
  return request<Channel>(`/api/channels/${channelId}/members`, jsonInit("POST", { user_ids: userIds }));
}

export function markChannelRead(channelId: number): Promise<void> {
  return request<void>(`/api/channels/${channelId}/read`, { method: "POST" });
}

// --- Messages -------------------------------------------------------------------

export function fetchMessages(
  channelId: number,
  params: { before?: string; after?: string; limit?: number } = {},
): Promise<MessagePage> {
  return request<MessagePage>(`/api/channels/${channelId}/messages${buildQuery(params)}`);
}

export function postMessage(channelId: number, content: string, attachmentIds: number[] = []): Promise<Message> {
  return request<Message>(
    `/api/channels/${channelId}/messages`,
    jsonInit("POST", { content, attachment_ids: attachmentIds }),
  );
}

export function editMessage(messageId: number, content: string): Promise<Message> {
  return request<Message>(`/api/messages/${messageId}`, jsonInit("PATCH", { content }));
}

export function deleteMessage(messageId: number): Promise<Message> {
  return request<Message>(`/api/messages/${messageId}`, { method: "DELETE" });
}

export function fetchThread(messageId: number): Promise<Thread> {
  return request<Thread>(`/api/messages/${messageId}/thread`);
}

export function postReply(messageId: number, content: string, attachmentIds: number[] = []): Promise<Message> {
  return request<Message>(
    `/api/messages/${messageId}/replies`,
    jsonInit("POST", { content, attachment_ids: attachmentIds }),
  );
}

export function setPinned(messageId: number, pinned: boolean): Promise<Message> {
  return request<Message>(`/api/messages/${messageId}/pin`, { method: pinned ? "POST" : "DELETE" });
}

export function fetchPins(channelId: number): Promise<Message[]> {
  return request<Message[]>(`/api/channels/${channelId}/pins`);
}

export function setSaved(messageId: number, saved: boolean): Promise<void> {
  return request<void>(`/api/messages/${messageId}/save`, { method: saved ? "POST" : "DELETE" });
}

export function fetchSaved(workspaceId: number): Promise<SavedItem[]> {
  return request<SavedItem[]>(`/api/workspaces/${workspaceId}/saved`);
}

export function toggleReaction(messageId: number, emoji: string): Promise<Message> {
  return request<Message>(`/api/messages/${messageId}/reactions`, jsonInit("POST", { emoji }));
}

export function uploadAttachment(workspaceId: number, file: File): Promise<Attachment> {
  const form = new FormData();
  form.append("file", file);
  return request<Attachment>(`/api/workspaces/${workspaceId}/attachments`, { method: "POST", body: form });
}

// --- Search ---------------------------------------------------------------------

export function searchMessages(workspaceId: number, filters: SearchFilters): Promise<SearchResult> {
  return request<SearchResult>(`/api/workspaces/${workspaceId}/search${buildQuery({ ...filters })}`);
}

// --- History import -------------------------------------------------------------

export function fetchImports(workspaceId: number): Promise<ImportBatch[]> {
  return request<ImportBatch[]>(`/api/workspaces/${workspaceId}/imports`);
}

export function runImport(
  workspaceId: number,
  file: File,
  options: { format?: ImportFormat; dryRun: boolean },
): Promise<ImportBatch> {
  const form = new FormData();
  form.append("file", file);
  if (options.format) form.append("format", options.format);
  form.append("dry_run", String(options.dryRun));
  return request<ImportBatch>(`/api/workspaces/${workspaceId}/imports`, { method: "POST", body: form });
}
