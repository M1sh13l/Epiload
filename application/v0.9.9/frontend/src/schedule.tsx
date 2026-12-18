import { ReactNode, useState } from "react";

export type Code = "D" | "N" | "OFF" | "AL" | "EDU";
export const CODE_LABEL: Record<Code, string> = { D: "Day", N: "Night", OFF: "Off", AL: "Vacation", EDU: "Education" };
export const CODE_TIME: Record<Code, string> = { D: "07:00–19:00", N: "19:00–07:00", OFF: "", AL: "Annual leave (vacation)", EDU: "Education day" };
export const REQUEST_LABEL: Record<string, string> = {
  day_off: "Day off", annual_leave: "Annual leave", shift_change: "Shift change", shift_swap: "Shift swap",
  oncall_swap: "On-call swap", monthly_preference: "Monthly preference",
};

export type StaffBrief = { id: number; name: string; job_title: string | null; employee_no: string | null };
export type Coverage = { D: number; N: number; AL: number; EDU: number; status: "ok" | "below_plan" | "unsafe" };
export type RosterGrid = { department: string; start: string; end: string; days: string[];
  staff: (StaffBrief & { codes: (Code | null)[]; shifts: number; nights: number; leave: number })[]; coverage: Record<string, Coverage>;
  plan_per_shift: number; safe_minimum: number; beds_per_nurse: number; occupied: number; shifts_per_month: number };
export type ScheduleRequest = {
  id: number; kind: string; status: string; start_day: string; end_day: string; requested_code: string | null; note: string;
  staff: StaffBrief; department: string | null; swap_with: StaffBrief | null; created_at: string; decided_by: string | null; decided_at: string | null; decision_note: string;
};

export const CodeChip = ({ c, small }: { c: Code | null | undefined; small?: boolean }) =>
  c ? <span className={`code code-${c} ${small ? "sm" : ""}`} title={`${CODE_LABEL[c]}${CODE_TIME[c] ? " · " + CODE_TIME[c] : ""}`}>{small ? (c === "OFF" ? "–" : c === "EDU" ? "E" : c === "AL" ? "V" : c) : CODE_LABEL[c]}</span> : <span className="code none">·</span>;

