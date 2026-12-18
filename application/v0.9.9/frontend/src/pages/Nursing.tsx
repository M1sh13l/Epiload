import { useState } from "react";
import { useAuth } from "../App";
import { Card, ErrorBox, Loading, Table, Tabs, Tag, ago, useApi } from "../ui";
import type { ScheduleRequest } from "../schedule";
import { Accounts, AcctReq, Directory, Requests, Roster } from "./StaffSchedules";

type Overview = { shift: { day: string; code: string }; units: { kind: string; name: string; occupied: number; staffed: number; nurses_on_shift: number;
  plan_per_shift: number | null; safe_minimum: number; beds_per_nurse: number; status: string; charge_nurse: string | null; head_nurse: string | null;
  bedside_nurses: number; pending_requests: number; incidents_7d: number }[] };
type Tab = "overview" | "requests" | "roster" | "staff" | "accounts" | "incidents";

export default function Nursing() {
  const { user } = useAuth();
  const director = user.position === "director_of_nursing" || user.role === "admin";
  const [tab, setTab] = useState<Tab>("overview");
  const ov = useApi<Overview>("/nursing/overview", [], 30000);
  const reqs = useApi<ScheduleRequest[]>("/schedule/requests?status=pending", [], 30000);
  const accts = useApi<AcctReq[]>("/accounts/requests", [], 30000);
  const myUnit = !director ? (ov.data?.units[0]?.kind as "general" | "icu" | undefined) : undefined;
  const n = (v?: number) => (v ? <span className="count info">{v}</span> : null);
  return (
    <div className="stack">
      <Tabs value={tab} onChange={setTab} items={[["overview", director ? "Hospital nursing" : "My unit"], ["requests", <>Schedule requests {n(reqs.data?.length)}</>],
        ["roster", "Roster"], ["staff", "Nursing staff"], ["accounts", <>Sign-in requests {n(accts.data?.length)}</>], ["incidents", "Incidents"]]} />
      {tab === "overview" && (ov.error ? <ErrorBox msg={ov.error} retry={ov.reload} /> : !ov.data ? <Loading /> : (
        <div className="grid g2">{ov.data.units.map((u) => (
          <Card key={u.kind} title={u.name} sub={`Head nurse: ${u.head_nurse || "—"}`} actions={<Tag v={u.status === "ok" ? "fully staffed" : u.status === "below_plan" ? "below plan" : "below safe minimum"} t={u.status === "ok" ? "good" : u.status === "below_plan" ? "warn" : "bad"} />}>
            <div className="stat-row" style={{ gridTemplateColumns: "repeat(3, minmax(0,1fr))" }}>
              <div className="stat"><div className="stat-l">Nurses on {ov.data!.shift.code === "D" ? "day" : "night"} shift</div><div className="stat-v">{u.nurses_on_shift}</div><div className="stat-s">plan {u.plan_per_shift} · safe min {u.safe_minimum}</div></div>
              <div className="stat"><div className="stat-l">Patients</div><div className="stat-v">{u.occupied}</div><div className="stat-s">staffed beds {u.staffed} · 1:{u.beds_per_nurse}</div></div>
              <div className="stat"><div className="stat-l">Charge nurse now</div><div className="stat-v" style={{ fontSize: 15 }}>{u.charge_nurse || "None"}</div></div>
            </div>
            <div className="row gap wrap small" style={{ marginTop: 10 }}><span>{u.bedside_nurses} bedside nurses</span><span>· {u.pending_requests} pending requests</span><span>· {u.incidents_7d} incidents (7 days)</span></div>
          </Card>
        ))}</div>
      ))}
      {tab === "requests" && <Requests onChanged={reqs.reload} />}
      {tab === "roster" && (director || myUnit ? <Roster fixedKind={myUnit} /> : ov.error ? <ErrorBox msg={ov.error} retry={ov.reload} /> : ov.data ? <div className="card">No assigned nursing unit.</div> : <Loading />)}
      {tab === "staff" && (director || myUnit ? <Directory initialRole="nurse" lockRole unit={myUnit} /> : ov.error ? <ErrorBox msg={ov.error} retry={ov.reload} /> : ov.data ? <div className="card">No assigned nursing unit.</div> : <Loading />)}
      {tab === "accounts" && <Accounts data={accts.data} error={accts.error} reload={accts.reload} />}
      {tab === "incidents" && <Incidents />}
    </div>
  );
}

function Incidents() {
  const { data, error, reload } = useApi<{ id: number; patient_id: string; patient: string; type: string; author: string; at: string; data: string; action: string }[]>("/nursing/incidents", []);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  return (
    <Card title="Incidents reported in progress notes" sub="Falls, medication errors, near misses and other safety events written by nurses">
      <Table head={["When", "Type", "Patient", "Reported by", "What happened", "Action taken"]} empty="No incidents reported."
        rows={data.map((i) => [<span className="small">{ago(i.at)}</span>, <Tag v={i.type.replace("_", " ")} t="bad" />, <a href={`/patients/${i.patient_id}`}>{i.patient}</a>, i.author,
          <span className="small">{i.data}</span>, <span className="small">{i.action}</span>])} />
    </Card>
  );
}
