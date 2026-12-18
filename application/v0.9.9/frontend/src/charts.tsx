import type { Forecast, Hospital } from "./types";
import { num } from "./ui";

export function worstLevel(h: Hospital): "critical" | "high" | "warning" | "stale" | "normal" {
  const levels = (h.alerts || []).map((a) => a.level);
  if (levels.includes("critical_actual")) return "critical";
  if (levels.includes("high_actual")) return "high";
  if (levels.includes("stale")) return "stale";
  if (levels.includes("warning") || levels.includes("watch")) return "warning";
  return "normal";
}
const COLOR = { critical: "#b91c1c", high: "#f59e0b", warning: "#eab308", stale: "#94a3b8", normal: "#0f766e" };

/** Schematic network map: positions from public approximate coordinates (equirectangular projection). No map tiles. */
export function NetworkMap({ hospitals, selected, onSelect }: { hospitals: Hospital[]; selected?: string | null; onSelect?: (id: string) => void }) {
  const W = 560, H = 420, pad = 54;
  const lats = hospitals.map((h) => h.latitude), lons = hospitals.map((h) => h.longitude);
  const [la0, la1, lo0, lo1] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  const k = Math.min((W - 2 * pad) / Math.max(0.01, (lo1 - lo0) * Math.cos((21.5 * Math.PI) / 180)), (H - 2 * pad) / Math.max(0.01, la1 - la0));
  const xy = (h: Hospital) => [pad + (h.longitude - lo0) * Math.cos((21.5 * Math.PI) / 180) * k, H - pad - (h.latitude - la0) * k];
  const maxBeds = Math.max(...hospitals.map((h) => h.departments.general.staffed + h.departments.icu.staffed), 1);
  return (
    <svg className="network-map" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Schematic map of hospitals in the network">
      <defs><pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28 0H0V28" fill="none" strokeWidth="1" /></pattern></defs>
      <rect width={W} height={H} className="bg" rx="12" /><rect width={W} height={H} fill="url(#grid)" rx="12" />
      {hospitals.map((h) => {
        const [x, y] = xy(h), lvl = worstLevel(h), beds = h.departments.general.staffed + h.departments.icu.staffed;
        const r = 9 + 15 * Math.sqrt(beds / maxBeds), icu = h.departments.icu;
        // Label placement: above by default; if another hospital is close, put the label on the side away from it.
        const near = hospitals.filter((o) => o.id !== h.id).map((o) => { const [ox, oy] = xy(o); return { ox, oy, d: Math.hypot(ox - x, oy - y) }; }).sort((a, b) => a.d - b.d)[0];
        const side = near && near.d < 90 ? (near.ox <= x ? "right" : "left") : "top";
        const lx = side === "top" ? x : side === "right" ? x + r + 7 : x - r - 7, ly = side === "top" ? y - r - 9 : y + 4;
        const anchor = side === "top" ? "middle" : side === "right" ? "start" : "end";
        return (
          <g key={h.id} className={`map-node ${selected === h.id ? "sel" : ""}`} onClick={() => onSelect?.(h.id)} style={{ cursor: onSelect ? "pointer" : "default" }}>
            <title>{`${h.name}\nICU ${icu.occupied}/${icu.staffed} · General ${h.departments.general.occupied}/${h.departments.general.staffed}`}</title>
            <circle cx={x} cy={y} r={r + 6} fill={COLOR[lvl]} opacity={0.16} />
            <circle cx={x} cy={y} r={r} fill={COLOR[lvl]} style={{ stroke: "var(--card)" }} strokeWidth={selected === h.id ? 4 : 2} />
            <text x={x} y={y + 4} textAnchor="middle" className="map-num" style={{ fill: lvl === "normal" || lvl === "critical" ? "#fff" : "#111827" }}>{icu.available}</text>
            <text x={lx} y={ly} textAnchor={anchor} className="map-label">{h.short_name}</text>
          </g>
        );
      })}
    </svg>
  );
}
export const MapLegend = () => (
  <div className="legend">{(Object.keys(COLOR) as (keyof typeof COLOR)[]).map((k) => <span key={k}><i style={{ background: COLOR[k] }} />{k === "high" ? "≥ 90% occupied" : k === "critical" ? "Full" : k === "warning" ? "Forecast warning" : k === "stale" ? "Needs verification" : "Normal"}</span>)}<span className="muted">Number = free ICU beds</span></div>
);

