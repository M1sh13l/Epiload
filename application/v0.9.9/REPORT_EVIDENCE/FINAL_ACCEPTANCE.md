# EpiLoad v0.9.9 — final academic closure record
15 December 2026 · Scope and application behavior frozen. Final stylesheet correction only.

## Evidence boundaries
The original v0.9.9 baseline, previous closure overlay, and all original research remain recoverable. This package is not a new release. The closure ZIP supplied by the team was opened and all 352 records were counted independently. `WINDOWS_CLOSURE_RAW.zip` is the unmodified supplied archive, including 23 representative screenshots and two contact sheets. `WINDOWS_CLOSURE_SUMMARY.json` records its SHA-256 and aggregate counts. The previous 526 persona checks and full regression are distinct historical runs; do not add them to the closure results. The 145-test Windows regression (276.47 s) is team-reported/reconstructed evidence, not executed anew here. Independent Linux 145-test log and seven focused closure tests are retained in `historical/`.

| Evidence gate | Result and boundary |
|---|---|
| Windows closure production build | PASS: archived build receipt and check; TypeScript and Vite. This is the source prior to the two CSS edits. |
| Full v0.9.9 backend regression | 145/145 on Windows, 276.47 s (team-reported); historical independent Linux 145/145. No backend change or rerun for CSS. |
| Employee sessions | 15/15 completed, including the five previously incomplete traversals. 15 logins and 15 permission-contract checks passed. |
| Authorization | 30 API authorization, 44 direct-route permission, 18 restricted-title and 12 cross-hospital denial checks passed in this closure run. Bounded coverage only. |
| Capacity | 22 formula checks and two cross-dashboard API parity checks passed. |
| Ward readiness | Five board-readiness, five chart-loading, one whole-unit selection and three selected-chart checks passed. Head nurse, director of nursing and charge nurse selected charts rendered. No persistent Ward loading defect reproduced in these checks. |
| Responsive/layout | 23 horizontal-overflow, 16 sidebar readability, 26 shared-title checks passed. No exhaustive device guarantee. |
| Cleanup/export | Owned server process exited and temporary clone removed, both PASS. Supplied ZIP successfully opened. |
| Accessibility before final CSS | 20 failing scans, 22 node occurrences: 20 avatar and 2 blood labels. 23 manual accessibility REVIEW entries; one administrator forecast request cancellation REVIEW. No other FAIL categories. |
| Final CSS | Two declarations only. Source-matched Chromium fixture: 14/14 computed color pairs >=4.5:1 after correction (9/14 before). The fixture is not the live application or a complete axe scan. |
| Final CSS Windows build | Not yet executed in available evidence. Optional included launcher applies source, rebuilds with existing dependencies and runs the component-only fixture. |
| Research integrity | Prior 88/88 protected research file SHA-256 results and closure 155/155 protected baseline comparisons retained. New patch changes only frontend/src/styles.css; exact before/after SHA-256 in manifest. |
| Browser clinical mutations | Explicitly UNTESTED in automated closure. Underlying backend lifecycle, rejection, and model parity tests passed in prior focused closure; manual synthetic rehearsal still necessary. |
| Exhaustive routes/tabs/states | Explicitly UNTESTED, not inferred from representative checks. |

Closure totals: 304 PASS, 20 FAIL, 24 REVIEW, 2 UNTESTED, 2 INFO, zero BLOCKED; 352 records including setup. The current contrast fixture results are separate from those counts; do not rewrite the original FAIL results as PASS. The administrator GET /api/forecasts/:id cancellation is unresolved review: insufficient evidence to classify it as application defect or successful fetch; no source change justified by a single cancellation. If needed, observe the administrator forecast page with normal navigation, without rerunning the audit.

## Final correction register
- Avatar: `color: var(--primary-600)` instead of `var(--primary)`; light 4.2305 -> 5.8616, dark 6.1029 -> 7.6795. Sidebar `.profile-card .avatar` white/teal override unchanged (5.4733).
- Blood group: `color: var(--bad)` instead of `#b91c1c`; light chart 6.47 and page 5.9651 unchanged; dark chart 2.6454 -> 6.1876, dark page 2.8567 -> 6.6817. `.blood.unk` stays muted and passes. Backgrounds resolved from actual stylesheet and source-matched component ancestry (white/near-white in light, #161c25/#0f141b in dark). No status meaning, role, API or clinical data change.
- W3C WCAG 2.2 SC 1.4.3: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html. A component contrast pass does not certify accessibility; manual/incomplete checks remain.

## Scope limitations and supervisor reconciliation
- Academic synthetic prototype for seven modeled hospitals, not a clinically validated CTAS/ESI or actual patient-care system. Model 1 predicts recorded NHAMCS urgency, advisory only, human confirmation required. Model 2 uses selected general/ICU and simulated ED branches; ED snapshots at 08:00. No third AI model. No retraining or change in weights, thresholds or datasets. Original evaluation metrics are research metrics, not deployment performance.
- Dedicated registration/ED roles, full laboratory result entry/validation/release, dedicated infection-prevention workspace, broader outbreak surveillance, pharmacy/resource redistribution remain incomplete/deferred. No fabricated NEDOCS or epidemic forecast; required observations unavailable. Original SRS traceability is retained. Supervisor agreement for deferral is not documented in supplied evidence; do not claim approval. Existing functionality retained.
- Physician privilege/supervision policy, exhaustive task/field authorization, clinical governance and hospital professional evaluation remain incomplete or not certified. No actual expert feedback or regulatory approval implied. No real hospital interfaces or patient records.
- SQLite tests are not PostgreSQL concurrency/load/backup/restore or production hosting qualification. Original 50-hospital/500-user target unverified. No production-level security certification or WCAG conformance claim. Remaining incomplete axe contrast checks and manual keyboard/screen-reader assessment are not passed.
- Browser mutation workflow and rehearsal remain untested; use `FINAL_DEMONSTRATION.md` with synthetic data only. Never share credentials, tokens, cookies or database files.

**Closure decision:** functional scope frozen at v0.9.9. The two CSS edits are independently component-tested. No further feature work or comprehensive audit is recommended for the capstone. Record the final local CSS build/check and manual demo rehearsal separately; do not describe them as executed until evidence exists. Retain original build, closure export, and patch hashes. Academic acceptance remains subject to supervisor/evaluator requirements.
