import { FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../App";
import { VitalsForm } from "../clinical";
import { Card, ErrorBox, Field, Loading, Select, Table, useAction, useApi, useUi } from "../ui";

type Appt = { id: number; patient_id: string; patient: string; mrn: string; age: number; sex: string; clinic: string; physician: string | null;
  physician_staff_id: number | null; start_at: string; reason: string; status: string; outcome: string; pregnant: boolean; allergies: string; blood_type: string; patient_status: string };
const STATUS: Record<string, [string, string]> = { booked: ["Booked", "neutral"], arrived: ["Checked in", "info"], in_consultation: ["With physician", "warn"],
  completed: ["Completed", "good"], no_show: ["Did not attend", "bad"], cancelled: ["Cancelled", "neutral"] };

export default function Outpatients() {
  const { user } = useAuth();
  const doc = user.role === "clinician";
  const [params, setParams] = useSearchParams();
  const [mine, setMine] = useState(doc);
  const [clinic, setClinic] = useState("");
  const [day, setDay] = useState(todayLocal());
  const { data, error, reload } = useApi<{ day: string; appointments: Appt[]; counts: Record<string, number> }>(`/outpatients?mine=${mine}&day=${day}`, [day, mine], 30000);
  const booking = params.get("book");
  const [vit, setVit] = useState<string | null>(null);
  const { busy, run } = useAction();
  const { prompt } = useUi();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading what="Loading clinics" />;
  const clinics = Array.from(new Set(data.appointments.map((a) => a.clinic)));
  const rows = data.appointments.filter((a) => !clinic || a.clinic === clinic);
  const act = async (a: Appt, action: string) => {
    let outcome = "";
    if (action === "complete" || action === "refer_ed") {
      const r = await prompt({ title: action === "complete" ? "Consultation outcome" : "Reason for referral to the emergency department", confirmLabel: action === "complete" ? "Complete" : "Refer to ED", danger: action === "refer_ed" });
      if (r === null) return; outcome = r;
    }
    if (await run(() => api(`/appointments/${a.id}`, "POST", { action, outcome }), action === "refer_ed" ? "Referred: the patient is now in the emergency queue for triage" : "Updated")) reload();
  };
  const c = data.counts;
  return (
    <div className="stack">
      <div className="stat-row">
        {[["Booked", c.booked], ["Checked in", c.arrived], ["With physician", c.in_consultation], ["Completed", c.completed], ["Did not attend", c.no_show]].map(([l, v]) =>
          <div key={l as string} className="stat"><div className="stat-l">{l}</div><div className="stat-v">{v ?? 0}</div></div>)}
      </div>
      <Card title={`Outpatient clinics · ${new Date(data.day + "T00:00:00").toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" })}`}
        sub="Nurses check patients in and record vital signs; the physician sees the patient, completes the visit or refers to the emergency department (which starts triage with Model 1)."
        actions={<>
          <input type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
          <Select label="Clinic filter" value={clinic} onChange={setClinic} options={[["", "All clinics"], ...clinics.map((x) => [x, x] as [string, string])]} />
          <button className="primary" onClick={() => setParams({ book: "" })}>＋ Book appointment</button>
          {doc && <label className="check"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> My clinic only</label>}
        </>}>
        <Table head={["Time", "Patient", "Clinic", "Physician", "Reason", "Status", ""]} empty="No appointments."
          rows={rows.flatMap((a) => {
            const row = [
              <b>{new Date(a.start_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</b>,
              <div><b>{a.patient}</b><div className="muted xs">MRN {a.mrn} · {a.age} y {a.sex[0]}{a.pregnant ? " · pregnant" : ""}{a.allergies && a.allergies !== "NKDA" ? ` · allergy: ${a.allergies}` : ""}</div></div>,
              <span className="small">{a.clinic}</span>, <span className="small">{a.physician || "—"}</span>, <span className="small">{a.reason}</span>,
              <span><span className={`tag ${STATUS[a.status][1]}`}>{STATUS[a.status][0]}</span>{a.outcome && <div className="muted xs">{a.outcome}</div>}</span>,
              <div className="row gap">
                {a.status === "booked" && <><button className="secondary sm" disabled={busy} onClick={() => act(a, "arrive")}>Check in</button><button className="ghost sm" disabled={busy} onClick={() => act(a, "no_show")}>No-show</button></>}
                {["arrived", "in_consultation"].includes(a.status) && <button className="ghost sm" onClick={() => setVit(vit === a.patient_id ? null : a.patient_id)}>Vitals</button>}
                {doc && (a.physician_staff_id === user.staff_id || user.position === "consultant") && a.status === "arrived" && <button className="primary sm" disabled={busy} onClick={() => act(a, "start")}>Start visit</button>}
                {doc && (a.physician_staff_id === user.staff_id || user.position === "consultant") && a.status === "in_consultation" && <><button className="success sm" disabled={busy} onClick={() => act(a, "complete")}>Complete</button><button className="danger sm" disabled={busy} onClick={() => act(a, "refer_ed")}>Refer to ED</button></>}
                {a.patient_status === "waiting" && <a className="btn secondary sm" href={`/patients/${a.patient_id}`}>Open (ED)</a>}
              </div>,
            ];
            return [row];
          })} />
        {booking !== null && <Book pid={booking || null} onClose={() => setParams({})} onDone={(d) => { setParams({}); setDay(d); reload(); }} />}
        {vit && <div className="card" style={{ marginTop: 10 }}><h3>Clinic vital signs · {data.appointments.find((a) => a.patient_id === vit)?.patient}</h3><VitalsForm pid={vit} done={() => { setVit(null); reload(); }} /></div>}
      </Card>
    </div>
  );
}

const todayLocal = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

function Book({ pid, onClose, onDone }: { pid: string | null; onClose: () => void; onDone: (day: string) => void }) {
  const [q, setQ] = useState("");
  const [patient, setPatient] = useState<{ id: string; full_name: string; mrn: string } | null>(null);
  const pre = useApi<{ id: string; full_name: string; mrn: string }>(pid ? `/patients/${pid}` : null, [pid]);
  const found = useApi<{ patients: { id: string; full_name: string; mrn: string; age: number; sex: string }[] }>(!pid && q.length >= 2 ? `/patients?status=all&include_census=true&limit=10&q=${encodeURIComponent(q)}` : null, [q]);
  const [f, setF] = useState({ clinic: "", physician: "", day: todayLocal(), time: "", reason: "" });
  const opts = useApi<{ clinics: string[]; physicians: { id: number; name: string; title: string }[]; slots: string[]; taken: string[] }>(
    `/clinics?day=${f.day}${f.physician ? `&physician_staff_id=${f.physician}` : ""}`, [f.day, f.physician]);
  const { busy, run } = useAction();
  const who = patient || (pid ? pre.data : null);
  const now = new Date();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!who || !f.time) return;
    if (await run(() => api("/appointments", "POST", { patient_id: who.id, clinic: f.clinic, physician_staff_id: Number(f.physician), day: f.day, time: f.time, reason: f.reason }),
      `Booked ${f.day} ${f.time}`)) onDone(f.day);
  };
  return (
    <div className="modal-back" onClick={onClose}>
      <form className="modal wide" role="dialog" aria-modal="true" aria-label="Book outpatient appointment" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <h2 className="dialog-heading">Book a clinic appointment</h2>
        {who ? <div className="callout row between"><span><b>{who.full_name}</b> · MRN {who.mrn}</span>{!pid && <button type="button" className="link" onClick={() => setPatient(null)}>Change</button>}</div> : (
          <Field label="Patient" hint="Search by name or MRN. New patients: use “Add patient” → Clinic appointment.">
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or MRN" />
            {found.data?.patients.map((x) => <button type="button" key={x.id} className="ghost sm" style={{ justifyContent: "flex-start" }} onClick={() => setPatient(x)}>{x.full_name} · MRN {x.mrn} · {x.age} y {x.sex[0]}</button>)}
          </Field>
        )}
        <div className="form-grid">
          <Field label="Clinic"><select required value={f.clinic} onChange={(e) => setF({ ...f, clinic: e.target.value })}><option value="">Choose…</option>{opts.data?.clinics.map((c) => <option key={c}>{c}</option>)}</select></Field>
          <Field label="Physician"><select required value={f.physician} onChange={(e) => setF({ ...f, physician: e.target.value, time: "" })}><option value="">Choose…</option>
            {opts.data?.physicians.map((d) => <option key={d.id} value={d.id}>{d.name} · {d.title}</option>)}</select></Field>
          <Field label="Date"><input type="date" required min={todayLocal()} value={f.day} onChange={(e) => setF({ ...f, day: e.target.value, time: "" })} /></Field>
          <Field label="Reason"><input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="e.g. Diabetes review" /></Field>
        </div>
        {f.physician && <><div className="eyebrow">Time</div><div className="slots">{opts.data?.slots.map((t) => {
          const past = f.day === todayLocal() && t <= `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
          const taken = opts.data!.taken.includes(t);
          return <button type="button" key={t} disabled={taken || past} className={f.time === t ? "primary sm" : "secondary sm"} onClick={() => setF({ ...f, time: t })}>{t}</button>;
        })}</div></>}
        <div className="row end"><button type="button" className="ghost" onClick={onClose}>Cancel</button><button className="primary" disabled={busy || !who || !f.time}>Book</button></div>
      </form>
    </div>
  );
}
