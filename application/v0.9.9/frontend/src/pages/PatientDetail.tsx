import { FormEvent, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../App";
import type { Candidate, PatientDetail as PD, Review } from "../types";
import { INITIATION } from "./Transfers";
import { Card, ErrorBox, Field, Level, LEVEL_NAME, Loading, Select, Table, Tag, TriageBadge, num, title, useAction, useApi, useUi, when } from "../ui";
import PatientChart from "../clinical";

const SPECIALTIES = ["general_medicine", "general_surgery", "respiratory", "critical_care", "cardiology", "neurology", "trauma"] as const;
const NORMAL: Record<string, string> = { hr: "Normal 51–90", rr: "Normal 12–20", sbp: "Normal 111–219", dbp: "Normal 60–90", spo2: "Normal ≥ 96", temp: "Normal 36.1–38.0 °C" };
const Req = ({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: string[] }) => (
  <select required value={value} onChange={(e) => onChange(e.target.value)} className={value ? "" : "unanswered"}>
    <option value="" disabled>Select…</option>{options.map((o) => <option key={o} value={o}>{title(o)}</option>)}
  </select>
);
const OBS = ["airway_compromise", "severe_respiratory_distress", "circulatory_instability", "active_seizure", "severe_bleeding", "new_neurological_symptoms", "immediate_intervention_needed", "high_risk_deterioration"];

export default function PatientDetail() {
  const { id } = useParams();
  const { data: p, error, reload } = useApi<PD>(`/patients/${id}`);
  const { user } = useAuth();
  if (error) return <ErrorBox msg={error} />;
  if (!p) return <Loading />;
  if ((p as any).transferred_out) return <TransferredOut p={p as any} />;
  const latest = p.assessments[p.assessments.length - 1];
  const editable = ["waiting", "admitted"].includes(p.status);
  return (
    <div className="stack">
      <div className="row between wrap">
        <div><Link to="/patients" className="muted small">← Patients</Link><h2 className="h2">{p.full_name || p.id} <span className="muted small">· MRN {p.mrn}</span></h2>
          <div className="row gap wrap small"><Tag v={p.status} />{p.age != null && <span>{p.age} y · {p.sex}</span>}{p.bed && <span>Bed <b>{p.bed}</b></span>}{p.department_kind && <span>{title(p.department_kind)} · {title(p.specialty)}</span>}
            {(p as any).blood_type && (p as any).blood_type !== "unknown" && <span className="blood">🩸 {(p as any).blood_type}</span>}
            {(p as any).pregnancy_status === "pregnant" && <span className="tag orange">Pregnant · {(p as any).gestation_weeks} wks</span>}
            {p.needs_vent && <Tag v="Ventilator" t="warn" />}{p.needs_isolation && <Tag v="Isolation" t="warn" />}</div></div>
      </div>
      <EDEncounterPanel p={p} onDone={reload} />
      {["nurse", "clinician"].includes(user.role) && <><TriagePanel p={p} /><Journey p={p} /></>}
      {latest && ["nurse", "clinician"].includes(user.role) && <AssessmentResult a={latest} canSee={["nurse", "clinician"].includes(user.role)} />}
      {editable && ["nurse", "clinician"].includes(user.role) && p.transfer?.state !== "accepted" && p.transfer?.state !== "in_transit" && <AssessmentForm p={p} onDone={reload} />}
      {user.role === "clinician" && latest && !latest.review && latest.confirmed_level === null && <ConfirmForm p={p} onDone={reload} />}
      {editable && p.status === "waiting" && p.confirmed_level && !p.transfer && (user.permissions || []).includes("patient.admit") && <NeedsForm mode="admit" p={p} onDone={reload} />}
      {editable && !p.transfer && ["nurse", "clinician", "coordinator", "manager"].includes(user.role) && <TransferReview p={p} onDone={reload} />}
      {editable && p.cleared && !p.transfer && ["coordinator", "clinician"].includes(user.role) && <Ranking p={p} onDone={reload} />}
      {p.transfer && <div className="callout warn row between"><span>Active transfer <b>{p.transfer.id}</b> · <Tag v={p.transfer.state} /> · {p.transfer.origin} → {p.transfer.destination}</span><Link className="btn secondary sm" to="/transfers">Open transfers</Link></div>}
      {["nurse", "clinician"].includes(user.role) && (p.status === "admitted" || p.status === "waiting") && <PatientChart pid={p.id} onChange={reload} />}
      {user.role === "clinician" && p.status === "admitted" && !p.transfer && <Discharge p={p} onDone={reload} />}
      <History p={p} />
    </div>
  );
}

function EDEncounterPanel({p,onDone}: {p: PD; onDone: () => void}) {
  const {user} = useAuth();
  const {busy,run} = useAction();
  const e = (p as PD & {ed_encounter?: {id:number;state:string;slot:number|null;can_leave_before:boolean}}).ed_encounter;
  if (!e) return null;
  const canAct = ["nurse","clinician"].includes(user.role) && !p.transfer;
  const act = async (action:string) => {if (await run(()=>api(`/patients/${p.id}/ed-action`,"POST",{action}), "ED encounter updated.")) onDone();};
  return <Card title="Emergency department encounter" sub="Synthetic individual encounter · treatment spaces are separate from inpatient beds">
    <div className="row gap wrap"><Tag v={e.state}/>{e.slot !== null && <b>ED space {e.slot}</b>}
      {canAct && e.state === "waiting" && <button className="secondary" disabled={busy} onClick={()=>act("assign")}>Assign treatment space</button>}
      {canAct && e.state === "treatment" && <button className="secondary" disabled={busy} onClick={()=>act("release")}>Return to waiting queue</button>}
      {canAct && user.role === "clinician" && p.confirmed_level && <button className="secondary" disabled={busy} onClick={()=>{if(window.confirm("Record physician discharge from ED?")) act("discharge");}}>Discharge from ED</button>}
      {canAct && e.can_leave_before && <button className="secondary" disabled={busy} onClick={()=>{if(window.confirm("Record patient left before treatment?")) act("left_before");}}>Record left before treatment</button>}
    </div>
    <p className="small muted">Assignment changes the current combined census. Admission or transfer departure closes the ED encounter and releases its treatment space. Daily history changes at the next 08:00 observation.</p>
  </Card>;
}

function AiLevel({ a }: { a: any }) {
  if (a.suggested_level) return <Level n={a.suggested_level} ai />;
  if (a.safety_level) return <span><Level n={a.safety_level} /> <span className="xs muted">safety pre-check</span></span>;
  return <span className="muted">Escalated to physician</span>;
}

function TriagePanel({ p }: { p: PD }) {
  const a = p.assessments[p.assessments.length - 1];
  return (
    <Card title={<span>Triage level <span className="ai-chip">AI · Model 1</span></span>} sub="Model 1 suggests a level from the nurse's assessment; the physician confirms or corrects it. Only the confirmed level is used for decisions.">
      <div className="row gap wrap" style={{ alignItems: "center" }}>
        {a && (a as any).safety_level && !a.confirmed_level
          ? <div><div className="eyebrow">Model 1 safety pre-check</div><TriageBadge n={(a as any).safety_level} /></div>
          : <div><div className="eyebrow">AI suggestion</div><TriageBadge n={a?.suggested_level} ai /></div>}
        <div className="flow-arrow">→</div>
        <div><div className="eyebrow">{a?.reviewed_by === "Model 1 (automatic)" ? "Legacy simulated review" : "Physician confirmed"}</div><TriageBadge n={p.confirmed_level} /></div>
        <div className="small muted" style={{ maxWidth: 460 }}>
          {a?.reviewed_by === "Model 1 (automatic)" ? `Legacy synthetic chart entry; reassess and obtain clinician confirmation before relying on it.` :
            !a ? "No triage assessment yet." :
            a.action === "immediate_escalation" ? <>
              <b>Model 1 ran and stopped at its safety pre-check: {(a as any).safety_level === 1 ? "life-threatening signs" : "critical findings that could not be ruled out"}.</b> By design it escalates straight to the physician instead of predicting a level, because these patients must not wait for an estimate.
              {((a as any).reasons || []).length > 0 && <div style={{ marginTop: 4 }}>Found: {((a as any).reasons as string[]).filter((r) => !["model_unavailable"].includes(r)).map((r) => r.replace(/_/g, " ")).join(", ")}.</div>}
              {!a.confirmed_level && <div className="bad-text strong" style={{ marginTop: 4 }}>Clinical review required; this pre-check is not a confirmed triage level.</div>}</> :
            a.suggested_level ? `AI suggested level ${a.suggested_level}. ${a.confirmed_level ? (a.confirmed_level === a.suggested_level ? "The physician agreed." : `The physician corrected it to level ${a.confirmed_level}.`) : "Waiting for the physician to confirm."}` :
            "The AI withheld a level; the physician decides."}
          {a?.reviewed_by && a.reviewed_by !== "Model 1 (automatic)" && <div>Confirmed by {a.reviewed_by}{a.reviewed_at ? ` · ${when(a.reviewed_at)}` : ""}</div>}
          {a?.result?.status === "model_unavailable_manual_review" && <div className="callout warn small">Model 1 unavailable — no AI prediction. Independent physician review required.</div>}
          {a && <div className="xs muted">{a.model_source === "nhamcs_catboost_nlp_2018_2022" ? "Selected CatBoost + NLP · research only" : "Legacy or synthetic historical assessment"}</div>}
          {a && <div>Assessment #{a.seq} · {when(a.created_at)} by {a.created_by}</div>}
        </div>
      </div>
    </Card>
  );
}

function Journey({ p }: { p: PD }) {
  const a = p.assessments[p.assessments.length - 1];
  const t = p.transfer ? p.transfers.find((x) => x.id === p.transfer!.id) : [...p.transfers].reverse().find((x) => x.state === "arrived");
  const st = t?.state;
  const localOnly = !p.cleared && !t;
  const accepted = !!t && ["accepted", "in_transit", "arrived"].includes(st!);
  const departed = !!t && ["in_transit", "arrived"].includes(st!);
  const steps: { label: string; who: string; done: boolean; ai?: string; skipped?: boolean; detail?: string }[] = [
    { label: "Registered", who: "Nurse", done: true, detail: when(p.created_at) },
    { label: "Triage assessment", who: "Nurse", ai: "Model 1", done: !!a, detail: a ? (a.suggested_level ? `AI L${a.suggested_level}` : (a as any).safety_level ? `Safety pre-check → L${(a as any).safety_level}` : "Escalated → physician") : undefined },
    { label: "Level applied", who: "Authorized physician", done: !!p.confirmed_level, detail: p.confirmed_level ? `L${p.confirmed_level} · ${LEVEL_NAME[p.confirmed_level]}` : undefined },
    { label: "Admitted here", who: "Physician", done: p.status === "admitted" || !!p.allocations.length, skipped: p.status === "waiting" && !!p.cleared, detail: p.bed ? `Bed ${p.bed}` : undefined },
    { label: "Transfer review", who: "Nurse reassesses · physician decides", done: !!p.cleared || !!t, skipped: localOnly && p.status !== "waiting" },
    { label: "Destinations ranked", who: "Coordinator", ai: "Model 2 + 3", done: !!t, skipped: localOnly && p.status !== "waiting", detail: t?.ranking ? `#${t.ranking.rank} of eligible` : undefined },
    { label: "Request sent", who: "Coordinator", done: !!t, skipped: localOnly && p.status !== "waiting", detail: t ? `to ${t.destination_name}` : undefined },
    { label: "Accepted · bed reserved", who: "Receiving physician, then bed manager", done: accepted, skipped: localOnly && p.status !== "waiting", detail: t?.bed ? `Bed ${t.bed}` : undefined },
    { label: "Prepared & departed", who: "Nurse, dispatcher, physician recheck", done: departed, skipped: localOnly && p.status !== "waiting" },
    { label: "Arrived · handover", who: "Receiving staff", done: st === "arrived", skipped: localOnly && p.status !== "waiting" },
  ];
  const cur = steps.findIndex((x) => !x.done && !x.skipped);
  const next = nextStep(p, a, t);
  return (
    <Card title="Patient journey" sub="Where this patient is in the process, who acts next, and where the AI is used.">
      <div className="journey">
        {steps.map((x, i) => (
          <div key={i} className={`jstep ${x.done ? "done" : i === cur ? "current" : ""} ${x.skipped ? "skipped" : ""} ${x.ai ? "ai" : ""}`}>
            <div className="row gap"><span className="jn">{x.done ? "✓" : i + 1}</span>{x.ai && <span className="ai-chip">AI · {x.ai}</span>}</div>
            <b>{x.label}</b><span className="muted xs">{x.skipped ? "Not needed" : x.who}</span>{x.detail && <span className="xs">{x.detail}</span>}
          </div>
        ))}
      </div>
      {next && <div className="next-box" style={{ marginTop: 12 }}><span className="tag info">Next</span><span><b>{next[0]}:</b> {next[1]}</span></div>}
    </Card>
  );
}

function nextStep(p: PD, a: PD["assessments"][number] | undefined, t: any): [string, string] | null {
  if (p.status === "discharged") return null;
  if (!a) return ["Nurse", "run the triage assessment below. Model 1 suggests a level from the answers and vital signs."];
  if (!a.confirmed_level) return ["Physician", "review the AI suggestion and the safety flags, then confirm or correct the triage level."];
  if (t) {
    if (t.state === "requested" || t.state === "accepted" || t.state === "in_transit") return ["Transfer center", t.waiting_on || "see the transfer for the next step."];
    if (t.state === "arrived") return null;
  }
  if (p.cleared) return ["Coordinator", "rank the receiving hospitals (the coordination algorithm uses each hospital's Model 2 occupancy forecast) and send the request to the best eligible one."];
  if (p.status === "waiting") return ["Physician", "admit here if a staffed bed is free, or start a transfer review if the patient may need to go elsewhere."];
  return ["Physician", "continue care here; if the unit is overloaded or the patient needs a service not available here, start a transfer review."];
}

function AssessmentResult({ a, canSee }: { a: PD["assessments"][number]; canSee: boolean }) {
  const sc = a.result?.screen;
  return (
    <Card title={`Triage assessment #${a.seq}`} sub={`Recorded ${when(a.created_at)} by ${a.created_by}`}>
      <div className="grid g4">
        <div className="subtle"><div className="eyebrow">{(a as any).safety_level ? "Model 1 safety pre-check" : "AI suggestion"}</div><AiLevel a={a} /></div>
        <div className="subtle"><div className="eyebrow">Review action</div><Tag v={a.action} />{a.action === "immediate_escalation" && <div className="small bad-text">Immediate clinical review</div>}</div>
        <div className="subtle"><div className="eyebrow">Stability (entered)</div><Tag v={a.stability} /></div>
        <div className="subtle"><div className="eyebrow">Confirmed level</div><Level n={a.confirmed_level} /><div className="muted small">{a.reviewed_by ? `by ${a.reviewed_by}` : "Pending clinician"}</div></div>
      </div>
      {canSee && sc && <div className="flags">{[...(sc.reasons || []), ...(sc.missing || []).map((m: string) => "Missing: " + m), ...(sc.conflicts || []).map((c: string) => "Conflict: " + c)].map((f: string, i: number) => <span key={i} className="flag">{f}</span>)}
        {!(sc.reasons?.length || sc.missing?.length || sc.conflicts?.length) && <span className="muted small">No additional screen flags.</span>}</div>}
    </Card>
  );
}

function AssessmentForm({ p, onDone }: { p: PD; onDone: () => void }) {
  const prev = p.assessments.length ? p.assessments[p.assessments.length - 1].result?.intake : null;
  const [f, setF] = useState<Record<string, string>>(() => ({
    complaint: prev?.complaint || "", arrival_mode: prev?.arrival_mode || "unknown", ems: prev?.ems || "Unknown", injury: prev?.injury || "Unknown",
    pain_present: prev?.pain_present || "unknown", pain: prev?.pain?.toString() ?? "", temperature_unit: "C",
    ...Object.fromEntries(["hr", "rr", "sbp", "dbp", "spo2", "temp"].map((k) => [k, ((p as any).latest_vitals?.[k] ?? prev?.measurements?.[k])?.toString() ?? ""])),
    consciousness: (p as any).latest_vitals?.consciousness === "alert" ? "alert" : prev?.observations?.consciousness || "", stability: "",
    change: p.assessments.length ? "" : "not_applicable", ...Object.fromEntries(OBS.map((k) => [k, ""])),
  }));
  const [open, setOpen] = useState(!p.assessments.length);
  const lv = (p as any).latest_vitals as { taken_at: string } | null;
  const { busy, run } = useAction();
  const set = (k: string) => (v: string) => setF((x) => ({ ...x, [k]: v }));
  const nb = (k: string) => (f[k] === "" ? null : Number(f[k]));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await run(() => api(`/patients/${p.id}/assess`, "POST", {
      complaint: f.complaint, arrival_mode: f.arrival_mode, ems: f.ems, injury: f.injury, pain_present: f.pain_present, pain: nb("pain"),
      measurements: Object.fromEntries(["hr", "rr", "sbp", "dbp", "spo2", "temp"].map((k) => [k, nb(k)])), temperature_unit: f.temperature_unit,
      observations: Object.fromEntries(["consciousness", "stability", "change", ...OBS].map((k) => [k, f[k]])),
    }), "Assessment saved. Awaiting clinician confirmation.");
    if (ok) { setOpen(false); onDone(); }
  };
  const emergency = () => {
    setF((x) => ({ ...x, stability: "unstable", change: p.assessments.length ? "worsening" : "not_applicable", immediate_intervention_needed: "yes", high_risk_deterioration: "yes" }));
    setOpen(true);
  };
  if (!open) return (
    <div className="row gap wrap">
      <button className="primary" onClick={() => setOpen(true)}>{p.assessments.length ? "Reassess triage" : "Triage assessment"}</button>
      {p.assessments.length > 0 && <button className="danger" onClick={emergency}>Patient deteriorating / arrest</button>}
      <span className="small muted">Reassess whenever the condition changes; the new level replaces the old one.</span>
    </div>
  );
  return (
    <Card title={p.assessments.length ? "Reassessment" : "Triage assessment"} >
      <form onSubmit={submit}>
        <div className="form-grid">
          <Field label="Chief complaint" full><textarea required maxLength={4000} value={f.complaint} onChange={(e) => set("complaint")(e.target.value)} /></Field>
          <Field label="Arrival mode"><Select value={f.arrival_mode} onChange={set("arrival_mode")} options={["unknown", "walking", "private_car", "public_ambulance", "private_ambulance", "public_transport", "wheelchair", "other"]} /></Field>
          <Field label="EMS arrival"><Select value={f.ems} onChange={set("ems")} options={["Unknown", "Yes", "No"]} /></Field>
          <Field label="Injury"><Select value={f.injury} onChange={set("injury")} options={["Unknown", "Yes", "No"]} /></Field>
          <Field label="Pain present"><Select value={f.pain_present} onChange={set("pain_present")} options={["unknown", "yes", "no"]} /></Field>
          <Field label="Pain score (0–10)"><input type="number" min={0} max={10} step="any" value={f.pain} onChange={(e) => set("pain")(e.target.value)} /></Field>
          {lv && <div className="callout full small">Vital signs below are pre-filled from the last charted observations ({when(lv.taken_at)}). Update them if they have changed.</div>}
          {([["hr", "Heart rate (bpm)", 20, 250], ["rr", "Respiratory rate (/min)", 4, 70], ["sbp", "Systolic BP (mmHg)", 40, 300], ["dbp", "Diastolic BP (mmHg)", 20, 200], ["spo2", "SpO₂ (%)", 50, 100], ["temp", "Temperature", 30, 110]] as const).map(([k, l, lo, hi]) =>
            <Field key={k} label={l} hint={NORMAL[k]}><input type="number" step="any" min={lo} max={hi} value={f[k]} onChange={(e) => set(k)(e.target.value)} /></Field>)}
          <Field label="Temperature unit"><Select value={f.temperature_unit} onChange={set("temperature_unit")} options={["C", "F"]} /></Field>
          <Field label="Consciousness"><Req value={f.consciousness} onChange={set("consciousness")} options={["alert", "voice", "pain", "unresponsive", "unknown"]} /></Field>
          <Field label="Stability"><Req value={f.stability} onChange={set("stability")} options={["stable", "unstable", "unknown"]} /></Field>
          <Field label="Change since last assessment"><Req value={f.change} onChange={set("change")} options={p.assessments.length ? ["improving", "unchanged", "worsening", "unknown"] : ["not_applicable", "unknown"]} /></Field>
          <div className="full eyebrow" style={{ marginTop: 6 }}>Critical findings: answer each one. "Unknown" sends the assessment straight to immediate clinician review.</div>
          {OBS.map((k) => <Field key={k} label={title(k)}><Req value={f[k]} onChange={set(k)} options={["no", "yes", "unknown"]} /></Field>)}
        </div>
        <div className="row gap end"><button type="button" className="ghost" onClick={() => setOpen(false)}>Cancel</button><button className="primary" disabled={busy}>{busy ? "Assessing…" : "Run triage assessment"}</button></div>
      </form>
    </Card>
  );
}

function ConfirmForm({ p, onDone }: { p: PD; onDone: () => void }) {
  const a = p.assessments[p.assessments.length - 1];
  const pre = (a as any).safety_level as number | null;
  const [level, setLevel] = useState(String(pre || a.suggested_level || ""));
  const [why, setWhy] = useState(""); const [flags, setFlags] = useState(false); const [esc, setEsc] = useState(false);
  const { busy, run } = useAction();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(() => api(`/patients/${p.id}/confirm`, "POST", { assessment_id: a.id, level: Number(level), rationale: why, flags_acknowledged: flags, escalation_addressed: esc }), "Clinical assessment confirmed.")) onDone();
  };
  return (
    <Card title="Clinician confirmation" className="highlight">
      <form onSubmit={submit} className="form-grid">
        {pre && <div className="callout bad full"><b>Model 1 safety pre-check: Level {pre} ({LEVEL_NAME[pre]}).</b> Life-threatening signs were found, so the level below is pre-selected. Treat now; confirm or correct.</div>}
        <Field label="Confirmed triage level"><select required value={level} onChange={(e) => setLevel(e.target.value)}>
          <option value="" disabled>Choose a level…</option>
          {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>L{n} · {LEVEL_NAME[n]}{n === pre ? " (Model 1 safety pre-check)" : n === a.suggested_level ? " (Model 1 suggestion)" : ""}</option>)}
        </select></Field>
        <Field label="Clinical rationale" full><textarea required value={why} onChange={(e) => setWhy(e.target.value)}  /></Field>
        <label className="check"><input type="checkbox" required checked={flags} onChange={(e) => setFlags(e.target.checked)} /> I reviewed all screen flags</label>
        <label className="check"><input type="checkbox" checked={esc} onChange={(e) => setEsc(e.target.checked)} /> Escalation addressed (required if flagged)</label>
        <div className="row end full"><button className="primary" disabled={busy}>{a.suggested_level && Number(level) !== a.suggested_level ? "Confirm corrected level" : "Confirm level"}</button></div>
      </form>
    </Card>
  );
}

