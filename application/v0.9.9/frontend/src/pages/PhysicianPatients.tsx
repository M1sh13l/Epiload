import { useMemo, useState } from "react";
import { useAuth } from "../App";
import PatientChart, { BoardPatient, FlagChips, NewsBadge } from "../clinical";
import { ErrorBox, Level, Loading, Table, useApi } from "../ui";

type Board = { me: { staff_id: number | null; name: string; kind: string | null }; scope: "mine" | "ward"; kind: "general" | "icu";
  ward: { occupied: number; staffed: number }; patients: (BoardPatient & { attending?: string | null; covering?: boolean })[] };

/** Physician rounds list: own (attending) patients plus, while on duty, the unit's patients being cross-covered. */
export default function PhysicianPatients() {
  const {user}=useAuth();
  const [view, setView] = useState<"mine" | "general" | "icu">("mine");
  const path = view === "mine" ? "/ward/board?scope=mine" : `/ward/board?scope=ward&kind=${view}`;
  const { data, error, reload } = useApi<Board>(path, [view], 30000);
  const [sel, setSel] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const rows = useMemo(() => (data?.patients || []).filter((p) => !q || `${p.full_name} ${p.mrn} ${p.bed} ${p.diagnosis}`.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => (a.confirmed_level ?? (a as any).provisional_level ?? 9) - (b.confirmed_level ?? (b as any).provisional_level ?? 9) || (b.vitals?.news2 ?? 0) - (a.vitals?.news2 ?? 0)), [data, q]);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading what="Loading patients" />;
  const own = rows.filter((p) => !p.covering).length, cover = rows.length - own;
  return (
    <div className="stack">
      <div className="row between wrap">
        <div className="seg big">
          <button className={view === "mine" ? "active" : ""} onClick={() => setView("mine")}>My patients</button>
          {(user.position === "consultant" || data.me.kind === "general") && <button className={view === "general" ? "active" : ""} onClick={() => setView("general")}>General ward</button>}
          {(user.position === "consultant" || data.me.kind === "icu") && <button className={view === "icu" ? "active" : ""} onClick={() => setView("icu")}>ICU</button>}
        </div>
        <div className="row gap"><span className="small muted">{view === "mine" ? `${own} attending${cover ? ` · ${cover} covering (their physician is off duty)` : ""}` : `${rows.length} inpatients`}</span>
          <input className="search" placeholder="Find patient, bed or problem" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      </div>
      <div className={sel ? "rounds split" : "rounds"}>
        <div className="card flush">
          <Table head={["Bed", "Patient", "Triage", "NEWS2", "Problem", "Flags", "To do", view === "mine" ? "" : "Attending"]} empty="No patients."
            rows={rows.map((p) => [
              <b>{p.bed || "—"}</b>,
              <button className="link-row" onClick={() => setSel(p.id)}><b>{p.full_name}</b><div className="muted xs">{p.age} y {p.sex[0]} · MRN {p.mrn}</div></button>,
              (p.confirmed_level ? <Level n={p.confirmed_level} /> : (p as any).provisional_level ? <span><Level n={(p as any).provisional_level} /> <span className="xs bad-text">unconfirmed</span></span> : <Level n={null} />), p.vitals ? <NewsBadge v={p.vitals} /> : "—",
              <span className="small">{p.diagnosis}</span>, <FlagChips f={p.flags} allergies={p.allergies} />,
              <span className="small">{p.alerts.filter((a) => ["critical", "high"].includes(a.severity)).map((a) => a.text).join(" · ") || "—"}</span>,
              view === "mine" ? (p.covering ? <span className="tag orange">Covering</span> : "") : <span className="small">{p.attending || "—"}</span>,
            ])} />
        </div>
        {sel && <div className="rounds-chart"><div className="row end"><button className="ghost sm" onClick={() => setSel(null)}>Close ✕</button></div><PatientChart pid={sel} onChange={reload} /></div>}
      </div>
    </div>
  );
}
