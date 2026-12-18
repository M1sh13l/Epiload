> **v0.9.8 security acceptance candidate:** Start with [START_HERE_V098.md](START_HERE_V098.md), [current acceptance gates](REPORT_EVIDENCE/ACCEPTANCE.md) and [increment](REPORT_EVIDENCE/V098_CHANGELOG.md). Older descriptions below remain for traceability; there are two trained AI models and a separate rule-based ranker.

> **Integration candidate v0.9.1:** This file preserves the original v0.9.0 documentation. For changed model selection, availability, clinical confirmation, ED scope, diversion, launch and new test results, read [INTEGRATION_README.md](INTEGRATION_README.md).

# EpiLoad Platform v0.2: architecture and decisions

## Overview
A **modular monolith**: one FastAPI process serves the REST API and the built React app, backed by one relational database. The services are separate modules (inventory, workflow, forecasting, scheduler, security). That's simpler to deploy, test and defend for a senior project than microservices, and they can be split later if load requires it.

```
Browser (React + TS) ──HTTPS──▶ FastAPI ── routes.py (auth + role/scope checks, one transaction per request)
                                   ├── workflow.py      Model 1 calls, confirmation, clearance, admission, discharge,
                                   │                    Model 3 ranking, transfer state machine, reservation expiry
                                   ├── inventory.py     live capacity maths, snapshots, constraint checks (source of truth)
                                   ├── forecasting.py   Model 2 calls, cached forecast runs, alert state machine
                                   ├── scheduler.py     background loop: expiry → daily roll-over → forecast refresh
                                   └── frozen_models.py bridge to frozen/models.py (unchanged research adapters)
                                 PostgreSQL 16 (production) / SQLite (zero-setup local)
```

## Key decisions (and why)
| Decision | Why |
|---|---|
| **PostgreSQL + SQLAlchemy 2 + Alembic** | Real concurrency and row locks; versioned schema migrations. SQLite is kept for one-command local runs, with every transaction started as `BEGIN IMMEDIATE`, so writers are serialized (correct, less concurrent). |
| **Per-hospital row locks** (`SELECT … FOR UPDATE`, sorted ids) plus **partial unique indexes** | Prevents double booking even under simultaneous requests. A patient can't have two occupied/reserved beds, two active transfers or two ventilators. A ventilator can't serve two transfers. Tested with a parallel last-bed race on PostgreSQL. |
| **Individual beds in rooms; isolation as a room property** | Real allocation of a specific bed. Isolation means a free bed in an isolation-capable ICU room. |
| **Staffed beds = min(in-service beds, nurses on shift × beds per nurse)** | Staffing drives operational capacity from an actual roster, instead of a typed-in count. |
| **Every occupied bed is a patient record** | Removes v0.1's anonymous "background census". The seed creates synthetic *seed-census* patients, so any patient can be discharged individually. |
| **Individual ventilators and ambulances with status** | Exact reservation, assignment and release, plus maintenance and out-of-service states. |
| **Cached forecasts** (`forecast_run`) refreshed by the scheduler | Pages are fast and consistent. Forecasts recompute after inventory changes ("dirty"), every 6 h, or on manager request. Each run stores its input hash and model output. |
| **Alerts: one open alert per hospital/department** | Deduplication. Escalation re-notifies, de-escalation doesn't, and normal closes the alert. **Actual** critical/high alerts come from live inventory and never depend on Model 2 (tested with an injected model outage). |
| **Staleness is a first-class state** | Counts not confirmed within `stale_hours` block forecasts, admissions and incoming eligibility rather than assuming capacity. Any inventory transaction or a manager confirmation re-verifies them. |
| **Reservations expire** (`reserved_until`) | Prevents abandoned reservations. The scheduler releases bed, ventilator and ambulance automatically. |
| **Scheduler in-process + PostgreSQL advisory lock** | No extra infrastructure, and only one worker does the work in multi-worker deployments. |
| **Bearer sessions, hashed in the database** (PBKDF2-SHA256, 600k iterations), lockout after 5 failures, per-IP login rate limit, forced password change for created users | Server-side authority for every permission. Sessions end on deactivation or password change. |
| **Security headers** (strict CSP, frame-deny, no-referrer, no-store on API) | Defence in depth for a public demo. |
| **React + TypeScript, no UI framework, SVG charts and map** | Small bundle (about 110 kB gzipped), no map tiles or third-party scripts (compatible with the strict CSP), full control of the design. |

## Data model (21 tables)
`hospital, department, room, bed, staff, ventilator, ambulance, capability, route, account, auth_session, patient, assessment, allocation, transfer, capacity_snapshot, forecast_run, alert, audit, setting, meta`, plus Alembic's version table. The migration is `epiload/migrations/versions/0001_initial_schema.py`.