function NeedsForm({ mode, p, onDone }: { mode: "admit" | "clear"; p: PD; onDone: () => void }) {
  const locked = mode === "clear" && p.status === "admitted";
  const [dep, setDep] = useState<"general" | "icu">((p.department_kind as any) || "general");
  const [spec, setSpec] = useState<string>(p.specialty || "general_medicine");
  const [vent, setVent] = useState(p.needs_vent); const [iso, setIso] = useState(p.needs_isolation); const [adv, setAdv] = useState(p.needs_advanced);
  const [ok, setOk] = useState(false); const [ob, setOb] = useState(false);
  const { busy, run } = useAction();
  const a = p.assessments[p.assessments.length - 1];
  const block = mode === "clear" ? (p as any).clearance_block as string | null : null;
  const obNeeded = mode === "clear" && (p as any).pregnancy_status === "pregnant" && ((p as any).gestation_weeks || 0) >= 20;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = { department: dep, specialty: spec, vent, isolation: iso, advanced: adv };
    const done = mode === "admit"
      ? await run(() => api(`/patients/${p.id}/admit`, "POST", body), "Admitted. Bed and resources allocated.")
      : await run(() => api(`/patients/${p.id}/clear`, "POST", { ...body, assessment_id: a.id, clinician_cleared: true, obstetric_review: ob }), "Independent transfer clearance recorded.");
    if (done) onDone();
  };
  return (
    <Card title={mode === "admit" ? "Local admission" : "Transfer eligibility review (clinician)"}
      sub={mode === "admit" ? "Allocates a specific staffed bed (isolation room if required) and a ventilator if required. Capacity is checked atomically."
        : "Triage severity alone does not decide transfer suitability. Record requirements and confirm the patient is stable and suitable for transfer. No AI can authorize a transfer."}>
      {block ? <div className="callout warn">{block}</div> : <form onSubmit={submit}>
        <div className="form-grid">
          <Field label="Department"><Select value={dep} onChange={(v) => { setDep(v); if (v === "general") { setVent(false); setIso(false); } }} options={["general", "icu"]} /></Field>
          <Field label="Specialty"><Select value={spec} onChange={setSpec} options={[...SPECIALTIES]} /></Field>
        </div>
        <div className="row gap wrap">
          <label className="check"><input type="checkbox" disabled={dep !== "icu" || locked} checked={vent} onChange={(e) => setVent(e.target.checked)} /> Ventilator</label>
          <label className="check"><input type="checkbox" disabled={dep !== "icu" || locked} checked={iso} onChange={(e) => setIso(e.target.checked)} /> Isolation</label>
          <label className="check"><input type="checkbox" disabled={locked} checked={adv} onChange={(e) => setAdv(e.target.checked)} /> Advanced transport</label>
          {mode === "clear" && <label className="check strong"><input type="checkbox" required checked={ok} onChange={(e) => setOk(e.target.checked)} /> I confirm current clinical stability and transfer suitability</label>}
          {obNeeded && <label className="check strong"><input type="checkbox" required checked={ob} onChange={(e) => setOb(e.target.checked)} /> Obstetric review documented ({(p as any).gestation_weeks} weeks pregnant)</label>}
        </div>
        {locked && <p className="muted small">Requirements of an admitted patient match the current allocation.</p>}
        <div className="row end"><button className="primary" disabled={busy}>{mode === "admit" ? "Admit and allocate" : "Record clearance"}</button></div>
      </form>}
    </Card>
  );
}

