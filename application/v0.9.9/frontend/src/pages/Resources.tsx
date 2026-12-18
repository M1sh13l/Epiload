import { FormEvent, useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import { DeptCard } from "./Overview";
import { Card, ErrorBox, Field, Loading, Select, Table, Tabs, Tag, title, useAction, useApi, useUi } from "../ui";

const SPECIALTIES = ["general_medicine", "general_surgery", "respiratory", "critical_care", "cardiology", "neurology", "trauma"];

export default function Resources() {
  const { user, network, refreshNetwork } = useAuth();
  const [hid, setHid] = useState(user.hospital_id || network!.hospitals[0].id);
  const [tab, setTab] = useState<"beds" | "staff" | "equipment" | "ambulances" | "specialties">("beds");
  const canEdit = user.role === "admin" || (user.role === "manager" && user.hospital_id === hid);
  const h = network!.hospitals.find((x) => x.id === hid)!;
  return (
    <div className="stack">
      <div className="row between wrap">
        {user.role === "admin" ? <Select label="Hospital" value={hid} onChange={setHid} options={network!.hospitals.map((x) => [x.id, x.name] as [string, string])} /> : <h2 className="h2">{h.name}</h2>}
        <Tabs value={tab} onChange={setTab} items={[["beds", "Rooms & beds"], ["staff", "Staff & shifts"], ["equipment", "Ventilators"], ["ambulances", "Ambulances"], ["specialties", "Specialties"]]} />
      </div>
      
      <div className="grid g2">{(["general", "icu"] as const).map((k) => <DeptCard key={k} d={h.departments[k]} />)}</div>
      {tab === "beds" && <Beds hid={hid} canEdit={canEdit} onChange={refreshNetwork} />}
      {tab === "staff" && <StaffTab hid={hid} canEdit={canEdit} onChange={refreshNetwork} />}
      {tab === "equipment" && <Equipment hid={hid} canEdit={canEdit} onChange={refreshNetwork} />}
      {tab === "ambulances" && <Ambulances hid={hid} canEdit={canEdit} onChange={refreshNetwork} />}
      {tab === "specialties" && <Specialties hid={hid} canEdit={canEdit} current={h.specialties} onChange={refreshNetwork} />}
    </div>
  );
}

function Beds({ hid, canEdit, onChange }: { hid: string; canEdit: boolean; onChange: () => void }) {
  const { data, error, reload } = useApi<any[]>(`/hospitals/${hid}/layout`);
  const { busy, run } = useAction();
  const [dep, setDep] = useState<"general" | "icu">("icu");
  const [room, setRoom] = useState({ label: "", beds: "1", isolation: false });
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const d = data.find((x) => x.kind === dep);
  const toggle = async (b: any) => {
    if (!canEdit || b.unavailable_reason === "cleaning" || !["available", "out_of_service"].includes(b.status)) return;
    if (await run(() => api(`/beds/${b.id}`, "PATCH", { status: b.status === "available" ? "out_of_service" : "available" }), `Bed ${b.label} ${b.status === "available" ? "taken out of service" : "returned to service"}.`)) { reload(); onChange(); }
  };
  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(() => api(`/hospitals/${hid}/rooms`, "POST", { kind: dep, label: room.label, beds: Number(room.beds), isolation: room.isolation }), "Room added.")) { setRoom({ label: "", beds: "1", isolation: false }); reload(); onChange(); }
  };
  return (
    <Card title="Rooms and beds" actions={<Tabs value={dep} onChange={setDep} items={[["general", "General ward"], ["icu", "ICU"]]} />}
      sub={canEdit ? "Click a free or maintenance bed to toggle it. Beds awaiting cleaning must be confirmed on the Bed board by authorised hospital staff." : undefined}>
      <div className="legend"><span><i className="bed-available" />Physical vacancy</span><span><i className="bed-occupied" />Occupied</span><span><i className="bed-reserved" />Reserved</span><span><i className="bed-cleaning" />Awaiting cleaning</span><span><i className="bed-out_of_service" />Out of service</span><span><i className="iso-dot" />Isolation room</span></div>
      <div className="room-grid">{d.rooms.map((r: any) => (
        <div key={r.id} className={`room ${r.isolation ? "iso" : ""}`}><div className="room-label">{r.label}{r.isolation && " · ISO"}</div>
          <div className="beds">{r.beds.map((b: any) => <button key={b.id} disabled={busy || !canEdit || b.unavailable_reason === "cleaning" || !["available", "out_of_service"].includes(b.status)} className={`bed bed-${b.unavailable_reason === "cleaning" ? "cleaning" : b.status}`} aria-label={`${b.label} · ${b.unavailable_reason === "cleaning" ? "Awaiting cleaning" : title(b.status)}`} title={`${b.label} · ${b.unavailable_reason === "cleaning" ? "Awaiting cleaning" : title(b.status)}${b.patient_id ? " · " + b.patient_id : ""}`} onClick={() => toggle(b)} />)}</div>
        </div>))}</div>
      {canEdit && <form className="row gap wrap end-items" onSubmit={add} style={{ marginTop: 16 }}>
        <Field label="New room label"><input required maxLength={40} value={room.label} onChange={(e) => setRoom({ ...room, label: e.target.value })} placeholder={dep === "icu" ? "ICU-201" : "G-201"} /></Field>
        <Field label="Beds"><input type="number" min={1} max={12} value={room.beds} onChange={(e) => setRoom({ ...room, beds: e.target.value })} /></Field>
        {dep === "icu" && <label className="check"><input type="checkbox" checked={room.isolation} onChange={(e) => setRoom({ ...room, isolation: e.target.checked })} /> Isolation-capable</label>}
        <button className="secondary" disabled={busy}>Add room</button>
      </form>}
    </Card>
  );
}