## How the three models connect
1. **Model 1** (frozen adult triage) runs on nurse intake. The output is stored raw. A clinician confirms or corrects it. A new assessment cancels a *requested* transfer and invalidates clearance. An accepted transfer must be cancelled or held before reassessment.
2. **Clearance** (clinician only) needs a confirmed, stable, non-L1, non-escalated latest assessment, plus requirements (department, specialty, ventilator, isolation, transport).
3. **Model 3 ranking** first applies hard constraints from live inventory (fresh data, staffed bed, isolation bed, specialty, ventilator, compatible origin ambulance). It then orders eligible hospitals by `minutes + max(0, Model 2 weekly peak − threshold)`. A missing forecast is ranked *after* hospitals with forecasts, never treated as low risk. The explanation is stored with the request.
4. Every transaction updates today's **capacity snapshot** and marks the department's forecast dirty. **Model 2** recomputes from the last 14 daily snapshots. New alerts and peaks feed the next Model 3 ranking. That closes the feedback loop.

## Hospitals, data and assumptions
- **JED02–JED05** keep their research E002 synthetic counts exactly (beds, staffed, occupied, nurses, ventilators, isolation, ambulances, specialties, routes).
- **JED06 King Abdulaziz University Hospital, JED07 KFSH&RC-Jeddah, JED08 King Abdulaziz Medical City-Jeddah (National Guard)** were added with public sources (`seed_data/hospitals.json`). Their capacities are simulated: chosen sizes, scaled with the occupancy and equipment *rates* of a research hospital. Research "Hospital A" (fictional) is retired. Its E002 rate trajectory is reused for JED06 so the network keeps one hospital under acute ICU pressure.
- **Travel times:** the research routes follow `4.99 + 2.315 × great-circle km` (fit on the 20 E002 routes, mean error 0.02 min). The same formula estimates every pair involving a new hospital. Original pairs keep their research minutes.
- **History:** the E002 21-day synthetic history is shifted so it ends yesterday (`synthetic_seed`). From then on, daily snapshots are recorded live. If the server is off for days, the gap is filled by carrying values forward (`carried_forward`) and labelled that way.
- **Model 1 identifiers:** the frozen API only accepts `^DEMO-…$` ids. The platform passes a deterministic `DEMO-` alias (frozen code unchanged).

## Clinical charting (v0.3)
New tables (migration `0002_clinical_charting`): `vital_sign`, `med_order`, `med_admin`, `clinical_order`, `lab_result`,
`intake_output`. `patient` gains identity (name, national ID with check digit, date of birth, allergies), admitting problem,
conditions, fall risk, assigned nurse and provenance. `account.staff_id` links a nurse login to the roster.
- **NEWS2** (RCP 2017, SpO₂ scale 1) is computed for every observation and drives the observation frequency, card colour and alerts.
- **MAR:** doses are generated from each order's frequency at standard times (Asia/Riyadh). A dose is *due* within ±60 min,
  *overdue* after that, and recorded as *given* or *held* (with a reason) exactly once.
- **Assignment:** on admission or transfer arrival, the patient goes to the admitting nurse if they work on that unit,
  otherwise to the least-loaded nurse on shift. Discharge or departure stops medications and cancels open orders.
- **Overload:** every admission, discharge or transfer re-evaluates the department's actual-capacity alert in the same transaction.

## Not implemented (honest scope)
Simultaneous MILP batch allocation (benchmarked in research only) · HL7/FHIR integration with real hospital systems · multi-factor authentication / SSO · push or email notifications (alerts are in-app) · pediatric or Arabic triage · per-room staffing · a distributed rate limiter (in-process only).

## Staff and scheduling (v0.4)
- `staff` carries the person's profile; `account.staff_id` links a sign-in to it and `staffing.sync_account` copies the
  name and e-mail to the account on every change, so a name is stored once.
- `shift_assignment` (staff, day → D/N/OFF/AL/EDU) is the published roster for this month and next; `staffing.ensure_roster`
  extends it when a new month starts. `on_call` holds a primary and backup per unit per day, drawn from nurses who are off.
- `schedule_request` (pending → approved/rejected/cancelled). Approval applies the change in the same transaction (codes,
  swaps, on-call reassignment). A change for today also sets `staff.on_shift`, so `inventory.touch` recomputes staffed beds.
- `education_booking` (partial unique per staff/day while booked) stores the code it replaced and restores it on cancel.
- Sign-in identifiers: username, then `account.email`, then `staff.employee_no`. `account.approval_status` gates self-service
  activations; `reset_requested_at` queues forgot-password requests for the hospital manager.
- Routes: `routes_staff.py` (`/auth/activate`, `/auth/forgot`, `/me/profile`, `/staff/{id}/profile`, `/schedule/*`, `/education*`, `/accounts/*`).
