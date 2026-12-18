# Closure update — 15 December 2026

| Finding | Disposition | Evidence |
|---|---|---|
| Recurring contrast failures | Shared CSS and map text corrected at source; 22 fixture contrast pairs passed | CLOSURE_CSS_FIXTURE.txt; full axe recheck pending |
| Duplicate landmarks | Repeated table/roster region names replaced with focusable named groups | source parse; browser scan pending |
| Heading order | Standalone department/restriction/modal headings and clinical notes corrected | source parse; browser scan pending |
| Nursing Ward loading | Separate board and chart readiness; whole-unit chart deferred until selection | three backend probes passed; Windows render pending |
| WinError 32 before report export | Explicit fixture close, bounded cleanup and separate export with fallback | five utility tests passed on Linux, actual Windows lock unverified |
| Five interrupted traversals | Diagnostic stage + errno and checkpoint retry; bounded closure retry | original root cause not established; local targeted checks pending |
| Full browser demo | Reproducible scenario and four existing lifecycle/model tests passed | DEMONSTRATION_CLOSURE.md; manual rehearsal not executed |

Earlier defects below are historical; do not re-open accepted baseline checks unless changed or new evidence warrants.

---

# Consolidated defect register — v0.9.7
Counts are observations in prior audit, not separate defects. See grouped CSV for route/account/endpoint/rule detail. Source fixes do not constitute browser verification.

| ID | Priority | Cause and evidence | Correction and impacted workspaces | Verification / unresolved |
|---|---|---|---|---|
| S97-01 | High | Shared shell permitted direct overview, forecasts, alerts, resources and other routes independent of nav; 259 layout 403 and 196 unlisted-route reviews | App route policy applied to direct routes and navigation; exact route titles; no weaker server checks. All 15 personas | Backend role matrix passed; browser direct route/menus pending. Not every prior layout 403 proven caused by this defect |
| S97-02 | High | Nonclinical/incorrectly opened nursing schedule caused 42 schedule/me 404, 36 unit 422, repeated colleague/on-call/education 403 | Explicit personal roster clinical staff authorization, route-gated clinical schedule, corrected no-unit profile labels. Existing hospital/unit restrictions retained | 15 personal roster tests; 2 physician fixture tests. Direct schedule tabs and lead-nurse no-unit behavior pending |
| S97-03 | Medium | Nonpatient routes incorrectly labelled Patient | Exact static/dynamic route title mapping in shared shell | Source corrected; browser pending |
| S97-04 | High | 1,229 loading reviews overall; overlapping polling could supersede slow replies; stale chart response possible | useApi suppress overlapping polls, manual reload supersedes pending result, path-scoped data, bounded GET timeout, retry/error in shared network shell and nursing views. All workspaces | Source corrected and TS syntax checked. Slow Ward may also reflect expensive board queries, SQLite serialization, audit traversals; performance profiling/browser pending |
| S97-05 | High | Bed Board physical vacancies presented as available despite staffing limits | inventory.dept_state remains source of truth; add explicit physical/headroom/admission-ready fields; stale data pauses readiness. Bed Board, overview, forecast, resource and ward labels corrected | 4 parity tests and full admission/transfer regression passed. Actual display parity pending; no changes to ranking/reservation math |
| S97-06 | High | Bed-board response returned patient full name to operational roles | Show transfer case reference in legacy field instead, retain transfer ID. Minimum disclosure | Source and backend tests; broader transport and clinical scope remain open |
| S97-07 | Medium | 3,852 repeated axe scan failures, 868 overflow findings; shared tables, landmark, tab roles, dialog names, select names and styles | Shared Table/Card/Tabs/Loading/Modal, login landmark, explicit filter labels, status tone/cleaning, dark tokens, width and sticky fixes; separate patient-worklist from roster CSS | Syntax checked only. Need axe rerun, keyboard/focus management, contrast measurement, all dialogs and responsive verification |
| S97-08 | Medium | Large directory render (up to 1,000 fetched rows); Ward worklist loading | 50-row client-side pages and scoped search; worklist width/scroll correction, no data/function removal | Backend retains existing API limit and list generation; server pagination and N+1/performance profiling still open |
| S97-09 | Medium | Administrative/operational staff were labelled as general ward if department absent | Staff profile displays hospital-wide/no assigned unit; no employee identity invented. Existing employee linking and hospital policies retained | Backend profile/identity tests; user roster and local patched records not inspected |
| S97-10 | Review | Audit endpoint console errors, canceled network requests, expected permission denials, timeouts | Audit route gated; no relaxation of audit read/redaction. 154 request-failure reviews may include navigation cancellation; console messages intentionally withheld | Cannot attribute every event; browser/API correlation needed |
| S97-11 | High | Transport crew not represented as stable assigned account relation; physician privileges shared | No architecture expansion without approval. Existing restrictions retained | OPEN: task/crew-specific authorization, explicit physician privileges and supervision, more thorough access/field audit |
| S97-12 | High | Missing complete outbreak scenario validation, dedicated lab/IPC and broader SRS modules | No fabricated modules or thresholds; scope decision in traceability | OPEN: original requirements reconciliation and genuine professional evaluation |
| S97-13 | High | npm dependency retrieval DNS failure; no final frontend production build/TypeScript or actual browser execution | Targeted local verifier added; prior browser evidence preserved | BLOCKED: build, UX, accessibility, Windows startup on this candidate |
| S97-14 | High | PostgreSQL concurrency, backups, restore, shared limiter and secure hosting unqualified | Existing transactional rules and deployment config retained | OPEN: PG race/rollback, load, restore, security before hosting; SQLite tests are not PG evidence |

