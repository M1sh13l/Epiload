# Current acceptance pointer — v0.9.9 closure
See `CLOSURE_ACCEPTANCE.md` and `V099_RECOVERED_WINDOWS_ACCEPTANCE.md` for the updated status. The following is the historical pre-local-build record, not the current status.

# EpiLoad v0.9.9 — consolidated academic candidate (HOLD)
The v0.9.7 Windows build is team-reported PASS. This candidate is changed and requires its own build.
| Gate | Current evidence |
|---|---|
| Full SQLite backend regression | PASS: 145 tests, 173.81 s, exit 0; V099_REGRESSION.txt. Version string updated during run; source under test contained all backend logic corrections. |
| Focused API verification | PASS: V099_MINIMAL_API.txt; includes actual 0011→0012 migration, staff preservation, foreign keys, unknown oxygen and allergy, no-score fallback, physician-only confirmation, restricted inventory responses. Initial synthetic fixture failure retained separately. |
| Original model/data integrity | PASS: 88/88 protected files match v0.9.8; V099_INTEGRITY.csv. |
| Full clinical/transfer regression | Included in 145-test suite; nurse preparation fixture explicitly assigns a synthetic nurse before action. No full browser lifecycle verified. |
| Frontend source | Syntax parser passed; no typecheck or production build in this environment: offline npm missing yallist. |
| Windows startup, light/dark, accessibility, persona navigation | UNTESTED for 0.9.9. Use RUN_FINAL_ACCEPTANCE.cmd once. |
| Task-level and clinical privilege acceptance | PARTIAL: clinical task scope and inpatient assignment enforced on write; task list may still show an unavailable action; full resident/specialist supervision policy requires clinical/supervisor agreement. |
| Outpatient | Assigned physician or consultant coverage enforced for consult mutations; full encounter history model and relationship-scoped read paths not completed. |
| Outbreak operations | ED no-space advisory displayed in forecast workspace; existing isolation/headroom/forecast evidence retained. No validated NEDOCS, automatic ED threshold, full IPC or incidence surveillance. |
| Original SRS closure | Lab order-to-result, dedicated registration/triage roles, resource redistribution and broader outbreak reporting remain partial; defer only with supervisor agreement. |
| PostgreSQL, concurrency, load and backup/restore | Not executed in this turn; not certified for hosted clinical use. |
| Hospital consultation | No original consultation transcript or new expert evaluation supplied. |
| Freeze | HOLD until remaining essential implementation and acceptance gates are resolved. |
Keep the v0.9.7 working folder and v0.9.8 ZIP. No real patient data. Synthetic academic prototype, not a production or clinically validated product.
