import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "./api";
import { useAuth } from "./App";
import { ago, ErrorBox, Field, Level, Loading, Select, Table, Tag, num, title, useAction, useApi, useUi, when } from "./ui";

export type Vitals = {
  hr: number | null; sbp: number | null; dbp: number | null; rr: number | null; spo2: number | null; temp: number | null; on_oxygen: boolean | null;
  consciousness: string; pain: number | null; glucose: number | null; news2: number | null; taken_at: string; recorded_by: string; source: string;
  parts: Record<string, number>; risk: string;
};
export type BoardPatient = {
  chart_access?: boolean;
  id: string; mrn: string; full_name: string; age: number; sex: string; status: string; department_kind: string; diagnosis: string; allergies: string;
  conditions: string[]; bed: string | null; room: string | null; flags: { fall_risk: boolean; allergy: boolean; isolation: boolean; ventilator: boolean; pregnant?: boolean };
  blood_type?: string; pregnancy_status?: string; gestation_weeks?: number | null;
  confirmed_level: number | null; assigned_staff_id: number | null; assigned_nurse: string | null; vitals: Vitals | null;
  trend: { t: string; news2: number | null; hr: number | null; spo2: number | null; sbp: number | null }[]; vitals_due_at: string;
  meds: { due: number; overdue: number }; orders: { new: number; tasks_due: number; tasks_overdue: number }; labs: { unack: number; abnormal: number; critical: number };
  alerts: { severity: string; text: string }[]; severity: string;
};
type Dose = { scheduled_at: string; status: string; recorded_by: string | null; reason: string };
type MarOrder = { id: number; drug: string; dose: string; route: string; frequency_hours: number | null; indication: string; status: string; ordered_by: string; doses: Dose[]; prn_given: Dose[] };
type Chart = {
  patient: BoardPatient & { national_id: string | null; date_of_birth: string | null; source: string; admitted_at: string | null; specialty: string | null;
    id_type: string; id_number: string | null; gravida: number | null; para: number | null; abortions: number | null; breastfeeding: boolean;
    phone: string | null; emergency_contact: string | null; emergency_phone: string | null };
  vitals: Vitals[]; mar: MarOrder[];
  orders: { id: number; category: string; description: string; status: string; ordered_by: string; ordered_at: string; due_at: string | null; acknowledged_by: string | null; completed_by: string | null }[];
  labs: { id: number; test: string; value: number; unit: string; ref_low: number | null; ref_high: number | null; flag: string; resulted_at: string; acknowledged_by: string | null }[];
  io: { entries: { id: number; at: string; direction: string; kind: string; amount_ml: number; recorded_by: string }[]; in_24h: number; out_24h: number };
};

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const dayTime = (iso: string) => new Date(iso).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });

export const NewsBadge = ({ v }: { v: Vitals | null }) =>
  v && v.news2 !== null ? <span className={`news ${v.risk}`} title="NEWS2 early-warning score">NEWS2 {v.news2}</span> : <span className="news incomplete">NEWS2 —</span>;

export function FlagChips({ f, allergies }: { f: BoardPatient["flags"]; allergies?: string }) {
  return (
    <span className="chips">
      {f.allergy && <span className="chip allergy" title={allergies}>ALLERGY</span>}
      {f.fall_risk && <span className="chip fall">FALL RISK</span>}
      {f.isolation && <span className="chip iso">ISOLATION</span>}
      {f.ventilator && <span className="chip vent">VENT</span>}
      {f.pregnant && <span className="chip preg">PREGNANT</span>}
    </span>
  );
}

export function Sparkline({ values, w = 90, h = 26, color = "var(--chart-line)" }: { values: (number | null)[]; w?: number; h?: number; color?: string }) {
  const v = values.filter((x): x is number => x !== null);
  if (v.length < 2) return <svg width={w} height={h} className="spark" />;
  const lo = Math.min(...v), hi = Math.max(...v), r = hi - lo || 1;
  const pts = v.map((x, i) => `${(i * (w - 4)) / (v.length - 1) + 2},${h - 3 - ((x - lo) / r) * (h - 6)}`).join(" ");
  const last = pts.split(" ").pop()!.split(",");
  return <svg width={w} height={h} className="spark" aria-hidden><polyline points={pts} fill="none" style={{ stroke: color }} strokeWidth={1.8} /><circle cx={last[0]} cy={last[1]} r={2.5} style={{ fill: color }} /></svg>;
}

const PARAMS: { key: keyof Vitals; label: string; unit: string; part?: string; fmt?: (v: Vitals) => string }[] = [
  { key: "hr", label: "Heart rate", unit: "bpm", part: "hr" },
  { key: "sbp", label: "Blood pressure", unit: "mmHg", part: "sbp", fmt: (v) => (v.sbp !== null ? `${v.sbp}/${v.dbp ?? "—"}` : "—") },
  { key: "rr", label: "Resp. rate", unit: "/min", part: "rr" },
  { key: "spo2", label: "SpO₂", unit: "%", part: "spo2", fmt: (v) => (v.spo2 !== null ? `${v.spo2}` : "—") },
  { key: "temp", label: "Temperature", unit: "°C", part: "temp" },
  { key: "pain", label: "Pain", unit: "/10" },
  { key: "glucose", label: "Glucose", unit: "mmol/L" },
  { key: "consciousness", label: "ACVPU", unit: "", part: "consciousness", fmt: (v) => title(v.consciousness) },
];

