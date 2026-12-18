import { FormEvent, useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import { Card, ErrorBox, Field, Loading, Select, Table, Tabs, Tag, ago, useAction, useApi, useUi } from "../ui";
import { Code, CODE_LABEL, dLabel, Legend, monthLabel, MonthNav, REQUEST_LABEL, RosterGrid, RosterTable, StaffingSummary, ScheduleRequest, shiftMonth, StaffBrief, todayIso } from "../schedule";
import type { Profile } from "./MySchedule";

type StaffRow = { id: number; code: string; display_name: string; role: string; department: string | null; on_shift: boolean; active: boolean;
  employee_no: string | null; job_title: string | null; email: string | null; phone: string | null; nationality: string | null; license_expiry: string | null; position: string | null };
export const POSITION_LABEL: Record<string, string> = { staff_nurse: "Staff Nurse", charge_nurse: "Charge Nurse", head_nurse: "Head Nurse", director_of_nursing: "Director of Nursing",
  resident: "Resident", specialist: "Specialist", consultant: "Consultant" };
function allowedPositions(role: string, position: string | null | undefined, target: StaffRow): string[] {
  if (target.role === "physician") return role === "manager" || role === "admin" ? ["resident", "specialist", "consultant"] : [];
  if (target.role !== "nurse") return [];
  if (role === "admin") return ["staff_nurse", "charge_nurse", "head_nurse", "director_of_nursing"];
  if (position === "director_of_nursing") return ["staff_nurse", "charge_nurse", "head_nurse"];
  if (position === "head_nurse") return ["staff_nurse", "charge_nurse"];
  return [];
}
export type AcctReq = { username: string; display_name: string; role: string; hospital_id: string; approval_status: string; created_at: string; reset_requested_at: string | null; staff: Profile | null };

export default function StaffSchedules() {
  const [tab, setTab] = useState<"directory" | "accounts">("directory");
  const accts = useApi<AcctReq[]>("/accounts/requests", [], 30000);
  const n = (v?: number) => (v ? <span className="count info">{v}</span> : null);
  return (
    <div className="stack">
      <div className="callout small">Nursing staff, rosters and schedule requests are managed by the head nurses and the director of nursing. Here you manage physicians and other staff records, grades and sign-in requests.</div>
      <Tabs value={tab} onChange={setTab} items={[["directory", "Physicians & other staff"], ["accounts", <>Sign-in requests {n(accts.data?.length)}</>]]} />
      {tab === "directory" && <Directory initialRole="physician" />}
      {tab === "accounts" && <Accounts data={accts.data} error={accts.error} reload={accts.reload} />}
    </div>
  );
}

export function Requests({ onChanged }: { onChanged: () => void }) {
  const [status, setStatus] = useState("pending");
  const { data, error, reload } = useApi<ScheduleRequest[]>(`/schedule/requests?status=${status}`, []);
  const { run } = useAction();
  const { prompt } = useUi();
  const decide = async (r: ScheduleRequest, decision: "approve" | "reject") => {
    let note = "";
    if (decision === "reject") { const x = await prompt({ title: `Decline ${REQUEST_LABEL[r.kind].toLowerCase()} for ${r.staff.name}?`, body: "The nurse sees this reason.", confirmLabel: "Decline", danger: true }); if (x === null) return; note = x; }
    if (await run(() => api(`/schedule/requests/${r.id}/decide`, "POST", { decision, note }), decision === "approve" ? "Approved · roster updated" : "Request declined")) { reload(); onChanged(); }
  };
  return (
    <Card title="Schedule requests" actions={<Select label="Request status" value={status} onChange={setStatus} options={[["pending", "Pending"], ["approved", "Approved"], ["rejected", "Declined"], ["all", "All"]]} />}>
      {error ? <ErrorBox msg={error} retry={reload} /> : !data ? <Loading /> : (
        <Table head={["Nurse", "Unit", "Request", "Dates", "Details", "Submitted", status === "pending" ? "" : "Status"]} empty="No requests here."
          rows={data.map((r) => [
            <div><b>{r.staff.name}</b><div className="muted xs">{r.staff.job_title} · {r.staff.employee_no}</div></div>,
            r.department === "icu" ? "ICU" : "Ward", <b>{REQUEST_LABEL[r.kind]}</b>,
            r.kind === "monthly_preference" ? monthLabel(r.start_day.slice(0, 7)) : r.start_day === r.end_day ? dLabel(r.start_day) : `${dLabel(r.start_day)} – ${dLabel(r.end_day)}`,
            <span className="small">{[r.requested_code ? `Wants ${CODE_LABEL[r.requested_code as Code] || r.requested_code}` : "", r.swap_with ? `with ${r.swap_with.name}` : "", r.note].filter(Boolean).join(" · ") || "—"}</span>,
            <span className="muted small">{ago(r.created_at)}</span>,
            r.status === "pending" ? <div className="row gap"><button className="success sm" onClick={() => decide(r, "approve")}>Approve</button><button className="danger sm" onClick={() => decide(r, "reject")}>Decline</button></div>
              : <span><Tag v={r.status} />{r.decision_note && <div className="muted xs">{r.decision_note}</div>}</span>,
          ])} />
      )}
    </Card>
  );
}

export function Roster({ fixedKind }: { fixedKind?: "general" | "icu" }) {
  const [kind, setKind] = useState<"general" | "icu">(fixedKind || "general");
  const thisMonth = todayIso().slice(0, 7);
  const [month, setMonth] = useState(thisMonth);
  const { data, error, reload } = useApi<RosterGrid>(`/schedule/unit?kind=${kind}&month=${month}`, []);
  const [cell, setCell] = useState<{ s: StaffBrief; day: string; code: Code | null } | null>(null);
  const { run, busy } = useAction();
  const save = async (code: Code) => {
    if (!cell) return;
    if (await run(() => api("/schedule/roster", "PUT", { staff_id: cell.s.id, day: cell.day, code }), `${cell.s.name}: ${CODE_LABEL[code]} on ${dLabel(cell.day)}`)) { setCell(null); reload(); }
  };
  return (
    <Card title="Unit roster" sub="Click a future cell to change it. Changes to today update the live duty board and staffed beds."
      actions={<>
        {!fixedKind && <div className="seg"><button className={kind === "general" ? "active" : ""} onClick={() => setKind("general")}>Ward</button><button className={kind === "icu" ? "active" : ""} onClick={() => setKind("icu")}>ICU</button></div>}
        <MonthNav month={month} onChange={setMonth} min={thisMonth} max={shiftMonth(thisMonth, 1)} />
      </>}>
      {error ? <ErrorBox msg={error} retry={reload} /> : !data ? <Loading /> : <><StaffingSummary grid={data} /><RosterTable grid={data} onCell={(s, day, code) => setCell({ s, day, code })} /><Legend /></>}
      {cell && (
        <div className="modal-back" onClick={() => setCell(null)}>
          <div className="modal" role="dialog" aria-modal="true" aria-label="Change scheduled shift" onClick={(e) => e.stopPropagation()}>
            <h2 className="dialog-heading">{cell.s.name}</h2>
            <p className="muted">{dLabel(cell.day, { weekday: "long", day: "numeric", month: "long" })} · currently {cell.code ? CODE_LABEL[cell.code] : "not rostered"}</p>
            <div className="row wrap">{(["D", "N", "OFF", "AL"] as Code[]).map((c) => <button key={c} disabled={busy || c === cell.code} className={c === "D" || c === "N" ? "secondary" : "ghost"} onClick={() => save(c)}>{CODE_LABEL[c]}</button>)}</div>
            <div className="row end"><button className="ghost" onClick={() => setCell(null)}>Close</button></div>
          </div>
        </div>
      )}
    </Card>
  );
}

export function Directory({ initialRole = "nurse", lockRole, unit }: { initialRole?: string; lockRole?: boolean; unit?: string | null }) {
  const { user } = useAuth();
  const { data, error, reload } = useApi<StaffRow[]>(`/hospitals/${user.hospital_id}/staff`, []);
  const [q, setQ] = useState("");
  const [role, setRole] = useState(initialRole);
  const [open, setOpen] = useState<number | null>(null);
  const [promo, setPromo] = useState<StaffRow | null>(null);
  const rows = useMemo(() => (data || []).filter((x) => (!role || x.role === role) && (!unit || x.department === unit)
    && (!q || `${x.display_name} ${x.employee_no} ${x.email} ${x.job_title}`.toLowerCase().includes(q.toLowerCase()))), [data, q, role, unit]);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  const soon = (d: string | null) => d && (new Date(d).getTime() - Date.now()) / 864e5 < 90;
  return (
    <Card title="Staff directory" sub={`${rows.length} shown${unit ? ` · ${unit === "icu" ? "ICU" : "ward"} only` : ""}`} actions={<>
      <input aria-label="Search staff directory" className="search" placeholder="Search name, ID, e-mail" value={q} onChange={(e) => setQ(e.target.value)} />
      {!lockRole && <Select label="Staff role filter" value={role} onChange={setRole} options={[["nurse", "Nurses"], ["physician", "Physicians"], ["", "All roles"]]} />}
    </>}>
      {!data ? <Loading /> : (
        <Table head={["Name", "Staff ID", "Position", "Unit", "Contact", "Licence", "Status", ""]} empty="No staff match."
          rows={rows.map((x) => [
            <b>{x.display_name}</b>, x.employee_no || "—",
            <span className="small">{x.position ? <span className={`tag ${["head_nurse", "director_of_nursing", "consultant"].includes(x.position) ? "info" : x.position === "charge_nurse" ? "orange" : "neutral"}`}>{POSITION_LABEL[x.position]}</span> : null}<div className="muted xs">{x.job_title}</div></span>,
            x.department === "icu" ? "ICU" : x.department ? "Ward" : "Hospital-wide",
            <span className="small">{x.email}<div className="muted xs">{x.phone}</div></span>,
            x.license_expiry ? <span className="small">{dLabel(x.license_expiry, { day: "numeric", month: "short", year: "numeric" })}{soon(x.license_expiry) && <> <Tag v="renewal due" t="warn" /></>}</span> : "—",
            <Tag v={!x.active ? "inactive" : x.on_shift ? "on shift" : "off shift"} />,
            <div className="row gap"><button className="secondary sm" onClick={() => setOpen(x.id)}>Edit</button>
              {allowedPositions(user.role, user.position, x).length > 0 && <button className="ghost sm" onClick={() => setPromo(x)}>Position</button>}</div>,
          ])} />
      )}
      {open !== null && <EditStaff id={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); reload(); }} />}
      {promo && <Promote x={promo} options={allowedPositions(user.role, user.position, promo)} onClose={() => setPromo(null)} onSaved={() => { setPromo(null); reload(); }} />}
    </Card>
  );
}