function StaffTab({ hid, canEdit, onChange }: { hid: string; canEdit: boolean; onChange: () => void }) {
  const { data, error, reload } = useApi<any[]>(`/hospitals/${hid}/staff`);
  const { network } = useAuth();
  const h = network!.hospitals.find((x) => x.id === hid)!;
  const { busy, run } = useAction();
  const [shift, setShift] = useState<Record<string, string>>({});
  const [n, setN] = useState({ display_name: "", role: "nurse", department: "general", on_shift: false });
  const [filter, setFilter] = useState("all");
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const rows = data.filter((s) => filter === "all" || s.department === filter);
  const patch = async (s: any, body: any) => { if (await run(() => api(`/staff/${s.id}`, "PATCH", body), "Roster updated.")) { reload(); onChange(); } };
  return (
    <div className="stack">
      <div className="grid g2">{(["general", "icu"] as const).map((k) => {
        const d = h.departments[k], roster = data.filter((s) => s.department === k && s.role === "nurse" && s.active).length;
        return <Card key={k} title={`${title(k)} · nurse staffing`} sub={`Staffed beds = min(in-service beds, nurses on shift × ${d.beds_per_nurse}).`}>
          <div className="row gap wrap end-items"><Field label={`Nurses on shift (roster ${roster})`}><input type="number" min={0} max={roster} disabled={!canEdit} value={shift[k] ?? d.nurses_on_shift} onChange={(e) => setShift({ ...shift, [k]: e.target.value })} /></Field>
            {canEdit && <button className="secondary" disabled={busy} onClick={async () => { if (await run(() => api(`/hospitals/${hid}/shift`, "POST", { kind: k, nurses_on_shift: Number(shift[k] ?? d.nurses_on_shift) }), "Shift updated.")) { reload(); onChange(); } }}>Apply shift</button>}
            <span className="small">→ <b>{Math.min(d.in_service, Number(shift[k] ?? d.nurses_on_shift) * d.beds_per_nurse)}</b> staffed beds ({d.occupied} occupied)</span></div>
        </Card>;
      })}</div>
      <Card title="Staff roster" actions={<Select label="Department filter" value={filter} onChange={setFilter} options={[["all", "All departments"], ["general", "General"], ["icu", "ICU"]]} />}>
        <div style={{ maxHeight: 420, overflow: "auto" }}><Table dense head={["Code", "Name", "Role", "Department", "Shift", "Status", ""]} rows={rows.map((s) => [
          <span className="small">{s.code}</span>, s.display_name, title(s.role), title(s.department || "—"), <Tag v={s.on_shift ? "On shift" : "Off shift"} />, <Tag v={s.active ? "Active" : "Inactive"} />,
          canEdit ? <span className="row gap"><button className="ghost sm" disabled={busy || !s.active} onClick={() => patch(s, { on_shift: !s.on_shift })}>{s.on_shift ? "End shift" : "Start shift"}</button>
            <button className="ghost sm" disabled={busy} onClick={() => patch(s, { active: !s.active })}>{s.active ? "Deactivate" : "Reactivate"}</button></span> : "",
        ])} /></div>
        {canEdit && <form className="row gap wrap end-items" style={{ marginTop: 14 }} onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/hospitals/${hid}/staff`, "POST", n), "Staff member added.")) { setN({ ...n, display_name: "" }); reload(); onChange(); } }}>
          <Field label="Display name"><input required minLength={2} value={n.display_name} onChange={(e) => setN({ ...n, display_name: e.target.value })} placeholder="Full name" /></Field>
          <Field label="Role"><Select value={n.role} onChange={(v) => setN({ ...n, role: v })} options={["nurse", "physician", "respiratory_therapist", "other"]} /></Field>
          <Field label="Department"><Select value={n.department} onChange={(v) => setN({ ...n, department: v })} options={["general", "icu"]} /></Field>
          <label className="check"><input type="checkbox" checked={n.on_shift} onChange={(e) => setN({ ...n, on_shift: e.target.checked })} /> On shift now</label>
          <button className="secondary" disabled={busy}>Add staff</button>
        </form>}
      </Card>
    </div>
  );
}

function Equipment({ hid, canEdit, onChange }: { hid: string; canEdit: boolean; onChange: () => void }) {
  const { data, error, reload } = useApi<any>(`/hospitals/${hid}/equipment`);
  const { busy, run } = useAction();
  const [count, setCount] = useState("1");
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  return (
    <Card title="Ventilators">
      <Table dense head={["Device", "Status", "Assignment", ""]} rows={data.ventilators.map((v: any) => [v.code, <Tag v={v.status} />,
        v.in_use ? <Tag v="In use" t="warn" /> : v.reserved ? <Tag v="Reserved" /> : <Tag v="Available" />,
        canEdit && !v.in_use && !v.reserved ? <button className="ghost sm" disabled={busy} onClick={async () => { if (await run(() => api(`/ventilators/${v.id}`, "PATCH", { status: v.status === "operational" ? "maintenance" : "operational" }), "Ventilator updated.")) { reload(); onChange(); } }}>{v.status === "operational" ? "Send to maintenance" : "Return to service"}</button> : ""])} />
      {canEdit && <form className="row gap end-items" style={{ marginTop: 14 }} onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/hospitals/${hid}/ventilators`, "POST", { count: Number(count) }), "Ventilators added.")) { reload(); onChange(); } }}>
        <Field label="Add ventilators"><input type="number" min={1} max={50} value={count} onChange={(e) => setCount(e.target.value)} /></Field><button className="secondary" disabled={busy}>Add</button></form>}
    </Card>
  );
}

