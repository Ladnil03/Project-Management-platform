import type { User } from "../features/auth/AuthContext";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getCookie(name: string): string | null {
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

interface AuthResponse {
  access_token: string;
  user: User;
}

let inMemoryToken: string | null = null;
let sessionVersion = 0;
let refreshRequest: Promise<AuthResponse | null> | null = null;
let onTokenRefreshed: ((token: string | null) => void) | null = null;

export function setAccessToken(token: string | null): void {
  sessionVersion++;
  refreshRequest = null;
  inMemoryToken = token;
}

export function registerTokenListener(
  cb: (token: string | null) => void,
): () => void {
  onTokenRefreshed = cb;
  return () => {
    if (onTokenRefreshed === cb) onTokenRefreshed = null;
  };
}

async function rotateToken(version: number): Promise<AuthResponse | null> {
  if (version !== sessionVersion) return null;
  const csrf = getCookie("csrf_token");
  const response = csrf
    ? await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      })
    : null;
  if (version !== sessionVersion) return null;
  if (!response?.ok) {
    if (!response || response.status === 401 || response.status === 403) {
      setAccessToken(null);
      onTokenRefreshed?.(null);
    }
    return null;
  }
  const data = (await response.json()) as AuthResponse;
  if (version !== sessionVersion) return null;
  inMemoryToken = data.access_token;
  onTokenRefreshed?.(data.access_token);
  return data;
}

// Share one rotation across concurrent 401s and React StrictMode bootstrap.
// Web Locks also serialize refresh-cookie use between tabs when available.
export function refreshSession(): Promise<AuthResponse | null> {
  if (refreshRequest) return refreshRequest;
  const version = sessionVersion;
  const rotate = () => rotateToken(version);
  const pending = navigator.locks
    ? navigator.locks.request("pm-session-refresh", rotate)
    : rotate();
  refreshRequest = pending.finally(() => {
    if (sessionVersion === version) refreshRequest = null;
  });
  return refreshRequest;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<T> {
  const version = sessionVersion;
  const token = inMemoryToken;
  const headers = new Headers(options.headers);
  if (
    options.body &&
    typeof options.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }
  if (inMemoryToken) {
    headers.set("Authorization", `Bearer ${inMemoryToken}`);
  }
  const csrf = getCookie("csrf_token");
  if (csrf && path.startsWith("/api/v1/auth/")) {
    headers.set("X-CSRF-Token", csrf);
  }

  const res = await fetch(path, {
    ...options,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && retry && !path.startsWith("/api/v1/auth/")) {
    if (version === sessionVersion && token === inMemoryToken)
      await refreshSession();
    if (version === sessionVersion && inMemoryToken) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (!res.ok) {
    let code = "HTTP_ERROR";
    let message = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as {
        error?: { code?: string; message?: string };
      };
      if (errBody.error?.code) code = errBody.error.code;
      if (errBody.error?.message) message = errBody.error.message;
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, code, message);
  }

  if (headers.get("Accept") === "text/event-stream") return res as T;
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}