/** History (actual) + 7-day forecast with 90% line and independent weekly peak. */
export function ForecastChart({ history, f }: { history: { day: string; rate: number | null; source: string }[]; f: Forecast }) {
  const pts = [...history.slice(-14).map((h) => ({ d: h.day, v: h.rate ?? 0, kind: h.source })), ...(f.daily || []).map((d) => ({ d: d.day, v: d.rate, kind: "forecast" }))];
  const W = 760, H = 270, L = 44, R = 16, T = 18, B = 40;
  const top = Math.max(110, Math.ceil(Math.max(...pts.map((p) => p.v), f.peak ?? 0) / 10) * 10);
  const x = (i: number) => L + (i * (W - L - R)) / Math.max(1, pts.length - 1);
  const y = (v: number) => T + (H - T - B) * (1 - v / top);
  const nh = Math.min(14, history.length);
  const line = (a: typeof pts, off: number) => a.map((p, i) => `${x(i + off)},${y(p.v)}`).join(" ");
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Occupancy history and seven-day forecast">
      {[0, 50, 90, 100, top].filter((v, i, a) => a.indexOf(v) === i).map((v) => (
        <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} style={{ stroke: v === 90 ? "#f59e0b" : v === 100 ? "#ef4444" : "var(--chart-grid)" }} strokeDasharray={v >= 90 && v <= 100 ? "5 4" : ""} />
          <text x={L - 8} y={y(v) + 4} textAnchor="end" className="axis">{v}%</text></g>
      ))}
      {nh > 0 && pts.length > nh && <rect x={x(nh - 1)} y={T} width={W - R - x(nh - 1)} height={H - T - B} style={{ fill: "var(--primary-50)" }} />}
      {f.peak !== undefined && <><line x1={x(nh - 1)} x2={W - R} y1={y(f.peak)} y2={y(f.peak)} style={{ stroke: "#b45309" }} strokeDasharray="2 4" strokeWidth={2} />
        <text x={W - R - 4} y={y(f.peak) - 6} textAnchor="end" className="axis strong">weekly peak {num(f.peak)}%</text></>}
      <polyline points={line(pts.slice(0, nh), 0)} fill="none" style={{ stroke: "var(--chart-hist)" }} strokeWidth={2.5} />
      {pts.length > nh && <polyline points={line(pts.slice(nh - 1), nh - 1)} fill="none" style={{ stroke: "var(--chart-line)" }} strokeWidth={3} strokeDasharray="7 5" />}
      {pts.map((p, i) => (
        <g key={i}><circle cx={x(i)} cy={y(p.v)} r={i >= nh ? 4 : 3} style={{ fill: i >= nh ? "var(--chart-line)" : p.kind === "live" ? "var(--ink)" : "var(--chart-hist)" }} />
          {(i >= nh || i === nh - 1) && <text x={x(i)} y={y(p.v) - 9} textAnchor="middle" className="axis strong">{num(p.v, 0)}</text>}
          {(i % 2 === 0 || i >= nh) && <text x={x(i)} y={H - 18} textAnchor="middle" className="axis">{p.d.slice(5)}</text>}</g>
      ))}
      <text x={x(nh - 1) + 6} y={H - B - 8} className="axis strong">Forecast →</text>
    </svg>
  );
}

export function MiniBars({ values }: { values: number[] }) {
  const m = Math.max(100, ...values);
  return <span className="minibars">{values.map((v, i) => <i key={i} style={{ height: `${Math.max(2, (v / m) * 22)}px`, background: v >= 100 ? "#ef4444" : v >= 90 ? "#f59e0b" : "#0f766e" }} title={`${num(v)}%`} />)}</span>;
}