export default function PatientChart({ pid, onChange }: { pid: string; onChange?: () => void }) {
  const { user } = useAuth();
  const { data, error, reload } = useApi<Chart>(`/patients/${pid}/chart`, [pid], 30000);
  const [tab, setTab] = useState<"overview" | "plan" | "vitals" | "mar" | "orders" | "io" | "notes" | "team">("overview");
  const refresh = () => { reload(); onChange?.(); };
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <div className="card"><Loading /></div>;
  const p = data.patient;
  const dueDoses = data.mar.reduce((a, o) => a + o.doses.filter((d) => d.status === "due" || d.status === "overdue").length, 0);
  const newOrders = data.orders.filter((o) => o.status === "new").length + data.labs.filter((l) => !l.acknowledged_by).length;
  return (
    <section className="card stack tight" data-chart-ready="true">
      <div className="chart-head">
        <div className="row gap" style={{ alignItems: "flex-start" }}>
          <div className="avatar" style={{ width: 44, height: 44, fontSize: 15 }}>{p.full_name.split(" ").map((x) => x[0]).slice(0, 2).join("")}</div>
          <div>
            <div className="row gap wrap"><h2 className="h2">{p.full_name}</h2>{p.bed && <span className="bedno-lg tag info">Bed {p.bed}</span>}<NewsBadge v={p.vitals} />
              {p.confirmed_level ? <Level n={p.confirmed_level} /> : (p as any).provisional_level ? <span><Level n={(p as any).provisional_level} /> <span className="xs bad-text">Model 1 pre-check · awaiting physician</span></span> : null}</div>
            <div className="small muted">MRN {p.mrn}{p.id_number ? ` · ${ID_LABEL[p.id_type] || "ID"} ${p.id_number}` : p.id_type === "unidentified" ? " · Unidentified" : ""} · {p.age} y · {p.sex}{p.date_of_birth ? ` · DOB ${p.date_of_birth}` : ""}</div>
            <div className="row gap wrap small" style={{ marginTop: 3 }}>
              <span className={`blood ${p.blood_type === "unknown" ? "unk" : ""}`} title="Blood group">🩸 {p.blood_type === "unknown" ? "Blood group not recorded" : p.blood_type}</span>
              {p.pregnancy_status === "pregnant" && <span className="tag orange">Pregnant · {p.gestation_weeks} wks</span>}
              {p.pregnancy_status === "postpartum" && <span className="tag orange">Postpartum</span>}
              {p.sex === "Female" && p.gravida != null && <span className="muted">G{p.gravida} P{p.para ?? 0}{p.abortions ? ` · ${p.abortions} miscarriage/abortion` : ""}{p.breastfeeding ? " · breastfeeding" : ""}</span>}
            </div>
            <div className="small"><b>Admitting problem:</b> {p.diagnosis || "—"}</div>
            {p.conditions.length > 0 && <div className="small muted">History: {p.conditions.join(", ")}</div>}
          </div>
        </div>
        <div className="stack tight" style={{ alignItems: "flex-end" }}>
          <FlagChips f={p.flags} allergies={p.allergies} />
          <div className="small muted">{(p as any).attending ? `Attending: ${(p as any).attending} · ` : ""}{p.assigned_nurse ? `Nurse: ${p.assigned_nurse}` : "No nurse assigned"}{p.admitted_at ? ` · admitted ${ago(p.admitted_at)}` : ""}</div>
          <Link to={`/patients/${p.id}`} className="small">Open encounter →</Link>
        </div>
      </div>
      <div className={`allergy-banner ${p.flags.allergy ? "" : "none"}`}>{p.flags.allergy ? `⚠ Allergies: ${p.allergies}` : "No known drug allergies"}</div>
      <div className="tabs" role="group" aria-label="Clinical chart sections">
        {([["overview", "Overview", 0], ["plan", "Care plan", 0], ["vitals", "Vitals", 0], ["mar", "Medications", dueDoses], ["orders", "Orders & results", newOrders], ["io", "Intake / output", 0],
          ["notes", "Progress notes", 0], ["team", "Care team", p.alerts.filter((a) => a.text.includes("care team")).length]] as const).map(([k, l, c]) =>
          <button key={k} type="button" aria-pressed={tab === k} className={tab === k ? "active" : ""} onClick={() => setTab(k)}>{l}{c > 0 && <span className="count info">{c}</span>}</button>)}
      </div>
      {tab === "overview" && <Overview c={data} refresh={refresh} />}
      {tab === "vitals" && <VitalsTab c={data} refresh={refresh} />}
      {tab === "mar" && <Mar c={data} refresh={refresh} role={user.role} />}
      {tab === "orders" && <Orders c={data} refresh={refresh} role={user.role} />}
      {tab === "io" && <IO c={data} refresh={refresh} role={user.role} />}
      {tab === "notes" && <Notes pid={p.id} role={user.role} />}
      {tab === "plan" && <CarePlans pid={p.id} role={user.role} onChange={refresh} />}
      {tab === "team" && <CareTeam pid={p.id} role={user.role} onChange={refresh} />}
      {p.pregnancy_status === "pregnant" && tab === "mar" && <div className="callout warn small">Pregnant ({p.gestation_weeks} weeks): teratogenic medicines (statins, warfarin, ACE inhibitors/ARBs, valproate, tetracyclines, methotrexate…) and NSAIDs from 20 weeks are blocked unless the physician documents a justification.</div>}
    </section>
  );
}

