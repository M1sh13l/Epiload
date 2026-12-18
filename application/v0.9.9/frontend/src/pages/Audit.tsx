import { useState } from "react";
import { RequirePerm, useAuth } from "../App";
import { Card, ErrorBox, Loading, Table, title, useApi, when } from "../ui";

export default function Audit() {
  const { user } = useAuth();
  const { data, error } = useApi<any[]>("/audit?limit=500", [], 30000);
  const [q, setQ] = useState("");
  const rows = (data || []).filter((a) => !q || JSON.stringify(a).toLowerCase().includes(q.toLowerCase()));
  return (
    <RequirePerm perm="audit.read">
      <Card title="Audit log" sub={user.role === "manager" ? "Your hospital's event metadata (clinical details restricted)." : user.role === "regional" ? "Network transfer events (no clinical detail)." : "All events (metadata only)."}
        actions={<input className="search" placeholder="Filter events" value={q} onChange={(e) => setQ(e.target.value)} />}>
        {error ? <ErrorBox msg={error} /> : !data ? <Loading /> : (
          <Table dense head={["When", "Actor", "Hospital", "Event"]} rows={rows.map((a) => [
            <span className="small">{when(a.at)}</span>, a.actor, a.hospital_id || "—", title(a.event)])} />
        )}
      </Card>
    </RequirePerm>
  );
}
