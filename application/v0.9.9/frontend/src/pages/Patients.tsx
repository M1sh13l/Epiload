import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../App";
import type { PatientRow } from "../types";
import { Card, ErrorBox, Field, Level, Loading, Select, Table, ago, title, useAction, useApi } from "../ui";

export function patientStage(p: PatientRow) {
  if (p.transfer) return `Transfer ${p.transfer.state}`;
  if (p.status === "admitted" && p.cleared) return "Admitted · cleared for transfer";
  if (p.status !== "waiting") return title(p.status);
  if (!p.assessment_id) return "Awaiting assessment";
  if (p.awaiting_confirmation) return "Awaiting clinician confirmation";
  if (p.cleared) return "Cleared for transfer";
  return "Confirmed · awaiting decision";
}

const TABS: [string, string][] = [["", "All current"], ["waiting", "Emergency"], ["admitted", "Inpatients"], ["in_transit", "In transfer"], ["discharged", "Outpatients & discharged"]];

export default function Patients() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState<string>(params.get("status") || "");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const pageSize = 50;
  const [scope,setScope] = useState<"mine"|"unit">("mine");
  const path = `/patients?limit=1000&include_census=true&scope=${scope}${status ? `&status=${status}` : ""}${q ? `&q=${encodeURIComponent(q)}` : ""}`;
  const { data, error, loading, reload } = useApi<{ total: number; patients: PatientRow[]; seed_census_admitted: number }>(path, [], 20000);
  const canRegister = (user.permissions || []).includes("patient.register");
  useEffect(() => setPage(0), [path]);
  const visiblePage = Math.min(page, Math.max(0, Math.ceil((data?.patients.length || 0) / pageSize) - 1));
  const adding = params.get("new") === "1";
  return (
    <div className="stack">
      <div className="row between wrap">
        <div className="seg big">{TABS.map(([k, l]) => <button key={k} className={status === k ? "active" : ""} onClick={() => setStatus(k)}>{l}</button>)}</div>
        <div className="row gap">
          {user.role === "nurse" && (user.position || "staff_nurse") === "staff_nurse" && <Select label="Patient scope" value={scope} onChange={v=>setScope(v as "mine"|"unit")} options={[["mine","My patients + ED"],["unit","My unit + ED"]]}/>}
          <input aria-label="Search patients" className="search" placeholder={user.role === "coordinator" || user.role === "manager" ? "Search case ID or MRN" : "Search name, MRN or ID"} value={q} onChange={(e) => setQ(e.target.value)} />
          {canRegister && <button className="primary" onClick={() => setParams({ new: "1" })}>＋ Add patient</button>}
        </div>
      </div>
      {error ? <ErrorBox msg={error} retry={reload} /> : loading && !data ? <Loading /> : (
        <div className="card flush">
          <Table head={["Patient", "Age · sex", "Problem", "Where", "Triage level", "Status", "Since", ""]} empty="No patients match."
            rows={data!.patients.slice(visiblePage * pageSize, (visiblePage + 1) * pageSize).map((p) => [
              p.chart_access === false ? <span>{p.full_name || p.id}</span> : <Link to={`/patients/${p.id}`} className="strong">{p.full_name || p.id}<div className="muted xs">MRN {p.mrn}</div></Link>,
              p.age == null ? "—" : `${p.age} · ${p.sex[0]}`, <span className="small">{(p.diagnosis || "—").slice(0, 70)}</span>,
              <span className="small">{p.bed ? `Bed ${p.bed}` : p.status === "waiting" ? "Emergency dept." : p.status === "discharged" ? "Not in hospital" : p.department_kind ? title(p.department_kind) : "—"}</span>,
              p.confirmed_level ? <Level n={p.confirmed_level} /> : (p as any).safety_level ? <span title="Model 1 safety pre-check, awaiting physician"><Level n={(p as any).safety_level} /> <span className="xs bad-text">unconfirmed</span></span> : p.suggested_level ? <Level n={p.suggested_level} ai /> : <span className="muted small">{p.status === "waiting" ? "Not triaged" : "—"}</span>,
              <span className="small">{patientStage(p)}</span>,
              <span className="small muted">{ago(p.admitted_at || p.created_at)}</span>,
              p.chart_access === false ? <span className="muted small">Assignment required</span> : <Link className="btn secondary sm" to={`/patients/${p.id}`}>Open</Link>,
            ])} />
          <div className="row gap wrap directory-pagination"><button className="secondary sm" disabled={visiblePage === 0} onClick={() => setPage(visiblePage - 1)}>Previous</button><span className="small">Page {visiblePage + 1} of {Math.max(1, Math.ceil(data!.patients.length / pageSize))} · {data!.patients.length} loaded</span><button className="secondary sm" disabled={(visiblePage + 1) * pageSize >= data!.patients.length} onClick={() => setPage(visiblePage + 1)}>Next</button></div>
          {data!.total > data!.patients.length && <p className="muted small" style={{ padding: "0 16px 12px" }}>Showing {data!.patients.length} of {data!.total}. Use search to narrow.</p>}
        </div>
      )}
      {canRegister && adding && (
        <div className="modal-back" onClick={() => setParams({})}>
          <div className="modal xwide" role="dialog" aria-modal="true" aria-label="Register synthetic patient" onClick={(e) => e.stopPropagation()}>
            <RegisterCard open onClose={() => setParams({})} />
          </div>
        </div>
      )}
    </div>
  );
}