function TransferReview({ p, onDone }: { p: PD; onDone: () => void }) {
  const { user } = useAuth();
  const { data, reload } = useApi<{ review: Review | null; cleared: boolean; current_review: Review | null; obs_valid_minutes: number; clearance_block: string | null;
    latest_assessment: { id: string; at: string; confirmed: boolean; fresh: boolean } | null }>(`/patients/${p.id}/transfer-review`, [p.assessments.length, p.cleared]);
  const { busy, run } = useAction();
  const [initiation, setInitiation] = useState("medical_necessity"); const [reason, setReason] = useState("");
  const [summary, setSummary] = useState("");
  const done = () => { reload(); onDone(); };
  if (!data) return null;
  const r = data.review;
  const open = r && ["awaiting_nurse", "awaiting_physician"].includes(r.status);
  const starter = ["clinician", "coordinator", "manager"].includes(user.role);
  const cancel = async () => { if (await run(() => api(`/patients/${p.id}/transfer-review/cancel`, "POST", { reason: "Review no longer needed" }), "Review cancelled.")) done(); };
  if (data.cleared && data.current_review) {
    const c = data.current_review;
    return <Card title="Transfer review — suitable" sub={`Decided by ${c.decided_by} · ${when(c.decided_at)}`}>
      <div className="handover"><div><span className="muted">Rationale</span><br />{c.rationale}</div><div><span className="muted">Receiving care</span><br />{c.receiving_care}</div>
        <div><span className="muted">Transport</span><br />{(c.transport_level || "").toUpperCase().replace("_", " ")}{c.escort ? ` · ${c.escort}` : ""}</div><div><span className="muted">Risks</span><br />{c.risks || "None recorded"}</div></div>
    </Card>;
  }
  if (!open) {
    if (!starter) return r?.status === "not_suitable" ? <div className="callout small">Last transfer review: <b>not suitable</b> — {r.rationale}</div> : null;
    return (
      <Card title="Transfer review" sub="Starts a structured review: the patient's nurse gets a reassessment task, then a physician decides whether transfer is suitable. A capacity warning or triage level never moves a patient by itself.">
        {r?.status === "not_suitable" && <div className="callout small">Last review ({when(r.decided_at)}): <b>not suitable</b> — {r.rationale}</div>}
        <div className="form-grid two">
          <Field label="Why is transfer being considered?"><Select value={initiation} onChange={setInitiation} options={Object.entries(INITIATION) as [string, string][]} /></Field>
          <Field label="Details"><input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} placeholder="e.g. ICU at capacity, needs cardiology" /></Field>
        </div>
        <div className="row end"><button className="primary" disabled={busy} onClick={async () => { if (await run(() => api(`/patients/${p.id}/transfer-review`, "POST", { initiation, reason }), "Review started. The nurse has a reassessment task.")) done(); }}>Start transfer review</button></div>
      </Card>
    );
  }
  const head = <div className="small muted">{INITIATION[r!.initiation]}{r!.reason ? ` — ${r!.reason}` : ""} · started by {r!.started_by} {when(r!.started_at)}</div>;
  if (r!.status === "awaiting_nurse") {
    return (
      <Card title="Transfer review · nurse reassessment" actions={starter ? <button className="ghost sm" disabled={busy} onClick={cancel}>Cancel review</button> : undefined}>
        {head}
        {user.role !== "nurse" ? <p className="muted small">Waiting for the nurse to update observations and care needs.</p> : <>
          {!data.latest_assessment?.fresh && <div className="callout warn small">The latest observations are older than {data.obs_valid_minutes} minutes. Record a new triage assessment above first.</div>}
          <Field label="Current condition and care requirements" full><textarea value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={2000}
            placeholder="Oxygen, lines and drains, mobility, infusions, monitoring, behaviour, family informed…" /></Field>
          <div className="row end"><button className="primary" disabled={busy || summary.trim().length < 5} onClick={async () => {
            if (await run(() => api(`/patients/${p.id}/transfer-review/nurse`, "POST", { summary }), "Reassessment sent to the physician.")) done(); }}>Send to physician</button></div></>}
      </Card>
    );
  }
  return (
    <Card title="Transfer review · physician decision" actions={starter ? <button className="ghost sm" disabled={busy} onClick={cancel}>Cancel review</button> : undefined}>
      {head}
      <div className="qa small"><div><b>Nurse reassessment</b> ({r!.nurse_by}, {when(r!.nurse_at)}): {r!.nurse_summary}</div></div>
      {user.role !== "clinician" ? <p className="muted small">Waiting for the physician's decision.</p>
        : !data.latest_assessment?.confirmed ? <div className="callout warn small">Confirm the triage level of the latest assessment first.</div>
        : <Decision p={p} block={data.clearance_block} onDone={done} />}
    </Card>
  );
}

