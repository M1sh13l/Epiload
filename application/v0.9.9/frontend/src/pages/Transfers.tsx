import { ReactNode, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../App";
import type { Ambulance, Center, Review, Transfer } from "../types";
import { Card, ErrorBox, Field, Level, Loading, Metric, Select, Table, Tabs, Tag, ago, num, title, until, useAction, useApi, useUi, when } from "../ui";

const STAGES = ["Requested", "Clinically accepted", "Bed reserved", "Ready to depart", "In transit", "Arrived", "Ambulance back"];
const CLOSED = ["declined", "cancelled", "expired"];
export const INITIATION: Record<string, string> = {
  predicted_overload: "Predicted overload", current_overload: "Current overload", medical_necessity: "Medical necessity", outbreak: "Outbreak / regional emergency",
};
const REVIEW_STATUS: Record<string, string> = { pending_review: "Awaiting clinical review", info_requested: "Information requested", clinically_accepted: "Clinically accepted" };
const ROLE_NAME: Record<string, string> = { nurse: "Nurse", clinician: "Physician", resource_officer: "Resource officer", bed_manager: "Bed manager", dispatcher: "Dispatcher", coordinator: "Coordinator" };

function stagesDone(t: Transfer) {
  if (t.state === "requested") return t.review_status === "clinically_accepted" ? 2 : 1;
  if (t.state === "accepted") return (t.blockers?.length ?? 1) === 0 ? 4 : 3;
  if (t.state === "in_transit") return 5;
  if (t.state === "arrived") return t.ambulance_returned ? 7 : 6;
  return 0;
}

type TabKey = "action" | "incoming" | "outgoing" | "reviews" | "capacity" | "fleet" | "network";

export default function Transfers() {
  const { user } = useAuth();
  const { data, error, reload } = useApi<Center>("/transfer-center", [], 15000);
  const hospital = !!user.hospital_id;
  const clinicalReview = ["nurse", "clinician", "coordinator", "manager"].includes(user.role);
  const [tab, setTab] = useState<TabKey>(hospital ? "action" : "network");
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const mine = data.transfers.filter((t) => t.my_turn);
  const myReviews = data.reviews.filter((r) => r.my_turn);
  const items: [TabKey, ReactNode][] = hospital ? [
    ["action", <>Needs my action <span className="count">{mine.length + myReviews.length}</span></>],
    ["incoming", <>Incoming <span className="count">{data.transfers.filter((t) => t.direction === "incoming").length}</span></>],
    ["outgoing", <>Outgoing <span className="count">{data.transfers.filter((t) => t.direction === "outgoing").length}</span></>],
    ...(clinicalReview ? [["reviews", <>Eligibility reviews <span className="count">{data.reviews.length}</span></>] as [TabKey, ReactNode]] : []),
    ...(["manager", "coordinator", "clinician"].includes(user.role) ? [["capacity", "Capacity review"] as [TabKey, ReactNode]] : []),
    ...(data.ambulances.length ? [["fleet", "Ambulances"] as [TabKey, ReactNode]] : []),
  ] : [["network", "Network transfers"]];
  const list = (rows: Transfer[], empty: string) => rows.length === 0 ? <Card><p className="muted">{empty}</p></Card> :
    <>{rows.map((t) => <TransferCard key={t.id} t={t} fleet={data.ambulances} crewOptions={data.crew_options || []} onChange={reload} />)}</>;
  return (
    <div className="stack">
      {hospital && <div className="grid g4">
        <Metric label="Needs my action" value={mine.length + myReviews.length} t={mine.length + myReviews.length ? "warn" : ""} />
        <Metric label="Active transfers" value={data.counts.active} />
        <Metric label="In transit" value={data.transfers.filter((t) => t.state === "in_transit").length} />
        {clinicalReview ? <Metric label="Open reviews" value={data.reviews.filter((r) => ["awaiting_nurse", "awaiting_physician"].includes(r.status)).length} />
          : <Metric label="Ambulances available" value={data.ambulances.filter((a) => a.status === "available").length} />}
      </div>}
      <Tabs value={tab} onChange={setTab} items={items} />
      {tab === "action" && <>
        {myReviews.length > 0 && <ReviewTable rows={myReviews} />}
        {list(mine, myReviews.length ? "No transfer needs your action." : "Nothing needs your action right now.")}
      </>}
      {tab === "incoming" && list(data.transfers.filter((t) => t.direction === "incoming"), "No incoming transfers in the last 24 hours.")}
      {tab === "outgoing" && list(data.transfers.filter((t) => t.direction === "outgoing"), "No outgoing transfers in the last 24 hours.")}
      {tab === "reviews" && <ReviewTable rows={data.reviews} />}
      {tab === "capacity" && <CapacityReview onChange={reload} />}
      {tab === "fleet" && <Fleet rows={data.ambulances} onChange={reload} />}
      {tab === "network" && list(data.transfers, "No active transfers in the network.")}
    </div>
  );
}

// ---------------------------------------------------------------- transfer card
function TransferCard({ t, fleet, crewOptions, onChange }: { t: Transfer; fleet: Ambulance[]; crewOptions: Center["crew_options"]; onChange: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const done = stagesDone(t);
  const closed = CLOSED.includes(t.state);
  const name = t.patient_name || t.handover?.name || (t.patient_id ? `Patient ${t.patient_id}` : "Patient (identity not shared)");
  return (
    <Card className={`transfer ${t.state} ${t.my_turn ? "my-turn" : ""}`}
      title={<span>{t.origin_name} → {t.destination_name} <span className="muted small">· {t.id}</span></span>}
      actions={<>{t.my_turn && <Tag v="Your action" t="warn" />}<Tag v={t.state} /></>}
      sub={<>{name} · {INITIATION[t.initiation || ""] || "Transfer"} · requested {ago(t.created_at)} by {t.requested_by}
        {t.outcome?.startsWith("diverted_from:") && <b className="bad-text"> · diverted from {t.outcome.split(":")[1]}</b>}
        {t.outcome === "returned_to_origin" && <b className="bad-text"> · returned to sending hospital</b>}</>}>
      {!closed ? <ol className="stepper compact">{STAGES.map((l, i) => <li key={l} className={i < done ? "done" : i === done ? "current" : ""}><span>{i < done ? "✓" : i + 1}</span>{l}</li>)}</ol>
        : <div className="callout bad small"><b>{title(t.state)}</b>{t.reason ? ` — ${t.reason}` : ""}</div>}
      <div className="grid g4 small">
        <div><div className="eyebrow">Waiting on</div><b>{t.waiting_on}</b>{t.state === "requested" && <div className="muted">{REVIEW_STATUS[t.review_status || ""]}</div>}</div>
        <div><div className="eyebrow">Requirements</div>{title(t.department_kind)} · {title(t.specialty)}{t.needs_vent && " · ventilator"}{t.needs_isolation && " · isolation"}
          {t.decision?.transport_level && <div>Transport: <b>{t.decision.transport_level.toUpperCase().replace("_", " ")}</b>{t.decision.escort ? ` · escort ${t.decision.escort}` : ""}</div>}</div>
        <div><div className="eyebrow">Reservation</div>{t.bed ? <>Bed <b>{t.bed}</b></> : "None yet"}
          {t.reserved_until && <div className={until(t.reserved_until) === "expired" ? "bad-text" : "muted"}>Holds {until(t.reserved_until)}</div>}
          {t.state === "in_transit" && <div className="muted">Protected during transport</div>}</div>
        <div><div className="eyebrow">Clinician-confirmed triage</div><Level n={t.confirmed_level} />
          <div className="muted">{t.ranking?.rank ? `Ranked #${t.ranking.rank}${t.ranking.minutes != null ? ` · ${num(t.ranking.minutes)} min` : ""}` : ""}</div></div>
      </div>
      {t.info_request && <div className="qa small"><div><b>Receiving physician asked:</b> {t.info_request}</div>{t.info_response ? <div><b>Sending team answered:</b> {t.info_response}</div> : <div className="muted">Waiting for the sending team's answer.</div>}</div>}
      {t.state === "accepted" && <Requirements t={t} onChange={onChange} />}
      {t.transport && <TransportPanel t={t} />}
      {t.decision?.rationale && <details><summary className="small strong">Physician transfer decision</summary>
        <div className="handover" style={{ marginTop: 6 }}>
          <div><span className="muted">Rationale</span><br />{t.decision.rationale}</div>
          <div><span className="muted">Care required at receiving hospital</span><br />{t.decision.receiving_care || "—"}</div>
          <div><span className="muted">Transport risks</span><br />{t.decision.risks || "None recorded"}</div>
          <div><span className="muted">Nurse reassessment</span><br />{t.decision.nurse_summary || "—"}{t.decision.nurse_by ? ` (${t.decision.nurse_by})` : ""}</div>
          <div><span className="muted">Decided by</span><br />{t.decision.decided_by}</div>
        </div></details>}
      {t.handover && <Handover t={t} />}
      {t.handover_notes && <div className="small"><b>Arrival handover</b> (identity confirmed by {t.identity_confirmed_by}): {t.handover_notes}</div>}
      {t.events && t.events.length > 0 && <details><summary className="small strong">Event log ({t.events.length})</summary>
        <ul className="timeline">{t.events.map((e, i) => <li key={i}><span className="muted xs">{when(e.at)}</span> <b>{title(e.kind)}</b>{e.actor ? ` · ${e.actor}` : ""}
          {e.detail && Object.keys(e.detail).length > 0 && <span className="muted xs"> — {Object.entries(e.detail).map(([k, v]) => `${title(k)}: ${v}`).join(" · ")}</span>}</li>)}</ul></details>}
      {t.next_actions && t.next_actions.length > 0 && <div className="row gap end wrap">
        {t.next_actions.map((a) => <button key={a.action} className={open === a.action ? "primary" : DANGER.includes(a.action) ? "ghost danger-text" : "secondary"}
          onClick={() => setOpen(open === a.action ? null : a.action)}>{a.label}</button>)}
      </div>}
      {open && <ActionForm t={t} action={open} fleet={fleet} crewOptions={crewOptions} onDone={() => { setOpen(null); onChange(); }} onCancel={() => setOpen(null)} />}
    </Card>
  );
}
const DANGER = ["decline", "cancel", "clinical_hold", "divert", "return_to_origin", "swap_ambulance"];

function Requirements({ t, onChange }: { t: Transfer; onChange: () => void }) {
  const { busy, run } = useAction();
  const done = async (id: number) => { if (await run(() => api(`/transfer-tasks/${id}/done`, "POST", { note: "" }), "Task completed.")) onChange(); };
  const blockers = t.blockers || [];
  return (
    <div className="checklist">
      <div className="eyebrow">Before departure {blockers.length === 0 ? <Tag v="All requirements met" t="good" /> : <Tag v={`${blockers.length} outstanding`} t="warn" />}</div>
      <ul>
        <li className={t.transport?.status === "assigned" ? "ok" : ""}>Ambulance and crew assigned{t.transport?.ambulance ? ` — ${t.transport.ambulance}${t.transport.crew ? ` (${t.transport.crew})` : ""}` : ""}<span className="muted xs"> · dispatcher</span></li>
        <li className={t.recheck_current ? "ok" : ""}>Predeparture physician recheck{t.recheck_at ? ` — ${t.recheck_by}, ${when(t.recheck_at)}${t.recheck_current ? "" : " (expired)"}` : ""}<span className="muted xs"> · sending physician</span></li>
        {(t.tasks || []).filter((k) => k.status !== "cancelled").map((k) => <li key={k.id} className={k.status === "done" ? "ok" : ""}>
          {k.title}{!k.mandatory && <span className="muted xs"> (optional)</span>}<span className="muted xs"> · {ROLE_NAME[k.role] || title(k.role)}, {k.hospital_id}</span>
          {k.status === "done" ? <span className="muted xs"> — done by {k.done_by}</span> : k.mine ? <button className="secondary sm" disabled={busy} onClick={() => done(k.id)}>Mark done</button> : null}
        </li>)}
      </ul>
      {blockers.filter((b) => !b.startsWith("Open task") && !b.startsWith("Ambulance and crew") && !b.startsWith("Predeparture")).map((b) => <div key={b} className="bad-text small">⚠ {b}</div>)}
    </div>
  );
}

function TransportPanel({ t }: { t: Transfer }) {
  const tr = t.transport!;
  return (
    <div className="transport-box small">
      <div className="row between wrap"><span><b>Transport</b> · {tr.ambulance} · {tr.level.toUpperCase().replace("_", " ")}{tr.crew ? ` · crew: ${tr.crew}` : ""}</span>
        <span><Tag v={tr.status === "en_route" ? "In transit" : tr.status} />{tr.planned_minutes != null && <span className="muted"> planned {num(tr.planned_minutes)} min{tr.delay_minutes ? `, +${tr.delay_minutes} min reported delay` : ""}</span>}</span></div>
      {tr.updates.length > 0 && <ul className="timeline">{tr.updates.map((x, i) => <li key={i} className={x.severity}><span className="muted xs">{when(x.at)}</span> <b>{title(x.kind)}</b> — {x.text} <span className="muted xs">({x.by})</span></li>)}</ul>}
      <div className="muted xs">Updates are reported by the crew and dispatcher; there is no live vehicle tracking.</div>
    </div>
  );
}

function Handover({ t }: { t: Transfer }) {
  const h = t.handover!;
  const { user } = useAuth();
  if (user.role === "coordinator") return <div className="callout small">Handover identity: <b>{h.name}</b> · MRN {h.mrn}. Clinical details are restricted to the care team.</div>;
  return (
    <details open={t.state === "requested" && user.hospital_id === t.destination && user.role === "clinician"}>
      <summary className="small strong">Clinical handover packet</summary>
      <div className="handover" style={{ marginTop: 6 }}>
        <div><span className="muted">Patient</span><br /><b>{h.name}</b> · {h.age} y {h.sex} · MRN {h.mrn}</div>
        <div><span className="muted">Problem</span><br />{h.diagnosis || "—"}</div>
        <div><span className="muted">Triage</span><br />AI {h.ai_level ? `L${h.ai_level}` : "escalated"} → confirmed <b>L{h.confirmed_level}</b>{h.confirmed_by ? ` by ${h.confirmed_by}` : ""}</div>
        <div><span className="muted">Allergies · blood group</span><br />{h.allergies} · {h.blood_type === "unknown" ? "not recorded" : h.blood_type}</div>
        {h.pregnancy_status === "pregnant" && <div><span className="muted">Pregnancy</span><br /><b>{h.gestation_weeks} weeks</b></div>}
        <div><span className="muted">Latest vitals</span><br />{h.vitals ? `HR ${h.vitals.hr ?? "—"} · BP ${h.vitals.sbp ?? "—"}/${h.vitals.dbp ?? "—"} · RR ${h.vitals.rr ?? "—"} · SpO₂ ${h.vitals.spo2 ?? "—"}% · NEWS2 ${h.vitals.news2 ?? "—"}` : "—"}</div>
        <div><span className="muted">History</span><br />{h.conditions?.join(", ") || "—"}</div>
        <div><span className="muted">Active medicines</span><br />{h.medications?.length ? h.medications.join("; ") : "None"}</div>
      </div>
    </details>
  );
}

// ---------------------------------------------------------------- action forms
function ActionForm({ t, action, fleet, crewOptions, onDone, onCancel }: { t: Transfer; action: string; fleet: Ambulance[]; crewOptions: Center["crew_options"]; onDone: () => void; onCancel: () => void }) {
  const { network } = useAuth();
  const { busy, run } = useAction();
  const [key] = useState(() => (crypto.randomUUID ? crypto.randomUUID() : String(Math.random())));
  const [reason, setReason] = useState(""); const [ok, setOk] = useState(false);
  const usable = useMemo(() => fleet.filter((a) => a.status === "available" && (!t.needs_advanced || a.advanced) && (!t.needs_vent || a.vent_capable) && (!t.needs_isolation || a.isolation_capable)), [fleet, t]);
  const [amb, setAmb] = useState(usable[0]?.id || ""); const [crew, setCrew] = useState("");
  const [crewId, setCrewId] = useState(crewOptions.length === 1 ? String(crewOptions[0].staff_id) : "");
  const [kind, setKind] = useState<"delay" | "incident" | "deterioration" | "note">("delay"); const [delay, setDelay] = useState(0);
  const others = (network?.hospitals || []).filter((h) => h.active && h.id !== t.origin && h.id !== t.destination);
  const [dest, setDest] = useState(others[0]?.id || "");
  const submit = async () => {
    const body: Record<string, any> = { action, reason, idempotency_key: key };
    if (action === "clinical_recheck") body.recheck = ok;
    if (action === "assign_transport") Object.assign(body, { ambulance_id: amb || null, crew, crew_staff_id: Number(crewId) });
    if (action === "assign_crew") body.crew_staff_id = Number(crewId);
    if (action === "transit_update") Object.assign(body, { kind, text: reason, delay_minutes: delay, reason: "" });
    if (action === "divert") body.destination = dest;
    if (action === "arrive") Object.assign(body, { identity_confirmed: ok, handover_notes: reason, reason: "" });
    if (await run(() => api(`/transfers/${t.id}/action`, "POST", body), "Recorded.")) onDone();
  };
  const text = (label: string, ph: string, required = true) => <Field label={label} full><textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder={ph} maxLength={1000} required={required} /></Field>;
  const crewSelect = <Field label="Authorized transport reporting employee"><Select value={crewId} onChange={setCrewId} options={[["", "Select employee"], ...crewOptions.map((a) => [String(a.staff_id), a.username] as [string, string])]} /></Field>;
  const F: Record<string, { help: string; body?: ReactNode; can: boolean; label: string; danger?: boolean }> = {
    clinical_accept: { help: "Accept on clinical grounds: your hospital can provide the care this patient needs. The bed is confirmed separately by your coordinator or bed manager.", body: text("Note (optional)", "e.g. accept to medical ward; start antibiotics on arrival", false), can: true, label: "Clinically accept" },
    request_info: { help: "Ask the sending team for what you need before deciding. The request stays open until they answer.", body: text("Question", "e.g. latest lactate, oxygen requirement, CT result"), can: reason.trim().length >= 5, label: "Send question" },
    provide_info: { help: `Question: ${t.info_request || ""}`, body: text("Answer", "Clinical information requested"), can: reason.trim().length >= 5, label: "Send answer" },
    decline: { help: "Declining ends this request. The sending hospital can choose another destination.", body: text("Reason", "e.g. no specialist cover tonight"), can: !!reason.trim(), label: "Decline", danger: true },
    accept: { help: `Reserves a ${t.department_kind === "icu" ? "ICU" : "ward"} bed${t.needs_isolation ? " in an isolation room" : ""}${t.needs_vent ? " and a ventilator" : ""} in one transaction, and creates preparation tasks for both hospitals. The reservation expires if departure does not happen in time.`, can: true, label: "Confirm bed and reserve" },
    assign_transport: { help: "Assign a compatible ambulance and crew. The ambulance is reserved for this transfer.", body: <div className="form-grid two">
      <Field label="Ambulance">{usable.length ? <Select value={amb} onChange={setAmb} options={usable.map((a) => [a.id, `${a.call_sign}${a.advanced ? " · ALS" : ""}${a.vent_capable ? " · vent" : ""}${a.isolation_capable ? " · isolation" : ""}`] as [string, string])} /> : <span className="bad-text small">No compatible ambulance is available</span>}</Field>
      {crewSelect}<Field label="Crew notes (optional)"><input value={crew} onChange={(e) => setCrew(e.target.value)} placeholder="e.g. Paramedic + nurse escort" maxLength={200} /></Field></div>, can: usable.length > 0 && !!crewId, label: "Assign" },
    assign_crew: { help: "Confirm or replace the authorized reporting employee for this active trip. Existing vehicle and bed reservations remain unchanged.", body: <>{crewSelect}{text("Reason", "e.g. shift handover")}</>, can: !!crewId && reason.trim().length >= 5, label: "Confirm employee" },
    clinical_recheck: { help: "Confirm immediately before departure that the patient is still stable, the requirements are unchanged and transfer is still appropriate.", body: <>
      <label className="check strong"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> Patient reviewed now: stable, requirements unchanged, transfer still appropriate</label>{text("Note (optional)", "", false)}</>, can: ok, label: "Record recheck" },
    clinical_hold: { help: "Stops the transfer, releases every reservation and withdraws transfer clearance.", body: text("Clinical reason", "e.g. new hypotension"), can: !!reason.trim(), label: "Place clinical hold", danger: true },
    cancel: { help: "Cancels the transfer and releases every reservation (bed, ventilator, ambulance).", body: text("Reason", ""), can: !!reason.trim(), label: "Cancel transfer", danger: true },
    depart: { help: (t.blockers || []).length ? "Departure is blocked until every requirement is met:" : "All requirements are met. Confirm when the patient leaves with the crew.", body: (t.blockers || []).length ? <ul className="small bad-text">{t.blockers!.map((b) => <li key={b}>{b}</li>)}</ul> : null, can: !(t.blockers || []).length, label: "Confirm departure" },
    transit_update: { help: "Report what is happening during transport. Deterioration alerts both hospitals.", body: <>
      <div className="form-grid two"><Field label="Type"><Select value={kind} onChange={setKind} options={[["delay", "Delay"], ["incident", "Incident"], ["deterioration", "Patient deterioration"], ["note", "Note"]]} /></Field>
        <Field label="Added delay (minutes)"><input type="number" min={0} max={600} value={delay} onChange={(e) => setDelay(Math.max(0, Math.min(600, Number(e.target.value) || 0)))} /></Field></div>
      {text("Details", "e.g. traffic on the coastal road; SpO₂ falling to 88 %")}</>, can: reason.trim().length >= 3, label: "Send update" },
    swap_ambulance: { help: "Use when the vehicle cannot continue. The current one is set out of service and a compatible one takes over.", body: text("Reason", "e.g. vehicle fault"), can: !!reason.trim(), label: "Replace ambulance", danger: true },
    divert: { help: "Automatic diversion is unavailable in this prototype. Coordinate alternate acceptance externally; the original reservation remains protected.", body: <>
      <Field label="New destination"><Select value={dest} onChange={setDest} options={others.map((h) => [h.id, h.name] as [string, string])} /></Field>{text("Clinical or transport reason", "")}</>, can: false, label: "Divert", danger: true },
    return_to_origin: { help: "The patient returns to your hospital. The receiving reservation is released; your bed manager prepares a bed.", body: text("Reason", ""), can: reason.trim().length >= 5, label: "Return to sending hospital", danger: true },
    arrive: { help: t.outcome === "returning_to_origin" ? "The patient is back at your hospital. A free bed is allocated." : "The reserved bed becomes the patient's allocation and the patient's record moves to your hospital (same identity, new admission).", body: <>
      <label className="check strong"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> Identity checked with two identifiers against the handover packet</label>
      {text("Handover received", "Condition on arrival, lines, medicines given in transit, belongings, documents")}</>, can: ok && reason.trim().length >= 5, label: "Confirm arrival" },
    return: { help: "The ambulance is back at base and available again.", can: true, label: "Ambulance available" },
  };
  const f = F[action];
  return (
    <div className="action-form">
      <p className="small" style={{ marginTop: 0 }}>{f.help}</p>
      {f.body}
      <div className="row gap end"><button className="ghost" onClick={onCancel}>Close</button>
        <button className={f.danger ? "danger" : "primary"} disabled={busy || !f.can} onClick={submit}>{f.label}</button></div>
    </div>
  );
}

// ---------------------------------------------------------------- reviews, capacity, fleet
const REVIEW_NEXT: Record<string, string> = { awaiting_nurse: "Nurse: update observations and care needs", awaiting_physician: "Physician: decide suitability",
  suitable: "Coordinator: choose a destination", not_suitable: "Closed — not suitable", cancelled: "Cancelled" };

function ReviewTable({ rows }: { rows: Review[] }) {
  return (
    <Card title="Transfer eligibility reviews" sub="Each nominated patient gets a nurse reassessment and an independent physician decision. A triage level never decides suitability on its own.">
      <Table dense head={["Patient", "Reason", "Status", "Next step", "Started"]} empty="No open reviews." rows={rows.map((r) => [
        <Link to={`/patients/${r.patient_id}`}><b>{r.patient_name}</b></Link>,
        <span className="small">{INITIATION[r.initiation]}{r.reason ? <div className="muted">{r.reason}</div> : null}</span>,
        <Tag v={r.status === "suitable" && !r.ready_to_request ? "used" : r.status} />,
        <span className={`small ${r.my_turn ? "strong" : ""}`}>{r.status === "suitable" && !r.ready_to_request ? "Request sent or clearance replaced" : REVIEW_NEXT[r.status]}</span>,
        <span className="small">{ago(r.started_at)} · {r.started_by}</span>])} />
    </Card>
  );
}

function CapacityReview({ onChange }: { onChange: () => void }) {
  const { data, error, reload } = useApi<{ alerts: { kind: string; level: string; basis: string; message: string }[]; patients: any[]; total: number; note: string }>("/transfer-center/operational-review");
  const { prompt } = useUi();
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  const initiation = data.alerts.some((a) => a.basis === "actual") ? "current_overload" : data.alerts.length ? "predicted_overload" : "medical_necessity";
  const nominate = async (p: any) => {
    const reason = await prompt({ title: `Nominate ${p.name} for transfer review`, body: `Reason: ${INITIATION[initiation]}. The patient's nurse gets a reassessment task; the physician then decides whether transfer is suitable.`, confirmLabel: "Start review" });
    if (!reason) return;
    if (await run(() => api(`/patients/${p.id}/transfer-review`, "POST", { initiation, reason }), "Review started. The nurse has a reassessment task.")) { reload(); onChange(); }
  };
  return (
    <div className="stack">
      {data.alerts.length ? data.alerts.map((a, i) => <div key={i} className={`callout ${a.basis === "actual" ? "bad" : "warn"}`}><b>{title(a.kind)} · {title(a.level)}</b> — {a.message}</div>)
        : <div className="callout">No capacity warning is open. Reviews can still be started for medical necessity from the patient's page.</div>}
      <Card title="Admitted patients" sub={`${data.note} The list is in admission order, not a ranking.`}>
        <Table dense head={["Patient", "Unit", "Needs", "Confirmed triage", "Admitted", "Attending", ""]} empty="No admitted patients available for review." rows={data.patients.map((p) => [
          <Link to={`/patients/${p.id}`}><b>{p.name}</b></Link>, title(p.department_kind), <span className="small">{title(p.specialty)}{p.needs_vent ? " · vent" : ""}{p.needs_isolation ? " · isolation" : ""}</span>,
          <Level n={p.confirmed_level} />, <span className="small">{p.admitted_at ? ago(p.admitted_at) : "—"}</span>, <span className="small">{p.attending || "—"}</span>,
          <button className="secondary sm" disabled={busy} onClick={() => nominate(p)}>Nominate</button>])} />
        {data.total > data.patients.length && <p className="muted small">Showing {data.patients.length} of {data.total}.</p>}
      </Card>
    </div>
  );
}

function Fleet({ rows, onChange }: { rows: Ambulance[]; onChange: () => void }) {
  const { user } = useAuth();
  const { busy, run } = useAction();
  const set = async (a: Ambulance, status: string) => { if (await run(() => api(`/ambulances/${a.id}`, "PATCH", { status }), "Ambulance updated.")) onChange(); };
  const canEdit = ["dispatcher", "manager"].includes(user.role);
  return (
    <Card title="Ambulance fleet" sub="Availability for transfers from this hospital. Vehicles on a job are released by the transfer workflow.">
      <Table dense head={["Call sign", "Capability", "Status", "Current transfer", ""]} rows={rows.map((a) => [
        <b>{a.call_sign}</b>, <span className="small">{a.advanced ? "ALS" : "BLS"}{a.vent_capable ? " · ventilator" : ""}{a.isolation_capable ? " · isolation" : ""}</span>,
        <Tag v={a.status} />, a.transfer_id || "—",
        canEdit && a.status === "available" ? <button className="ghost sm" disabled={busy} onClick={() => set(a, "out_of_service")}>Out of service</button>
          : canEdit && a.status === "out_of_service" ? <button className="secondary sm" disabled={busy} onClick={() => set(a, "available")}>Back in service</button> : ""])} />
    </Card>
  );
}