const ID_HELP: Record<string, [string, string]> = {
  national_id: ["Saudi National ID", "10 digits starting with 1 (citizens). The last digit is a check digit."],
  iqama: ["Iqama (resident ID)", "10 digits starting with 2 (residents). The last digit is a check digit."],
  gcc_id: ["GCC national ID", "8–15 digits, from another Gulf country"],
  passport: ["Passport", "5–12 letters or digits (visitors, pilgrims)"],
  unidentified: ["Unidentified (emergency)", "No ID available now; add it later. Use for unconscious or unknown patients."],
};
function testId(first: "1" | "2") {
  const body = [Number(first), ...Array.from({ length: 8 }, () => Math.floor(Math.random() * 10))];
  const t = body.reduce((a, d, i) => a + (i % 2 === 0 ? Math.floor((d * 2) / 10) + ((d * 2) % 10) : d), 0);
  return body.join("") + String((10 - (t % 10)) % 10);
}

function RegisterCard({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { network } = useAuth();
  const hosted = network?.hosted_demo === true;
  const [f, setF] = useState({ full_name: "", id_type: "national_id", id_number: "", nationality: "Saudi", date_of_birth: "", sex: "Female", phone: "",
    blood_type: "unknown", pregnancy_status: "unknown", gestation_weeks: "", gravida: "", para: "", abortions: "", breastfeeding: false,
    allergies: "", emergency_contact: "", emergency_phone: "", encounter: "emergency" });
  const { busy, run } = useAction();
  const nav = useNavigate();
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const n = (v: string) => (v === "" ? null : Number(v));
  const female = f.sex === "Female";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = {
      full_name: f.full_name, id_type: f.id_type, id_number: f.id_type === "unidentified" ? null : f.id_number.trim(), nationality: f.nationality || null,
      date_of_birth: f.date_of_birth, sex: f.sex, phone: f.phone || null, blood_type: f.blood_type, allergies: f.allergies.trim(),
      emergency_contact: f.emergency_contact || null, emergency_phone: f.emergency_phone || null,
      encounter: f.encounter, pregnancy_status: female ? f.pregnancy_status : "not_applicable", gestation_weeks: female && f.pregnancy_status === "pregnant" ? n(f.gestation_weeks) : null,
      gravida: female ? n(f.gravida) : null, para: female ? n(f.para) : null, abortions: female ? n(f.abortions) : null, breastfeeding: female && f.breastfeeding,
    };
    if (hosted) Object.assign(body, { full_name: "Demo Patient", id_type: "unidentified", id_number: null, nationality: null, phone: null, emergency_contact: null, emergency_phone: null });
    let id = "";
    if (await run(async () => { id = (await api<{ id: string }>("/patients", "POST", body)).id; },
      f.encounter === "clinic" ? "Patient registered. Book the clinic appointment." : "Patient registered. Enter vital signs and run the triage assessment."))
      nav(f.encounter === "clinic" ? `/outpatients?book=${id}` : `/patients/${id}`);
  };
  const [label, help] = ID_HELP[f.id_type];
  return (
    <Card title="Add patient" className={open ? "flush-card" : ""} actions={<button className="ghost sm" onClick={onClose}>Close</button>}>
      <form onSubmit={submit} className="stack tight">
        <div className="row gap wrap"><span className="eyebrow">Visit</span>
          <div className="seg"><button type="button" className={f.encounter === "emergency" ? "active" : ""} onClick={() => setF({ ...f, encounter: "emergency" })}>Emergency (triage now)</button>
            <button type="button" className={f.encounter === "clinic" ? "active" : ""} onClick={() => setF({ ...f, encounter: "clinic" })}>Clinic appointment</button></div></div>
        <div className="eyebrow">Identity</div>
        <div className="form-grid">
          {hosted ? <div className="callout small">A fictional patient alias will be generated. No real identity or contact details.</div> : <>
          <Field label="Full name" hint="Fictional name only"><input required minLength={3} value={f.full_name} onChange={set("full_name")} /></Field>
          <Field label="ID type"><Select value={f.id_type} onChange={(v) => setF({ ...f, id_type: v, nationality: v === "national_id" ? "Saudi" : f.nationality === "Saudi" ? "" : f.nationality })}
            options={Object.entries(ID_HELP).map(([k, [l]]) => [k, l] as [string, string])} /></Field>
          {f.id_type !== "unidentified" && <Field label={label} hint={help}>
            <input required value={f.id_number} maxLength={f.id_type === "national_id" || f.id_type === "iqama" ? 10 : 15}
              inputMode={f.id_type === "passport" ? "text" : "numeric"} onChange={(e) => setF({ ...f, id_number: f.id_type === "passport" ? e.target.value.toUpperCase() : e.target.value.replace(/\D/g, "") })} />
            {(f.id_type === "national_id" || f.id_type === "iqama") && <button type="button" className="link xs" style={{ alignSelf: "flex-start" }} onClick={() => setF({ ...f, id_number: testId(f.id_type === "national_id" ? "1" : "2") })}>Fill a valid test number</button>}
          </Field>}
          {f.id_type === "unidentified" && <div className="callout small">{help}</div>}
          <Field label="Nationality"><input value={f.nationality} onChange={set("nationality")} placeholder="e.g. Saudi, Egyptian" /></Field>
          </>}
          <Field label="Date of birth" hint="Fictional date only"><input type="date" required value={f.date_of_birth} onChange={set("date_of_birth")} /></Field>
          <Field label="Sex"><Select value={f.sex} onChange={(v) => setF({ ...f, sex: v })} options={["Female", "Male"]} /></Field>
          {!hosted && <Field label="Mobile"><input inputMode="tel" value={f.phone} onChange={set("phone")} placeholder="05XXXXXXXX" /></Field>}
        </div>
        <div className="eyebrow">Clinical safety</div>
        <div className="form-grid">
          <Field label="Blood group" hint="Needed before any transfusion"><Select value={f.blood_type} onChange={(v) => setF({ ...f, blood_type: v })}
            options={[["unknown", "Not known yet"], "O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"] as any} /></Field>
          <Field label="Allergies"><input value={f.allergies} onChange={set("allergies")} placeholder="Unknown if blank; NKDA only if confirmed" /></Field>
          {female && <>
            <Field label="Pregnancy"><Select value={f.pregnancy_status} onChange={(v) => setF({ ...f, pregnancy_status: v })}
              options={[["unknown", "Unknown / not asked"], ["not_pregnant", "Not pregnant"], ["pregnant", "Pregnant"], ["postpartum", "Postpartum (≤ 6 weeks)"]]} /></Field>
            {f.pregnancy_status === "pregnant" && <Field label="Gestation (weeks)"><input type="number" required min={1} max={44} value={f.gestation_weeks} onChange={set("gestation_weeks")} /></Field>}
            <Field label="Gravida" hint="Times pregnant"><input type="number" min={0} max={20} value={f.gravida} onChange={set("gravida")} /></Field>
            <Field label="Para" hint="Births"><input type="number" min={0} max={20} value={f.para} onChange={set("para")} /></Field>
            <Field label="Miscarriages / abortions"><input type="number" min={0} max={20} value={f.abortions} onChange={set("abortions")} /></Field>
            <label className="check"><input type="checkbox" checked={f.breastfeeding} onChange={(e) => setF({ ...f, breastfeeding: e.target.checked })} /> Breastfeeding</label>
          </>}
        </div>
        {!hosted && <div className="eyebrow">Emergency contact</div>}
        <div className="form-grid">
          {!hosted && <> <Field label="Name and relation"><input value={f.emergency_contact} onChange={set("emergency_contact")} placeholder="e.g. Saad Al-Otaibi (husband)" /></Field>
          <Field label="Mobile"><input inputMode="tel" value={f.emergency_phone} onChange={set("emergency_phone")} placeholder="05XXXXXXXX" /></Field>
          </>}
          <div className="row end-items"><button className="primary" disabled={busy}>{f.encounter === "clinic" ? "Register & book →" : "Register & triage →"}</button></div>
        </div>
      </form>
    </Card>
  );
}
