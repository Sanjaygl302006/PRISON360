function resolveApiBase(): string {
  const envUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host !== "localhost" && host !== "127.0.0.1") {
      return `${window.location.protocol}//${host}:8000/api/v1`;
    }
  }
  return envUrl || "http://localhost:8000/api/v1";
}

function resolveWsBase(): string {
  const envUrl = process.env.NEXT_PUBLIC_WS_BASE_URL;
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
    if (host !== "localhost" && host !== "127.0.0.1") {
      return `${wsProto}//${host}:8000/api/v1`;
    }
  }
  return envUrl || "ws://localhost:8000/api/v1";
}

export const API_BASE = resolveApiBase();
export const WS_BASE = resolveWsBase();

export const TOKEN_STORAGE_KEY = "prison360_access_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      detail = json.detail || json.message || detail;
    } catch {
      // ignore json parse failure
    }
    throw new ApiError(detail, res.status);
  }

  const text = await res.text();
  if (!text) return undefined as T;
  return JSON.parse(text) as T;
}

export function protectedAudioUrl(recordingId: string): string {
  const token = getStoredToken();
  return `${API_BASE}/recordings/${recordingId}/audio${token ? `?token=${encodeURIComponent(token)}` : ""}`;
}