function Decision({ p, block, onDone }: { p: PD; block: string | null; onDone: () => void }) {
  const locked = p.status === "admitted";
  const [suitable, setSuitable] = useState<"" | "yes" | "no">("");
  const [dep, setDep] = useState<"general" | "icu">((p.department_kind as any) || "general");
  const [spec, setSpec] = useState<string>(p.specialty || "general_medicine");
  const [vent, setVent] = useState(p.needs_vent); const [iso, setIso] = useState(p.needs_isolation); const [adv, setAdv] = useState(p.needs_advanced);
  const [rationale, setRationale] = useState(""); const [care, setCare] = useState(""); const [level, setLevel] = useState("bls");
  const [escort, setEscort] = useState(""); const [risks, setRisks] = useState(""); const [ob, setOb] = useState(false);
  const { busy, run } = useAction();
  const a = p.assessments[p.assessments.length - 1];
  const obNeeded = (p as any).pregnancy_status === "pregnant" && ((p as any).gestation_weeks || 0) >= 20;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body = suitable === "yes"
      ? { suitable: true, assessment_id: a.id, department: dep, specialty: spec, vent, isolation: iso, advanced: adv || level !== "bls", obstetric_review: ob,
          rationale, receiving_care: care, transport_level: level, escort, risks }
      : { suitable: false, rationale };
    if (await run(() => api(`/patients/${p.id}/transfer-review/decision`, "POST", body), suitable === "yes" ? "Suitable for transfer. The coordinator can choose a destination." : "Recorded: not suitable for transfer.")) onDone();
  };
  return (
    <form onSubmit={submit} className="stack" style={{ gap: 10 }}>
      <p className="small muted" style={{ margin: 0 }}>Your independent clinical judgement. The triage level and Model 1 output are decision support only; a high or low level does not make a patient transferable.</p>
      <div className="row gap">
        <label className="check"><input type="radio" name="suit" checked={suitable === "yes"} onChange={() => setSuitable("yes")} /> Suitable for transfer</label>
        <label className="check"><input type="radio" name="suit" checked={suitable === "no"} onChange={() => setSuitable("no")} /> Not suitable</label>
      </div>
      {suitable === "yes" && block && <div className="callout bad small">{block}</div>}
      {suitable === "yes" && !block && <>
        <div className="form-grid">
          <Field label="Receiving unit"><Select value={dep} onChange={(v) => { setDep(v); if (v === "general") { setVent(false); setIso(false); } }} options={["general", "icu"]} /></Field>
          <Field label="Specialty"><Select value={spec} onChange={setSpec} options={[...SPECIALTIES]} /></Field>
          <Field label="Transport level"><Select value={level} onChange={setLevel} options={[["bls", "BLS"], ["als", "ALS"], ["critical_care", "Critical care"]]} /></Field>
          <Field label="Escort"><input value={escort} onChange={(e) => setEscort(e.target.value)} maxLength={100} placeholder="e.g. ICU nurse" /></Field>
        </div>
        <div className="row gap wrap">
          <label className="check"><input type="checkbox" disabled={dep !== "icu" || locked} checked={vent} onChange={(e) => setVent(e.target.checked)} /> Ventilator</label>
          <label className="check"><input type="checkbox" disabled={dep !== "icu" || locked} checked={iso} onChange={(e) => setIso(e.target.checked)} /> Isolation</label>
          <label className="check"><input type="checkbox" disabled={locked} checked={adv} onChange={(e) => setAdv(e.target.checked)} /> Advanced ambulance</label>
          {obNeeded && <label className="check strong"><input type="checkbox" required checked={ob} onChange={(e) => setOb(e.target.checked)} /> Obstetric review documented ({(p as any).gestation_weeks} weeks)</label>}
        </div>
        <Field label="Care the receiving hospital must provide" full><input required value={care} onChange={(e) => setCare(e.target.value)} maxLength={300} placeholder="e.g. cardiology review within 12 h, telemetry bed" /></Field>
        <Field label="Transport risks" full><input value={risks} onChange={(e) => setRisks(e.target.value)} maxLength={500} placeholder="e.g. may need increased oxygen" /></Field>
      </>}
      {suitable && <Field label="Clinical rationale" full><textarea required value={rationale} onChange={(e) => setRationale(e.target.value)} maxLength={2000} /></Field>}
      {suitable && <div className="row end"><button className="primary" disabled={busy || rationale.trim().length < 5 || (suitable === "yes" && !!block)}>{suitable === "yes" ? "Authorise as suitable" : "Record not suitable"}</button></div>}
    </form>
  );
}

