import { FormEvent, useMemo, useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import { Card, ErrorBox, Field, Loading, Select, Table, Tabs, Tag, useAction, useApi, useUi, when } from "../ui";
import {
  Code, CodeChip, CODE_LABEL, CODE_TIME, dLabel, Legend, MonthCalendar, MonthNav, monthLabel, REQUEST_LABEL, RosterGrid, RosterTable, StaffingSummary,
  ScheduleRequest, StaffBrief, todayIso,
} from "../schedule";

type Day = { day: string; code: Code | null; on_call: "primary" | "backup" | null; education: string | null };
type Mine = {
  staff: StaffBrief; department: string | null; month: string; days: Day[];
  totals: { shifts: number; hours: number; nights: number; on_call: number; leave: number; education: number };
  published_until: string; preference_month: string; preference_deadline: string;
};
type Tab = "roster" | "requests" | "oncall" | "education" | "team";

export default function MySchedule() {
  const [tab, setTab] = useState<Tab>("roster");
  const [prefill, setPrefill] = useState<Partial<ReqForm> | null>(null);
  const thisMonth = todayIso().slice(0, 7);
  const [month, setMonth] = useState(thisMonth);
  const mine = useApi<Mine>(`/schedule/me?month=${month}`, []);
  const ask = (f: Partial<ReqForm>) => { setPrefill(f); setTab("requests"); };
  const maxMonth = mine.data?.published_until.slice(0, 7);
  return (
    <div className="stack">
      <Tabs value={tab} onChange={setTab} items={[["roster", "My roster"], ["team", "Team roster"], ["requests", "Requests"], ["oncall", "On-call"], ["education", "Education day"]]} />
      {tab === "roster" && (mine.error ? <ErrorBox msg={mine.error} retry={mine.reload} /> : !mine.data ? <Loading what="Loading roster" /> :
        <RosterView d={mine.data} month={month} setMonth={setMonth} min={thisMonth} max={maxMonth} ask={ask} />)}
      {tab === "requests" && <Requests prefill={prefill} clearPrefill={() => setPrefill(null)} info={mine.data} />}
      {tab === "oncall" && <OnCall month={month} setMonth={setMonth} min={thisMonth} max={maxMonth} me={mine.data?.staff.id} ask={ask} />}
      {tab === "education" && <Education month={month} setMonth={setMonth} min={thisMonth} max={maxMonth} onChanged={mine.reload} />}
      {tab === "team" && <Team month={month} setMonth={setMonth} min={thisMonth} max={maxMonth} me={mine.data?.staff.id} />}
    </div>
  );
}

function RosterView({ d, month, setMonth, min, max, ask }: { d: Mine; month: string; setMonth: (m: string) => void; min: string; max?: string; ask: (f: Partial<ReqForm>) => void }) {
  const t = todayIso();
  const by = useMemo(() => Object.fromEntries(d.days.map((x) => [x.day, x])), [d]);
  const [sel, setSel] = useState<string>(d.days.find((x) => x.day >= t)?.day || d.days[0]?.day);
  const s = by[sel];
  const upcoming = d.days.filter((x) => x.day >= t && (x.code === "D" || x.code === "N" || x.on_call || x.code === "EDU")).slice(0, 7);
  const today = by[t];
  return (
    <>
      <div className="stat-row">
        <Stat label="Today" value={today?.code ? CODE_LABEL[today.code] : "—"} sub={today?.code ? CODE_TIME[today.code] || (today.on_call ? "On call" : "Rest day") : monthLabel(month)} accent />
        <Stat label="Shifts this month" value={d.totals.shifts} sub={`${d.totals.hours} h scheduled`} />
        <Stat label="Night shifts" value={d.totals.nights} />
        <Stat label="On-call days" value={d.totals.on_call} />
        <Stat label="Leave · education" value={`${d.totals.leave} · ${d.totals.education}`} />
      </div>
      <div className="split-2">
        <Card title="Roster" sub={`${d.department === "icu" ? "Adult ICU" : d.department === "general" ? "Adult general ward" : "No assigned inpatient unit"} · published until ${dLabel(d.published_until, { day: "numeric", month: "long" })}`}
          actions={<MonthNav month={month} onChange={setMonth} min={min} max={max} />}>
          <MonthCalendar month={month} selected={sel} onPick={setSel} render={(iso) => {
            const x = by[iso];
            return <>{x?.code && <CodeChip c={x.code} />}{x?.on_call && <span className={`oc ${x.on_call}`}>On call{x.on_call === "backup" ? " (B)" : ""}</span>}</>;
          }} />
          <Legend />
        </Card>
        <div className="stack">
          <Card title={sel ? dLabel(sel, { weekday: "long", day: "numeric", month: "long" }) : "Day"}>
            {s ? (
              <div className="stack tight">
                <div className="row gap"><CodeChip c={s.code} /><span className="muted">{s.code ? CODE_TIME[s.code] : "Not rostered"}</span></div>
                {s.on_call && <div className="callout">You are the <b>{s.on_call}</b> on-call nurse for your unit.</div>}
                {s.education && <div className="callout">Education day: <b>{s.education}</b></div>}
                {s.day >= t && (
                  <div className="row wrap">
                    {s.code !== "OFF" && s.code !== "AL" && <button className="secondary sm" onClick={() => ask({ kind: "day_off", start_day: s.day })}>Request day off</button>}
                    {(s.code === "D" || s.code === "N" || s.code === "OFF") && <button className="ghost sm" onClick={() => ask({ kind: "shift_change", start_day: s.day, requested_code: s.code === "D" ? "N" : "D" })}>Change shift</button>}
                    {(s.code === "D" || s.code === "N") && <button className="ghost sm" onClick={() => ask({ kind: "shift_swap", start_day: s.day })}>Swap with colleague</button>}
                    {s.on_call && <button className="ghost sm" onClick={() => ask({ kind: "oncall_swap", start_day: s.day })}>Swap on-call</button>}
                  </div>
                )}
              </div>
            ) : <p className="muted">Select a day.</p>}
          </Card>
          <Card title="Upcoming">
            {upcoming.length ? <ul className="upcoming">{upcoming.map((x) => (
              <li key={x.day} onClick={() => setSel(x.day)}><div className="up-date"><b>{Number(x.day.slice(8))}</b><span>{dLabel(x.day, { weekday: "short" })}</span></div>
                <div><div className="strong">{x.code === "EDU" ? x.education : x.code ? `${CODE_LABEL[x.code]} shift` : "On call"}</div>
                  <div className="muted small">{x.code && x.code !== "EDU" ? CODE_TIME[x.code] : ""}{x.on_call ? `${x.code && x.code !== "OFF" ? " · " : ""}On call (${x.on_call})` : ""}</div></div></li>
            ))}</ul> : <p className="muted small">Nothing scheduled for the rest of this month.</p>}
          </Card>
        </div>
      </div>
    </>
  );
}

const Stat = ({ label, value, sub, accent }: { label: string; value: React.ReactNode; sub?: string; accent?: boolean }) => (
  <div className={`stat ${accent ? "accent" : ""}`}><div className="stat-l">{label}</div><div className="stat-v">{value}</div>{sub && <div className="stat-s">{sub}</div>}</div>
);

// ---------------------------------------------------------------- requests
type ReqForm = { kind: string; start_day: string; end_day: string; requested_code: string; swap_with_staff_id: string; note: string };
const EMPTY: ReqForm = { kind: "day_off", start_day: "", end_day: "", requested_code: "D", swap_with_staff_id: "", note: "" };

function Requests({ prefill, clearPrefill, info }: { prefill: Partial<ReqForm> | null; clearPrefill: () => void; info: Mine | null }) {
  const [f, setF] = useState<ReqForm>({ ...EMPTY, ...(prefill || {}) });
  const list = useApi<ScheduleRequest[]>("/schedule/requests", []);
  const mates = useApi<StaffBrief[]>("/schedule/colleagues", []);
  const { busy, run } = useAction();
  const { confirm } = useUi();
  const prefMonth = info?.preference_month;
  const range = f.kind === "day_off" || f.kind === "annual_leave" || f.kind === "shift_change";
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const body: any = { kind: f.kind, note: f.note };
    if (f.kind === "monthly_preference") { body.start_day = `${prefMonth}-01`; if (f.requested_code !== "any") body.requested_code = f.requested_code; }
    else { body.start_day = f.start_day; if (range && f.end_day) body.end_day = f.end_day; }
    if (f.kind === "shift_change") body.requested_code = f.requested_code;
    if (f.kind === "shift_swap" || f.kind === "oncall_swap") body.swap_with_staff_id = Number(f.swap_with_staff_id);
    if (await run(() => api("/schedule/requests", "POST", body), "Request sent to your nurse manager")) { setF(EMPTY); clearPrefill(); list.reload(); }
  };
  const cancel = async (r: ScheduleRequest) => {
    if (await confirm({ title: "Withdraw this request?", confirmLabel: "Withdraw", danger: true }))
      if (await run(() => api(`/schedule/requests/${r.id}/cancel`, "POST"), "Request withdrawn")) list.reload();
  };
  const deadlinePassed = info ? todayIso() > info.preference_deadline : false;
  return (
    <div className="split-2 wide-left">
      <Card title="Requests" sub="Your manager reviews every request; approved changes update your roster automatically.">
        {list.error ? <ErrorBox msg={list.error} retry={list.reload} /> : !list.data ? <Loading /> : (
          <Table head={["Request", "Dates", "Details", "Status", ""]} empty="You have not made any requests yet."
            rows={list.data.map((r) => [
              <b>{REQUEST_LABEL[r.kind]}</b>,
              r.kind === "monthly_preference" ? monthLabel(r.start_day.slice(0, 7)) : r.start_day === r.end_day ? dLabel(r.start_day) : `${dLabel(r.start_day)} – ${dLabel(r.end_day)}`,
              <span className="small">{[r.requested_code ? `Wants ${CODE_LABEL[r.requested_code as Code] || r.requested_code}` : "", r.swap_with ? `with ${r.swap_with.name}` : "", r.note].filter(Boolean).join(" · ") || "—"}
                {r.decision_note && <div className="muted xs">Manager: {r.decision_note}</div>}</span>,
              <Tag v={r.status} />,
              r.status === "pending" ? <button className="ghost sm" onClick={() => cancel(r)}>Withdraw</button> : <span className="muted xs">{r.decided_at ? when(r.decided_at) : ""}</span>,
            ])} />
        )}
      </Card>
      <div className="stack">
        <Card title="New request">
          <form className="stack tight" onSubmit={submit}>
            <Field label="Type"><Select value={f.kind} onChange={(v) => setF({ ...f, kind: v })} options={Object.entries(REQUEST_LABEL).map(([k, l]) => [k, l] as [string, string])} /></Field>
            {f.kind === "monthly_preference" ? (
              <>
                <div className={`callout ${deadlinePassed ? "warn" : ""}`}>Preferences for <b>{prefMonth ? monthLabel(prefMonth) : "next month"}</b> are due by <b>{info ? dLabel(info.preference_deadline, { day: "numeric", month: "long" }) : "—"}</b>.</div>
                <Field label="Preferred pattern"><Select value={f.requested_code} onChange={(v) => setF({ ...f, requested_code: v })} options={[["any", "No preference"], ["D", "Mostly day shifts"], ["N", "Mostly night shifts"], ["OFF", "Fewer shifts / part-time"]]} /></Field>
              </>
            ) : (
              <div className="form-grid two">
                <Field label={range ? "From" : "Date"}><input type="date" required min={todayIso()} value={f.start_day} onChange={(e) => setF({ ...f, start_day: e.target.value })} /></Field>
                {range && <Field label="To (optional)"><input type="date" min={f.start_day || todayIso()} value={f.end_day} onChange={(e) => setF({ ...f, end_day: e.target.value })} /></Field>}
              </div>
            )}
            {f.kind === "shift_change" && <Field label="Shift wanted"><Select value={f.requested_code} onChange={(v) => setF({ ...f, requested_code: v })} options={[["D", "Day 07:00–19:00"], ["N", "Night 19:00–07:00"], ["OFF", "Off"]]} /></Field>}
            {(f.kind === "shift_swap" || f.kind === "oncall_swap") && (
              <Field label="Colleague"><select required value={f.swap_with_staff_id} onChange={(e) => setF({ ...f, swap_with_staff_id: e.target.value })}>
                <option value="">Choose a colleague…</option>{(mates.data || []).map((m) => <option key={m.id} value={m.id}>{m.name}{m.job_title ? ` · ${m.job_title}` : ""}</option>)}
              </select></Field>
            )}
            <Field label="Note for your manager"><textarea maxLength={500} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="Reason or details" /></Field>
            <button className="primary wide" disabled={busy || (f.kind === "monthly_preference" && deadlinePassed)}>Submit request</button>
          </form>
        </Card>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- on-call
type OnCallRow = { day: string; kind: "primary" | "backup"; staff_id: number; name: string; phone: string | null };
function OnCall({ month, setMonth, min, max, me, ask }: { month: string; setMonth: (m: string) => void; min: string; max?: string; me?: number; ask: (f: Partial<ReqForm>) => void }) {
  const { data, error, reload } = useApi<{ department: string; rows: OnCallRow[] }>(`/schedule/oncall?month=${month}`, []);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const days = Array.from(new Set(data.rows.map((r) => r.day)));
  const t = todayIso();
  const mineCount = data.rows.filter((r) => r.staff_id === me).length;
  return (
    <Card title="On-call rota" sub={`${data.department === "icu" ? "Adult ICU" : "Adult general ward"} · primary and backup nurse each day · you: ${mineCount} day${mineCount === 1 ? "" : "s"} this month`}
      actions={<MonthNav month={month} onChange={setMonth} min={min} max={max} />}>
      <Table dense head={["Date", "Primary", "Backup", ""]} empty="No on-call rota published for this month."
        rows={days.map((d) => {
          const p = data.rows.find((r) => r.day === d && r.kind === "primary"), b = data.rows.find((r) => r.day === d && r.kind === "backup");
          const mineRow = [p, b].some((x) => x?.staff_id === me);
          const who = (x?: OnCallRow) => x ? <span className={x.staff_id === me ? "strong" : ""}>{x.name}{x.staff_id === me && <span className="tag info">You</span>}<div className="muted xs">{x.phone}</div></span> : "—";
          return [<span className={d === t ? "strong" : d < t ? "muted" : ""}>{dLabel(d)}</span>, who(p), who(b),
            mineRow && d >= t ? <button className="ghost sm" onClick={() => ask({ kind: "oncall_swap", start_day: d })}>Request swap</button> : null];
        })} />
    </Card>
  );
}

// ---------------------------------------------------------------- education
type Edu = { department: string; capacity: number; topics: string[]; days: { day: string; taken: number; capacity: number; bookable: boolean }[];
  mine: { id: number; day: string; topic: string; status: string; previous_code: string }[] };
function Education({ month, setMonth, min, max, onChanged }: { month: string; setMonth: (m: string) => void; min: string; max?: string; onChanged: () => void }) {
  const { data, error, reload } = useApi<Edu>(`/education?month=${month}`, []);
  const [day, setDay] = useState("");
  const [topic, setTopic] = useState("");
  const { busy, run } = useAction();
  const { confirm } = useUi();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const by = Object.fromEntries(data.days.map((d) => [d.day, d]));
  const book = async (e: FormEvent) => {
    e.preventDefault();
    if (await run(() => api("/education", "POST", { day, topic }), "Education day reserved")) { setDay(""); reload(); onChanged(); }
  };
  const cancel = async (id: number) => {
    if (await confirm({ title: "Cancel this education day?", body: "Your original shift for that day is restored.", confirmLabel: "Cancel booking", danger: true }))
      if (await run(() => api(`/education/${id}/cancel`, "POST"), "Booking cancelled")) { reload(); onChanged(); }
  };
  return (
    <div className="split-2">
      <Card title="Reserve an education day" sub={`Up to ${data.capacity} nurses per day on your unit. Pick an available date.`} actions={<MonthNav month={month} onChange={setMonth} min={min} max={max} />}>
        <MonthCalendar month={month} selected={day} onPick={(iso) => by[iso]?.bookable && setDay(iso)} render={(iso) => {
          const x = by[iso];
          if (!x) return null;
          const left = x.capacity - x.taken;
          return x.bookable ? <span className="slot ok">{left} place{left === 1 ? "" : "s"}</span> : iso > todayIso() && left <= 0 ? <span className="slot full">Full</span> : null;
        }} />
      </Card>
      <div className="stack">
        <Card title="Booking">
          <form className="stack tight" onSubmit={book}>
            <Field label="Date"><input readOnly required value={day ? dLabel(day, { weekday: "long", day: "numeric", month: "long" }) : ""} placeholder="Choose a date on the calendar" /></Field>
            <Field label="Course / topic"><input list="edu-topics" required minLength={3} value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. ACLS provider course" />
              <datalist id="edu-topics">{data.topics.map((x) => <option key={x} value={x} />)}</datalist></Field>
            <button className="primary wide" disabled={busy || !day}>Reserve day</button>
          </form>
        </Card>
        <Card title="My education days">
          {data.mine.length ? <ul className="upcoming">{data.mine.map((b) => (
            <li key={b.id}><div className="up-date"><b>{Number(b.day.slice(8))}</b><span>{dLabel(b.day, { month: "short" })}</span></div>
              <div style={{ flex: 1 }}><div className="strong">{b.topic}</div><div className="muted small"><Tag v={b.status} /></div></div>
              {b.status === "booked" && b.day > todayIso() && <button className="ghost sm" onClick={() => cancel(b.id)}>Cancel</button>}</li>
          ))}</ul> : <p className="muted small">No education days booked yet.</p>}
        </Card>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- team
function Team({ month, setMonth, min, max, me }: { month: string; setMonth: (m: string) => void; min: string; max?: string; me?: number }) {
  const { data, error, reload } = useApi<RosterGrid>(`/schedule/unit?month=${month}`, []);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  return (
    <Card title="Team roster" sub={data ? (data.department === "icu" ? "Adult ICU" : "Adult general ward") : ""} actions={<MonthNav month={month} onChange={setMonth} min={min} max={max} />}>
      {!data ? <Loading /> : <><StaffingSummary grid={data} /><RosterTable grid={data} meId={me} /><Legend /></>}
    </Card>
  );
}

// ---------------------------------------------------------------- profile
export type Profile = {
  id: number; code: string; display_name: string; role: string; department: string | null; on_shift: boolean; active: boolean; employee_no: string | null;
  email: string | null; phone: string | null; gender: string | null; nationality: string | null; job_title: string | null; license_no: string | null;
  license_expiry: string | null; hire_date: string | null; certifications: string[]; account: { username: string; status: string; active: boolean } | null; hospital?: string;
};
export function ProfileView() {
  const { data, error, reload, setData } = useApi<Profile>("/me/profile", []);
  const [edit, setEdit] = useState<{ phone: string; email: string } | null>(null);
  const { busy, run } = useAction();
  const { refreshNetwork } = useAuth();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const save = async (e: FormEvent) => {
    e.preventDefault();
    let p: Profile | null = null;
    if (await run(async () => { p = await api<Profile>("/me/profile", "PATCH", edit); }, "Contact details updated")) { setData(p); setEdit(null); refreshNetwork(); }
  };
  const expDays = data.license_expiry ? Math.round((new Date(data.license_expiry).getTime() - Date.now()) / 864e5) : null;
  const years = data.hire_date ? ((Date.now() - new Date(data.hire_date).getTime()) / 3.156e10).toFixed(1) : null;
  return (
    <div className="split-2">
      <Card title="My profile" sub="Name, role and licence details are maintained by your hospital manager.">
        <div className="profile-head">
          <div className="avatar xl">{data.display_name.split(" ").map((x) => x[0]).slice(0, 2).join("")}</div>
          <div><h2 className="h2">{data.display_name}</h2><div className="muted">{data.job_title} · {data.department === "icu" ? "Adult ICU" : data.department === "general" ? "Adult general ward" : "Hospital-wide"}</div><div className="muted small">{data.hospital}</div></div>
        </div>
        <dl className="kv">
          <dt>Staff ID</dt><dd>{data.employee_no}</dd>
          <dt>Nationality</dt><dd>{data.nationality || "—"}</dd>
          <dt>Gender</dt><dd>{data.gender || "—"}</dd>
          <dt>Joined</dt><dd>{data.hire_date ? `${dLabel(data.hire_date, { day: "numeric", month: "short", year: "numeric" })} · ${years} years` : "—"}</dd>
          <dt>SCFHS licence</dt><dd>{data.license_no || "—"}{expDays !== null && <> · expires {dLabel(data.license_expiry!, { day: "numeric", month: "short", year: "numeric" })} {expDays < 90 && <Tag v={expDays < 0 ? "expired" : "renewal due"} t={expDays < 0 ? "bad" : "warn"} />}</>}</dd>
          <dt>Certifications</dt><dd className="row wrap">{data.certifications.length ? data.certifications.map((c) => <span key={c} className="tag info">{c}</span>) : "—"}</dd>
        </dl>
      </Card>
      <Card title="Contact details" actions={!edit ? <button className="ghost sm" onClick={() => setEdit({ phone: data.phone || "", email: data.email || "" })}>Edit</button> : undefined}>
        {edit ? (
          <form className="stack tight" onSubmit={save}>
            <Field label="Work e-mail" hint="Also used to sign in"><input type="email" required value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} /></Field>
            <Field label="Mobile"><input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
            <div className="row end"><button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button className="primary" disabled={busy}>Save</button></div>
          </form>
        ) : (
          <dl className="kv"><dt>Work e-mail</dt><dd>{data.email || "—"}</dd><dt>Mobile</dt><dd>{data.phone || "—"}</dd><dt>Sign-in</dt><dd>{data.account?.username}</dd></dl>
        )}
      </Card>
    </div>
  );
}
