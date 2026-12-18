import { FormEvent, useState } from "react";
import { api } from "../api";
import { RequirePerm, ROLE_LABEL, useAuth } from "../App";
import { Accounts, AcctReq } from "./StaffSchedules";
import { Card, ErrorBox, Field, Loading, Metric, Select, Table, Tabs, Tag, ago, num, title, useAction, useApi, useUi } from "../ui";

const SPECIALTIES = ["general_medicine", "general_surgery", "respiratory", "critical_care", "cardiology", "neurology", "trauma"];

export default function Admin() {
  const [tab, setTab] = useState<"hospitals" | "users" | "settings" | "system">("hospitals");
  return (
    <RequirePerm perm="admin.users">
      <div className="stack">
        <Tabs value={tab} onChange={setTab} items={[["hospitals", "Hospitals"], ["users", "Users"], ["settings", "Settings"], ["system", "System"]]} />
        {tab === "hospitals" && <Hospitals />}
        {tab === "users" && <Users />}
        {tab === "settings" && <Settings />}
        {tab === "system" && <System />}
      </div>
    </RequirePerm>
  );
}

function Hospitals() {
  const { network, refreshNetwork } = useAuth();
  const { busy, run } = useAction();
  const { confirm } = useUi();
  const empty = { id: "", name: "", short_name: "", latitude: "21.55", longitude: "39.20", source_url: "", published_beds: "", general_beds: "60", icu_beds: "10", isolation_beds: "2", general_nurses_on_shift: "12", icu_nurses_on_shift: "5", ventilators: "6", specialties: ["general_medicine", "critical_care"] as string[] };
  const [f, setF] = useState(empty);
  const [open, setOpen] = useState(false);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { ...f, latitude: Number(f.latitude), longitude: Number(f.longitude), published_beds: f.published_beds ? Number(f.published_beds) : null,
      ...Object.fromEntries(["general_beds", "icu_beds", "isolation_beds", "general_nurses_on_shift", "icu_nurses_on_shift", "ventilators"].map((k) => [k, Number((f as any)[k])])) };
    if (await run(() => api("/admin/hospitals", "POST", body), `Hospital ${f.id} created with rooms, beds, roster, ventilators and estimated routes.`)) { setF(empty); setOpen(false); refreshNetwork(); }
  };
  return (
    <div className="stack">
      <Card title="Hospitals in the network" actions={<button className="primary" onClick={() => setOpen(!open)}>{open ? "Close form" : "Add hospital"}</button>}>
        <Table head={["ID", "Hospital", "Location", "Beds (staffed)", "Data origin", "Status", ""]} rows={network!.hospitals.map((h) => [
          h.id, <b>{h.name}</b>, <span className="small">{num(h.latitude, 4)}, {num(h.longitude, 4)}<div className="muted">{h.location_quality}</div></span>,
          `${h.departments.general.staffed} + ${h.departments.icu.staffed} ICU`, <span className="small">{h.data_origin}</span>, <Tag v={h.active ? "Active" : "Inactive"} />,
          <button className="ghost sm" disabled={busy} onClick={async () => {
            if (await confirm({ title: `${h.active ? "Deactivate" : "Reactivate"} ${h.name}?`, body: h.active ? "Inactive hospitals are excluded from destination ranking. Active transfers must be resolved first." : undefined, danger: h.active, confirmLabel: h.active ? "Deactivate" : "Reactivate" }))
              if (await run(() => api(`/admin/hospitals/${h.id}`, "PATCH", { active: !h.active }), "Hospital updated.")) refreshNetwork();
          }}>{h.active ? "Deactivate" : "Reactivate"}</button>,
        ])} />
      </Card>
      {open && <Card title="Add hospital" className="highlight">
        <form onSubmit={submit}><div className="form-grid">
          <Field label="ID (A–Z, 0–9)"><input required pattern="[A-Z0-9]{3,12}" value={f.id} onChange={(e) => setF({ ...f, id: e.target.value.toUpperCase() })} placeholder="JED09" /></Field>
          <Field label="Full name" full><input required minLength={3} value={f.name} onChange={set("name")} /></Field>
          <Field label="Short name"><input required minLength={2} value={f.short_name} onChange={set("short_name")} /></Field>
          <Field label="Latitude"><input required type="number" step="any" value={f.latitude} onChange={set("latitude")} /></Field>
          <Field label="Longitude"><input required type="number" step="any" value={f.longitude} onChange={set("longitude")} /></Field>
          <Field label="Published beds (optional)"><input type="number" min={0} value={f.published_beds} onChange={set("published_beds")} /></Field>
          <Field label="Public source URL (optional)" full><input value={f.source_url} onChange={set("source_url")} /></Field>
          <Field label="General beds"><input type="number" min={0} required value={f.general_beds} onChange={set("general_beds")} /></Field>
          <Field label="ICU beds"><input type="number" min={0} required value={f.icu_beds} onChange={set("icu_beds")} /></Field>
          <Field label="ICU isolation beds"><input type="number" min={0} value={f.isolation_beds} onChange={set("isolation_beds")} /></Field>
          <Field label="General nurses on shift" hint="× 5 beds per nurse"><input type="number" min={0} value={f.general_nurses_on_shift} onChange={set("general_nurses_on_shift")} /></Field>
          <Field label="ICU nurses on shift" hint="× 2 beds per nurse"><input type="number" min={0} value={f.icu_nurses_on_shift} onChange={set("icu_nurses_on_shift")} /></Field>
          <Field label="Ventilators"><input type="number" min={0} value={f.ventilators} onChange={set("ventilators")} /></Field>
        </div>
          <div className="row gap wrap">{SPECIALTIES.map((s) => <label key={s} className="check"><input type="checkbox" checked={f.specialties.includes(s)} onChange={(e) => setF({ ...f, specialties: e.target.checked ? [...f.specialties, s] : f.specialties.filter((x) => x !== s) })} /> {title(s)}</label>)}</div>
          <p className="muted small">Travel times to other hospitals are estimated from the coordinates.</p>
          <div className="row end"><button className="primary" disabled={busy}>Create hospital</button></div>
        </form>
      </Card>}
    </div>
  );
}

