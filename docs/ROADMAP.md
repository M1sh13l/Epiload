# Engineering and research roadmap

## Source and evidence consolidation
- [ ] Import latest verified frontend/backend source and any database migrations.
- [ ] Reconcile duplicate archives and isolate experimental notebooks from production serving artifacts.
- [ ] Record pinned runtime/dependency versions and reproducible setup.
- [ ] Import only cleared synthetic fixtures and licensed/de-identified research derivatives.
- [ ] Add authoritative experiment tables with dates, splits, seed values and artifact checksums.

## Clinical safety and data-quality work
- [ ] Audit triage target labels, leakage and intake-only features.
- [ ] Validate physiological ranges including pediatric ranges, units and missing values.
- [ ] Assess urgent-class recall and precision alongside macro F1 and alarm burden.
- [ ] Freeze model thresholds and record nurse/clinician confirmation steps.
- [ ] Perform independent external testing and communicate non-generalizability.

## Forecasts
- [ ] Confirm seven-day targets and consistent source census definitions.
- [ ] Test rolling-origin baselines and locked chronological holdouts.
- [ ] Report MAE, alert metrics and peak errors by ward/ICU/ED separately.
- [ ] Confirm all metrics against original model reports and run logs.

## Transfer system
- [ ] Enforce role permissions and valid transfer lifecycle state transitions.
- [ ] Add concurrency/idempotency tests for admission, discharge and transfer.
- [ ] Separate real operational capacity from forecast pressure.
- [ ] Validate hard resource constraints, transport and destination acceptance.
- [ ] Add integration, security and usability test evidence.

## Documentation and release
- [ ] Build complete run instructions and environment sample files without secrets.
- [ ] Publish model cards, dataset provenance and a limitations statement.
- [ ] Review academic intellectual property and team approval for publication.
- [ ] Link approved final report, defense slides and demo without private signatures.