function Ranking({ p, onDone }: { p: PD; onDone: () => void }) {
  const { user } = useAuth();
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const { busy, run } = useAction();
  const { confirm } = useUi();
  const nav = useNavigate();
  const load = () => run(async () => setRows(await api<Candidate[]>(`/patients/${p.id}/candidates`)));
  const request = async (c: Candidate) => {
    if (!(await confirm({ title: `Request transfer to ${c.name}?`, body: `${c.short_name} must accept before a bed is reserved.`, confirmLabel: "Send request" }))) return;
    if (await run(() => api(`/patients/${p.id}/transfer`, "POST", { destination: c.id }), "Request sent. The receiving hospital must accept.")) { onDone(); nav("/transfers"); }
  };
  return (
    <Card title="Transfer destinations" className="highlight" actions={<button className="primary" disabled={busy} onClick={load}>{rows ? "Re-rank" : "Rank receiving hospitals"}</button>}>
      <p className="small muted" style={{ marginTop: 0 }}><span className="ai-chip">AI · Model 2</span> forecasts each hospital's occupancy for the next 7 days (shown here only as a pressure band).{" "}
        <span className="ai-chip">Coordination algorithm</span> ranks eligible hospitals by score = travel minutes + penalty when the forecast peak is above the threshold. Lower is better. A person sends the request; the algorithm never authorises a transfer.</p>
      {rows && <Table head={["Rank", "Hospital", "Travel", "Forecast pressure (Model 2)", "Ranking score", "Can accept", ""]} rows={rows.map((c) => [
        c.rank ? <b>#{c.rank}</b> : "—", <span><b>{c.name}</b>{c.explanation && <div className="muted xs" style={{ maxWidth: 340 }}>{c.explanation}</div>}</span>, c.minutes !== null ? `${num(c.minutes)} min` : "—",
        <span className={`pressure ${c.pressure || "unknown"}`}>{{ low: "Low", moderate: "Moderate", high: "High", very_high: "Very high", unknown: "No forecast" }[c.pressure || "unknown"]}</span>,
        c.score !== null && c.score !== undefined ? <span>{num(c.score)}{c.penalty ? <span className="muted xs"> (+{num(c.penalty)} pressure)</span> : null}</span> : "—",
        c.eligible ? <Tag v="Yes" t="good" /> : <span className="small bad-text">No — {c.reasons.join("; ")}</span>,
        c.eligible && user.role === "coordinator" ? <button className="secondary sm" disabled={busy} onClick={() => request(c)}>Request transfer</button> : "",
      ])} />}
    </Card>
  );
}