function Overview({ c, refresh }: { c: Chart; refresh: () => void }) {
  const v = c.patient.vitals;
  const series = (k: keyof Vitals) => c.vitals.map((x) => (typeof x[k] === "number" ? (x[k] as number) : null));
  const [show, setShow] = useState(false);
  const due = new Date(c.patient.vitals_due_at);
  return (
    <div className="stack tight">
      <div className="row between wrap">
        <div className="small">{v ? <>Last observations {time(v.taken_at)} ({ago(v.taken_at)}) by {v.recorded_by}</> : "No observations recorded"} · next due <b className={due < new Date() ? "bad-text" : ""}>{time(c.patient.vitals_due_at)}</b></div>
        <button className="primary sm" onClick={() => setShow(!show)}>{show ? "Close" : "Record vitals"}</button>
      </div>
      {show && <VitalsForm pid={c.patient.id} done={() => { setShow(false); refresh(); }} />}
      <div className="vtiles">
        {PARAMS.map((pr) => {
          const s = v && pr.part ? v.parts[pr.part] ?? 0 : 0;
          const val = !v ? "—" : pr.fmt ? pr.fmt(v) : v[pr.key] === null || v[pr.key] === undefined ? "—" : String(v[pr.key]);
          return (
            <div key={pr.key} className={`vtile s${s}`}>
              <span className="l">{pr.label}{pr.key === "spo2" && v ? (v.on_oxygen === null ? " · O₂ support unknown" : v.on_oxygen ? " · on O₂" : "") : ""}</span>
              <div className="row between"><span className="v">{val}<span className="u">{val !== "—" ? pr.unit : ""}</span></span>
                {pr.key !== "consciousness" && <Sparkline values={series(pr.key)} w={70} />}</div>
            </div>
          );
        })}
      </div>
      {c.patient.alerts.length > 0 && <div className="stack tight">{c.patient.alerts.map((a, i) => <div key={i} className="row gap small"><span className={`dot ${a.severity}`} />{a.text}</div>)}</div>}
      <NewsTrend c={c} />
    </div>
  );
}

function NewsTrend({ c }: { c: Chart }) {
  const pts = c.vitals.filter((v) => v.news2 !== null);
  if (pts.length < 2) return null;
  const W = 640, H = 120, L = 28, B = 22, max = Math.max(9, ...pts.map((p) => p.news2!));
  const x = (i: number) => L + (i * (W - L - 8)) / (pts.length - 1), y = (n: number) => 8 + (H - B - 8) * (1 - n / max);
  return (
    <div>
      <div className="eyebrow">NEWS2 · last 48 h</div>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img" aria-label="NEWS2 trend">
        <rect x={L} y={y(max)} width={W - L - 8} height={y(7) - y(max)} style={{ fill: "var(--bad-bg)" }} />
        <rect x={L} y={y(7)} width={W - L - 8} height={y(5) - y(7)} style={{ fill: "var(--orange-bg)" }} />
        {[0, 5, 7].map((n) => <text key={n} x={L - 6} y={y(n) + 4} textAnchor="end" className="axis">{n}</text>)}
        <polyline points={pts.map((p, i) => `${x(i)},${y(p.news2!)}`).join(" ")} fill="none" style={{ stroke: "var(--chart-line)" }} strokeWidth={2.2} />
        {pts.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.news2!)} r={3} style={{ fill: p.news2! >= 7 ? "#ef4444" : p.news2! >= 5 ? "#f97316" : "var(--chart-line)" }} />)}
        {pts.map((p, i) => ((i % Math.ceil(pts.length / 8) === 0 && pts.length - 1 - i >= Math.ceil(pts.length / 8) / 2) || i === pts.length - 1) && <text key={"t" + i} x={x(i)} y={H - 6} textAnchor="middle" className="axis">{time(p.taken_at)}</text>)}
      </svg>
    </div>
  );
}

export function VitalsForm({ pid, done }: { pid: string; done: () => void }) {
  const [f, setF] = useState<Record<string, string>>({ hr: "", sbp: "", dbp: "", rr: "", spo2: "", temp: "", pain: "", glucose: "", consciousness: "alert", on_oxygen: "unknown" });
  const { busy, run } = useAction();
  const { notify } = useUi();
  const n = (k: string) => (f[k] === "" ? null : Number(f[k]));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    let res: any;
    if (await run(async () => { res = await api(`/patients/${pid}/vitals`, "POST", { hr: n("hr"), sbp: n("sbp"), dbp: n("dbp"), rr: n("rr"), spo2: n("spo2"), temp: n("temp"), pain: n("pain"), glucose: n("glucose"), consciousness: f.consciousness, on_oxygen: f.on_oxygen === "unknown" ? null : f.on_oxygen === "yes" }); })) {
      notify(res.news2 !== null && res.news2 >= 5 ? `Vitals saved — NEWS2 ${res.news2}: escalate per protocol` : `Vitals saved${res.news2 !== null ? ` — NEWS2 ${res.news2}` : ""}`, res.news2 >= 5 ? "bad" : "good");
      done();
    }
  };
  const box = (k: string, l: string, step = "1") => <Field key={k} label={l}><input type="number" step={step} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>;
  return (
    <form className="drawer-form" onSubmit={submit}>
      <div className="form-grid">
        {box("hr", "Heart rate (bpm)")}{box("sbp", "Systolic (mmHg)")}{box("dbp", "Diastolic (mmHg)")}{box("rr", "Resp. rate (/min)")}{box("spo2", "SpO₂ (%)")}
        {box("temp", "Temperature (°C)", "0.1")}{box("pain", "Pain (0–10)")}{box("glucose", "Glucose (mmol/L)", "0.1")}
        <Field label="Supplemental O₂"><Select value={f.on_oxygen} onChange={(v) => setF({ ...f, on_oxygen: v })} options={[["unknown", "Not recorded"], ["no", "Room air"], ["yes", "On oxygen"]]} /></Field>
        <Field label="ACVPU"><Select value={f.consciousness} onChange={(v) => setF({ ...f, consciousness: v })} options={[["alert", "Alert"], ["confusion", "New confusion"], ["voice", "Voice"], ["pain", "Pain"], ["unresponsive", "Unresponsive"]]} /></Field>
      </div>
      <div className="row end"><button className="primary" disabled={busy}>Save observations</button></div>
    </form>
  );
}