function Promote({ x, options, onClose, onSaved }: { x: StaffRow; options: string[]; onClose: () => void; onSaved: () => void }) {
  const [pos, setPos] = useState(x.position || options[0]);
  const [dept, setDept] = useState<string>(x.department || "general");
  const [note, setNote] = useState("");
  const { run, busy } = useAction();
  const save = async () => {
    if (await run(() => api(`/staff/${x.id}/position`, "POST", { position: pos, department: pos === "director_of_nursing" ? null : dept, note }),
      `${x.display_name} is now ${POSITION_LABEL[pos]}`)) onSaved();
  };
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Review staff request" onClick={(e) => e.stopPropagation()}>
        <h2 className="dialog-heading">Change position · {x.display_name}</h2>
        <p className="muted small">Currently {x.position ? POSITION_LABEL[x.position] : "—"}. Access changes immediately: e.g. charge nurses can assign patients, head nurses run their unit's roster and requests.</p>
        <div className="form-grid">
          <Field label="New position"><Select value={pos} onChange={setPos} options={options.map((o) => [o, POSITION_LABEL[o]] as [string, string])} /></Field>
          {x.role === "nurse" && pos !== "director_of_nursing" && <Field label="Unit"><Select value={dept} onChange={setDept} options={[["general", "Medical ward"], ["icu", "ICU"]]} /></Field>}
          <Field label="Note (e.g. effective date, reason)" full><input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
        <div className="row end"><button className="ghost" onClick={onClose}>Cancel</button><button className="primary" disabled={busy || pos === x.position} onClick={save}>Save position</button></div>
      </div>
    </div>
  );
}