function Discharge({ p, onDone }: { p: PD; onDone: () => void }) {
  const { confirm } = useUi();
  const { busy, run } = useAction();
  return <div className="row end"><button className="danger" disabled={busy} onClick={async () => {
    if (await confirm({ title: "Record discharge?", body: `Marks bed ${p.bed} for cleaning${p.needs_vent ? " and releases the assigned ventilator" : ""}. The bed cannot be reused until marked ready. This cannot be undone.`, confirmLabel: "Discharge", danger: true }))
      if (await run(() => api(`/patients/${p.id}/discharge`, "POST"), "Discharged. Bed awaiting cleaning; other allocated resources released.")) onDone();
  }}>Record discharge</button></div>;
}

function History({ p }: { p: PD }) {
  return (
    <div className="grid g2">
      <Card title="Assessment history"><Table dense head={["#", "When", "AI", "Action", "Confirmed", "By"]} empty="No assessments yet." rows={[...p.assessments].reverse().map((a) => [
        a.seq, when(a.created_at), <AiLevel a={a} />, <Tag v={a.action} />, <Level n={a.confirmed_level} />, <span className="small">{a.reviewed_by || "—"}</span>])} /></Card>
      <Card title="Allocation & transfer history">
        <Table dense head={["Hospital", "Bed", "Ventilator", "From", "To"]} empty="No allocations." rows={p.allocations.map((a) => [
          a.hospital_id, a.bed, a.ventilator || "—", <span className="small">{when(a.started_at)}<div className="muted">{title(a.start_reason)}</div></span>,
          <span className="small">{a.ended_at ? when(a.ended_at) : <Tag v="current" t="good" />}<div className="muted">{a.end_reason ? title(a.end_reason) : ""}</div></span>])} />
        {p.transfers.length > 0 && <Table dense head={["Transfer", "Route", "State", "Reason"]} rows={p.transfers.map((t) => [t.id, `${t.origin} → ${t.destination}`, <Tag v={t.state} />, <span className="small">{t.reason || "—"}</span>])} />}
      </Card>
    </div>
  );
}

