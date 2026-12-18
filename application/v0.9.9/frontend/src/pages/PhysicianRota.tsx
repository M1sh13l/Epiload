import { useState } from "react";
import { useAuth } from "../App";
import { Card, ErrorBox, Loading, useApi } from "../ui";
import { CodeChip, CODE_LABEL, CODE_TIME, dLabel, Legend, MonthCalendar, MonthNav, RosterGrid, RosterTable, todayIso, Code } from "../schedule";

type Mine = { days: { day: string; code: Code | null }[]; totals: { shifts: number; nights: number; leave: number }; published_until: string; department: string | null };

/** Physician rota: own month, the unit's physician rota, and who covers the unit right now. */
export default function PhysicianRota() {
  const { user } = useAuth();
  const thisMonth = todayIso().slice(0, 7);
  const [month, setMonth] = useState(thisMonth);
  const [kind, setKind] = useState<"" | "general" | "icu">("");
  const mine = useApi<Mine>(`/schedule/me?month=${month}`, [month]);
  const unit = useApi<RosterGrid & { on_duty_now: { id: number; name: string; title: string }[]; shift_now: string }>(`/schedule/physicians?month=${month}${kind ? `&kind=${kind}` : ""}`, [month, kind]);
  const by = Object.fromEntries((mine.data?.days || []).map((d) => [d.day, d.code]));
  const max = mine.data?.published_until.slice(0, 7);
  return (
    <div className="stack">
      {unit.data && <div className="next-box"><span className="tag info">Now</span>
        <span><b>{unit.data.shift_now === "D" ? "Day" : "Night"} cover · {unit.data.department === "icu" ? "ICU" : "General ward"}:</b> {unit.data.on_duty_now.map((x) => x.name).join(", ") || "nobody rostered"}.
          {" "}Patients whose own physician is off duty are covered by the physician on duty.</span></div>}
      <div className="split-2">
        <Card title="My rota" sub="Day 07:00–19:00 · Night 19:00–07:00 (covers the whole unit) · the day after a night is off" actions={<MonthNav month={month} onChange={setMonth} min={thisMonth} max={max} />}>
          {mine.error ? <ErrorBox msg={mine.error} retry={mine.reload} /> : !mine.data ? <Loading /> : <>
            <MonthCalendar month={month} render={(iso) => <CodeChip c={by[iso]} />} />
            <p className="small muted">{mine.data.totals.shifts} shifts · {mine.data.totals.nights} nights · {mine.data.totals.leave} leave days this month</p></>}
        </Card>
        <Card title="Today">
          {(() => { const c = by[todayIso()]; return c ? <div className="stack tight"><CodeChip c={c} /><span className="muted">{CODE_TIME[c] || CODE_LABEL[c]}</span></div> : <p className="muted">Not rostered today.</p>; })()}
          <p className="small muted" style={{ marginTop: 12 }}>Signed in as {user.display_name}. Rota changes are made by the hospital's medical administration.</p>
        </Card>
      </div>
      <Card title="Unit physician rota" actions={<div className="seg"><button className={kind !== "icu" ? "active" : ""} onClick={() => setKind("general")}>General ward</button><button className={kind === "icu" ? "active" : ""} onClick={() => setKind("icu")}>ICU</button></div>}>
        {unit.error ? <ErrorBox msg={unit.error} retry={unit.reload} /> : !unit.data ? <Loading /> : <><RosterTable grid={unit.data} meId={user.staff_id ?? undefined} /><Legend /></>}
        <p className="small muted">Footer rows count physicians on day and night duty; red means a shift without a physician.</p>
      </Card>
      <p className="xs muted">{dLabel(todayIso(), { weekday: "long", day: "numeric", month: "long" })}</p>
    </div>
  );
}