function EditStaff({ id, onClose, onSaved }: { id: number; onClose: () => void; onSaved: () => void }) {
  const { data, error } = useApi<Profile>(`/staff/${id}/profile`, []);
  const [f, setF] = useState<Record<string, string> | null>(null);
  const { run, busy } = useAction();
  if (data && !f) setF({ display_name: data.display_name, employee_no: data.employee_no || "", email: data.email || "", phone: data.phone || "", gender: data.gender || "Female",
    nationality: data.nationality || "", job_title: data.job_title || "", license_no: data.license_no || "", license_expiry: data.license_expiry || "", hire_date: data.hire_date || "",
    certifications: data.certifications.join(", ") });
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body: any = Object.fromEntries(Object.entries(f!).filter(([k, v]) => k !== "certifications" && v !== ""));
    body.certifications = f!.certifications.split(",").map((x) => x.trim()).filter(Boolean);
    if (await run(() => api(`/staff/${id}/profile`, "PATCH", body), "Staff record updated")) onSaved();
  };
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f!, [k]: e.target.value });
  return (
    <div className="modal-back" onClick={onClose}>
      <div className="modal wide" role="dialog" aria-modal="true" aria-label="Staff account details" onClick={(e) => e.stopPropagation()}>
        <h2 className="dialog-heading">Edit staff record</h2>
        {error ? <ErrorBox msg={error} /> : !f ? <Loading /> : (
          <form onSubmit={save}>
            <div className="form-grid">
              <Field label="Full name"><input required minLength={2} value={f.display_name} onChange={set("display_name")} /></Field>
              <Field label="Staff ID"><input required value={f.employee_no} onChange={set("employee_no")} /></Field>
              <Field label="Job title"><input value={f.job_title} onChange={set("job_title")} /></Field>
              <Field label="Work e-mail"><input type="email" value={f.email} onChange={set("email")} /></Field>
              <Field label="Mobile"><input value={f.phone} onChange={set("phone")} /></Field>
              <Field label="Gender"><Select value={f.gender} onChange={(v) => setF({ ...f, gender: v })} options={["Female", "Male"]} /></Field>
              <Field label="Nationality"><input value={f.nationality} onChange={set("nationality")} /></Field>
              <Field label="SCFHS licence no."><input value={f.license_no} onChange={set("license_no")} /></Field>
              <Field label="Licence expiry"><input type="date" value={f.license_expiry} onChange={set("license_expiry")} /></Field>
              <Field label="Hire date"><input type="date" value={f.hire_date} onChange={set("hire_date")} /></Field>
              <Field label="Certifications" full hint="Comma-separated, e.g. BLS, ACLS"><input value={f.certifications} onChange={set("certifications")} /></Field>
            </div>
            {data?.account && <p className="muted small">Sign-in account: <b>{data.account.username}</b> · name and e-mail changes apply to it immediately.</p>}
            <div className="row end"><button type="button" className="ghost" onClick={onClose}>Cancel</button><button className="primary" disabled={busy}>Save changes</button></div>
          </form>
        )}
      </div>
    </div>
  );
}