function TransferredOut({ p }: { p: { full_name: string; age: number; sex: string; destination_name: string; status_at_destination: string; transfer: any } }) {
  const t = p.transfer;
  const row = (l: string, v: any) => <><dt>{l}</dt><dd>{v || "—"}</dd></>;
  return (
    <div className="stack">
      <div><Link to="/patients" className="muted small">← Patients</Link><h2 className="h2">{p.full_name} <span className="muted small">· {p.age} y {p.sex}</span></h2></div>
      <Card title={`Transferred to ${p.destination_name}`} sub="This patient's chart is now held by the receiving hospital. Your hospital keeps this record of the transfer.">
        <dl className="kv">
          {row("Transfer", t.id)}{row("Status", <Tag v={t.state} />)}{row("Requested", `${when(t.created_at)} by ${t.requested_by}`)}
          {row("Departed", t.departed_at && when(t.departed_at))}{row("Arrived", t.arrived_at && when(t.arrived_at))}
          {row("Triage at transfer", t.confirmed_level && `L${t.confirmed_level} · ${LEVEL_NAME[t.confirmed_level]}`)}
          {row("Unit", `${title(t.department_kind)} · ${title(t.specialty)}`)}{row("Last recorded transfer state", <Tag v={p.status_at_destination} />)}
        </dl>
        <p className="small muted">When the patient left, the bed{t.needs_vent ? ", ventilator" : ""} and ambulance here were released and this hospital's occupancy and forecast were updated; the receiving hospital's occupancy went up when the patient arrived.</p>
      </Card>
    </div>
  );
}