function Ambulances({ hid, canEdit, onChange }: { hid: string; canEdit: boolean; onChange: () => void }) {
  const { data, error, reload } = useApi<any>(`/hospitals/${hid}/equipment`);
  const { busy, run } = useAction();
  const [a, setA] = useState({ call_sign: "", advanced: false, vent_capable: false, isolation_capable: false });
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  return (
    <Card title="Ambulance fleet">
      <Table dense head={["Ambulance", "Capabilities", "Status", ""]} rows={data.ambulances.map((x: any) => [x.id, [x.advanced && "Advanced", x.vent_capable && "Ventilator", x.isolation_capable && "Isolation"].filter(Boolean).join(" · ") || "Basic",
        <Tag v={x.status} />, canEdit && ["available", "out_of_service"].includes(x.status) ? <button className="ghost sm" disabled={busy} onClick={async () => { if (await run(() => api(`/ambulances/${x.id}`, "PATCH", { status: x.status === "available" ? "out_of_service" : "available" }), "Ambulance updated.")) { reload(); onChange(); } }}>{x.status === "available" ? "Take out of service" : "Return to service"}</button> : ""])} />
      {canEdit && <form className="row gap wrap end-items" style={{ marginTop: 14 }} onSubmit={async (e) => { e.preventDefault(); if (await run(() => api(`/hospitals/${hid}/ambulances`, "POST", a), "Ambulance added.")) { setA({ ...a, call_sign: "" }); reload(); onChange(); } }}>
        <Field label="Call sign"><input required minLength={2} value={a.call_sign} onChange={(e) => setA({ ...a, call_sign: e.target.value })} placeholder="AMB09" /></Field>
        {(["advanced", "vent_capable", "isolation_capable"] as const).map((k) => <label key={k} className="check"><input type="checkbox" checked={a[k]} onChange={(e) => setA({ ...a, [k]: e.target.checked })} /> {title(k)}</label>)}
        <button className="secondary" disabled={busy}>Add ambulance</button></form>}
    </Card>
  );
}

function Specialties({ hid, canEdit, current, onChange }: { hid: string; canEdit: boolean; current: string[]; onChange: () => void }) {
  const [sel, setSel] = useState<string[]>(current);
  const { busy, run } = useAction();
  const { confirm } = useUi();
  return (
    <Card title="Specialties">
      <div className="row gap wrap">{SPECIALTIES.map((s) => <label key={s} className="check"><input type="checkbox" disabled={!canEdit} checked={sel.includes(s)} onChange={(e) => setSel(e.target.checked ? [...sel, s] : sel.filter((x) => x !== s))} /> {title(s)}</label>)}</div>
      {canEdit && <div className="row end"><button className="primary" disabled={busy} onClick={async () => { if (await confirm({ title: "Save specialties?", confirmLabel: "Save" })) if (await run(() => api(`/hospitals/${hid}/capabilities`, "PUT", { specialties: sel }), "Specialties saved.")) onChange(); }}>Save</button></div>}
    </Card>
  );
}
