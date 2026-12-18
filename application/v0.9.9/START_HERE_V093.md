> Historical instructions only. For the current candidate, use START_HERE_V095.md.

# EpiLoad v0.9.3 — Patient Workflow and Staff Integration Candidate
Effat University · Computer Science · Senior Project II · 12 December 2026

**Academic research prototype — synthetic hospital operations only. Not clinically validated; do not enter real patient information.** This is an integration candidate, not a final release. The current frontend build/browser test is blocked by npm dependency availability in the verification environment. Older README, screenshots and evidence are retained for provenance; this file and MASTER_PROJECT_TRACKER.md supersede older claims about current behavior.

## Windows demonstration setup
1. Install Python 3.13 (with `py` launcher) and Node.js 22 LTS. Extract this entire archive into a new directory; keep v0.9.2 as backup.
2. Double-click `START_WINDOWS.cmd`. The launcher installs pinned Python requirements, executes `npm ci` and the frontend production build, and starts Uvicorn on loopback. First-run schema migration and synthetic seeding happen on startup.
3. Open http://127.0.0.1:8000. Read locally generated credentials in `backend/runtime/initial_credentials.txt`. Do not distribute that file or commit runtime databases. Demo account aliases retain their prior names.
4. Optional: run `CREATE_DESKTOP_SHORTCUT.cmd` to create a branded Windows shortcut (provided, not executed on Windows here).
5. To stop, press Ctrl+C in the server console. For repeat runs, preserve `backend/runtime/`. Do not delete a database containing work you wish to retain.

### Explicit PowerShell commands
Run from the extracted project root:
```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q
cd ..\frontend
npm ci --no-audit --no-fund
npm run build
cd ..\backend
.\.venv\Scripts\python.exe -m uvicorn epiload.main:app --host 127.0.0.1 --port 8000
```
Use separate terminal windows for the server and additional commands. The test harness uses a separate temporary SQLite database by default. Never point `EPILOAD_TEST_DATABASE_URL` at a real or valuable database: the PostgreSQL test harness drops its public schema. The production build needs network access to npm on first installation. Do not replace the lockfile simply to work around missing packages.

### Upgrading a previous local database
Stop v0.9.2, make a SQLite backup with its associated WAL checkpoint (or use the SQLite backup API), and copy only the backup database into the new backend/runtime directory. Startup upgrades 0008 -> 0009 and links known operational demo identities. Custom legacy hospital accounts with no verified staff record cannot sign in; an administrator must provision an authorized account using an existing employee number. Duplicate legacy staff links cause migration to fail rather than silently merge accounts; resolve using backup and reviewed employee identities. Do not downgrade a live database: downgrade removes the encounter/event/reconciliation tables. The migration was verified on a disposable SQLite copy. PostgreSQL runtime/concurrency verification remains outstanding.

## Changes and engineering rationale
- `backend/epiload/tables.py`, migration `0009_ed_encounters.py`: explicit ED encounters, immutable-by-service event ledger, daily decomposition and unique active patient/slot and account/staff constraints. Database-level constraints complement application validation.
- `ed_encounters.py`, `ed_flow.py`: preserve old 08:00 observations; each next observation merges event deltas with the anonymous simulated background. Background flow cannot occupy tracked treatment-space capacity at the cutoff. Current view uses last anonymous snapshot plus current registered encounter state; no claim of real-time anonymous flow. The individual cohort and anonymous cohort are disjoint by construction. The historical background cohort is still synthetic and not individually reconstructed. Existing waiting records enter at cutover, not retroactively.
- `workflow.py`, `transfers.py`, `routes_care.py`, `routes.py`: open on registration/clinic referral, release on admission/ED discharge/transfer departure; admission/transfer uses the existing bed/resource service in the same transaction. ED slots are not inpatient beds and cannot be reserved by transfer ranking. ED slot assignment is explicit; capacity is enforced under hospital locks. Anonymous slots are count-based, not named individuals. The system supports adult patient journeys, not a real ED staffing or clinical priority algorithm.
- `security.py`, `seed.py`, `routes_staff.py`, `routes_clinical.py`: staff-account matching, unique employee link, active/approved check on authentication and session resolution, same-unit access for nurses below director and non-consultant physicians, assigned-patient default list for bedside nurses. Within-unit coverage remains explicit and allowed; the ED waiting queue is shared among authorized hospital clinical staff. Consultant and nursing director have hospital coverage; transfer endpoints maintain their dedicated role/side rules. A full fine-grained patient-specific ACL, break-glass workflow and comprehensive disclosure audit are not implemented. Existing outpatient and historic patient policies need further review.
- `staffing.py`: fresh demo roster swaps prefer a rest-safe choice; if no safe swap is possible, adjacent staffing gap is preferred to N->D. Existing historical rosters are not rewritten. Outpatient regression test now creates its own future booking rather than depending on time of day.
- `frontend/src/pages/{PatientDetail,Forecasts,Admin,Patients,ShiftBoard,PhysicianPatients}.tsx`: ED actions/current census, employee-number provisioning, assigned/unit scope and role-specific navigation. TypeScript syntax parser passed; real build and UI/UX review are pending.
- `tests/`: new ED encounter and integration tests plus assertions in existing lifecycle, chart scope, staff login, outpatient and ward assignment tests. See evidence/ for dated actual execution.

## Demonstration sequence (after frontend build)
Use only fabricated patient details. Sign in as `jed06-nurse`; register an adult emergency patient; assign an ED space if available; enter valid synthetic triage observations. The model suggests urgency; physician confirms independently. Use `jed06-clinician` to review; admit to general ward if eligible; ED slot releases and inpatient occupancy rises. Use `jed06-manager` to see seven-day forecasts. Open transfer review as coordinator; nurse reassesses, physician authorizes; request eligible destination. Receiving physician accepts clinically, receiving bed manager/coordinator reserves, dispatcher assigns transport, preparation roles complete tasks, physician rechecks, transport departs, receiving team confirms arrival, ambulance returns. Verify origin and destination counts and cleaning state. The original backend lifecycle test exercises this sequence with actual HTTP requests via TestClient, including forecast refresh; browser exercise remains a separate task.

Other demo roles: `regional`, `admin`, `jed06-icu-nurse`, `jed06-charge-nurse`, `jed06-head-nurse`, `jed06-cno`, `jed06-icu-clinician`, `jed06-bed-manager`, `jed06-resource-officer`, `jed06-dispatcher`, `jed06-transport`. Replace jed06 with jed02 through jed08 for other sites. Employee IDs are in staff profiles. Passwords are generated on startup; no real credentials bundled.

## Research safeguards
Models remain advisory and original selected artifacts and evaluation unchanged. Model 1 predicts recorded NHAMCS urgency, not independently validated Saudi triage. Model 2 general branch is acute-care proxy, ICU is retrospective NY data, ED trained/evaluated on simulated flow. Combined ED history is a new demonstration input distribution, not a fresh accuracy benchmark. ED warning notifications remain disabled. Recommendation algorithm is rule-based, not a third trained model; human authorization required. This is not FHIR conformant: the encounter lifecycle design is inspired by HL7 FHIR Encounter (https://hl7.org/fhir/encounter.html). Access controls follow least privilege and per-request checks as in OWASP (https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html); transaction approach uses SQLAlchemy (https://docs.sqlalchemy.org/en/20/orm/session_transaction.html). No production clinical or security certification claimed.
