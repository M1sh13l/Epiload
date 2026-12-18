import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import { ForecastChart } from "../charts";
import type { Dept, Forecast } from "../types";
import { Card, ErrorBox, Loading, Metric, Select, Table, Tabs, Tag, ago, num, title, useAction, useApi } from "../ui";

type F = Record<"general" | "icu", { forecast: Forecast; current: Dept; dirty: boolean; history: { day: string; staffed: number; occupied: number; source: string; rate: number | null }[]; comparison: { day: string; predicted_rate: number; actual_rate: number; error_pp: number; actual_source: string }[] }>;

export default function Forecasts() {
  const { user, network } = useAuth();
  const [hid, setHid] = useState(user.hospital_id || network!.hospitals.find((h) => h.active)!.id);
  const [dep, setDep] = useState<"general" | "icu" | "ed">("icu");
  const { data, error, reload } = useApi<F>(`/forecasts/${hid}`, [], 60000);
  const { busy, run } = useAction();
  const [showEd, setShowEd] = useState(false);
  const canRefresh = user.role === "admin" || (user.role === "manager" && user.hospital_id === hid);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  const d = dep === "ed" ? undefined : data?.[dep];
  const f = d?.forecast;
  return (
    <div className="stack">
      <div className="callout">General is an acute-care proxy; ICU uses the selected ensemble. Forecasts are advisory. ED uses hospital-specific simulated 08:00 histories, separate from live bed inventory.</div>
      <div className="row between wrap">
        <div className="row gap wrap">
          {!user.hospital_id && <Select label="Hospital forecast" value={hid} onChange={setHid} options={network!.hospitals.filter((h) => h.active).map((h) => [h.id, h.name] as [string, string])} />}
          <Tabs value={dep} onChange={setDep} items={[["general", "General beds"], ["icu", "ICU beds"], ["ed", "Emergency department"]]} />
        </div>
        {canRefresh && dep !== "ed" && <button className="secondary" disabled={busy} onClick={async () => { await run(() => api(`/forecasts/${hid}/refresh`, "POST"), "Forecast recomputed."); reload(); }}>Recompute now</button>}
      </div>
      <div><button className="secondary" onClick={() => setShowEd(!showEd)}>{showEd ? "Hide" : "View"} archived ED simulation</button></div>
      {showEd && <EdScenario />}
      {dep === "ed" ? <HospitalEd key={hid} hid={hid} /> : !d || !f ? <Loading /> : (
        <>
          <div className="grid g4">
            <Metric label="Occupied now (actual)" value={`${d.current.occupied} / ${d.current.staffed}`} sub={`${num(d.current.rate)}% · ${d.current.reserved} reserved`} />
            <Metric label="Staffed bed headroom" value={d.current.available} sub={d.current.stale ? "Admissions paused pending verification" : `${d.current.free_physical} physical vacancies`} />
            <Metric label="Predicted weekly peak" value={f.peak !== undefined ? `${num(f.peak)}%` : "—"} sub="Highest expected in the next 7 days" />
            <Metric label="Forecast status" value={<Tag v={f.status} />} sub={f.computed_at ? `Computed ${ago(f.computed_at)} · ${title(f.trigger)}${d.dirty ? " · refresh pending" : ""}` : f.reason} />
          </div>
          {f.daily ? (
            <Card title={`${title(dep)} occupancy · last 14 days and next 7`}>
              <ForecastChart history={d.history} f={f} />
              <Table dense head={["Date", "Predicted occupancy", "Estimated census", "Estimated free"]} rows={f.daily.map((x) => [x.day, `${num(x.rate)}%`, num(x.estimated_occupied), num(x.estimated_free)])} />
              <div className="small muted">Daily model: {title(f.daily_model)} · Peak model: {title(f.peak_model)} · New-crossing score: {f.score === null || f.score === undefined ? "not applicable (already ≥ 90%)" : `${num(f.score * 100)} / 100 (not a calibrated probability)`}
                {dep === "general" ? " · General acute-to-non-ICU mapping is provisional." : ""} · Input sources: {(f.input_sources || []).map(title).join(", ")}</div>
            </Card>
          ) : <Card title="Forecast unavailable"><p>{f.reason}</p><p className="muted">A forecast needs 14 days of bed-count history and confirmed current counts.</p></Card>}
          <div className="grid">
            <Card title="Forecast vs actual (day-ahead)">
              <Table dense empty="Builds up as the platform runs for several days." head={["Day", "Predicted", "Actual", "Error"]} rows={d.comparison.map((c) => [c.day, `${num(c.predicted_rate)}%`, `${num(c.actual_rate)}%`, `${c.error_pp > 0 ? "+" : ""}${num(c.error_pp)} pp`])} />
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function EdScenario() {
  const {data, error} = useApi<any>("/research/ed-forecast");
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  const f = data.forecast;
  return <Card title="ED · archived simulated outbreak" sub="Research example only. Not the selected hospital's current ED. No automatic warnings or transfer recommendations.">
    <p className="small">Episode {f.episode_id} · history through {f.as_of} · {data.history.length} observed simulated days</p>
    <Table dense head={["Day", "Predicted treatment-space occupancy", "Estimated occupied spaces"]} rows={f.days.map((r: any) => [r.date, `${num(r.occupancy_or_demand_pct)}%`, num(r.forecast_bed_count)])} />
  </Card>;
}


type EdRow = { day: string; staffed: number; occupied: number; waiting: number; available: number; rate: number; source: string; arrivals_since_previous_snapshot: number; ed_exits_since_previous_snapshot: number; left_before_simulated_treatment: number };
type EdForecast = { status: string; reason?: string; as_of?: string; peak_pressure_pct?: number; input_hash?: string; days?: { date: string; occupancy_or_demand_pct: number; forecast_bed_count: number; available_beds: number }[] };
type EdView = { hospital_id: string; current: EdRow | null; history: EdRow[]; forecast: EdForecast; workflow_waiting_status_count: number; live?: {staffed:number;occupied:number;waiting:number;available:number;tracked_waiting:number;tracked_occupied:number;background_as_of:string}; observation_time: string; timezone: string };
function HospitalEd({hid}: {hid: string}) {
  const { data, error, reload } = useApi<EdView>(`/forecasts/${hid}/ed`, [], 60000);
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const c = data.current, f = data.forecast;
  const chart: Forecast = { status: f.status, peak: f.peak_pressure_pct, daily: f.days?.map(r => ({day:r.date, rate:r.occupancy_or_demand_pct, estimated_occupied:r.forecast_bed_count, estimated_free:r.available_beds})) };
  return <div className="stack">
    <div className="callout"><strong>Simulation only · {hid}</strong> — 08:00 {data.timezone} aggregate ED treatment-space census. Not real hospital records, not an intraday peak or a live transfer resource. Automatic ED alerts are disabled.</div>
    <div className="row between wrap"><span className="small muted">Latest observation: {c?.day || "Unavailable"} · {data.history.length} stored days</span><button className="secondary" onClick={reload}>Reload ED forecast</button></div>
    {c && <div className="grid g4">
      <Metric label="Simulated occupied spaces" value={`${c.occupied} / ${c.staffed}`} sub={`${num(c.rate)}% · 08:00 snapshot`} />
      <Metric label="Simulated waiting" value={c.waiting} sub="Separate from occupied spaces" />
      <Metric label="Simulated arrivals / exits" value={`${c.arrivals_since_previous_snapshot} / ${c.ed_exits_since_previous_snapshot}`} sub="Previous 24h; exits include leaving early" />
      <Metric label="Forecast maximum daily occupancy" value={f.peak_pressure_pct === undefined ? "—" : `${num(f.peak_pressure_pct)}%`} sub="Next seven 08:00 snapshots" />
    </div>}
    {f.days && c ? <Card title="ED occupancy · simulated history and next 7 days" sub="Selected stress-trained Ridge model; no validated uncertainty interval">
      <ForecastChart history={data.history} f={chart} />
      <Table dense head={["Date (08:00)", "Forecast occupancy", "Estimated occupied spaces", "Estimated free spaces"]} rows={f.days.map(r=>[r.date, `${num(r.occupancy_or_demand_pct)}%`, num(r.forecast_bed_count), num(r.available_beds)])} />
      <p className="small muted">Input fingerprint: {f.input_hash?.slice(0,16)} · Synthetic aggregate cohort. Threshold lines are descriptive, not alarms.</p>
    </Card> : <Card title="ED forecast unavailable"><p>{f.reason}</p></Card>}
    <Card title="ED operational history · simulated"><Table dense head={["Date", "Staffed", "Occupied", "Waiting", "Arrivals", "Exits", "Left early"]} rows={[...data.history].reverse().map(r=>[r.day,r.staffed,r.occupied,r.waiting,r.arrivals_since_previous_snapshot,r.ed_exits_since_previous_snapshot,r.left_before_simulated_treatment])} /></Card>
    <Card title="Current ED operational census" sub="Anonymous background at the latest 08:00 observation plus current individual encounters; not real-time anonymous flow">
      {data.live && data.live.available === 0 && <div className="callout warn"><b>Operational advisory: no free treatment spaces in this synthetic census.</b> Review staffing, waiting patients and current clinical needs. This is a capacity condition, not a clinical threshold or a NEDOCS score.</div>}
      {data.live ? <div className="grid g4"><Metric label="Occupied spaces" value={`${data.live.occupied} / ${data.live.staffed}`} sub="Combined synthetic census"/><Metric label="Available spaces" value={data.live.available}/><Metric label="Registered patients waiting" value={data.live.tracked_waiting}/><Metric label="Registered patients in treatment" value={data.live.tracked_occupied}/></div> : <p>Current ED census unavailable.</p>}
      <p className="small muted">Individual activity is included in the next daily observation; the forecast remains anchored to the latest completed observation.</p>
    </Card>
  </div>;
}
