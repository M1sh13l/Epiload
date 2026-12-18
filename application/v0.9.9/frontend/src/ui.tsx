import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api } from "./api";

// ---------------------------------------------------------------- formatting
export const title = (s?: string | null) =>
  String(s ?? "").replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase()).replace(/\bIcu\b/g, "ICU");
export const num = (v: number | null | undefined, d = 1) =>
  v === null || v === undefined || !Number.isFinite(v) ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
export const when = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
export function ago(iso?: string | null) {
  if (!iso) return "—";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h} h ago` : `${Math.round(h / 24)} d ago`;
}
export function until(iso?: string | null) {
  if (!iso) return "—";
  const m = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
  return m <= 0 ? "expired" : m < 60 ? `${m} min left` : `${Math.floor(m / 60)} h ${m % 60} min left`;
}

// ---------------------------------------------------------------- data hook
export function useApi<T>(path: string | null, deps: unknown[] = [], pollMs = 0) {
  const [result, setResult] = useState<{ path: string | null; data: T | null; error: string | null; loading: boolean }>({ path, data: null, error: null, loading: Boolean(path) });
  const seq = useRef(0);
  const active = useRef(false);
  const load = useCallback(async (force = false) => {
    if (!path || (active.current && !force)) return;
    active.current = true;
    const n = ++seq.current;
    try {
      const d = await api<T>(path);
      if (n === seq.current) setResult({ path, data: d, error: null, loading: false });
    } catch (e: any) {
      if (n === seq.current) setResult(prev => ({ path, data: prev.path === path ? prev.data : null, error: e.message, loading: false }));
    } finally {
      if (n === seq.current) active.current = false;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(() => {
    ++seq.current; active.current = false;
    setResult({ path, data: null, error: null, loading: Boolean(path) });
    void load();
    const t = pollMs && path ? setInterval(() => void load(), pollMs) : undefined;
    return () => { ++seq.current; active.current = false; if (t) clearInterval(t); };
  }, [load, pollMs, path]);
  // Never render a previous patient's or hospital's response after a route change.
  const current = result.path === path ? result : { path, data: null, error: null, loading: Boolean(path) };
  const reload = useCallback(() => load(true), [load]);
  const setData = useCallback((data: T | null) => {
    ++seq.current; active.current = false; setResult({ path, data, error: null, loading: false });
  }, [path]);
  return { data: current.data, error: current.error, loading: current.loading, reload, setData };
}

// ---------------------------------------------------------------- tones
const BAD = /critical|full|hold|declined|unavailable|cancelled|expired|no |locked|inactive|out of service|maintenance/i;
const WARN = /warning|pressure|high|watch|requested|accepted|pending|awaiting|stale|reserved|transit|returning|verification/i;
const NEUTRAL = /unknown|waiting|discharged|not cleared|off shift|census|carried/i;
const GOOD = /normal|available|eligible|cleared|arrived|admitted|operational|on shift|active|live|confirmed/i;
export function tone(v: string) {
  const key = v.toLowerCase().replaceAll("_", " ");
  if (["cleaning", "awaiting cleaning", "reserved"].includes(key)) return "warn";
  if (["occupied", "physical vacancy", "not staffed"].includes(key)) return "neutral";
  return BAD.test(key) ? "bad" : WARN.test(key) ? "warn" : NEUTRAL.test(key) ? "neutral" : GOOD.test(key) ? "good" : "neutral";
}
const LABEL: Record<string, string> = {
  critical_actual: "Full", "Critical actual": "Full", high_actual: "High occupancy", "High pressure actual": "High occupancy",
  stale: "Needs verification", review_required: "Review required", immediate_escalation: "Immediate review", in_transit: "In transit",
};
export function Tag({ v, t, title: tip }: { v: string; t?: string; title?: string }) {
  const label = LABEL[v] ?? title(v);
  return <span className={`tag ${t || tone(label === "Full" ? "full" : v)}`} title={tip}>{label}</span>;
}
const LEVEL_TONE = ["", "l1", "l2", "l3", "l4", "l5"];
export const LEVEL_NAME = ["", "Resuscitation", "Emergent", "Urgent", "Less urgent", "Non-urgent"];
/** Large, readable triage level: colour, number and meaning. */
export function TriageBadge({ n, ai, size = "lg" }: { n: number | null | undefined; ai?: boolean; size?: "lg" | "md" }) {
  if (!n) return <div className={`triage-badge none ${size}`}><b>—</b><span>{ai ? "AI withheld a level" : "Not confirmed yet"}</span></div>;
  return <div className={`triage-badge ${LEVEL_TONE[n]} ${ai ? "ai" : ""} ${size}`}><b>{ai ? "AI " : ""}L{n}</b><span>{LEVEL_NAME[n]}</span></div>;
}
export function Level({ n, ai }: { n: number | null | undefined; ai?: boolean }) {
  if (!n) return <span className="muted">{ai ? "Withheld" : "—"}</span>;
  return <span className={`level ${LEVEL_TONE[n]} ${ai ? "ai" : ""}`} title={`${ai ? "AI suggestion (advisory)" : "Physician-confirmed"}: ${LEVEL_NAME[n]}`}>{ai ? "AI " : ""}L{n} · {LEVEL_NAME[n]}</span>;
}

// ---------------------------------------------------------------- layout primitives
export const Card = ({ title: t, actions, children, className = "", sub }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; sub?: ReactNode }) => (
  <section className={`card ${className}`}>
    {(t || actions) && <div className="card-head"><div>{t && <h2 className="card-title">{t}</h2>}{sub && <div className="muted small">{sub}</div>}</div>{actions && <div className="row gap">{actions}</div>}</div>}
    {children}
  </section>
);
export const Metric = ({ label, value, sub, t }: { label: string; value: ReactNode; sub?: ReactNode; t?: string }) => (
  <div className={`metric-card ${t || ""}`}><div className="eyebrow">{label}</div><div className="metric">{value}</div>{sub && <div className="muted small">{sub}</div>}</div>
);
export function Bar({ rate }: { rate: number | null }) {
  const r = rate ?? 0;
  return <div className="bar"><span className={r >= 100 ? "bad" : r >= 90 ? "warn" : ""} style={{ width: `${Math.min(100, Math.max(0, r))}%` }} /></div>;
}
export function Table({ head, rows, empty = "Nothing to show yet.", dense }: { head: ReactNode[]; rows: ReactNode[][]; empty?: string; dense?: boolean }) {
  return (
    <div className="table-wrap" tabIndex={0} role="group" aria-label="Scrollable data table"><table className={dense ? "dense" : ""}>
      <thead><tr>{head.map((h, i) => <th key={i} scope="col">{h === "" || h == null ? "Actions" : h}</th>)}</tr></thead>
      <tbody>{rows.length ? rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>) : <tr><td colSpan={head.length} className="empty">{empty}</td></tr>}</tbody>
    </table></div>
  );
}
export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, ReactNode][] }) {
  return <div className="tabs" role="group" aria-label="View options">{items.map(([k, l]) => <button key={k} type="button" aria-pressed={k === value} className={k === value ? "active" : ""} onClick={() => onChange(k)}>{l}</button>)}</div>;
}
export const Loading = ({ what = "Loading" }: { what?: string }) => <div className="loading" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" />{what}…</div>;
export const ErrorBox = ({ msg, retry }: { msg: string; retry?: () => void }) => (
  <div className="error-box" role="alert"><b>Something went wrong.</b> {msg} {retry && <button className="link" onClick={retry}>Retry</button>}</div>
);
export const Field = ({ label, children, full, hint }: { label: string; children: ReactNode; full?: boolean; hint?: string }) => (
  <label className={`field ${full ? "full" : ""}`}><span>{label}</span>{children}{hint && <small className="muted">{hint}</small>}</label>
);
export function Select<T extends string>({ value, onChange, options, name, label }: { value: T; onChange: (v: T) => void; options: (T | [T, string])[]; name?: string; label?: string }) {
  return <select name={name} aria-label={label} value={value} onChange={(e) => onChange(e.target.value as T)}>{options.map((o) => { const [v, l] = Array.isArray(o) ? o : [o, title(o)]; return <option key={v} value={v}>{l}</option>; })}</select>;
}

// ---------------------------------------------------------------- toasts & dialogs
type Toast = { id: number; msg: string; tone: "good" | "bad" };
type DialogReq = { kind: "confirm" | "prompt"; title: string; body?: string; confirmLabel?: string; danger?: boolean; resolve: (v: any) => void };
const Ctx = createContext<{ notify: (m: string, t?: "good" | "bad") => void; confirm: (o: Omit<DialogReq, "resolve" | "kind">) => Promise<boolean>; prompt: (o: Omit<DialogReq, "resolve" | "kind">) => Promise<string | null> }>(null!);
export const useUi = () => useContext(Ctx);

export function UiProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dialog, setDialog] = useState<DialogReq | null>(null);
  const [text, setText] = useState("");
  const notify = useCallback((msg: string, t: "good" | "bad" = "good") => {
    const id = Date.now() + Math.random();
    setToasts((x) => [...x, { id, msg, tone: t }]);
    setTimeout(() => setToasts((x) => x.filter((y) => y.id !== id)), t === "bad" ? 7000 : 4000);
  }, []);
  const confirm = useCallback((o: any) => new Promise<boolean>((resolve) => setDialog({ ...o, kind: "confirm", resolve })), []);
  const prompt = useCallback((o: any) => { setText(""); return new Promise<string | null>((resolve) => setDialog({ ...o, kind: "prompt", resolve })); }, []);
  const close = (v: any) => { dialog?.resolve(v); setDialog(null); };
  return (
    <Ctx.Provider value={{ notify, confirm, prompt }}>
      {children}
      <div className="toasts" aria-live="polite">{toasts.map((t) => <div key={t.id} className={`toast ${t.tone}`}>{t.msg}</div>)}</div>
      {dialog && (
        <div className="modal-back" onClick={() => close(dialog.kind === "confirm" ? false : null)}>
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="shared-dialog-title" onClick={(e) => e.stopPropagation()}>
            <h2 className="dialog-heading" id="shared-dialog-title">{dialog.title}</h2>
            {dialog.body && <p className="muted">{dialog.body}</p>}
            {dialog.kind === "prompt" && <textarea aria-label="Reason" autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Reason" maxLength={500} />}
            <div className="row gap end">
              <button className="ghost" onClick={() => close(dialog.kind === "confirm" ? false : null)}>Cancel</button>
              <button className={dialog.danger ? "danger" : "primary"} disabled={dialog.kind === "prompt" && !text.trim()}
                onClick={() => close(dialog.kind === "confirm" ? true : text.trim())}>{dialog.confirmLabel || "Confirm"}</button>
            </div>
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}

/** Run an action with busy state, success toast and error toast. */
export function useAction() {
  const { notify } = useUi();
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (fn: () => Promise<unknown>, ok?: string) => {
    setBusy(true);
    try { await fn(); if (ok) notify(ok); return true; }
    catch (e: any) { notify(e.message, "bad"); return false; }
    finally { setBusy(false); }
  }, [notify]);
  return { busy, run };
}
