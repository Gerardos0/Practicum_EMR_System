import type { Role, User } from "../types";

const origin = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

export const API_BASE = `${origin}/api/v1`;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// Reads reused for a short time. See request() below.
const recent = new Map<string, { at: number; value: unknown }>();

export const SESSION_KEY = "emr.session";
export const SESSION_EVENT = "emr:session";

export interface StoredSession {
  user: User;
  activeRole: Role;
  courseId?: string;
  accessToken: string;
  refreshToken?: string;
  mustChangePassword: boolean;
}

export function readSession(): StoredSession | null {
  try {
    const raw = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? "null") as StoredSession | null;
    if (!raw?.accessToken || !raw.user || !raw.activeRole) return null;
    return raw;
  } catch {
    return null;
  }
}

export function writeSession(session: StoredSession | null, notify = true) {
  const before = readSession();
  if (!session || before?.user.id !== session.user.id || before?.activeRole !== session.activeRole || before?.courseId !== session.courseId) {
    clearReadCache();
  }
  try {
    if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    /* ignore quota / private mode */
  }
  if (notify) window.dispatchEvent(new Event(SESSION_EVENT));
}

export function tokenExpiresAt(token: string): number | null {
  try {
    const payload = token.split(".")[1];
    if (!payload) return null;
    const json = JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/"))) as { exp?: number };
    return typeof json.exp === "number" ? json.exp * 1000 : null;
  } catch {
    return null;
  }
}

const NOTICE_KEY = "emr.signedOutReason";

export function setSignedOutNotice(message: string) {
  try {
    sessionStorage.setItem(NOTICE_KEY, message);
  } catch {
    /* ignore */
  }
}

export function takeSignedOutNotice(): string {
  try {
    const notice = sessionStorage.getItem(NOTICE_KEY) ?? "";
    if (notice) sessionStorage.removeItem(NOTICE_KEY);
    return notice;
  } catch {
    return "";
  }
}

let refreshing: Promise<string | null> | null = null;

export function refreshAccessToken(): Promise<string | null> {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    const current = readSession();
    if (!current) return null;
    if (!current.refreshToken) {
      writeSession(null);
      return null;
    }
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refreshToken: current.refreshToken }),
    });
    if (!res.ok) {
      writeSession(null);
      return null;
    }
    const body = (await res.json()) as {
      access_token: string;
      refresh_token?: string;
      mustChangePassword: boolean;
      user: User;
    };
    const latest = readSession() ?? current;
    writeSession({
      ...latest,
      accessToken: body.access_token,
      refreshToken: body.refresh_token ?? latest.refreshToken,
      mustChangePassword: body.mustChangePassword,
      user: body.user,
    });
    return body.access_token;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

function queryString(query?: Record<string, string | number | undefined>): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function errorMessage(res: Response): Promise<string> {
  const body = await res.json().catch(() => null) as { detail?: unknown } | null;
  const detail = body?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : ""))
      .filter(Boolean);
    if (messages.length) return messages.join(" ");
  }
  return "Something went wrong. Try again.";
}

interface RequestOptions {
  method?: string;
  json?: unknown;
  form?: URLSearchParams;
  formData?: FormData;
  query?: Record<string, string | number | undefined>;
  auth?: boolean;
  responseType?: "json" | "text" | "blob";
}

const inflight = new Map<string, Promise<unknown>>();
const RECENT_MS = 30_000;
// Only the navigation lists are reused. Charts, notes, queues, presence and the
// sim lab change under other people's hands, so they are always read fresh.
const REUSABLE_PATHS = [/^\/patients$/, /^\/my-grades$/, /^\/note-templates$/, /^\/reference\/(icd10|cpt|medications)$/];
let freshReads = 0;
// Bumped on every clear, so a read that started before a change is not cached after it.
let generation = 0;

/** Forget every cached read. Any change made from this browser calls this. */
export function clearReadCache() {
  generation += 1;
  recent.clear();
}

/**
 * Run fn with cached reads switched off for the requests it starts right away.
 * useAsync's reload() uses it, so a manual refresh always asks the server.
 */
export function withFreshReads<T>(fn: () => T): T {
  freshReads += 1;
  try {
    return fn();
  } finally {
    freshReads -= 1;
  }
}

/**
 * GETs are shared while on the wire. The navigation lists (REUSABLE_PATHS) are
 * also reused for 30 seconds, so moving between pages shows them at once. Any
 * POST, PATCH, PUT or DELETE clears that cache, so a read after a change is fresh.
 */
export function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const shareable = method === "GET" && !options.responseType && options.auth !== false;
  if (!shareable) {
    return send<T>(path, options).then((value) => {
      if (method !== "GET") clearReadCache();
      return value;
    });
  }
  const key = `${readSession()?.user.id ?? ""} ${path}${queryString(options.query)}`;
  const reusable = REUSABLE_PATHS.some((pattern) => pattern.test(path));
  if (reusable && freshReads === 0) {
    const hit = recent.get(key);
    if (hit && Date.now() - hit.at < RECENT_MS) return Promise.resolve(hit.value as T);
  }
  const pending = inflight.get(key);
  if (pending && freshReads === 0) return pending as Promise<T>;
  const startedAt = generation;
  const call = send<T>(path, options)
    .then((value) => {
      if (reusable && startedAt === generation) recent.set(key, { at: Date.now(), value });
      return value;
    })
    .finally(() => { if (inflight.get(key) === call) inflight.delete(key); });
  inflight.set(key, call);
  return call;
}

/** Start a read now so the page that needs it finds the answer ready. */
export function prefetch(path: string, query?: Record<string, string | number | undefined>) {
  request(path, { query }).catch(() => undefined);
}

async function send<T>(path: string, options: RequestOptions): Promise<T> {
  const headers = new Headers();
  let body: BodyInit | undefined;
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.json);
  } else if (options.form) {
    headers.set("Content-Type", "application/x-www-form-urlencoded");
    body = options.form;
  } else if (options.formData) {
    body = options.formData;
  }

  if (options.auth !== false) {
    let token = readSession()?.accessToken ?? null;
    const exp = token ? tokenExpiresAt(token) : null;
    if (token && exp !== null && exp - Date.now() < 60_000) {
      token = await refreshAccessToken();
    }
    if (!token) {
      writeSession(null);
      throw new ApiError(401, "Your session expired. Sign in again.");
    }
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}${queryString(options.query)}`, {
    method: options.method ?? "GET",
    headers,
    body,
  });
  if (res.status === 401 && options.auth !== false) {
    writeSession(null);
    throw new ApiError(401, "Your session expired. Sign in again.");
  }
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  if (res.status === 204) return undefined as T;
  if (options.responseType === "text") return (await res.text()) as T;
  if (options.responseType === "blob") return (await res.blob()) as T;
  return (await res.json()) as T;
}

export async function downloadFile(
  path: string, filename: string, query?: Record<string, string | number | undefined>,
): Promise<void> {
  const blob = await request<Blob>(path, { query, responseType: "blob" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