function VitalsTab({ c, refresh }: { c: Chart; refresh: () => void }) {
  const [show, setShow] = useState(false);
  const cols = [...c.vitals].reverse().slice(0, 12);
  const rows: [string, (v: Vitals) => string, string | null][] = [
    ["Heart rate", (v) => v.hr?.toString() ?? "", "hr"], ["BP", (v) => (v.sbp ? `${v.sbp}/${v.dbp ?? ""}` : ""), "sbp"], ["Resp. rate", (v) => v.rr?.toString() ?? "", "rr"],
    ["SpO₂", (v) => (v.spo2 ? `${v.spo2}${v.on_oxygen ? "*" : ""}` : ""), "spo2"], ["Temp °C", (v) => v.temp?.toString() ?? "", "temp"], ["ACVPU", (v) => v.consciousness[0].toUpperCase(), "consciousness"],
    ["Pain", (v) => v.pain?.toString() ?? "", null], ["Glucose", (v) => v.glucose?.toString() ?? "", null], ["NEWS2", (v) => v.news2?.toString() ?? "—", null], ["By", (v) => v.recorded_by, null],
  ];
  return (
    <div className="stack tight">
      <div className="row between"><span className="small muted">Flowsheet · newest first · * on oxygen</span><button className="primary sm" onClick={() => setShow(!show)}>{show ? "Close" : "Record vitals"}</button></div>
      {show && <VitalsForm pid={c.patient.id} done={() => { setShow(false); refresh(); }} />}
      <div className="table-wrap"><table className="dense flowsheet">
        <thead><tr><th>Parameter</th>{cols.map((v) => <th key={v.taken_at}>{dayTime(v.taken_at)}</th>)}</tr></thead>
        <tbody>{rows.map(([l, f, part]) => <tr key={l}><td>{l}</td>{cols.map((v) => {
          const s = part ? v.parts[part] ?? 0 : l === "NEWS2" ? (v.news2 ?? 0) >= 7 ? 3 : (v.news2 ?? 0) >= 5 ? 2 : 0 : 0;
          return <td key={v.taken_at} className={s ? `s${s}` : ""}>{f(v)}</td>;
        })}</tr>)}</tbody>
      </table></div>
    </div>
  );
}

