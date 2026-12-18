import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../App";
import PatientChart, { BoardPatient, FlagChips, NewsBadge, Sparkline } from "../clinical";
import { Bar, ErrorBox, Loading, num, useApi } from "../ui";

type Board = {
  me: { staff_id: number | null; name: string; kind: string | null }; scope: "mine" | "ward"; kind: "general" | "icu";
  shift: { name: string; start: string; end: string };
  ward: { staffed: number; occupied: number; reserved: number; available: number; rate: number | null; nurses_on_shift: number; admissions_today: number; discharges_today: number; waiting_ed: number; patients_per_nurse: number | null };
  totals: { patients: number; meds_due: number; meds_overdue: number; news2_high: number; obs_overdue: number; new_orders: number; results: number };
  patients: BoardPatient[];
};
const SEV_ORDER: Record<string, number> = { critical: 4, high: 3, medium: 2, info: 1, ok: 0 };

export default function ShiftBoard() {
  const { user } = useAuth();
  const [scope, setScope] = useState<"mine" | "ward">((user.role === "nurse" && !["head_nurse", "director_of_nursing"].includes(user.position || "")) || user.role === "clinician" ? "mine" : "ward");
  const [kind, setKind] = useState<"general" | "icu" | "">("");
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "attention">("all");
  const { data, error, reload } = useApi<Board>(`/ward/board?scope=${scope}${kind ? `&kind=${kind}` : ""}`, [], 30000);
  const [sel, setSel] = useState<string | null>(null);
  const list = useMemo(() => (data?.patients || []).filter((p) =>
    (filter === "all" || SEV_ORDER[p.severity] >= 2) &&
    (!q || `${p.full_name} ${p.mrn} ${p.bed} ${p.diagnosis}`.toLowerCase().includes(q.toLowerCase()))), [data, q, filter]);
  useEffect(() => {
    if (!data) return;
    setSel(current => current && data.patients.some(p => p.id === current) ? current : scope === "mine" ? data.patients[0]?.id ?? null : null);
  }, [data, scope]);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading what="Loading shift board" />;
  const t = data.totals, w = data.ward;
  const feed = data.patients.flatMap((p) => p.alerts.map((a) => ({ ...a, p }))).sort((a, b) => SEV_ORDER[b.severity] - SEV_ORDER[a.severity]).slice(0, 40);
  const kpi = (v: number, l: string, tone = "") => <div className={`kpi ${v > 0 ? tone : ""}`}><div className="v">{v}</div><div className="l">{l}</div></div>;
  return (
    <div className="stack" data-ward-board="ready" data-ward-scope={data.scope}>
      <div className="shift-head">
        <div className="shift-title"><span className="live" /><div><h2 className="h2">{data.shift.name} shift · {data.kind === "icu" ? "Intensive care unit" : "General ward"}</h2>
          <div className="small muted">{data.shift.start}–{data.shift.end} · {data.me.name}{scope === "mine" ? ` · ${t.patients} assigned patients` : ` · ${t.patients} patients on unit`}</div></div></div>
        <div className="row gap wrap">
          <div className="seg">{data.me.staff_id && <button className={scope === "mine" ? "active" : ""} onClick={() => { if (scope !== "mine") setSel(null); setScope("mine"); setKind(""); }}>My patients</button>}<button className={scope === "ward" ? "active" : ""} onClick={() => { if (scope !== "ward") setSel(null); setScope("ward"); }}>Whole unit</button></div>
          {((user.role === "clinician" && user.position === "consultant") || (user.role === "nurse" && user.position === "director_of_nursing" && scope === "ward")) && <div className="seg"><button className={data.kind === "general" ? "active" : ""} onClick={() => { if (data.kind !== "general") setSel(null); setKind("general"); }}>Ward</button><button className={data.kind === "icu" ? "active" : ""} onClick={() => { if (data.kind !== "icu") setSel(null); setKind("icu"); }}>ICU</button></div>}
          {user.role === "nurse" && <Link className="btn primary" to="/patients?new=1">Register patient</Link>}
        </div>
      </div>
      <div className="kpis">
        {kpi(t.patients, scope === "mine" ? "My patients" : "Patients", "")}
        {kpi(t.meds_due, "Meds due now", "info")}{kpi(t.meds_overdue, "Meds overdue", "bad")}
        {kpi(t.news2_high, "NEWS2 ≥ 5", "bad")}{kpi(t.obs_overdue, "Obs overdue", "warn")}
        {kpi(t.new_orders, "New orders", "info")}{kpi(t.results, "Results to review", "warn")}
      </div>
      <div className="board">
        <div className="stack tight">
          <div className="row gap"><div className="search-box" style={{ flex: 1 }}><input aria-label="Search ward worklist" placeholder="Search name, MRN, bed" value={q} onChange={(e) => setQ(e.target.value)} /></div>
            <div className="seg"><button className={filter === "all" ? "active" : ""} onClick={() => setFilter("all")}>All</button><button className={filter === "attention" ? "active" : ""} onClick={() => setFilter("attention")}>Needs attention</button></div></div>
          <div className="patient-worklist" role="group" aria-label="Patient worklist">
            {list.length === 0 && <div className="card muted small">{scope === "mine" ? "No patients assigned to you." : "No patients."}</div>}
            {list.map((p) => (
              <button key={p.id} aria-pressed={sel === p.id} className={`pcard sev-${p.severity} ${sel === p.id ? "selected" : ""}`} onClick={() => setSel(p.id)}>
                <div className="top"><span className="row gap"><span className="bedno">{p.bed || "—"}</span><span className="name">{p.full_name}</span></span><NewsBadge v={p.vitals} /></div>
                <div className="dx">{p.age == null ? "Unit overview · restricted chart" : `${p.age} y ${p.sex[0]} · ${p.diagnosis || "—"}`}</div>
                <div className="meta"><FlagChips f={p.flags} allergies={p.allergies} /><Sparkline values={p.trend.map((x) => x.news2)} w={64} h={20} /></div>
                {p.alerts.length > 0 && <div className="issues">{p.alerts.slice(0, 3).map((a, i) => <span key={i} className={`issue ${a.severity}`}>{a.text}</span>)}</div>}
              </button>
            ))}
          </div>
        </div>
        <div data-ward-chart="panel">{sel ? data.patients.find(p=>p.id===sel)?.chart_access === false ? <div className="card muted">This patient is not assigned to you. Contact the charge nurse for a care assignment.</div> : <PatientChart key={sel} pid={sel} onChange={reload} /> : <div className="card muted">Select a patient.</div>}</div>
        <div className="side-col">
          <section className="card">
            <div className="card-head" style={{ marginBottom: 6 }}><h3>Alerts</h3><span className={`count ${feed.some((f) => f.severity === "critical") ? "bad" : feed.length ? "warn" : ""}`}>{feed.length}</span></div>
            <div className="feed">
              {feed.length === 0 && <span className="small muted">No active alerts.</span>}
              {feed.map((f, i) => <button key={i} className="feed-item" onClick={() => setSel(f.p.id)}><span className={`dot ${f.severity}`} /><span className="small"><b>{f.p.bed} · {f.p.full_name}</b><br />{f.text}</span></button>)}
            </div>
          </section>
          <section className="card stack tight">
            <h3>{data.kind === "icu" ? "ICU" : "Ward"} overview</h3>
            <div className="row between small"><span>Occupancy</span><b>{w.occupied} / {w.staffed} ({num(w.rate)}%)</b></div>
            <Bar rate={w.rate} />
            <div className="grid g2 small">
              <div><div className="muted xs">Staffed capacity headroom</div><b>{w.available}</b></div>
              <div><div className="muted xs">Reserved</div><b>{w.reserved}</b></div>
              <div><div className="muted xs">Admissions today</div><b>{w.admissions_today}</b></div>
              <div><div className="muted xs">Discharges today</div><b>{w.discharges_today}</b></div>
              <div><div className="muted xs">Nurses on shift</div><b>{w.nurses_on_shift}</b></div>
              <div><div className="muted xs">Patients / nurse</div><b>{w.patients_per_nurse ?? "—"}</b></div>
            </div>
            <div className="row between small"><span>Waiting in emergency</span><Link to="/patients?status=waiting"><b>{w.waiting_ed}</b> →</Link></div>
          </section>
        </div>
      </div>
    </div>
  );
}
