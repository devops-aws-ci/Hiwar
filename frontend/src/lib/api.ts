/** Typed API client: token injection, French error messages, JSON/form helpers. */
import type { ProfileUpdatePayload, RegisterPayload, Token, User } from "@/types";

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
