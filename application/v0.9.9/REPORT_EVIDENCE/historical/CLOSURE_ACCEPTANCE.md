# EpiLoad v0.9.9 — closure correction acceptance (15 December 2026)

Scope frozen. Academic prototype; synthetic operational data; not clinically validated or production certified. This patch is not a new full release. The baseline archive and working local installation are recoverable. All original backend source, tests, training artifacts, models, datasets, lockfiles, recommendation logic and brand assets remain unchanged. Only UI and verification-tool sources and report documentation are changed. No schema migration.

## Evidence ledger
| Gate | Evidence and status |
|---|---|
| Windows baseline build | PASS, team-reported/reconstructed: TypeScript + Vite, 68 modules, 4.67s. See V099_RECOVERED_WINDOWS_ACCEPTANCE.md. |
| Windows baseline backend | PASS, team-reported/reconstructed: 145/145 in 276.47s. Existing independent 145-test Linux log also preserved. No repeat of full regression required for UI-only patch. |
| Baseline browser | 526 persona checks (486 PASS, 16 FAIL, 17 REVIEW, 7 BLOCKED); 15 logins/contracts matched, ten traversals complete. All recorded API auth, direct-route, cross-hospital and capacity checks passed. Original screenshots not supplied in this turn. |
| Current focused backend | 7/7 passed on fresh disposable SQLite DB (32.58s). Three Ward API probes, admitted-patient journey, rejected/alternate/hold workflow, Model 1 parity and Model 2 parity across hospitals. See CLOSURE_FOCUSED_API.txt. |
| Shared contrast | 22 computed style pairs >=4.5:1 using Chromium fixture, disabled-bed opacity 1 in both themes. Not actual application/axe conformance. |
| Verifier | 5/5 self-tests on Linux: locked cleanup simulated, checkpoint retry, connection close, private export exclusion, owned process stop. Actual Windows cleanup and five worker errors not independently reproduced. |
| Frontend closure patch | All 29 TypeScript/TSX files parsed; production compilation and rendered app require Windows run. No dependency changes. |
| Ward UI | Whole-unit views no longer automatically fetch first chart; explicit chart selection. Probe found no slow API here. Windows UI timing and selected chart recheck outstanding. |
| Accessibility | Known source contrast/landmark/heading causes corrected; actual axe scans pending. Exact original node selectors not provided. No claim of WCAG compliance. |
| Incomplete traversals | Specialist, bed manager, resource officer, transport, regional. Retry bounded checks on current patched build; original parts preserved. Prior PermissionError root cause unproven; stage and errno now reported without private messages. |
| Browser lifecycle | Manual rehearsal still required. Reproducible instructions and API tests included; no claimed successful full browser journey. |
| Research preservation | All backend files and lockfile byte-for-byte identical to v0.9.9; historical 88/88 evidence in V099_INTEGRITY.csv. CLOSURE_PATCH_MANIFEST.json records exact replacements. |
| Final freeze | Scope frozen now; final acceptance conditional on targeted local build/visual checks and demo rehearsal. No new feature work authorized. |

## Deferred / known limitations (unchanged from baseline)
- Full institutional physician privilege/supervision policy and exhaustive task-level security assessment not certified. Assigned transport reporter and specific patient/unit restrictions exist; do not equate tests with a production security certification.
- Dedicated registration/ED roles, lab result lifecycle, infection-prevention workflow, broader outbreak surveillance/resource redistribution and NEDOCS inputs remain partial or deferred. Existing useful functions retained. Supervisor agreement for deferred original requirements is not documented in available evidence; obtain/record it if required for SRS reconciliation.
- PostgreSQL concurrency/load, backup/restore and production hosting qualification not verified; outside this closure patch. No real hospital connection or clinical validation; no invented hospital feedback.
- ED forecast uses simulated 08:00 observations; no automatic ED alert or calculated NEDOCS. Model 1 predicts NHAMCS urgency; not CTAS/ESI certification. Clinical judgment required.
- Current browser tests cover bounded representative screens, not every tab, interaction or keyboard/screen-reader behavior. PermissionError may be local file locking, browser lifecycle or another cause; sanitized diagnostic stage and errno on retry necessary. Preserve old partial evidence rather than sum overlapping counts.