function Users() {
  const { network } = useAuth();
  const { data, error, reload } = useApi<any[]>("/admin/users");
  const acct = useApi<AcctReq[]>("/accounts/requests", []);
  const { busy, run } = useAction();
  const { prompt } = useUi();
  const [f, setF] = useState({ username: "", display_name: "", role: "nurse", hospital_id: network!.hospitals[0].id, temporary_password: "", employee_no: "" });
  const [q, setQ] = useState("");
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  const hospitalRole = ["nurse", "clinician", "manager", "coordinator", "bed_manager", "resource_officer", "dispatcher", "transport"].includes(f.role);
  const rows = data.filter((u) => !q || u.username.includes(q.toLowerCase()) || (u.hospital_id || "").toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="stack">
      {(acct.data?.length ?? 0) > 0 && <Accounts data={acct.data} error={acct.error} reload={() => { acct.reload(); reload(); }} />}
      <Card title="Create user">
        <form className="form-grid" onSubmit={async (e) => { e.preventDefault(); if (await run(() => api("/admin/users", "POST", { ...f, hospital_id: hospitalRole ? f.hospital_id : null, employee_no: hospitalRole ? f.employee_no : null }), `User ${f.username} created.`)) { setF({ ...f, username: "", display_name: "", temporary_password: "", employee_no: "" }); reload(); } }}>
          <Field label="Username"><input required pattern="[a-z0-9][a-z0-9._\-]{2,59}" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value.toLowerCase() })} /></Field>
          <Field label="Display name"><input required minLength={2} value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></Field>
          <Field label="Role"><Select value={f.role} onChange={(v) => setF({ ...f, role: v })} options={Object.entries(ROLE_LABEL) as [string, string][]} /></Field>
          {hospitalRole && <Field label="Hospital"><Select value={f.hospital_id} onChange={(v) => setF({ ...f, hospital_id: v })} options={network!.hospitals.map((h) => [h.id, h.short_name] as [string, string])} /></Field>}
          {hospitalRole && <Field label="Employee number" hint="Existing active employee must match hospital and role"><input required value={f.employee_no} onChange={(e)=>setF({...f,employee_no:e.target.value})}/></Field>}
          <Field label="Temporary password" hint="Min. 10 characters, upper/lower case and a digit"><input required type="text" autoComplete="off" value={f.temporary_password} onChange={(e) => setF({ ...f, temporary_password: e.target.value })} /></Field>
          <div className="row end full"><button className="primary" disabled={busy}>Create user</button></div>
        </form>
      </Card>
      <Card title={`Accounts (${data.length})`} actions={<input className="search" placeholder="Filter" value={q} onChange={(e) => setQ(e.target.value)} />}>
        <Table dense head={["Username", "Name", "Role", "Hospital", "Status", "Last sign-in", ""]} rows={rows.map((u) => [
          <b>{u.username}</b>, u.display_name, ROLE_LABEL[u.role], u.hospital_id || "—",
          <span className="row gap"><Tag v={u.active ? "Active" : "Inactive"} />{u.locked && <Tag v="Locked" />}{u.must_change_password && <Tag v="Pending password" t="warn" />}</span>,
          <span className="small">{u.last_login_at ? ago(u.last_login_at) : "never"}</span>,
          <span className="row gap">
            <button className="ghost sm" disabled={busy} onClick={async () => { const p = await prompt({ title: `Reset password for ${u.username}`, body: "Enter a temporary password. The user must change it at next sign-in.", confirmLabel: "Reset" }); if (p && await run(() => api(`/admin/users/${u.username}`, "PATCH", { temporary_password: p }), "Password reset.")) reload(); }}>Reset password</button>
            {u.locked && <button className="ghost sm" disabled={busy} onClick={async () => { if (await run(() => api(`/admin/users/${u.username}`, "PATCH", { unlock: true }), "Unlocked.")) reload(); }}>Unlock</button>}
            <button className="ghost sm" disabled={busy} onClick={async () => { if (await run(() => api(`/admin/users/${u.username}`, "PATCH", { active: !u.active }), u.active ? "Deactivated; sessions ended." : "Reactivated.")) reload(); }}>{u.active ? "Deactivate" : "Reactivate"}</button>
          </span>,
        ])} />
      </Card>
    </div>
  );
}

