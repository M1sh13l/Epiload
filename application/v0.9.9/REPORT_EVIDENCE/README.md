# Final report evidence — EpiLoad v0.9.9
Start with `FINAL_ACCEPTANCE.md`. This is the current status ledger; earlier acceptance/defect/architecture/traceability documents under `historical/` are preserved as dated evidence and may contain statuses superseded by this ledger. Do not quote an older pending gate as current or retroactively label old failures passed.

- `WINDOWS_CLOSURE_RAW.zip` — team-supplied raw evidence (audit.json, REPORT.html, progress, checkpoint, 23 screenshot images and two contact sheets). Synthetic-only export; review images locally before sharing further. No post-CSS application screenshot claimed.
- `WINDOWS_CLOSURE_SUMMARY.json` — independently computed counts, persona completion, build receipt, original archive hash.
- `CONTRAST_BEFORE.json`, `CONTRAST_AFTER.json` — actual Chromium computed-style fixture results on exact old and corrected stylesheet; not the real app's final screenshots or axe certification.
- `CSS_CHANGE_MANIFEST.json` — only changed application file and exact SHA-256 fingerprints.
- `FINAL_DEMONSTRATION.md` — existing test-backed synthetic demonstration instructions, including negative scenario; passwords excluded.
- `historical/IMPLEMENTATION_ARCHITECTURE.md`, `PERMISSION_MATRIX.md`, `ROLE_COMPONENT_COVERAGE.md`, `REQUIREMENTS_TRACEABILITY.md` — architecture, staff responsibilities and requirement mappings, with later v0.9.8/0.9.9 changes in the changelogs and final ledger. The CSS patch adds no architectural or role changes.
- `historical/HISTORICAL_TRIAGE_RESULTS.csv`, `HISTORICAL_FORECAST_METRICS.csv`, `HISTORICAL_ED_INTEGRATION_OUTPUTS.json`, `CURRENT_INPATIENT_FORECAST_SAMPLE.json` — original research results and earlier actual integration samples; these are not new evaluation scores or live hospital metrics.
- `historical/V099_REGRESSION.txt`, `V099_RECOVERED_WINDOWS_ACCEPTANCE.md`, `CLOSURE_FOCUSED_API.txt`, `CLOSURE_VERIFIER_SELFTEST.txt` — prior backend and verifier evidence; the current Windows closure is in the raw archive.
- `historical/V099_INTEGRITY.csv`, `CLOSURE_PATCH_MANIFEST.json`, `RESEARCH_INTEGRITY.csv` — preservation evidence.
- `historical/DEFECT_REGISTER.md`, `CLOSURE_CHANGELOG.md`, `V099_CHANGELOG.md` — previous corrections and remaining issues; use final ledger for last two CSS changes and residual review items.

The project is frozen as an academic prototype; not all SRS requirements or production/clinical requirements are met. Do not add this archive's counts to historical run counts. No passwords or new patient data in these added summaries.
