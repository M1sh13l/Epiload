# v0.9.6 — security increment (14 December 2026)
- Centralized patient-care relationship checks and purpose-limited serializers, restricted historical chart disclosure and operational audit/transfer responses.
- Generic diagnostic completion denied; unassigned bedside nurse claim guarded under hospital lock.
- Dashboard requests no longer renew session; explicit activity endpoint and interaction-based client heartbeat.
- Scope-aware frontend changes and test/CI updates. Full SQLite regression 120 passed; focused API smoke passed. First 112/7 run retained; frontend build blocked.
- Model/seed/requirements integrity preserved. Role/requirements audit and future integration design documented; no new clinical personas or live integrations.

# v0.9.5 — focused verification candidate (13 December 2026)
- Shared discharge/transfer cleaning state; generic bed-status bypass denied; bed-board and room UI adjusted.
- Migration 0010: server-side request inactivity, absolute expiry retained, legacy tokens revoked.
- Outpatient list and actions enforce current patient hospital.
- Minimal SQLite API and feasibility smoke executed, full seeded test attempts timed out; frontend npm cache missing.
- Windows PATH fallback and verification script; private CI template for build/SQLite/PostgreSQL (not run).

# v0.9.4 — 12 December 2026

- Physician-only admission; reject automatic-review bypass.
- Network transfer-list data minimization and closed handover restriction.
- Stale forecast suppression when inputs change.
- Reference-prediction regressions for both models; original artifacts preserved.
- Private hosted demo configuration guard, direct identity restriction, UI simulation banner, Compose overlay.
- Recovered original SRS/architecture, traceability, expert evaluation, defect and deployment documentation.
- Full SQLite regression 116 passed; production UI/PG/hosting gates remain.

## v0.9.3 — 12 December 2026 (integration candidate)

- Individual ED encounter state and daily reconciliation, migration 0009; old history preserved.
- Unique employee-account linkage, scope controls, clinical workflow integration, ED controls.
- Rest-safe synthetic seed adjustment; deterministic clinic test.
- See RELEASE_STATUS.md for actual regression and frontend blockers.

# v0.9.2 — ED integration candidate

- Add dedicated ED flow table and migration 0008, deterministic aggregate simulator, startup/daily rollover, scoped ED inference endpoint and ED dashboard source.
- Preserve selected artifacts; add focused ED tests and SQLite migration evidence. Browser build and complete patient-level ED workflow remain outstanding.

> **Integration candidate v0.9.1:** This file preserves the original v0.9.0 documentation. For changed model selection, availability, clinical confirmation, ED scope, diversion, launch and new test results, read [INTEGRATION_README.md](INTEGRATION_README.md).

# Changelog
## v0.9.0 — 2026-12-07 (Phase 2: permissions, personas, departments, design system; based on v0.7.2 + transfer module)
- Central permission registry (`epiload/permissions.py`): 75 permissions, 21 personas (role + staff position). Every
  protected endpoint declares its permission and is checked server-side before the body is read; ~70 role-name and
  nurse-rank checks and the transfer role tuples replaced. Hospital/unit/patient scope unchanged.
- `/api/auth/me` and sign-in return persona + permissions; web pages and navigation are guarded by the same list.
- Personas for receptionist, ED triage nurse, pharmacist, lab/radiology technicians and infection control defined
  (reviewed now, built in later phases).
- Design system: deep navy shell, teal actions, violet AI marker; decorative gradients removed; dark mode keeps contrast.
- Docs: docs/phase2 (generated permission matrix, personas and workspaces, departments, design system).
- Tests: 85 backend tests on SQLite and PostgreSQL (new matrix test: every protected endpoint × 13 demo personas);
  51-step browser E2E, no JavaScript errors.

## v0.8.0 — 2026-12-07 (inter-hospital transfer module)
- Structured eligibility review: initiation reason → nurse reassessment task → independent physician decision (rationale,
  required receiving care, transport level, escort, risks). Triage level is not the eligibility rule.
- Capacity review: warnings list admitted patients for nomination only; nothing moves automatically.
- Receiving side: physician clinical acceptance / information request / decline, then coordinator or bed manager confirms
  the bed (atomic reservation). Both are required.
- Preparation tasks per role; dispatcher assigns ambulance and crew; departure blocked with plain-language blockers.
- In transit: delay/incident/deterioration reports (no GPS), ambulance replacement, diversion, return to sending hospital.
- Arrival: identity + handover confirmation; vacated origin bed goes to cleaning until the bed manager releases it;
  ambulance return tracked separately.
- New roles and demo accounts: bed manager, resource officer, ambulance dispatcher, transport medical team.
- Transfer center with role queues, next permitted actions, event log; bed board; Model 3 ranking explanations.
- Idempotency keys, transfer event log, Model 1 outage returns 503 with nothing recorded. Migration 0007.
- Tests: 69 backend (SQLite and PostgreSQL), 50-step browser E2E. See docs/transfer_module/TRANSFER_MODULE.md.

