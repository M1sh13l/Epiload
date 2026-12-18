import { Link } from "react-router-dom";
import { Card, ErrorBox, Level, Loading, Table, Tag, ago, useApi } from "../ui";

type WL = { my_inpatients: number; clinic_today: number;
  to_confirm: { id: string; name: string; ai_level: number | null; action: string; since: string }[];
  to_triage: { id: string; name: string; since: string }[];
  messages: { id: number; patient_id: string; patient: string; from: string; priority: string; body: string; at: string }[];
  results: { id: number; patient_id: string; patient: string; test: string; value: number; unit: string; flag: string; at: string }[] };

export default function PhysicianHome() {
  const { data, error, reload } = useApi<WL>("/physician/worklist", [], 30000);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading what="Loading worklist" />;
  return (
    <div className="stack">
      <div className="stat-row">
        <Link to="/ward" className="stat"><div className="stat-l">My inpatients</div><div className="stat-v">{data.my_inpatients}</div><div className="stat-s">attending</div></Link>
        <div className={`stat ${data.to_confirm.length ? "warn" : ""}`}><div className="stat-l">Triage to confirm</div><div className="stat-v">{data.to_confirm.length}</div><div className="stat-s">emergency department</div></div>
        <div className={`stat ${data.messages.some((m) => m.priority === "urgent") ? "bad" : ""}`}><div className="stat-l">Messages from nursing</div><div className="stat-v">{data.messages.length}</div></div>
        <div className="stat"><div className="stat-l">Results to review</div><div className="stat-v">{data.results.length}</div><div className="stat-s">abnormal, my patients</div></div>
        <Link to="/outpatients" className="stat"><div className="stat-l">Clinic today</div><div className="stat-v">{data.clinic_today}</div><div className="stat-s">remaining appointments</div></Link>
      </div>
      <div className="grid g2">
        <Card title={<span>Triage to confirm <span className="ai-chip">AI · Model 1</span></span>} sub="The AI has suggested a level (or withheld it). Your confirmed level is the one used.">
          <Table dense head={["Patient", "AI suggestion", "Safety check", "Waiting", ""]} empty="Nothing to confirm."
            rows={data.to_confirm.map((p) => [<b>{p.name}</b>, (p as any).safety_level ? <span><Level n={(p as any).safety_level} /> <span className="xs bad-text">safety pre-check</span></span> : <Level n={p.ai_level} ai />, <Tag v={p.action} />, ago(p.since), <Link className="btn primary sm" to={`/patients/${p.id}`}>Review</Link>])} />
          {data.to_triage.length > 0 && <p className="small muted">{data.to_triage.length} patient(s) waiting for the nurse's triage assessment.</p>}
        </Card>
        <Card title="Messages from nursing" sub="About your patients">
          <Table dense head={["", "Patient", "From", "Message", ""]} empty="No unacknowledged messages."
            rows={data.messages.map((m) => [m.priority === "urgent" ? <Tag v="urgent" t="bad" /> : "", <b>{m.patient}</b>, <span className="small">{m.from}</span>, <span className="small">{m.body}</span>,
              <Link className="btn secondary sm" to={`/patients/${m.patient_id}`}>Open</Link>])} />
        </Card>
      </div>
      <Card title="Abnormal results · my patients">
        <Table dense head={["Patient", "Test", "Result", "Flag", "When", ""]} empty="No results waiting."
          rows={data.results.map((r) => [<b>{r.patient}</b>, r.test, `${r.value} ${r.unit}`, <Tag v={r.flag.startsWith("H") ? "high" : "low"} t={r.flag.length > 1 ? "bad" : "warn"} />, ago(r.at),
            <Link className="btn secondary sm" to={`/patients/${r.patient_id}`}>Open</Link>])} />
      </Card>
    </div>
  );
}
