# Current evidence index — v0.9.9 closure (15 December 2026)

Read `CLOSURE_ACCEPTANCE.md` first. `V099_RECOVERED_WINDOWS_ACCEPTANCE.md` is the team-provided independent reconstruction of baseline Windows evidence. `CLOSURE_CHANGELOG.md`, `CLOSURE_FOCUSED_API.txt`, `CLOSURE_VERIFIER_SELFTEST.txt`, `CLOSURE_CSS_FIXTURE.txt`, `CLOSURE_SOURCE_CHECKS.txt`, `DEMONSTRATION_CLOSURE.md` and `CLOSURE_PATCH_MANIFEST.json` document the minimal correction patch. Actual post-patch TypeScript/Vite build and targeted browser evidence must be exported locally; retain original parts and screenshots separately. Do not aggregate old and new overlapping checks. Original architecture, permission matrix, traceability and historical model results below remain useful; read the current acceptance and limitations before using earlier claims.

---

# Current v0.9.8 evidence index
See V098_CHANGELOG.md, WINDOWS_BUILD_V097.txt, V098_REGRESSION_EXISTING.txt, V098_REGRESSION_FOCUSED.txt, V098_TRANSPORT_MINIMAL.txt, V098_INTEGRITY.csv and ACCEPTANCE.md. The following v0.9.7 artifacts remain historical.

# EpiLoad 0.9.7 — evidence index
15 December 2026 | Effat University academic prototype | synthetic data only

**Status: stabilization candidate, not final accepted release.** The original v0.9.6 archive is the rollback baseline. The source tree contains the complete application, not a patch. No training, data reseeding policy, ranking formula, branding assets, or architecture replacement was performed. A new installation initializes synthetic data; do not overwrite a running database.

## Evidence map
- `AUDIT_SUMMARY.json`, `AUDIT_DEDUPLICATED.csv`, `AUDIT_ACCESSIBILITY_RULES.csv`, `AUDIT_ACCOUNT_COVERAGE.csv`: full machine-readable audit analysis of the two user attachments. 1,005 observation groups (not 1,005 bugs); an axe scan may contain multiple rules. Raw screenshots were not attached. The original audit is not a v0.9.7 test.
- `DEFECT_REGISTER.md`, `ROLE_COMPONENT_COVERAGE.md`, `PERMISSION_MATRIX.md`, `REQUIREMENTS_TRACEABILITY.md`, `IMPLEMENTATION_ARCHITECTURE.md`: current scope and source corrections.
- `REGRESSION_INITIAL.txt`: actual complete 139-test backend run before addition of two physician fixtures; `PERSONA_REGRESSION.txt`: actual two additional independent tests. `REGRESSION_FINAL.txt`: actual combined run, 141 passed in 156.07 s, exit=0. All runs use temporary SQLite, not the user's database. Test files include essential journey, shortages, model parity, and authorization checks.
- `TYPESCRIPT_SYNTAX.txt`: actual parsing only. `FRONTEND_BUILD.txt`: actual dependency retrieval failure; production compilation and TypeScript type checking blocked, not passed. `PYTHON_SYNTAX.txt`: compilation only.
- `CURRENT_INPATIENT_FORECAST_SAMPLE.json`: fourteen actual forecast records from the separate synthetic physician-persona test session (not a new accuracy experiment).
- `HISTORICAL_TRIAGE_RESULTS.csv`, `HISTORICAL_FORECAST_METRICS.csv`, `HISTORICAL_ED_INTEGRATION_OUTPUTS.json`: preserved research/development outputs, not new experiments. `../docs/selected_models/` has original reports, replay results and warning metrics; original selected-model config and artifacts are in `../backend/selected_models`. The actual new parity tests use identical inputs to direct selected-model inference across seven hospitals and three branches. No clinical accuracy is inferred.
- `RESEARCH_INTEGRITY.csv`, `RESEARCH_INTEGRITY.txt`: original model/dataset/research file SHA-256 comparisons with v0.9.6. `CHANGED_BASELINE_FILES.csv`: changed existing files. Historic logs in `../evidence` have their original version labels and are not current release tests.
- `DEMONSTRATION.md`: reproducible isolated backend scenario and role-by-role demonstration script with no passwords.
- `SCREENSHOTS_PENDING.md`: how to collect compact actual final images. The historic `../screenshots` directory is not current evidence.
- `ACCEPTANCE.md`, `CHANGELOG_V097.md`: release gates and remaining limitations.

External professional references used to inform implementation, not evidence of compliance: [OWASP authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html); [Playwright Python timeouts](https://playwright.dev/python/docs/api/class-page); [WCAG 2.2](https://www.w3.org/TR/WCAG22/); [HL7 Encounter](https://hl7.org/fhir/encounter.html); [Saudi MOH referral initiative](https://www.moh.gov.sa/en/ministry/mediacenter/news/pages/news-2024-05-21-001.aspx). Source requirements: `../docs/original_requirements/EpiLoad_SRS_Final.pdf` §§2.2.4–2.2.11, 3.4–3.5 and `EpiLoad_Assignment3_Final.pdf` §§1–4. No Mashael consultation notes were recovered; do not attribute any claims to hospital staff.
