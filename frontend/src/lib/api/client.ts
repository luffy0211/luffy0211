import { TOKEN_KEY, REFRESH_TOKEN_KEY } from "@/lib/constants";

const isLocalDev =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

const API_BASE_RAW = isLocalDev
  ? (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  : (typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");

export const API_BASE = API_BASE_RAW.replace(/\/+$/, "");
export const API_PREFIX = `${API_BASE}/api/jvlang`;

export class AuthExpiredError extends Error {
  constructor() {
    super("登录已过期，请重新登录");
    this.name = "AuthExpiredError";
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function apiUrl(path: string): string {
  if (!path) return API_BASE;
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/.test(path)) {
    try {
      const u = new URL(path);
      return `${API_BASE}${u.pathname}${u.search}`;
    } catch {
      /* fall through */
    }
  }
  return `${API_BASE}${path.startsWith("/") ? "" : "/"}${path}`;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setRefreshToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem(REFRESH_TOKEN_KEY, token);
  else localStorage.removeItem(REFRESH_TOKEN_KEY);
}

export function clearAuth(): void {
  setToken(null);
  setRefreshToken(null);
}

let _refreshPromise: Promise<boolean> | null = null;

async function _doRefresh(): Promise<boolean> {
  const refreshTokenStr = getRefreshToken();
  if (!refreshTokenStr) return false;
  try {
    const r = await fetch(`${API_PREFIX}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshTokenStr }),
    });
    if (!r.ok) return false;
    const data = await r.json();
    setToken(data.access_token);
    return true;
  } catch {
    return false;
  }
}

function refreshSingleton(): Promise<boolean> {
  if (_refreshPromise) return _refreshPromise;
  _refreshPromise = _doRefresh().finally(() => {
    _refreshPromise = null;
  });
  return _refreshPromise;
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

interface RequestOptions {
  method: string;
  path: string;
  body?: unknown;
  retryOn401?: boolean;
}

async function execute(opts: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { ...authHeaders() };
  if (opts.body !== undefined && opts.body !== null) {
    headers["Content-Type"] = "application/json";
  }
  return fetch(`${API_PREFIX}${opts.path}`, {
    method: opts.method,
    headers,
    body: opts.body !== undefined && opts.body !== null ? JSON.stringify(opts.body) : undefined,
  });
}

export async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  retryOn401 = true,
): Promise<T> {
  let r = await execute({ method, path, body });

  if (
    r.status === 401 &&
    retryOn401 &&
    path !== "/auth/login" &&
    !path.startsWith("/auth/refresh")
  ) {
    const refreshed = await refreshSingleton();
    if (refreshed) {
      r = await execute({ method, path, body });
    } else {
      throw new AuthExpiredError();
    }
  }

  if (!r.ok) {
    const text = await r.text();
    let detail = text;
    try {
      detail = JSON.parse(text).detail || text;
    } catch {}
    throw new ApiError(detail || `HTTP ${r.status}`, r.status);
  }

  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export async function requestBlob(path: string, retryOn401 = true): Promise<Blob> {
  let r = await execute({ method: "GET", path });

  if (r.status === 401 && retryOn401) {
    const refreshed = await refreshSingleton();
    if (refreshed) {
      r = await execute({ method: "GET", path });
    } else {
      throw new AuthExpiredError();
    }
  }

  if (!r.ok) {
    const text = await r.text();
    let detail = text;
    try {
      detail = JSON.parse(text).detail || text;
    } catch {}
    throw new ApiError(detail || `HTTP ${r.status}`, r.status);
  }

  return r.blob();
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  del: <T>(path: string, body?: unknown) =>
    body !== undefined ? request<T>("DELETE", path, body) : request<T>("DELETE", path),
};

export function toQuery(params?: Record<string, unknown>): string {
  if (!params) return "";
  const entries = Object.entries(params).filter(
    ([, v]) => v !== undefined && v !== null && v !== "",
  );
  if (entries.length === 0) return "";
  return (
    "?" +
    new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString()
  );
}