export const dLabel = (iso: string, opts: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short" }) =>
  new Date(iso + "T00:00:00").toLocaleDateString([], opts);
export const monthLabel = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString([], { month: "long", year: "numeric" });
export function shiftMonth(m: string, by: number) {
  const [y, mo] = m.split("-").map(Number);
  const d = new Date(y, mo - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}
export const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

export function MonthNav({ month, onChange, min, max, right }: { month: string; onChange: (m: string) => void; min?: string; max?: string; right?: ReactNode }) {
  return (
    <div className="month-nav">
      <button className="icon-btn" aria-label="Previous month" disabled={!!min && month <= min} onClick={() => onChange(shiftMonth(month, -1))}>‹</button>
      <b>{monthLabel(month)}</b>
      <button className="icon-btn" aria-label="Next month" disabled={!!max && month >= max} onClick={() => onChange(shiftMonth(month, 1))}>›</button>
      {right}
    </div>
  );
}

/** Mon-first month calendar. */
export function MonthCalendar({ month, render, onPick, selected }: { month: string; render: (iso: string) => ReactNode; onPick?: (iso: string) => void; selected?: string }) {
  const [y, m] = month.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const lead = (first.getDay() + 6) % 7;
  const n = new Date(y, m, 0).getDate();
  const t = todayIso();
  const cells: (string | null)[] = [...Array(lead).fill(null), ...Array.from({ length: n }, (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`)];
  while (cells.length % 7) cells.push(null);
  return (
    <div className="cal">
      {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="cal-h">{d}</div>)}
      {cells.map((iso, i) => iso ? (
        <div key={i} className={`cal-d ${iso === t ? "today" : ""} ${iso < t ? "past" : ""} ${selected === iso ? "sel" : ""} ${onPick ? "pick" : ""}`}
          onClick={onPick ? () => onPick(iso) : undefined} role={onPick ? "button" : undefined} tabIndex={onPick ? 0 : undefined}
          onKeyDown={onPick ? (e) => { if (e.key === "Enter") onPick(iso); } : undefined}>
          <span className="cal-n">{Number(iso.slice(8))}</span>{render(iso)}
        </div>
      ) : <div key={i} className="cal-d blank" />)}
    </div>
  );
}

export function StaffingSummary({ grid }: { grid: RosterGrid }) {
  const t = todayIso();
  const c = grid.coverage[t];
  const short = Object.values(grid.coverage).filter((x) => x.status !== "ok").length;
  const unsafe = Object.values(grid.coverage).filter((x) => x.status === "unsafe").length;
  const box = (label: string, v: number, sub: string, tone = "") => <div className={`stat ${tone}`}><div className="stat-l">{label}</div><div className="stat-v">{v}</div><div className="stat-s">{sub}</div></div>;
  return (
    <div className="stat-row">
      {box("Planned per shift", grid.plan_per_shift, `1 nurse : ${grid.beds_per_nurse} beds`)}
      {box("Safe minimum now", grid.safe_minimum, `${grid.occupied} patients ÷ ${grid.beds_per_nurse}`)}
      {c ? box("Today · day shift", c.D, c.D < grid.safe_minimum ? "Below safe minimum" : c.D < grid.plan_per_shift ? "Below plan" : "Fully staffed", c.D < grid.safe_minimum ? "bad" : c.D < grid.plan_per_shift ? "warn" : "") : box("Today · day shift", 0, "—")}
      {c ? box("Today · night shift", c.N, c.N < grid.safe_minimum ? "Below safe minimum" : c.N < grid.plan_per_shift ? "Below plan" : "Fully staffed", c.N < grid.safe_minimum ? "bad" : c.N < grid.plan_per_shift ? "warn" : "") : box("Today · night shift", 0, "—")}
      {box("Short-staffed days", short, unsafe ? `${unsafe} below the safe minimum` : "this month", unsafe ? "bad" : short ? "warn" : "")}
    </div>
  );
}

export function RosterTable({ grid, onCell, meId }: { grid: RosterGrid; onCell?: (staff: StaffBrief, day: string, code: Code | null) => void; meId?: number }) {
  const t = todayIso();
  const [q, setQ] = useState("");
  const [onlyDay, setOnlyDay] = useState("");
  const rows = grid.staff.filter((s) => (!q || s.name.toLowerCase().includes(q.toLowerCase()))
    && (!onlyDay || ["D", "N"].includes(s.codes[grid.days.indexOf(onlyDay)] || "")));
  const mon = (d: string) => new Date(d + "T00:00:00").getDay() === 1;
  const covCell = (d: string, k: "D" | "N") => {
    const c = grid.coverage[d]; const v = c?.[k] ?? 0;
    const tone = v < grid.safe_minimum ? "bad" : v < grid.plan_per_shift ? "warn" : "ok";
    return <td key={d + k} className={`cov ${tone} ${mon(d) ? "wk" : ""} ${d === t ? "today" : ""}`} title={`${k === "D" ? "Day" : "Night"} shift: ${v} of ${grid.plan_per_shift} planned (safe minimum ${grid.safe_minimum})`}>{v}</td>;
  };
  return (
    <div className="stack tight">
      <div className="row wrap">
        <input className="search" placeholder="Find a nurse" value={q} onChange={(e) => setQ(e.target.value)} />
        <select aria-label="Roster day filter" value={onlyDay} onChange={(e) => setOnlyDay(e.target.value)}>
          <option value="">Everyone on the unit</option>
          {grid.days.map((d) => <option key={d} value={d}>Working on {dLabel(d)}</option>)}
        </select>
        <span className="muted small">{rows.length} {grid.shifts_per_month ? `nurses · target ${grid.shifts_per_month} shifts each (12 h)` : "physicians"}</span>
      </div>
      <div className="roster-wrap" tabIndex={0} role="group" aria-label="Scrollable monthly roster">
        <table className="roster">
          <thead>
            <tr><th scope="col" className="sticky">{grid.shifts_per_month ? "Nurse" : "Physician"}</th>{grid.days.map((d) => <th scope="col" key={d} className={`${d === t ? "today" : ""} ${mon(d) ? "wk" : ""}`}><div>{dLabel(d, { weekday: "narrow" })}</div><div>{Number(d.slice(8))}</div></th>)}
              <th className="tot" title="Shifts this month">Shifts</th><th className="tot" title="Night shifts">Nights</th><th className="tot" title="Vacation days">Vac.</th></tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.id} className={s.id === meId ? "me" : ""}>
                <th scope="row" className="sticky"><div className="rn">{s.name}{s.id === meId && <span className="tag info">You</span>}</div><div className="muted xs">{s.job_title}</div></th>
                {s.codes.map((c, i) => (
                  <td key={i} className={`${grid.days[i] === t ? "today" : ""} ${mon(grid.days[i]) ? "wk" : ""}`}>
                    {onCell && grid.days[i] >= t
                      ? <button className="cell-btn" title={`${s.name} · ${grid.days[i]}`} onClick={() => onCell(s, grid.days[i], c)}><CodeChip c={c} small /></button>
                      : <CodeChip c={c} small />}
                  </td>
                ))}
                <td className={`tot ${grid.shifts_per_month && s.shifts > grid.shifts_per_month ? "bad-text" : ""}`}>{grid.shifts_per_month ? `${s.shifts}/${grid.shifts_per_month}` : s.shifts}</td><td className="tot">{s.nights}</td><td className="tot">{s.leave || ""}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr><th className="sticky">Day shift staff</th>{grid.days.map((d) => covCell(d, "D"))}<td colSpan={3} /></tr>
            <tr><th className="sticky">Night shift staff</th>{grid.days.map((d) => covCell(d, "N"))}<td colSpan={3} /></tr>
            <tr><th className="sticky">On vacation</th>{grid.days.map((d) => <td key={d} className={`cov ${mon(d) ? "wk" : ""}`}>{grid.coverage[d]?.AL || ""}</td>)}<td colSpan={3} /></tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}

export const Legend = () => (
  <div className="legend">{(["D", "N", "OFF", "AL", "EDU"] as Code[]).map((c) => <span key={c}><CodeChip c={c} small /> {CODE_LABEL[c]}{CODE_TIME[c] && c !== "AL" && c !== "EDU" ? ` ${CODE_TIME[c]}` : ""}</span>)}<span><span className="oc-dot" /> On call</span>
    <span><span className="cov-dot ok" /> Fully staffed</span><span><span className="cov-dot warn" /> Below plan</span><span><span className="cov-dot bad" /> Below safe minimum</span></div>
);
