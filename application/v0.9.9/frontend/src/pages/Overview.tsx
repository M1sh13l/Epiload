import { ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../App";
import { MapLegend, MiniBars, NetworkMap, worstLevel } from "../charts";
import type { Dept, Hospital, PatientRow, Transfer } from "../types";
import { ago, Bar, Card, Level, Metric, num, Table, Tag, title, useAction, useApi, useUi } from "../ui";

export function DeptCard({ d }: { d: Dept }) {
  const st = d.stale ? "Needs verification" : d.actual_status === "critical_actual" ? "Full" : d.actual_status === "high_actual" ? "High occupancy" : "Available";
  return (
    <div className="dept-card">
      <div className="row between"><h2 className="dept-heading">{d.kind === "icu" ? "ICU" : "General ward"}</h2><Tag v={st} /></div>
      <div className="big-num">{d.stale ? "Paused" : d.available}<span>admission-ready beds</span></div>
      <Bar rate={d.rate} />
      <div className="row between small"><span>{d.occupied} occupied · {d.reserved} reserved · {d.staffed} staffed</span><b>{d.rate === null ? "—" : num(d.rate) + "%"}</b></div>
      <div className="muted small">{d.free_physical} physical vacancies{d.stale ? " · verification required" : ""} · {d.nurses_on_shift} nurses on shift{d.kind === "icu" ? ` · ${d.isolation_free} isolation beds free` : ""} · updated {ago(d.verified_at)}</div>
    </div>
  );
}

export default function Overview() {
  const { user, network } = useAuth();
  const own = network!.hospitals.find((h) => h.id === user.hospital_id);
  if (!own) return <NetworkOverview hospitals={network!.hospitals} />;
  return (
    <div className="stack">
      <StaleNotice h={own} />
      {user.role === "clinician" && <ClinicianHome h={own} />}
      {user.role === "coordinator" && <CoordinatorHome h={own} />}
      {user.role === "manager" && <ManagerHome h={own} />}
    </div>
  );
}

function StaleNotice({ h }: { h: Hospital }) {
  const { user, refreshNetwork } = useAuth();
  const { confirm } = useUi();
  const { busy, run } = useAction();
  if (!Object.values(h.departments).some((d) => d.stale)) return null;
  return (
    <div className="callout warn row between wrap">
      <span><b>Bed counts need confirmation.</b> Admissions and incoming transfers are paused until they are confirmed.</span>
      {user.role === "manager" ? <button className="primary" disabled={busy} onClick={async () => {
        if (await confirm({ title: "Confirm current bed counts?", confirmLabel: "Confirm" })) { await run(() => api(`/hospitals/${h.id}/verify-capacity`, "POST"), "Bed counts confirmed."); refreshNetwork(); }
      }}>Confirm bed counts</button> : <span className="small">Contact your hospital manager.</span>}
    </div>
  );
}

const Beds = ({ h }: { h: Hospital }) => <div className="grid g2">{(["general", "icu"] as const).map((k) => <DeptCard key={k} d={h.departments[k]} />)}</div>;

function PatientList({ rows, empty, extra }: { rows: PatientRow[]; empty: string; extra?: (p: PatientRow) => ReactNode }) {
  return <Table dense empty={empty} head={["Patient", "Age / sex", "Triage", "Status", "Since", ""]} rows={rows.map((p) => [
    <b>{p.id}</b>, p.age == null ? "Restricted" : `${p.age} · ${p.sex?.[0] || "—"}`, p.confirmed_level ? <Level n={p.confirmed_level} /> : <Level n={p.suggested_level} ai />,
    extra ? extra(p) : <Tag v={p.status} />, <span className="small">{ago(p.created_at)}</span>, <Link className="btn secondary sm" to={`/patients/${p.id}`}>Open</Link>])} />;
}

function usePatients() {
  return useApi<{ patients: PatientRow[]; total: number }>("/patients?limit=500", [], 20000).data?.patients || [];
}
function useTransfers() {
  return useApi<Transfer[]>("/transfers?active_only=true", [], 15000).data || [];
}

function ClinicianHome({ h }: { h: Hospital }) {
  const ps = usePatients();
  const ts = useTransfers();
  const toConfirm = ps.filter((p) => p.awaiting_confirmation);
  const toClear = ps.filter((p) => p.confirmed_level && !p.cleared && !p.transfer && p.status === "waiting");
  const rechecks = ts.filter((t) => t.origin === h.id && t.state === "accepted" && !t.recheck_current);
  return (
    <>
      <div className="grid g4">
        <Metric label="Awaiting your confirmation" value={toConfirm.length} t={toConfirm.length ? "warn" : ""} />
        <Metric label="Predeparture rechecks" value={rechecks.length} t={rechecks.length ? "warn" : ""} />
        <Metric label="Admitted" value={ps.filter((p) => p.status === "admitted").length} />
        <Metric label="ICU staffed headroom" value={h.departments.icu.available} t={h.departments.icu.available === 0 ? "bad" : ""} />
      </div>
      <Card title="Assessments awaiting confirmation"><PatientList rows={toConfirm} empty="Nothing to confirm." extra={() => <Tag v="Awaiting confirmation" />} /></Card>
      {rechecks.length > 0 && <Card title="Transfers awaiting your recheck" actions={<Link className="btn secondary sm" to="/transfers">Open transfers</Link>}>
        <Table dense head={["Transfer", "Patient", "To", "Reserved until"]} rows={rechecks.map((t) => [t.id, t.patient_id, t.destination_name, t.reserved_until ? new Date(t.reserved_until).toLocaleTimeString([], { timeStyle: "short" }) : "—"])} /></Card>}
      <Card title="Confirmed — decide admission or transfer"><PatientList rows={toClear} empty="No patients waiting for a decision." extra={() => <Tag v="Confirmed" />} /></Card>
    </>
  );
}

function CoordinatorHome({ h }: { h: Hospital }) {
  const ps = usePatients();
  const ts = useTransfers();
  const incoming = ts.filter((t) => t.destination === h.id && (t.state === "requested" || t.state === "in_transit"));
  const outgoing = ts.filter((t) => t.origin === h.id && (t.state === "accepted" || (t.state === "arrived" && !t.ambulance_returned)));
  const ready = ps.filter((p) => p.cleared && !p.transfer);
  return (
    <>
      <div className="grid g4">
        <Metric label="Incoming requests" value={incoming.filter((t) => t.state === "requested").length} t={incoming.length ? "warn" : ""} />
        <Metric label="Arriving" value={incoming.filter((t) => t.state === "in_transit").length} />
        <Metric label="Ready to transfer" value={ready.length} />
        <Metric label="Ambulances available" value={h.ambulances.available} sub={`of ${h.ambulances.total}`} />
      </div>
      <Card title="Needs your action" actions={<Link className="btn secondary sm" to="/transfers">All transfers</Link>}>
        <Table dense empty="No transfer actions pending." head={["Transfer", "Route", "Status", "Next step"]} rows={[...incoming, ...outgoing].map((t) => [t.id, `${t.origin_name} → ${t.destination_name}`, <Tag v={t.state} />,
          t.destination === h.id ? (t.state === "requested" ? "Accept or decline" : "Record arrival") : t.state === "accepted" ? (t.recheck_current ? "Record departure" : "Waiting for clinician recheck") : "Record ambulance return"])} />
      </Card>
      <Card title="Patients cleared for transfer"><PatientList rows={ready} empty="No cleared patients." extra={() => <Tag v="Cleared" />} /></Card>
    </>
  );
}

function ManagerHome({ h }: { h: Hospital }) {
  return (
    <>
      {h.alerts && h.alerts.length > 0 && <div className="alert-strip">{h.alerts.map((a) => <div key={a.id} className={`alert-pill ${a.level}`}><Tag v={a.level} /> <b>{title(a.kind)}</b> {a.message}</div>)}</div>}
      <Beds h={h} />
      <div className="grid g4">
        <Metric label="Forecast peak · General" value={h.forecast?.general.peak !== undefined ? num(h.forecast!.general.peak) + "%" : "—"} sub={<Tag v={h.forecast?.general.status || "Unavailable"} />} />
        <Metric label="Forecast peak · ICU" value={h.forecast?.icu.peak !== undefined ? num(h.forecast!.icu.peak) + "%" : "—"} sub={<Tag v={h.forecast?.icu.status || "Unavailable"} />} />
        <Metric label="Ventilators free" value={h.ventilators.available} sub={`${h.ventilators.in_use} in use · ${h.ventilators.maintenance} maintenance`} />
        <Metric label="Ambulances available" value={h.ambulances.available} sub={`of ${h.ambulances.total}`} />
      </div>
      <div className="row gap"><Link className="btn secondary" to="/forecasts">7-day forecasts & ED pressure</Link><Link className="btn secondary" to="/resources">Manage staffing & beds</Link></div>
    </>
  );
}

export function NetworkTable({ hospitals }: { hospitals: Hospital[] }) {
  return <Table dense head={["Hospital", "General headroom", "ICU headroom", "Vent.", "ICU peak", "Status"]} rows={hospitals.map((h) => [
    h.short_name, `${h.departments.general.available} / ${h.departments.general.staffed}`, `${h.departments.icu.available} / ${h.departments.icu.staffed}`, h.ventilators.available,
    h.forecast?.icu.peak !== undefined ? num(h.forecast.icu.peak) + "%" : "—", <StatusTag h={h} />])} />;
}
const StatusTag = ({ h }: { h: Hospital }) => <Tag v={{ critical: "Full", high: "High occupancy", warning: "Forecast warning", stale: "Needs verification", normal: "Normal" }[worstLevel(h)]} />;

function NetworkOverview({ hospitals }: { hospitals: Hospital[] }) {
  const { user, refreshNetwork } = useAuth();
  const [sel, setSel] = useState<string | null>(hospitals[0]?.id ?? null);
  const { confirm } = useUi();
  const { busy, run } = useAction();
  const active = hospitals.filter((h) => h.active);
  const sum = (f: (h: Hospital) => number) => active.reduce((a, h) => a + f(h), 0);
  const s = hospitals.find((h) => h.id === sel);
  const anyStale = active.some((h) => Object.values(h.departments).some((d) => d.stale));
  return (
    <div className="stack">
      {user.role === "admin" && anyStale && <div className="callout warn row between wrap"><span><b>Some hospitals' bed counts need confirmation.</b></span><button className="primary" disabled={busy} onClick={async () => {
        if (await confirm({ title: "Confirm bed counts for all hospitals?", confirmLabel: "Confirm all" })) { await run(() => api("/admin/verify-all", "POST"), "Bed counts confirmed."); refreshNetwork(); }
      }}>Confirm all</button></div>}
      <div className="grid g4">
        <Metric label="Staffed beds" value={num(sum((h) => h.departments.general.staffed + h.departments.icu.staffed), 0)} />
        <Metric label="ICU verified headroom" value={sum((h) => h.departments.icu.stale ? 0 : h.departments.icu.available)} sub={`${sum((h) => h.departments.icu.stale ? h.departments.icu.available : 0)} unverified headroom excluded`} t={sum((h) => h.departments.icu.stale ? 0 : h.departments.icu.available) < 10 ? "warn" : ""} />
        <Metric label="Hospitals at ≥ 90%" value={active.filter((h) => ["critical", "high"].includes(worstLevel(h))).length} />
        <Metric label="Ventilators free" value={sum((h) => h.ventilators.available)} />
      </div>
      <div className="grid map-grid">
        <Card title="Network map"><NetworkMap hospitals={active} selected={sel} onSelect={setSel} /><MapLegend /></Card>
        {s && (
          <Card title={s.name} actions={<StatusTag h={s} />}>
            <div className="grid g2">{(["general", "icu"] as const).map((k) => <div key={k} className="subtle"><div className="row between"><b>{k === "icu" ? "ICU" : "General"}</b><Tag v={s.forecast?.[k].status || "Unavailable"} /></div>
              <div className="big-num sm">{s.departments[k].available}<span>{s.departments[k].stale ? "unverified headroom" : "verified headroom"} of {s.departments[k].staffed} staffed</span></div><Bar rate={s.departments[k].rate} />
              <div className="small muted">Forecast peak {s.forecast?.[k].peak !== undefined ? num(s.forecast[k].peak) + "%" : "—"}</div></div>)}</div>
            <div className="small" style={{ marginTop: 12 }}><b>Specialties:</b> {s.specialties.map(title).join(", ")}</div>
            <div className="small"><b>Ventilators:</b> {s.ventilators.available} free of {s.ventilators.operational} · <b>Ambulances:</b> {s.ambulances.available} of {s.ambulances.total}</div>
            {s.alerts && s.alerts.length > 0 && <div className="alert-strip">{s.alerts.map((a) => <div key={a.id} className={`alert-pill ${a.level}`}><Tag v={a.level} /> {title(a.kind)} — {a.message}</div>)}</div>}
          </Card>
        )}
      </div>
      <Card title="All hospitals"><Table head={["Hospital", "General", "ICU", "ICU trend (14 d)", "Vent. free", "Status"]} rows={active.map((h) => [
        <button className="link" onClick={() => setSel(h.id)}>{h.name}</button>,
        `${h.departments.general.occupied}/${h.departments.general.staffed} (${num(h.departments.general.rate)}%)`,
        `${h.departments.icu.occupied}/${h.departments.icu.staffed} (${num(h.departments.icu.rate)}%)`,
        <Trend hid={h.id} />, h.ventilators.available, <StatusTag h={h} />,
      ])} /></Card>
    </div>
  );
}

function Trend({ hid }: { hid: string }) {
  const { data } = useApi<any>(`/forecasts/${hid}`);
  const v: number[] = data ? data.icu.history.slice(-14).map((x: any) => x.rate ?? 0) : [];
  return v.length ? <MiniBars values={v} /> : <span className="muted">—</span>;
}
