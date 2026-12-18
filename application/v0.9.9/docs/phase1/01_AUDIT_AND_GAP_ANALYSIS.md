# EpiLoad — Phase 1 audit and gap analysis

Audit of `EpiLoad_Platform_v0_7_1` (git `2006679`), carried out on 2026-12-07 by inspecting the source, running the
application, and probing the API with the seeded demo accounts. Every statement below about the current system was
checked against code or a live request; items that were not verified are marked **unverified**.

## 1. What exists today (inventory)

### 1.1 Technology
| Layer | Current implementation |
|---|---|
| Frontend | React 19 + TypeScript + Vite 7, react-router 7; 19 page modules, ~3,500 lines (`frontend/src`) |
| Backend | Python FastAPI modular monolith, ~5,900 lines (`backend/epiload`), served with the built frontend |
| Database | SQLAlchemy 2 + Alembic (6 migrations, 0001–0006); SQLite locally, PostgreSQL 16 tested |
| AI | Frozen research artifacts under `backend/frozen` (51 files, SHA-256 verified at start-up) |
| Background jobs | In-process scheduler every 30 s (reservation expiry, snapshot gaps, forecast refresh, duty-board sync) |
| Tests | 54 backend tests (pass on PostgreSQL and SQLite), 44-step Playwright browser walkthrough |

### 1.2 API — 103 endpoints in 4 modules
| Module | Endpoints | Covers |
|---|---|---|
| `routes.py` | 50 | auth, patients (register, assess, confirm, admit, clear, discharge, transfer), transfers, network, forecasts, alerts, beds/rooms/ventilators/ambulances, staff, admin (users, hospitals, routes, settings, system, verification), audit, model info |
| `routes_clinical.py` | 20 | shift board, chart, vitals, MAR doses, orders, labs acknowledge, intake/output, med orders, care plans, progress notes, care-team messages |
| `routes_staff.py` | 24 | activation, forgot password, profiles, rosters, on-call, schedule requests, education days, account approvals, promotions, physician rota |
| `routes_care.py` | 9 | charge-nurse assignments, nursing overview/incidents, outpatient clinics and booking, physician worklist |

### 1.3 Database — 35 tables
`hospital, department, room, bed, ventilator, ambulance, capability, route, capacity_snapshot, forecast_run, alert,
patient, assessment, allocation, transfer, vital_sign, med_order, med_admin, clinical_order, lab_result, intake_output,
progress_note, care_message, care_plan, appointment, staff, account, auth_session, shift_assignment, on_call,
schedule_request, education_booking, audit, setting, meta`.

### 1.4 Roles and positions
* **Account roles (6):** `nurse, clinician, manager, coordinator, regional, admin`.
* **Positions on the staff record:** nurses `staff_nurse, charge_nurse, head_nurse, director_of_nursing`;
  physicians `resident, specialist, consultant`.
* **Staff professions in the schema:** `nurse, physician, respiratory_therapist, other`.

### 1.5 Hospitals and departments
* 7 hospitals: JED02–JED05 (research scenario E002), JED06 KAUH, JED07 KFSH&RC-J, JED08 KAMC-NG (profiles **scaled**
  from E002 hospitals JED01/JED03/JED05).
* Each hospital has exactly **two units**: `general` (adult general beds) and `icu` (database constraint
  `kind IN ('general','icu')`). There is no emergency department, clinic, laboratory, pharmacy or radiology unit.

### 1.6 Frontend pages (current sitemap)
| Role | Navigation |
|---|---|
| Staff / charge nurse | My shift · All patients · Outpatients · (Unit) assignments · My schedule |
| Head nurse / director of nursing | Nursing · Inpatients · Assignments · All patients |
| Physician (`clinician`) | Worklist · My patients · All patients · Clinic · My rota · Transfers |
| Transfer coordinator | Home · Patients · Transfers |
| Hospital manager | Home · Staff · Capacity forecast · Resources · Alerts · Audit log |
| Regional | Network · Transfers · Forecasts · Alerts · Audit log |
| Admin | Network · Administration · Resources · Forecasts · Alerts · Audit log · Models |