## v0.7.2 — 2026-12-07 (Phase 1: audit and design)
- `docs/phase1/`: audit and gap analysis, role/permission matrix (25 positions), department hierarchy and sitemap, workflow
  diagrams, database migration plan.
- Security fix S1: model versions and artifact verification (`/api/model-info`) restricted to the system administrator.
- Fix: PostgreSQL seeding could fail on long generated clinic diagnoses (column limit).
- Test updated for physician cross-cover (it failed only during day hours).

## v0.7.1 — 2026-12-02
- Fix: a life-threatening patient (e.g. unresponsive, BP 76/42, SpO2 82 %) showed "AI withheld" and the confirmation form
  pre-selected Level 3. Model 1 stops at its safety pre-check for such patients (by design, before the ML prediction); the
  platform now shows that pre-check as **Level 1** (life-threatening sign) or **Level 2** (other escalation) everywhere
  (patient page, chart header, patient lists, physician worklist sorted first), pre-selects it for the physician, and lists
  the signs found. It is labelled as a rule, not an ML prediction. The confirmation form never defaults to Level 3.

## v0.7.0 — 2026-12-02
- Every seeded inpatient now has a real Model 1 arrival triage (frozen model run once on all 7,470 seed records by
  `scripts/precompute_triage.py`, 0 errors; routine results auto-applied, flagged ones confirmed by the admitting physician).
  Emergency-department patients waiting for triage are the examples to work through.
- Triage: a routine Model 1 result becomes the working level immediately; flagged results wait for a physician; reassessment
  can change the level at any time. Vital signs are range-checked in the browser and the API (never negative or zero).
- Physicians have their own screens: patient list (My patients / General ward / ICU), worklist, rota with night and weekend
  cover; a covering physician sees off-duty colleagues' patients.
- One "All patients" page with tabs and an "Add patient" button; clinic booking (patient, clinic, physician, slot).
- Progress notes in any common format: narrative, SOAP, SOAPI, DAR, PIE (nurses and physicians).
- Charge-nurse assignments grouped by nurse with plain-language care-load explanation; larger, full-width team roster.
- The sending hospital keeps a read-only record of a patient it transferred out; the receiving hospital gets the live chart.
- "How it works" page removed. Migration 0006.

## v0.6.0 — 2026-12-02 (phase 2: roles, flow and models made visible)
- Patient page: large triage panel (Model 1 suggestion → physician-confirmed level, with meaning), a 10-step **patient journey**
  (registration → triage [AI Model 1] → confirmation → admit or clearance → ranking [AI Models 2+3] → request → acceptance →
  recheck/departure → arrival) with "Next: who does what".
- **How it works** page for every role: flow diagram, the three models, a worked example with demo accounts, who does what, NEWS2.
- Transfer ranking shows each destination's Model 2 forecast pressure band and the Model 3 score; the receiving hospital gets a
  **clinical handover summary** (triage, allergies, blood group, pregnancy, vitals, medicines). Regional/admin never see patient data.
- Nursing hierarchy (Staff Nurse, Charge Nurse, Head Nurse, Director of Nursing) with generated identities and demo accounts;
  access follows the position; promotions (head nurse → up to charge nurse on own unit; director → up to head nurse; admin → all;
  hospital manager → physician grades). Nursing staff, rosters, requests and nurse sign-ins moved from the hospital manager to nursing leadership.
- Charge-nurse **shift assignments** with a suggestion that balances acuity, competency, ratio, continuity and bed geography;
  reassignment at each shift change; each shift has a charge nurse.
- Physicians: real identities and linked accounts (ward and ICU), attending physician per inpatient ("My patients"),
  physician worklist (triage to confirm, nursing messages, abnormal results, clinic), **care plans** whose instructions become
  (recurring) nursing tasks.
- **Outpatient clinics**: today's appointments (check-in, vitals, start/complete visit, refer to ED → triage).
- Nursing leadership page: unit staffing status, requests, roster, staff and promotions, sign-in requests, incidents.
- Migration 0005.

## v0.5.0 — 2026-12-02 (phase 1 of the nurse/physician/leadership update)
- Registration: ID type (Saudi National ID starting 1, Iqama starting 2, both with check digit; GCC ID; passport; unidentified
  emergency patient), nationality, mobile, emergency contact, blood group, pregnancy status and weeks, gravida/para/miscarriages, breastfeeding.
- Pregnancy safety: medicines to avoid in pregnancy (statins, warfarin, ACE inhibitors/ARBs, retinoids, valproate, tetracyclines,
  methotrexate, misoprostol, fluoroquinolones, …; NSAIDs from 20 weeks) are blocked unless the physician documents a justification (audited);
  transfer clearance at 20+ weeks requires a documented obstetric review. Pregnant and blood-group badges on the chart.