export function Accounts({ data, error, reload }: { data: AcctReq[] | null; error: string | null; reload: () => void }) {
  const { run } = useAction();
  const { prompt, confirm } = useUi();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const decide = async (a: AcctReq, decision: "approve" | "reject") => {
    if (decision === "reject" && !(await confirm({ title: `Decline account for ${a.display_name}?`, confirmLabel: "Decline", danger: true }))) return;
    if (await run(() => api(`/accounts/${a.username}/decide`, "POST", { decision }), decision === "approve" ? "Account approved" : "Account declined")) reload();
  };
  const reset = async (a: AcctReq) => {
    const pw = await prompt({ title: `Temporary password for ${a.display_name}`, body: "At least 10 characters with upper- and lower-case letters and a digit. Give it to the staff member in person; they must change it at sign-in.", confirmLabel: "Set password" });
    if (pw && await run(() => api(`/accounts/${a.username}/reset`, "POST", { temporary_password: pw }), "Temporary password set")) reload();
  };
  return (
    <Card title="Sign-in requests" sub="New staff accounts and forgotten-password requests for your hospital.">
      <Table head={["Staff member", "Staff ID", "Role", "Request", "When", ""]} empty="No pending sign-in requests."
        rows={data.map((a) => [
          <div><b>{a.display_name}</b><div className="muted xs">{a.staff?.job_title}{a.staff?.department ? ` · ${a.staff.department === "icu" ? "ICU" : "Ward"}` : ""}{a.staff?.email ? ` · ${a.staff.email}` : ""}</div></div>,
          a.staff?.employee_no || a.username, a.role === "clinician" ? "Clinician" : a.role[0].toUpperCase() + a.role.slice(1),
          a.approval_status === "pending" ? <Tag v="new account" t="info" /> : <Tag v="password reset" t="warn" />,
          <span className="muted small">{ago(a.approval_status === "pending" ? a.created_at : a.reset_requested_at)}</span>,
          a.approval_status === "pending"
            ? <div className="row gap"><button className="success sm" onClick={() => decide(a, "approve")}>Approve</button><button className="danger sm" onClick={() => decide(a, "reject")}>Decline</button></div>
            : <button className="secondary sm" onClick={() => reset(a)}>Set temporary password</button>,
        ])} />
    </Card>
  );
}
