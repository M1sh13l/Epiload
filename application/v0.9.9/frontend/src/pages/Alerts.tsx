import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../App";
import type { Alert } from "../types";
import { Card, ErrorBox, Loading, Table, Tag, ago, title, useAction, useApi, when } from "../ui";

export default function Alerts() {
  const { user } = useAuth();
  const [closed, setClosed] = useState(false);
  const { data, error, reload } = useApi<Alert[]>(`/alerts?include_closed=${closed}`, [], 20000);
  const { busy, run } = useAction();
  const canAck = ["manager", "coordinator", "regional", "admin"].includes(user.role);
  return (
    <div className="stack">
      <Card title="Capacity alerts" sub="Open critical alerts first. Acknowledge means seen, not resolved; alerts close when the underlying condition clears." actions={<label className="check"><input type="checkbox" checked={closed} onChange={(e) => setClosed(e.target.checked)} /> Include closed</label>}>
        {error ? <ErrorBox msg={error} retry={reload} /> : !data ? <Loading /> : (
          <Table empty="No open alerts." head={["Hospital", "Department", "Level", "Basis", "Detail", "Opened", "Notifications", ""]} rows={data.map((a) => [
            a.hospital_name || a.hospital_id, title(a.kind), <Tag v={a.level} />, title(a.basis), <span className="small">{a.message}</span>,
            <span className="small">{when(a.opened_at)}<div className="muted">escalated {ago(a.escalated_at)}</div></span>, a.notifications,
            a.closed_at ? <span className="muted small">Closed {ago(a.closed_at)}</span> : a.acknowledged_by ? <span className="small">Ack. by {a.acknowledged_by}</span> :
              canAck ? <button className="secondary sm" disabled={busy} onClick={async () => { await run(() => api(`/alerts/${a.id}/ack`, "POST"), "Alert acknowledged."); reload(); }}>Acknowledge</button> : "—",
          ])} />
        )}
      </Card>
    </div>
  );
}