- Progress notes: nursing DAR (Data/Action/Response) and physician SOAP notes side by side; incident reporting (fall, medication error, …);
  corrections are new notes. Care-team messages: physician ↔ nursing communication about one patient, urgent flag, acknowledgement, replies;
  unacknowledged messages show on the shift board.
- Triage form: vital signs pre-filled from the last charted observations, normal ranges shown, every critical finding must be answered.
- Transfer clearance explains exactly why it is blocked (instead of "Safety gate: …").
- Seeded vital signs settle into normal ranges after arrival for stable patients.
- Roster: 16 twelve-hour shifts per nurse per month, every shift filled to the unit's planned nurses per shift, no day shift after a night,
  at most 3 in a row, planned vacation blocks; staffing summary (planned, safe minimum = patients ÷ ratio, today's day/night cover,
  short-staffed days), per-nurse totals, vacation row, filters. The duty board follows the roster at each shift change (07:00/19:00).
- Profile moved to the left sidebar (own page).
- Migration 0004.

## v0.4.0 — 2026-12-01
- New sign-in screen with the EpiLoad logo; sign in with username, work e-mail or staff ID. Staff account activation
  (staff ID + work e-mail, approved by the hospital manager) and forgot-password requests (manager issues a temporary password).
- Logo in the sidebar, sign-in, password change and browser tab.
- Staff identities stored in the database (name, staff ID, e-mail, phone, nationality, title, SCFHS licence, hire date,
  certifications); linked accounts follow name/e-mail changes. Existing databases are backfilled on start-up.
- Nurse **My schedule**: roster calendar, requests (day off, leave, shift change/swap, on-call swap, monthly preference with deadline),
  on-call rota, education-day booking, team roster, profile.
- Manager **Staff & schedules**: request approvals applied to the roster, editable unit roster (today's change updates staffed
  capacity), staff directory and record editing, sign-in requests. Admin sees sign-in requests too.
- Patient registration no longer asks for a national ID (optional in the API; duplicate check only when one is given).
- Fix: nurses can again switch the whole-unit board to the ICU; "My patients" stays on the nurse's own unit (v0.3.1 over-restricted it).
- Migration 0003; settings `education_slots_per_day`, `roster_request_deadline_day`.

## v0.3.1 — 2026-12-01
- Fix: a nurse's shift board is locked to their rostered unit. Previously, switching to ICU under "Whole unit" and back to
  "My patients" showed the ICU header and occupancy over ward patients. Only clinicians switch between units now. Regression test added.
- SpO₂ tile shows "on O₂" in its label; NEWS2 chart time labels no longer overlap.

## v0.3.0 — 2026-12-01
- Patients seeded from real de-identified NHAMCS 2022 ED visits (held-out test split); identities and later course generated and labelled.
- Nurse shift board: assigned patients, NEWS2, vitals flowsheet and trends, medication administration, orders/tasks, lab acknowledgement, intake/output, alerts feed, ward overview; ICU nurse accounts.
- Registration with full name, national ID (check digit), date of birth, allergies; sequential MRNs.
- Clinician medication and order entry with allergy check; ward board for clinicians.
- Immediate overload alert on admission/discharge/transfer.
- Blue design system with Inter font, light/dark mode.
- Fix: SQLite timezone handling (UTC column type).
## v0.2.1 — 2026-12-01
Hospital data isolation across all endpoints; role-specific home screens and navigation; interface text cleanup; ranking shows destinations without other hospitals' capacity data.
## v0.2.0 — 2026-12-01 · EpiLoad Platform
New application (supersedes the v0.1.x prototype; frozen research v1.3 models unchanged, 51/51 verified).
- PostgreSQL + Alembic (SQLite for local); React + TypeScript frontend.
- Configurable hospitals (admin), rooms/beds, staff roster with shifts, individual ventilators & ambulances, specialties, routes, users, settings.
- Fictional Hospital A retired; added KAUH, KFSH&RC-Jeddah, KAMC-Jeddah (National Guard) with public sources; all capacity simulated.
- Every occupied bed is a patient record (seed census), allocation history, patient queue ordered by confirmed triage.
- Background scheduler: reservation expiry, daily snapshots, cached Model 2 forecasts, deduplicated alerts (actual alerts independent of AI).
- Explained Model 3 ranking stored with each request; forecast-vs-actual comparison.
- Security: PBKDF2 600k, lockout, rate limit, forced password change, CSP/security headers.
## v0.1.1 — 2026-12-01
Verification release of the original prototype (see EpiLoad_System_v0_1_1).

## v0.9.7
See REPORT_EVIDENCE/CHANGELOG_V097.md for actual changes and verification limits.

## v0.9.8 security acceptance increment
See REPORT_EVIDENCE/V098_CHANGELOG.md for the verified scope, new assignment relationship, clinical unit boundaries, evidence and remaining gates.

## 0.9.9
See REPORT_EVIDENCE/V099_CHANGELOG.md. Consolidated academic candidate; release acceptance HOLD.
