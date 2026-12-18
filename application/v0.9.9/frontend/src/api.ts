// Thin API client. The server is the authority for permissions; the UI only hides what a role cannot do.
const KEY = "epiload-session";
let token: string | null = sessionStorage.getItem(KEY);
let onUnauthorized: () => void = () => {};

export function setToken(t: string | null) {
  token = t;
  lastActivitySent = 0;
  if (t) sessionStorage.setItem(KEY, t);
  else sessionStorage.removeItem(KEY);
}
export const hasToken = () => !!token;
export function onSessionExpired(fn: () => void) {
  onUnauthorized = fn;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  let r: Response;
  const requestToken = token;
  const controller = method === "GET" ? new AbortController() : undefined;
  const timeout = controller ? setTimeout(() => controller.abort(), 45000) : undefined;
  try {
    r = await fetch("/api" + path, {
      method, signal: controller?.signal,
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    if (timeout) clearTimeout(timeout);
    throw new ApiError(0, controller?.signal.aborted ? "Request timed out. Retry to refresh this view." : "Cannot reach the EpiLoad server. Check your connection and retry.");
  }
  let j: any = null;
  try {
    j = await r.json();
  } catch {
    if (controller?.signal.aborted) throw new ApiError(0, "Request timed out. Retry to refresh this view.");
    j = { detail: r.ok ? "Unexpected server response" : `Server error (${r.status}). Please retry.` };
  } finally { if (timeout) clearTimeout(timeout); }
  if (!r.ok) {
    if (r.status === 401 && requestToken === token && !path.startsWith("/auth/login")) {
      setToken(null);
      onUnauthorized();
    }
    const d = j?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x: any) => `${(x.loc || []).slice(1).join(".")}: ${x.msg}`).join("; ") : "Request failed";
    throw new ApiError(r.status, msg);
  }
  return j as T;
}

// Explicit trusted interaction only. Background GET polling never renews the session.
let lastActivitySent = 0;
export function trackHumanActivity(event: Event) {
  if (!event.isTrusted || !token || document.visibilityState !== "visible") return;
  const now = Date.now();
  if (now - lastActivitySent < 30_000) return;
  lastActivitySent = now;
  void api("/auth/activity", "POST").catch(() => { /* 401 handled centrally */ });
}
