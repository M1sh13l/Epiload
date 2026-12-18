import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import { Card, ErrorBox, Level, Loading, Tag, useAction, useApi } from "../ui";

type Board = {
  department: string; beds_per_nurse: number; unassigned: number; target_acuity: number | null; can_edit: boolean;
  nurses: { id: number; name: string; title: string; position: string; certifications: string[]; patients: number; acuity: number; beds: string[]; over_ratio: boolean }[];
  patients: { id: string; name: string; bed: string; level: number | null; news2: number | null; vent: boolean; isolation: boolean; pregnant: boolean; acuity: number; assigned_staff_id: number | null; assigned_name: string | null }[];
};

export default function Assignments() {
  const { user } = useAuth();
  const [kind, setKind] = useState<"general" | "icu">("general");
  const director = user.position === "director_of_nursing";
  const { data, error, reload, setData } = useApi<Board>(`/assignments${director ? `?kind=${kind}` : ""}`, [kind]);
  const [draft, setDraft] = useState<Record<string, number | null>>({});
  const [find, setFind] = useState("");
  const { busy, run } = useAction();
  useEffect(() => { if (data) setDraft(Object.fromEntries(data.patients.map((p) => [p.id, p.assigned_staff_id]))); }, [data]);
  const load = useMemo(() => {
    const m: Record<number, { n: number; a: number }> = {};
    data?.patients.forEach((p) => { const s = draft[p.id]; if (s != null) { m[s] = m[s] || { n: 0, a: 0 }; m[s].n++; m[s].a += p.acuity; } });
    return m;
  }, [draft, data]);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading what="Loading assignments" />;
  const changed = data.patients.filter((p) => draft[p.id] !== p.assigned_staff_id).length;
  const suggest = async () => {
    let plan: Record<string, number | null> = {};
    if (await run(async () => { plan = (await api<{ plan: Record<string, number | null> }>(`/assignments/suggest${director ? `?kind=${kind}` : ""}`, "POST")).plan; }, "Suggestion ready — review and publish")) setDraft(plan);
  };
  const publish = async () => {
    const plan = Object.fromEntries(data.patients.filter((p) => draft[p.id] !== p.assigned_staff_id).map((p) => [p.id, draft[p.id]]));
    let b: Board | null = null;
    if (await run(async () => { b = await api<Board>("/assignments", "POST", { kind: director ? kind : undefined, plan }); }, "Assignments published to the nurses")) setData(b);
  };
  const unassigned = data.patients.filter((p) => draft[p.id] == null);
  const PatientLine = ({ p }: { p: Board["patients"][number] }) => (
    <div className={`pline ${draft[p.id] !== p.assigned_staff_id ? "changed" : ""}`}>
      <b className="pl-bed">{p.bed}</b>
      <div className="pl-name"><a href={`/patients/${p.id}`}>{p.name}</a>
        <div className="row gap xs">{p.level && <Level n={p.level} />}{p.news2 != null && <span className="muted">NEWS2 {p.news2}</span>}
          {p.vent && <Tag v="vent" t="warn" />}{p.isolation && <Tag v="isolation" t="warn" />}{p.pregnant && <Tag v="pregnant" t="orange" />}</div></div>
      <span className="pl-load" title="Care load points">{p.acuity}</span>
      {data.can_edit && <select value={draft[p.id] ?? ""} onChange={(e) => setDraft({ ...draft, [p.id]: e.target.value ? Number(e.target.value) : null })} aria-label={`Move ${p.name}`}>
        <option value="">Move to…</option>{data.nurses.map((n) => <option key={n.id} value={n.id}>{n.name} ({load[n.id]?.n || 0})</option>)}</select>}
    </div>
  );
  return (
    <div className="stack">
      <Card title={`Shift assignments · ${data.department === "icu" ? "Adult ICU" : "Adult general ward"}`}
        sub={data.can_edit ? `As charge nurse you assign this shift's patients. “Suggest” shares the work fairly: sicker patients count more, ventilated patients go to critical-care-trained nurses, nobody goes over 1:${data.beds_per_nurse}, nurses keep the patients they had, and each nurse's beds are close together.` : "Assignments are made by the charge nurse. This is the current plan for your unit."}
        actions={<>
          {director && <div className="seg"><button className={kind === "general" ? "active" : ""} onClick={() => setKind("general")}>Ward</button><button className={kind === "icu" ? "active" : ""} onClick={() => setKind("icu")}>ICU</button></div>}
          {data.can_edit && <button className="secondary" disabled={busy} onClick={suggest}>Suggest assignments</button>}
          {data.can_edit && <button className="primary" disabled={busy || !changed} onClick={publish}>Publish{changed ? ` (${changed})` : ""}</button>}
        </>}>
        <div className="stat-row">
          <div className="stat"><div className="stat-l">Patients</div><div className="stat-v">{data.patients.length}</div></div>
          <div className="stat"><div className="stat-l">Nurses on shift</div><div className="stat-v">{data.nurses.length}</div><div className="stat-s">ratio 1 : {data.beds_per_nurse}</div></div>
          <div className={`stat ${data.unassigned ? "bad" : ""}`}><div className="stat-l">Unassigned</div><div className="stat-v">{data.patients.filter((p) => draft[p.id] == null).length}</div></div>
          <div className="stat"><div className="stat-l">Fair load per nurse</div><div className="stat-v">{data.target_acuity ?? "—"}</div><div className="stat-s">care-load points · charge nurse takes half</div></div>
          <div className={`stat ${data.nurses.some((n) => (load[n.id]?.n || 0) > data.beds_per_nurse) ? "warn" : ""}`}><div className="stat-l">Over ratio</div><div className="stat-v">{data.nurses.filter((n) => (load[n.id]?.n || 0) > data.beds_per_nurse).length}</div></div>
        </div>
      </Card>
      <Card title="By nurse" sub={data.can_edit ? "Each card is one nurse's patients for this shift. Use “Move to” to change a pairing, then Publish." : undefined}
        actions={<input className="search" placeholder="Find nurse or patient" value={find} onChange={(e) => setFind(e.target.value)} />}>
        {unassigned.length > 0 && <div className="nurse-card unassigned"><div className="nc-head"><b>Not assigned</b><span className="tag bad">{unassigned.length}</span></div>
          {unassigned.map((p) => <PatientLine key={p.id} p={p} />)}</div>}
        <div className="nurse-grid">
          {data.nurses.filter((n) => !find || n.name.toLowerCase().includes(find.toLowerCase()) || data.patients.some((p) => draft[p.id] === n.id && p.name.toLowerCase().includes(find.toLowerCase()))).map((n) => {
            const l = load[n.id] || { n: 0, a: 0 };
            const mine = data.patients.filter((p) => draft[p.id] === n.id);
            return (
              <div key={n.id} className={`nurse-card ${l.n > data.beds_per_nurse ? "over" : ""}`}>
                <div className="nc-head"><div><b>{n.name}</b>{n.position === "charge_nurse" && <span className="tag info" style={{ marginLeft: 6 }}>Charge nurse</span>}
                  <div className="muted xs">{n.title} · {n.certifications.join(", ")}</div></div>
                  <div className="nc-load"><b>{l.n}</b><span>patients</span><small>load {l.a}</small></div></div>
                {mine.map((p) => <PatientLine key={p.id} p={p} />)}
                {!mine.length && <p className="muted small">No patients.</p>}
                {l.n > data.beds_per_nurse && <div className="xs bad-text">More patients than the 1:{data.beds_per_nurse} ratio</div>}
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}

/* Care load points (shown on each patient): a stable patient = 1–2 points; triage level 1 adds 4, level 2 adds 3, level 3 adds 2;
   ventilator +2, isolation +1, NEWS2 5–6 +1 or 7+ +2, pregnancy +1. They only balance the work between nurses. */