### 1.7 AI integration contracts (verified in code)
| Model | What is frozen | How the platform calls it |
|---|---|---|
| Model 1 triage | `frozen/vendor/triage` (screen + ML hierarchy) via `frozen/models.py: run_triage, review_triage` | `workflow.assess` builds the intake (IDs passed through a `DEMO-` alias the frozen API requires). Routine results are auto-applied; flagged results wait for a physician. Life-threatening findings stop at the safety pre-check (no ML level, by design). |
| Model 2 forecast | NY-trained Ridge (general) / Extra Trees (ICU) daily + Random Forest peak via `frozen/models.py: forecast` | `forecasting.py` feeds the last 14 daily snapshots per unit; results cached in `forecast_run`; warnings raised as alerts. |
| Model 3 coordination | **No trained model.** The research package (`frozen/vendor/coordination`) is a dataset audit + Model 2 bridge + an allocation *pilot* comparing greedy and MILP methods. | `workflow.candidates` re-implements the pilot's forecast-aware cost (`minutes + max(0, peak − 80)`) with hard constraints (bed, ventilator, isolation, specialty, ambulance, clearance). |

## 2. Findings

### 2.1 Security and authorization (probed with live requests)
| # | Finding | Severity | Evidence |
|---|---|---|---|
| S1 | `/api/model-info` (model versions, artifact hashes) was readable by **every** signed-in role. **Fixed in v0.7.2**: administrator only (test added). | Medium | before the fix: 200 for nurse, physician, coordinator, manager, regional |
| S2 | Authorization is **role-string based** (`require(u, "nurse", …)` + position checks) spread over 4 modules. There is no central permission registry, so adding 20+ positions safely needs one. | High (design) | code review |
| S3 | Hospital isolation holds for the probed endpoints (other hospital's staff/layout/forecast → 403; network filtered to own hospital). | OK | probe |
| S4 | Frontend guards (`RequireRole`) exist on 7 routes only; `/transfers`, `/forecasts`, `/alerts`, `/resources`, `/audit`, `/admin` rely on the backend returning 403. Backend does enforce, but direct-URL pages render an error page rather than "not authorised". | Low | `App.tsx` |
| S5 | Session token in `sessionStorage` (mitigated by strict CSP `default-src 'self'`); sessions expire after 8 h; lockout after 5 failures for 15 min; login rate limit 20/min/IP. No idle timeout. | Low | `config.py`, `api.ts` |
| S6 | Demo accounts share one password (`EPILOAD_DEMO_PASSWORD`). Not safe for an open website. | High for deployment | seed |
| S7 | Hospital manager can list all patients of their hospital (`/api/patients` 200). Least privilege would limit this to operational data. | Medium | probe |

### 2.1b Defects found while auditing (fixed in v0.7.2)
| # | Defect | Fix |
|---|---|---|
| B1 | Seeding on **PostgreSQL** could fail (`value too long for character varying(200)`) when a generated clinic patient's diagnosis text exceeded 200 characters; SQLite does not enforce the limit, so it was hidden locally. | Text cut to the column limit; full suite re-run on PostgreSQL. |
| B2 | A test assumed a physician's "My patients" contains only own attending patients; since v0.7 cross-cover it also contains off-duty colleagues' patients (marked "covering"), so the test failed during day hours. | Test updated to the intended behaviour. |

### 2.2 Data model gaps
| # | Finding |
|---|---|
| D1 | **No encounter entity.** `patient` is both the person and the current visit (status `waiting/admitted/in_transit/discharged`). Outpatients reuse status `discharged`. A returning patient gets a new `patient` row → duplicate identities and no encounter history. |
| D2 | Departments are fixed to `general` and `icu`; no ED, clinics, lab, pharmacy, radiology, support departments; units can't be configured per hospital. |
| D3 | Capacity is "physical beds" + "staffed (nurse ratio)" + "occupied" + "reserved". "Unavailable" exists as bed status (`blocked`, `cleaning`) but is not reported as its own capacity category. |
| D4 | Lab results are generated by the seed / order completion; there is no specimen, verification or publication workflow. Imaging orders have no radiology workflow. Medication orders have no pharmacy verification/dispensing. |
| D5 | Ambulances exist as inventory only (no trips, dispatcher, return). |
| D6 | No notification entity: alerts (capacity), care messages and computed "tasks" are separate mechanisms. |
| D7 | Amendment history: progress notes are append-only with `amends_id`; vitals, triage, orders are append-only; **patient demographics are overwritten** without history. |

### 2.3 Workflow gaps (current vs required)
| Required workflow | Current state | Gap |
|---|---|---|
| Reception: registration, booking, reschedule, cancel, check-in, queue | Registration by nurse/physician; booking by physician/nurse; check-in by nurse | No receptionist role; no reschedule/cancel; no waiting queue view; no duplicate-identity check |
| Emergency triage | Triage form + Model 1 + confirmation + reassessment | No triage-nurse worklist separate from ward nurse; ED is not a unit with its own capacity |
| Staff nurse | Shift board, chart, MAR, I/O, notes, care-plan tasks, schedule | Formal handover missing |
| Nursing management | Assignments, rosters, requests, incidents, promotions | Mostly complete |
| Physician | Worklist, attending patients, orders, care plans, notes, clearance, clinic, rota | No diagnosis list (free-text only), no consultation requests, resident/specialist/consultant have identical privileges |
| Lab / pharmacy / radiology | — | Missing |
| Admissions & bed management | Admission is done by nurse/physician in one step | No admission request → bed manager allocation step; no cleaning-status workflow role |
| Resource management | Manager edits beds, ventilators, ambulances | No resource officer role, no maintenance history |
| HR | Head nurse / director / manager edit staff records | No HR role |
| Hospital manager | Overview, forecast, resources, alerts, audit | No departmental performance or reports |
| Transfer coordinator | Ranking, request, accept, depart, arrive, cancel | Ambulance assignment is implicit (auto-picked), no dispatcher |
| Infection control | Isolation requirement on transfer needs | No isolation capacity view, no outbreak monitoring role |
| Regional | Network, transfers, forecasts, alerts | Mostly complete |
| Admin | Users, hospitals, routes, settings, verification, models | Permissions and department configuration missing |
| i18n | English only | Arabic + RTL missing |

### 2.4 Points that need your decision (not assumed)
1. **Five vs seven hospitals.** The brief says "five-hospital network"; the research Model 3 package used **five** (JED01
   fictional "Hospital A" + JED02–JED05). The platform currently runs **seven** (JED01 replaced by a KAUH profile scaled
   from JED01, plus KFSH&RC-J and KAMC-NG scaled from JED03/JED05). Options: keep 7 (documented as scaled), or return to 5.
2. **Model 3 is a ranking rule from a pilot, not a trained model.** The brief asks for staffing, predicted occupancy,
   travel, ambulance and acceptance factors — these are already hard constraints or cost terms. Expected length of stay
   and historical acceptance rates are **not available** and will be listed as limitations, not invented.
3. **Model 2 supports only adult general beds and ICU.** No department-specific forecasts (ED, paediatrics, etc.) will
   be produced; other departments show observed occupancy only.
4. **Automatic application of routine Model 1 levels** (added in v0.7 at your request) vs the brief's "clinician
   confirmation". Proposed: keep it, labelled "applied automatically — physician may override", and require physician
   confirmation for anything flagged (already the case). Confirm you are happy with this.
5. **Hosting for the website** (Render, Railway, own server or a temporary link) — needed for Phase 7.

## 3. Preserve / improve / extend
| Keep as is | Improve | Extend (new) |
|---|---|---|
| Transactional inventory with row locks, reservations with expiry, overload alerts from actual occupancy | Authorization → central permission registry; demographics history; capacity categories; frontend route guards | Encounters; configurable departments/units; receptionist, admission/bed manager, lab, pharmacy, radiology, HR, resource officer, dispatcher, infection control workspaces |
| Frozen model adapters and artifact verification | Model info moved to a restricted technical workspace | Notifications/task inbox; ambulance trips; Arabic/RTL |
| Clinical charting (vitals/NEWS2, MAR, orders, notes, care plans, messages) | Physician privilege tiers; diagnosis list | Lab/radiology/pharmacy order lifecycles |
| Staff identities, rosters, requests, assignments, promotions | — | HR records |
| Transfer state machine and handover | Explicit ambulance assignment | Dispatcher workflow |

## 4. Phased plan (from the brief, adjusted to the findings)
| Phase | Scope | Main deliverables |
|---|---|---|
| 1 (this document set) | Audit, roles & permissions, departments, sitemap, workflows, migration plan | `docs/phase1/*` |
| 2 | Permission registry; encounter model + migration; receptionist workspace (registration with duplicate check, booking, reschedule/cancel, check-in, waiting queue) | migration 0007–0008, new tests |
| 3 | ED unit + triage-nurse worklist; admission request → bed allocation; physician tiers; handover; discharge records | |
| 4 | Configurable departments/units; capacity categories; bed manager & resource officer; HR | |
| 5 | Notifications/task inbox; event contracts between triage, forecast and coordination services; regional command centre polish | |
| 6 | Laboratory, pharmacy, radiology, ambulance dispatch, infection control | |
| 7 | Arabic/RTL, accessibility pass, security hardening for public demo, deployment, full verification report | |