const SETTING_HELP: Record<string, [string, string]> = {
  stale_hours: ["Capacity verification window (hours)", "After this, counts must be re-verified; forecasts and eligibility are blocked."],
  reservation_ttl_minutes: ["Reservation lifetime (minutes)", "Accepted transfers release their bed, ventilator and ambulance if the patient has not departed."],
  recheck_valid_minutes: ["Predeparture recheck validity (minutes)", "Clinician recheck must be this recent at departure."],
  forecast_refresh_hours: ["Forecast refresh interval (hours)", "Forecasts also refresh after any inventory change."],
  forecast_max_age_hours: ["Maximum forecast age (hours)", "Older cached forecasts are treated as unavailable for ranking."],
  ranking_peak_threshold: ["Ranking peak threshold (%)", "Rule-based ranking penalty = max(0, predicted weekly peak − threshold)."],
  education_slots_per_day: ["Education places per unit per day", "How many nurses on one unit may take an education day on the same date."],
  roster_request_deadline_day: ["Roster preference deadline (day of month)", "Nurses submit next month's preferences up to this day."],
};
function Settings() {
  const { data, error, reload } = useApi<Record<string, number>>("/admin/settings");
  const [v, setV] = useState<Record<string, string>>({});
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  return (
    <Card title="Operational settings">
      <form className="form-grid" onSubmit={async (e) => { e.preventDefault(); if (await run(() => api("/admin/settings", "PUT", Object.fromEntries(Object.entries(v).map(([k, x]) => [k, Number(x)]))), "Settings saved.")) { setV({}); reload(); } }}>
        {Object.entries(data).map(([k, val]) => <Field key={k} label={SETTING_HELP[k]?.[0] || k} hint={SETTING_HELP[k]?.[1]}><input type="number" step="any" value={v[k] ?? String(val)} onChange={(e) => setV({ ...v, [k]: e.target.value })} /></Field>)}
        <div className="row end full"><button className="primary" disabled={busy || !Object.keys(v).length}>Save settings</button></div>
      </form>
    </Card>
  );
}

function System() {
  const { data, error, reload } = useApi<any>("/admin/system", [], 15000);
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  return (
    <div className="stack">
      <div className="grid g4">
        <Metric label="Version" value={data.version} sub={`${title(data.database)} · ${data.timezone}`} />
        <Metric label="Frozen artifacts" value={data.artifacts.ok ? `${data.artifacts.checked}/${data.artifacts.checked}` : "MISMATCH"} sub="SHA-256 verified at start-up" t={data.artifacts.ok ? "" : "bad"} />
        <Metric label="Scheduler" value={data.scheduler.enabled ? "Running" : "Disabled"} sub={data.scheduler.last_tick ? `Last tick ${ago(data.scheduler.last_tick)}` : "No tick yet"} t={data.scheduler.last_error ? "bad" : ""} />
        <Metric label="Today" value={data.today} sub="Platform date (configured time zone)" />
      </div>
      {data.scheduler.last_error && <ErrorBox msg={`Scheduler error: ${data.scheduler.last_error}`} />}
      <Card title="Database contents" actions={<button className="secondary" disabled={busy} onClick={async () => { await run(() => api("/admin/scheduler/run", "POST"), "Scheduler pass completed."); reload(); }}>Run scheduler now</button>}>
        <Table dense head={["Table", "Rows"]} rows={Object.entries(data.counts).map(([k, n]) => [title(k), num(n as number, 0)])} />
        <p className="small muted">Scheduler totals since start: {data.scheduler.ticks} passes · {data.scheduler.forecasts} forecasts · {data.scheduler.expired} reservations expired · {data.scheduler.snapshots} snapshots.</p>
        <p className="small muted">{data.meta.seed_scenario} · seeded {data.meta.seeded_at}</p>
      </Card>
    </div>
  );
}
