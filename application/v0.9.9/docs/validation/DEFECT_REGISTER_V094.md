# Defect and release-gate register — v0.9.4
Severity is an engineering prioritization for the synthetic demo, not an assessment of clinical safety.

| ID | Priority | Finding / root cause | Disposition and evidence |
|---|---|---|---|
| D094-01 | High | Nurse admission permission allowed choosing clinical requirements after confirmation; automatic-review path could satisfy review check | Fixed physician-only service and permission check, UI visibility, rejection regression; test_v094_release.py |
| D094-02 | High | Shared network transfer serializer exposed identifiers and clinical free text to unrelated/network roles | Fixed selected transfer-list fields, closed handover not retrieved; regression covers both network roles. Remaining disclosure review D094-07 |
| D094-03 | High | Cached inpatient dashboard forecast could display outdated prediction after inputs changed | Fixed input fingerprint and capacity freshness checks; regression |
| D094-04 | High | Hosted deployment could use weak/demo configuration and collect direct patient identifiers | Partially mitigated via mandatory PostgreSQL/HTTPS settings, distinct secret lengths, generated synthetic name and limited registration fields. Free-text endpoints and shared demo account password remain; keep private and supervised |
| D094-05 | High gate | npm registry DNS EAI_AGAIN; no React dependency install | Blocked: frontend build, typecheck, browser pages/workflows and accessibility cannot be certified; V094_NPM.txt and V094_ENVIRONMENT.txt |
| D094-06 | High gate | PostgreSQL/Docker tooling and driver unavailable in execution environment | Blocked: migration, concurrent reservations, rollback, restart, container build and restore drills on PostgreSQL |
| D094-07 | High | No exhaustive read-authorization and disclosure audit (historical/outpatient/chart/audit, case-level regional transfer metadata), inactivity timeout gap | Open: audit all record routes, role separation, 15-minute idle requirement, access-log and negative tests; no public exposure |
| D094-08 | High | Inpatient discharge can mark a bed available immediately, unlike transfer departure cleaning pathway | Open: reconcile housekeeping workflow, enforce appropriate cleaning and confirm ED turnover assumptions with bed manager/infection control; add test |
| D094-09 | High scope | NEDOCS inputs not available; ED overload warning disabled; outbreak-specific gaps | Open: validate outbreak-specific policies/scenarios, confirm whether original SRS surveillance/resource redistribution ambitions remain in scope; do not fabricate clinical thresholds |
| D094-10 | High gate | Prior teammate hospital consultation not recovered and no current expert usability session | Open: obtain notes, approved expert evaluation, workflow sign-off and follow-up |
| D094-11 | Medium | Complete model feature boundary / missingness / shift audit and original training reproduction incomplete | Open: parity tests passed, training artifacts frozen; original raw development data/notebooks not all recovered; document local domain shift |
| D094-12 | High gate | TLS/domain, secrets rotation, monitoring, database backup/restore, dependency/security scan, performance load and Windows launcher not executed | Open: execute deployment plan in isolated synthetic environment before hosted access |

Verification evidence: `../../evidence/V094_FINAL_REGRESSION.txt`; tests in `../../backend/tests/test_v094_release.py`; all other evidence files retain date/version. No claim of clinical validation or release-ready status while open high-priority gates remain.
