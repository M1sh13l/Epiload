import { Card, ErrorBox, Loading, Table, useApi } from "../ui";

export default function ModelInfo() {
  const { data, error } = useApi<any>("/model-info");
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <Loading />;
  return (
    <div className="stack">
      <div className="callout"><b>Research prototype.</b> Two selected AI models and a constrained recommendation algorithm assist — they never decide. Clinicians confirm triage and transfer suitability; receiving hospitals accept transfers; live inventory is the only source of truth for availability. Model artifacts are verified by SHA-256 at every start ({data.artifacts.ok ? `${data.artifacts.checked}/${data.artifacts.checked} unchanged` : "MISMATCH"}).</div>
      <div className="grid g3">
        {(["model1", "model2", "model3"] as const).map((k) => (
          <Card key={k} title={data[k].name}>
            {k === "model1" && <><p className="small"><b>Primary:</b> {data.model1.primary}</p><p className="small"><b>Safety screen:</b> {data.model1.screen}</p></>}
            {k === "model2" && <><p className="small"><b>General:</b> {data.model2.general}</p><p className="small"><b>ICU:</b> {data.model2.icu}</p><p className="small"><b>ED:</b> {data.model2.ed}</p></>}
            {k === "model3" && <p className="small"><b>Cost:</b> {data.model3.cost}</p>}
            <div className="eyebrow">Known limitations</div><ul className="small">{data[k].limits.map((l: string) => <li key={l}>{l}</li>)}</ul>
          </Card>
        ))}
      </div>
      <Card title="Selected research evidence" sub="Retrospective evaluation and simulation only; not clinical validation. See the updated Model 1 and Model 2 development reports.">
        <Table dense head={["Component", "Measure", "Result", "Context"]} rows={[
          ["Model 1", "Accuracy / macro F1", "54.28% / 42.22%", "NHAMCS 2022 reused benchmark"],
          ["Model 1", "Exact L1 recall / L1-L2 recall", "19.42% / 69.38%", "Known safety limitation; all suggestions require review"],
          ["Model 2 · General", "Occupancy MAE", "5.49 pp (6.99 beds)", "NY acute-care proxy; persistence 6.36 pp"],
          ["Model 2 · ICU", "Occupancy MAE", "9.99 pp (1.92 beds)", "NY ICU; persistence 11.65 pp"],
          ["Model 2 · ED", "Stress-scenario occupancy MAE", "13.55 pp", "Simulated only; automatic alerts disabled"],
          ["Component 3", "Verification", "Software workflow tests", "No clinical accuracy or optimality claim"],
        ].map((r) => r.map((c, i) => (i === 2 ? <b>{c}</b> : c)))} />
      </Card>
      <Card title="What this platform is — and is not">
        <ul className="small">
          <li><b>Is:</b> a working regional coordination system with real transactional inventory, role-based access, automatic forecasting and alerting, using real public hospital names with simulated operations.</li>
          <li><b>Is not:</b> clinically validated, connected to any real hospital system, or approved for patient care. The frozen Model 1 itself only accepts synthetic (DEMO-) identifiers.</li>
          <li><b>Travel times</b> are estimates (research route formula); <b>staffing</b> uses nurse ratios; <b>seed history</b> is the synthetic E002 scenario shifted to current dates.</li>
        </ul>
      </Card>
    </div>
  );
}