function Mar({ c, refresh, role }: { c: Chart; refresh: () => void; role: string }) {
  const { prompt, confirm } = useUi();
  const { busy, run } = useAction();
  const [add, setAdd] = useState(false);
  const act = async (o: MarOrder, d: Dose | null, action: "given" | "held") => {
    let reason = "";
    if (action === "held") { const r = await prompt({ title: `Hold ${o.drug} ${o.dose}`, body: "Record why this dose is held.", confirmLabel: "Hold dose", danger: true }); if (!r) return; reason = r; }
    else if (!(await confirm({ title: `Give ${o.drug} ${o.dose} ${o.route}?`, body: `${c.patient.full_name} · allergies: ${c.patient.allergies || "not recorded"}${d ? ` · scheduled ${time(d.scheduled_at)}` : " · PRN"}`, confirmLabel: "Confirm given" }))) return;
    if (await run(() => api(`/med-orders/${o.id}/doses`, "POST", { scheduled_at: d?.scheduled_at ?? null, action, reason }), action === "given" ? `${o.drug} recorded as given.` : `${o.drug} dose held.`)) refresh();
  };
  const active = c.mar.filter((o) => o.status === "active");
  return (
    <div className="stack tight">
      {role === "clinician" && <div className="row end" style={{ marginTop: 0 }}><button className="secondary sm" onClick={() => setAdd(!add)}>{add ? "Close" : "New medication order"}</button></div>}
      {add && <MedOrderForm pid={c.patient.id} pregnant={c.patient.pregnancy_status === "pregnant"} done={() => { setAdd(false); refresh(); }} />}
      {active.length === 0 && <p className="muted">No active medication orders.</p>}
      <div>
        {active.map((o) => (
          <div key={o.id} className="mar-row">
            <div>
              <div className="strong">{o.drug} {o.dose} <span className="tag neutral">{o.route}</span></div>
              <div className="small muted">{o.frequency_hours ? `Every ${o.frequency_hours} h` : "PRN"} · {o.indication || "—"} · by {o.ordered_by}</div>
              {role === "clinician" && <button className="link small" disabled={busy} onClick={async () => { if (await confirm({ title: `Stop ${o.drug}?`, danger: true, confirmLabel: "Stop order" })) if (await run(() => api(`/med-orders/${o.id}/stop`, "POST"), "Order stopped.")) refresh(); }}>Stop order</button>}
            </div>
            <div className="doses">
              {o.frequency_hours ? o.doses.map((d) => (
                <span key={d.scheduled_at} className={`dose ${d.status}`} title={d.recorded_by ? `${title(d.status)} by ${d.recorded_by}${d.reason ? ` — ${d.reason}` : ""}` : title(d.status)}>
                  {dayTime(d.scheduled_at)}
                  {role === "nurse" && (d.status === "due" || d.status === "overdue") && <>
                    <button className="xs-btn primary" disabled={busy} onClick={() => act(o, d, "given")}>Give</button>
                    <button className="xs-btn ghost" disabled={busy} onClick={() => act(o, d, "held")}>Hold</button></>}
                </span>
              )) : <>
                {o.prn_given.map((d) => <span key={d.scheduled_at} className="dose given">{dayTime(d.scheduled_at)}</span>)}
                {role === "nurse" && <button className="sm secondary" disabled={busy} onClick={() => act(o, null, "given")}>Give PRN dose</button>}
              </>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function MedOrderForm({ pid, done, pregnant }: { pid: string; done: () => void; pregnant?: boolean }) {
  const [f, setF] = useState({ drug: "", dose: "", route: "PO", frequency: "24", indication: "", why: "" });
  const { busy, run } = useAction();
  return (
    <form className="drawer-form" onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/patients/${pid}/med-orders`, "POST", { drug: f.drug, dose: f.dose, route: f.route, frequency_hours: f.frequency === "prn" ? null : Number(f.frequency), indication: f.indication, pregnancy_override_reason: f.why || null }), "Medication ordered.")) done(); }}>
      <div className="form-grid">
        <Field label="Drug"><input required minLength={2} value={f.drug} onChange={(e) => setF({ ...f, drug: e.target.value })} /></Field>
        <Field label="Dose"><input required value={f.dose} onChange={(e) => setF({ ...f, dose: e.target.value })} placeholder="e.g. 500 mg" /></Field>
        <Field label="Route"><Select value={f.route} onChange={(v) => setF({ ...f, route: v })} options={["PO", "IV", "SC", "IM", "NEB", "INH", "TOP", "PR", "SL"]} /></Field>
        <Field label="Frequency"><Select value={f.frequency} onChange={(v) => setF({ ...f, frequency: v })} options={[["4", "Every 4 h"], ["6", "Every 6 h"], ["8", "Every 8 h"], ["12", "Every 12 h"], ["24", "Once daily"], ["prn", "PRN"]]} /></Field>
        <Field label="Indication"><input value={f.indication} onChange={(e) => setF({ ...f, indication: e.target.value })} /></Field>
        {pregnant && <Field label="Pregnancy justification" full hint="Only needed if the system blocks a medicine to avoid in pregnancy"><input value={f.why} onChange={(e) => setF({ ...f, why: e.target.value })} /></Field>}
      </div>
      <div className="row end"><button className="primary" disabled={busy}>Place order</button></div>
    </form>
  );
}

function Orders({ c, refresh, role }: { c: Chart; refresh: () => void; role: string }) {
  const { busy, run } = useAction();
  const [add, setAdd] = useState(false);
  const [f, setF] = useState({ category: "lab", description: "", due: "60" });
  const open = c.orders.filter((o) => o.status === "new" || o.status === "acknowledged");
  const doneOrders = c.orders.filter((o) => o.status === "completed").slice(-5);
  const now = Date.now();
  return (
    <div className="stack">
      <div>
        <div className="row between"><h3>Orders & tasks</h3>{role === "clinician" && <button className="secondary sm" onClick={() => setAdd(!add)}>{add ? "Close" : "New order"}</button>}</div>
        {add && <form className="drawer-form" style={{ marginTop: 10 }} onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/patients/${c.patient.id}/orders`, "POST", { category: f.category, description: f.description, due_in_minutes: Number(f.due) }), "Order placed.")) { setAdd(false); setF({ ...f, description: "" }); refresh(); } }}>
          <div className="form-grid">
            <Field label="Type"><Select value={f.category} onChange={(v) => setF({ ...f, category: v })} options={[["lab", "Laboratory"], ["imaging", "Imaging"], ["nursing", "Nursing"]]} /></Field>
            <Field label="Order" full><input required minLength={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
            <Field label="Due in"><Select value={f.due} onChange={(v) => setF({ ...f, due: v })} options={[["0", "Now"], ["30", "30 min"], ["60", "1 hour"], ["240", "4 hours"], ["720", "12 hours"]]} /></Field>
          </div>
          <div className="row end"><button className="primary" disabled={busy}>Place order</button></div>
        </form>}
        <Table dense empty="No open orders." head={["Type", "Order", "Due", "Status", ""]} rows={open.map((o) => {
          const overdue = o.due_at && new Date(o.due_at).getTime() < now - 30 * 60000;
          return [<Tag v={title(o.category)} t={o.category === "lab" ? "info" : o.category === "imaging" ? "neutral" : "warn"} />, <span>{o.description}<div className="xs muted">by {o.ordered_by} · {ago(o.ordered_at)}</div></span>,
            o.due_at ? <span className={overdue ? "bad-text strong" : ""}>{dayTime(o.due_at)}</span> : "—", o.status === "new" ? <Tag v="New" t="info" /> : <Tag v="Acknowledged" t="neutral" />,
            <span className="row gap">{o.status === "new" && <button className="xs-btn secondary" disabled={busy} onClick={async () => { if (await run(() => api(`/orders/${o.id}/acknowledge`, "POST"), "Order acknowledged.")) refresh(); }}>Acknowledge</button>}
              {o.category === "nursing" ? <button className="xs-btn success" disabled={busy} onClick={async () => { if (await run(() => api(`/orders/${o.id}/complete`, "POST"), "Marked complete.")) refresh(); }}>Done</button> : null}</span>];
        })} />
        {doneOrders.length > 0 && <div className="xs muted" style={{ marginTop: 6 }}>Recently completed: {doneOrders.map((o) => o.description).join(" · ")}</div>}
      </div>
      <div>
        <h3 style={{ marginBottom: 8 }}>Laboratory results</h3>
        <Table dense empty="No results." head={["Resulted", "Test", "Result", "Reference", ""]} rows={c.labs.slice(0, 30).map((l) => [
          <span className="small">{dayTime(l.resulted_at)}</span>, l.test,
          <span>{num(l.value, 2)} <span className="muted xs">{l.unit}</span> {l.flag && <span className={`lab-flag ${l.flag}`}>{l.flag}</span>}</span>,
          <span className="small muted">{l.ref_low ?? ""}–{l.ref_high ?? ""}</span>,
          l.acknowledged_by ? <span className="xs muted">Seen</span> : <button className="xs-btn secondary" disabled={busy} onClick={async () => { if (await run(() => api(`/labs/${l.id}/acknowledge`, "POST"), `${l.test} acknowledged.`)) refresh(); }}>Acknowledge</button>,
        ])} />
      </div>
    </div>
  );
}

function IO({ c, refresh, role }: { c: Chart; refresh: () => void; role: string }) {
  const [f, setF] = useState({ direction: "in", kind: "Oral", amount: "" });
  const { busy, run } = useAction();
  const bal = c.io.in_24h - c.io.out_24h;
  return (
    <div className="stack tight">
      <div className="io-totals">
        <div className="vtile"><span className="l">Intake 24 h</span><span className="v">{num(c.io.in_24h, 0)}<span className="u">mL</span></span></div>
        <div className="vtile"><span className="l">Output 24 h</span><span className="v">{num(c.io.out_24h, 0)}<span className="u">mL</span></span></div>
        <div className={`vtile ${Math.abs(bal) > 1500 ? "s2" : ""}`}><span className="l">Balance</span><span className="v">{bal > 0 ? "+" : ""}{num(bal, 0)}<span className="u">mL</span></span></div>
      </div>
      {role === "nurse" && <form className="row gap wrap end-items" onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/patients/${c.patient.id}/io`, "POST", { direction: f.direction, kind: f.kind, amount_ml: Number(f.amount) }), "Entry recorded.")) { setF({ ...f, amount: "" }); refresh(); } }}>
        <Field label="Type"><Select value={f.direction} onChange={(v) => setF({ ...f, direction: v, kind: v === "in" ? "Oral" : "Urine" })} options={[["in", "Intake"], ["out", "Output"]]} /></Field>
        <Field label="Source"><Select value={f.kind} onChange={(v) => setF({ ...f, kind: v })} options={f.direction === "in" ? ["Oral", "IV fluid", "Enteral feed", "Blood product"] : ["Urine", "Drain", "Emesis", "Stool"]} /></Field>
        <Field label="Amount (mL)"><input type="number" min={1} max={5000} required value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
        <button className="primary" disabled={busy}>Add</button>
      </form>}
      <Table dense empty="No entries in the last 24 h." head={["Time", "Type", "Source", "Amount", "By"]} rows={c.io.entries.slice(0, 20).map((x) => [dayTime(x.at), x.direction === "in" ? <Tag v="Intake" t="info" /> : <Tag v="Output" t="neutral" />, x.kind, `${x.amount_ml} mL`, <span className="xs muted">{x.recorded_by}</span>])} />
    </div>
  );
}

export { Level, when };

const ID_LABEL: Record<string, string> = { national_id: "NID", iqama: "Iqama", gcc_id: "GCC ID", passport: "Passport" };
const INCIDENTS: [string, string][] = [["fall", "Fall"], ["medication_error", "Medication error"], ["near_miss", "Near miss"], ["pressure_injury", "Pressure injury"],
  ["aggression", "Aggression / violence"], ["equipment_failure", "Equipment failure"], ["iv_complication", "IV / line complication"], ["other", "Other"]];
type Note = { id: number; discipline: "nursing" | "physician"; format?: string; author: string; author_name: string; author_title: string; created_at: string;
  sections: Record<string, string>; incident: boolean; incident_type: string; amends_id: number | null };
const FORMATS: Record<string, { label: string; parts: [string, string, string][] }> = {
  narrative: { label: "Narrative", parts: [["N", "Note", "What happened, what you assessed and did, how the patient responded, and the plan, in plain language"]] },
  soap: { label: "SOAP", parts: [["S", "Subjective", "What the patient says (symptoms, pain, concerns)"], ["O", "Objective", "What you observed and measured (vital signs, examination, results)"],
    ["A", "Assessment", "Your interpretation of the patient's condition"], ["P", "Plan", "What happens next"]] },
  soapi: { label: "SOAPI", parts: [["S", "Subjective", "What the patient says"], ["O", "Objective", "Observations and measurements"], ["A", "Assessment", "Interpretation"],
    ["P", "Plan", "Plan"], ["I", "Intervention", "What was done (medication given, procedures, education)"]] },
  dar: { label: "DAR", parts: [["D", "Data", "What you observed or what happened"], ["A", "Action", "What you did"], ["R", "Response", "How the patient responded"]] },
  pie: { label: "PIE", parts: [["P", "Problem", "The problem being addressed"], ["I", "Intervention", "What was done"], ["E", "Evaluation", "The result"]] },
};

function Notes({ pid, role }: { pid: string; role: string }) {
  const { data, error, reload } = useApi<Note[]>(`/patients/${pid}/notes`, [pid]);
  const mine = role === "clinician" ? "physician" : "nursing";
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Record<string, string>>({});
  const [inc, setInc] = useState(false); const [it, setIt] = useState("");
  const [amend, setAmend] = useState<number | null>(null);
  const [fmt, setFmt] = useState(role === "clinician" ? "soap" : "narrative");
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(() => api(`/patients/${pid}/notes`, "POST", { format: fmt, sections: f, incident: inc, incident_type: inc ? it : "", amends_id: amend }), inc ? "Note saved and incident reported" : "Progress note saved")) {
      setF({}); setInc(false); setIt(""); setAmend(null); setOpen(false); reload();
    }
  };
  const col = (disc: "nursing" | "physician") => (
    <div className="notes-col">
      <h3>{disc === "nursing" ? "Nurse progress notes" : "Physician progress notes"}</h3>
      {data.filter((n) => n.discipline === disc).map((n) => (
        <article key={n.id} className={`note ${n.incident ? "incident" : ""}`}>
          <div className="note-head"><b>{new Date(n.created_at).toLocaleDateString([], { day: "2-digit", month: "2-digit", year: "numeric" })} @ {time(n.created_at)}</b>
            <span className="muted small">{n.author_name}{n.author_title ? ` · ${n.author_title}` : ""}</span></div>
          {n.incident && <div className="tag bad">Incident · {INCIDENTS.find(([k]) => k === n.incident_type)?.[1] || n.incident_type}</div>}
          {n.amends_id && <div className="muted xs">Amends note #{n.amends_id}</div>}
          {(FORMATS[n.format || (disc === "nursing" ? "dar" : "soap")] || FORMATS.narrative).parts.map(([k, l]) => n.sections[k] ? <p key={k}>{k === "N" ? null : <b>{l}: </b>}{n.sections[k]}</p> : null)}
          {n.author_name && disc === mine && <button className="link xs" onClick={() => { setAmend(n.id); setOpen(true); }}>Add correction</button>}
        </article>
      ))}
      {!data.some((n) => n.discipline === disc) && <p className="muted small">No notes yet.</p>}
    </div>
  );
  return (
    <div className="stack tight">
      <div className="row between"><span className="small muted">Notes are permanent and time-stamped; a correction is added as a new note.</span>
        <button className="primary sm" onClick={() => { setOpen(!open); setAmend(null); }}>{open ? "Close" : `New ${mine === "nursing" ? "nursing" : "physician"} note`}</button></div>
      {open && (
        <form className="card subtle-form stack tight" onSubmit={submit}>
          {amend && <div className="callout small">Correction to note #{amend}</div>}
          <div className="row gap wrap"><span className="small strong">Format</span>
            <div className="seg">{Object.entries(FORMATS).map(([k, v]) => <button type="button" key={k} className={fmt === k ? "active" : ""} onClick={() => setFmt(k)}>{v.label}</button>)}</div></div>
          {FORMATS[fmt].parts.map(([k, l, hint]) => <Field key={k + fmt} label={l} hint={hint}><textarea rows={k === "N" ? 6 : 2} maxLength={6000} required={k === "N"} value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>)}
          {<div className="row gap wrap">
            <label className="check"><input type="checkbox" checked={inc} onChange={(e) => setInc(e.target.checked)} /> This note reports an incident</label>
            {inc && <select aria-label="Incident type" required value={it} onChange={(e) => setIt(e.target.value)}><option value="">Incident type…</option>{INCIDENTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>}
          </div>}
          <div className="row end"><button className="primary" disabled={busy}>Save note</button></div>
        </form>
      )}
      <div className="notes-grid">{col("physician")}{col("nursing")}</div>
    </div>
  );
}

type Msg = { id: number; author: string; author_name: string; author_role: "nursing" | "physician"; to_role: string; priority: string; body: string;
  created_at: string; reply_to: number | null; acknowledged_by: string | null; acknowledged_at: string | null };

function CareTeam({ pid, role, onChange }: { pid: string; role: string; onChange: () => void }) {
  const { data, error, reload } = useApi<Msg[]>(`/patients/${pid}/messages`, [pid], 20000);
  const me = role === "clinician" ? "physician" : "nursing";
  const [body, setBody] = useState(""); const [urgent, setUrgent] = useState(false); const [reply, setReply] = useState<Msg | null>(null);
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(() => api(`/patients/${pid}/messages`, "POST", { body, priority: urgent ? "urgent" : "routine", reply_to: reply?.id ?? null }), "Message sent")) {
      setBody(""); setUrgent(false); setReply(null); reload(); onChange();
    }
  };
  const ack = async (m: Msg) => { if (await run(() => api(`/messages/${m.id}/acknowledge`, "POST"), "Acknowledged")) { reload(); onChange(); } };
  return (
    <div className="stack tight">
      <p className="small muted">Messages between the physicians and nurses caring for this patient. They stay in the patient record.</p>
      <div className="thread">
        {data.length === 0 && <p className="muted small">No messages yet.</p>}
        {data.map((m) => {
          const parent = m.reply_to ? data.find((x) => x.id === m.reply_to) : null;
          const toMe = m.author_role !== me && (m.to_role === me || m.to_role === "all");
          return (
            <div key={m.id} className={`msg ${m.author_role === me ? "mine" : ""} ${m.priority}`}>
              <div className="msg-head"><b>{m.author_name}</b><span className="muted xs">{m.author_role === "physician" ? "Physician" : "Nursing"} → {m.to_role === "all" ? "everyone" : m.to_role === "physician" ? "physician" : "nursing"} · {dayTime(m.created_at)}</span>
                {m.priority === "urgent" && <span className="tag bad">URGENT</span>}</div>
              {parent && <div className="quote">↪ {parent.author_name}: {parent.body.slice(0, 90)}{parent.body.length > 90 ? "…" : ""}</div>}
              <div>{m.body}</div>
              <div className="row gap msg-foot">
                {m.acknowledged_at ? <span className="xs good-text">✓ Seen by {m.acknowledged_by} {ago(m.acknowledged_at)}</span>
                  : toMe ? <button className="secondary xs-btn" onClick={() => ack(m)}>Acknowledge</button> : <span className="xs muted">Not yet acknowledged</span>}
                <button className="link xs" onClick={() => setReply(m)}>Reply</button>
              </div>
            </div>
          );
        })}
      </div>
      <form className="stack tight" onSubmit={send}>
        {reply && <div className="callout small row between"><span>Replying to {reply.author_name}</span><button type="button" className="link" onClick={() => setReply(null)}>Cancel</button></div>}
        <textarea required minLength={2} maxLength={2000} value={body} onChange={(e) => setBody(e.target.value)} placeholder={me === "nursing" ? "Message the physician about this patient…" : "Message the nursing team about this patient…"} />
        <div className="row between"><label className="check"><input type="checkbox" checked={urgent} onChange={(e) => setUrgent(e.target.checked)} /> Urgent</label>
          <button className="primary sm" disabled={busy}>Send to {me === "nursing" ? "physician" : "nursing team"}</button></div>
      </form>
    </div>
  );
}

type Plan = { id: number; problem: string; goal: string; status: string; created_by: string; created_at: string; resolved_at: string | null;
  instructions: { text: string; every_hours: number | null; done_count: number; task: { id: number; status: string; due_at: string | null; completed_by: string | null; completed_at: string | null } | null }[] };

function CarePlans({ pid, role, onChange }: { pid: string; role: string; onChange: () => void }) {
  const { data, error, reload } = useApi<Plan[]>(`/patients/${pid}/care-plans`, [pid]);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ problem: "", goal: "", items: [{ text: "", every: "" }] });
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const done = async (taskId: number) => { if (await run(() => api(`/orders/${taskId}/complete`, "POST"), "Recorded as done")) { reload(); onChange(); } };
  const create = async (e: FormEvent) => {
    e.preventDefault();
    const body = { problem: f.problem, goal: f.goal, instructions: f.items.filter((i) => i.text.trim()).map((i) => ({ text: i.text.trim(), every_hours: i.every ? Number(i.every) : null })) };
    if (await run(() => api(`/patients/${pid}/care-plans`, "POST", body), "Care plan sent to the nursing team")) { setOpen(false); setF({ problem: "", goal: "", items: [{ text: "", every: "" }] }); reload(); onChange(); }
  };
  const resolve = async (id: number) => { if (await run(() => api(`/care-plans/${id}/resolve`, "POST"), "Plan resolved")) { reload(); onChange(); } };
  return (
    <div className="stack tight">
      <div className="row between"><span className="small muted">{role === "clinician" ? "Write the plan for each problem; each instruction becomes a task on the nurse's board." : "The physician's plan. Tick each instruction when done; repeating ones come back when next due."}</span>
        {role === "clinician" && <button className="primary sm" onClick={() => setOpen(!open)}>{open ? "Close" : "New care plan"}</button>}</div>
      {open && (
        <form className="card subtle-form stack tight" onSubmit={create}>
          <div className="form-grid">
            <Field label="Problem"><input required minLength={3} value={f.problem} onChange={(e) => setF({ ...f, problem: e.target.value })} placeholder="e.g. Community-acquired pneumonia" /></Field>
            <Field label="Goal"><input value={f.goal} onChange={(e) => setF({ ...f, goal: e.target.value })} placeholder="e.g. SpO₂ ≥ 94% on room air" /></Field>
          </div>
          <div className="eyebrow">Instructions for nursing</div>
          {f.items.map((it, i) => (
            <div key={i} className="row gap">
              <input style={{ flex: 1 }} value={it.text} onChange={(e) => { const items = [...f.items]; items[i] = { ...it, text: e.target.value }; setF({ ...f, items }); }} placeholder="e.g. Neuro observations, turn patient, strict fluid balance…" />
              <select aria-label="Care plan frequency" value={it.every} onChange={(e) => { const items = [...f.items]; items[i] = { ...it, every: e.target.value }; setF({ ...f, items }); }}>
                <option value="">Once</option>{[1, 2, 4, 6, 8, 12, 24].map((h) => <option key={h} value={h}>Every {h} h</option>)}
              </select>
            </div>
          ))}
          <div className="row between"><button type="button" className="link" onClick={() => setF({ ...f, items: [...f.items, { text: "", every: "" }] })}>+ Add instruction</button>
            <button className="primary" disabled={busy}>Send plan to nursing</button></div>
        </form>
      )}
      {data.length === 0 && <p className="muted small">No care plan yet.</p>}
      {data.map((c) => (
        <div key={c.id} className={`note ${c.status === "resolved" ? "" : ""}`}>
          <div className="note-head"><b>{c.problem}</b><span className="muted small">{c.created_by} · {dayTime(c.created_at)} · <Tag v={c.status} /></span></div>
          {c.goal && <p><b>Goal:</b> {c.goal}</p>}
          <Table dense head={["Instruction", "How often", "Next due", "Done", ""]} rows={c.instructions.map((i) => [
            i.text, i.every_hours ? `Every ${i.every_hours} h` : "Once", i.task?.due_at && ["new", "acknowledged"].includes(i.task.status) ? dayTime(i.task.due_at) : "—",
            i.done_count ? `${i.done_count}×${i.task?.completed_by ? ` · last by ${i.task.completed_by}` : ""}` : "—",
            role === "nurse" && c.status === "active" && i.task && ["new", "acknowledged"].includes(i.task.status) ? <button className="success xs-btn" disabled={busy} onClick={() => done(i.task!.id)}>Done</button> : null])} />
          {role === "clinician" && c.status === "active" && <div className="row end"><button className="ghost sm" onClick={() => resolve(c.id)}>Mark problem resolved</button></div>}
        </div>
      ))}
    </div>
  );
}
