import { api } from "../api";
import { useAuth } from "../App";
import { Card, ErrorBox, Loading, Metric, Table, Tag, title, useAction, useApi } from "../ui";

type Board = {
  summary: Record<string, { available: number; free_physical: number; admission_ready: number; staffed_headroom: number; staffed: number; stale: boolean; occupied: number; reserved: number; cleaning: number; unavailable: number }>;
  cleaning: { id: number; label: string; room: string; department: string }[];
  incoming: { transfer_id: string; state: string; review_status: string; department: string; bed: string | null; isolation: boolean; ventilator: boolean; origin: string; patient_name: string }[];
};

export default function BedBoard() {
  const { user } = useAuth();
  const { data, error, reload } = useApi<Board>("/bed-board", [], 20000);
  const { busy, run } = useAction();
  if (error) return <ErrorBox msg={error} retry={reload} />;
  if (!data) return <Loading />;
  const canClean = ["bed_manager", "manager"].includes(user.role);
  const ready = async (id: number) => { if (await run(() => api(`/beds/${id}/ready`, "POST"), "Bed is clean. Staffing and capacity verification determine admission eligibility.")) reload(); };
  return (
    <div className="stack">
      {Object.entries(data.summary).map(([k, s]) => (
        <div key={k}>
          <div className="eyebrow">{k === "icu" ? "ICU" : "General ward"}</div>
          <div className="grid g4">
            <Metric label="Admission-ready beds" value={s.stale ? "Paused" : s.admission_ready} sub={s.stale ? "Capacity verification required" : `Of ${s.staffed} staffed beds`} /><Metric label="Physical vacancies" value={s.free_physical} sub="Clean, unreserved beds; may not be staffed" /><Metric label="Occupied" value={s.occupied} /><Metric label="Reserved" value={s.reserved} t={s.reserved ? "warn" : ""} />
            <Metric label="Cleaning" value={s.cleaning} t={s.cleaning ? "warn" : ""} /><Metric label="Unavailable" value={s.unavailable} />
          </div>
        </div>
      ))}
      <Card title="Beds waiting for cleaning" sub="A bed vacated by discharge or transfer stays unavailable until it is cleaned and marked ready.">
        <Table dense head={["Bed", "Room", "Unit", ""]} empty="No beds waiting for cleaning." rows={data.cleaning.map((b) => [
          <b>{b.label}</b>, b.room, title(b.department), canClean ? <button className="secondary sm" disabled={busy} onClick={() => ready(b.id)}>Clean · ready</button> : ""])} />
      </Card>
      <Card title="Incoming transfers" sub="Requests and reservations for beds in this hospital.">
        <Table dense head={["Transfer case", "From", "Unit", "Needs", "Bed", "Status"]} empty="No incoming transfers." rows={data.incoming.map((t) => [
          <b>{t.patient_name}</b>, t.origin, title(t.department), <span className="small">{t.isolation ? "Isolation " : ""}{t.ventilator ? "Ventilator" : ""}{!t.isolation && !t.ventilator ? "—" : ""}</span>,
          t.bed || "Not reserved yet", <Tag v={t.state === "requested" ? t.review_status : t.state} />])} />
      </Card>
    </div>
  );
}