No unresolved item is silently closed. Historical defect context: `../docs/validation/DEFECT_REGISTER.md`, `V096_SCOPE_AND_AUTHORIZATION.md`.

Combined backend regression: 141 passed; see `REGRESSION_FINAL.txt`.

## v0.9.8 follow-up (2026-12-15)

| ID | Status / correction | Evidence and remaining work |
|---|---|---|
| S97-11A | Transport assignment is now a separate durable relationship to a stable staff ID; dispatch-authorized staff choose an active approved transport identity. Missing legacy links fail closed; explicit reassignment with reason is audited. Both transfer lists, fleet references and direct actions enforce assignment. | Actual SQLite migration and API checks passed; existing 141-test suite passed. One designated reporting employee per trip is not a full crew roster, qualification or crew availability scheduling system. Browser selector acceptance pending. |
| S97-11B | Clinical transfer review endpoints now enforce patient unit scope, and transfer list/action scope checks use the sending patient unit or receiving requested unit. | Actual cross-unit resident denial for review reads/writes and list passed. Same-unit bedside task ownership, transfer preparation tasks, full field audit, resident/specialist supervision and hospital-defined privileges remain open. |
| S97-13 | v0.9.7 frontend build resolved on team Windows machine. | Team-provided build metrics recorded; raw log/dist not supplied. v0.9.8 small selector change needs new production build and targeted browser acceptance, not old exhaustive audit. |
| S97-14A | PostgreSQL destructive test reset now requires explicit opt-in, loopback host and database name epiload_test. CI uses disposable service. | Configuration/source change only; actual PostgreSQL execution remains unverified. Never run on a valuable DB, even with this guard. |

No other open S97 findings are closed by this increment.

## v0.9.9 consolidated correction ledger
| ID | Defect | Correction / status |
|---|---|---|
| C99-01 | Unknown allergy asserted NKDA | Source and actual API verified |
| C99-02 | Missing oxygen asserted room air | Nullable migration, incomplete NEWS2; actual API verified |
| C99-03 | Model inference unavailable | Deterministic screen, clinician confirmation, no fabricated score; actual API verified |
| C99-04 | Broad preparation task writes | Clinical unit and origin chart assignment checks; full regression passed, dedicated negative task test/visible mine flags pending |
| C99-05 | Inventory patient identifiers, broad staff read | API minimization and roster scope tested |
| C99-06 | Outpatient consultation mutation broad | Assigned physician/consultant coverage source implemented; full regression passed; dedicated wrong-doctor negative test and historical encounter semantics pending |
| C99-07 | Stale headroom included in network total | Source correction; render pending |
| C99-08 | Alert acknowledgement ambiguity | Criticality sort and duplicate/closed check; regression run; dedicated edge tests pending |
| C99-09 | Faded disabled bed statuses, truncated identities, generic release | Shared CSS and footer corrected; visual verification pending |
| C99-10 | ED pressure visibility | Zero-space advisory in existing forecast page; no clinical threshold; rendered and sustained-surge testing pending |
| C99-11 | Full lab release/registration/triage roles/IPC and broader SRS | Not implemented in this increment; explicit supervisor scope decision required |
| C99-12 | Browser, Windows, PostgreSQL acceptance | Outstanding. No fabricated screenshots or execution evidence. |
