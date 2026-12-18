> **v0.9.8 security acceptance candidate:** Start with [START_HERE_V098.md](START_HERE_V098.md), [current acceptance gates](REPORT_EVIDENCE/ACCEPTANCE.md) and [increment](REPORT_EVIDENCE/V098_CHANGELOG.md). Older descriptions below remain for traceability; there are two trained AI models and a separate rule-based ranker.

# Current candidate: v0.9.6 — security increment

Read [START_HERE_V096.md](START_HERE_V096.md), [RELEASE_STATUS.md](RELEASE_STATUS.md), and [MASTER_PROJECT_TRACKER.md](MASTER_PROJECT_TRACKER.md). Everything below is historical context, not current release evidence.

# Current candidate: v0.9.5 — focused verification candidate

Read [START_HERE_V095.md](START_HERE_V094.md), [RELEASE_STATUS.md](RELEASE_STATUS.md) and [MASTER_PROJECT_TRACKER.md](MASTER_PROJECT_TRACKER.md) first. The following historical README is retained for context and does not certify current functionality.

> **Current v0.9.3 candidate:** read [START_HERE_V093.md](START_HERE_V093.md), [MASTER_PROJECT_TRACKER.md](MASTER_PROJECT_TRACKER.md), and `RELEASE_STATUS.md` first. The rest of this file is historical documentation; do not use its old build or clinical claims as current evidence.

> **v0.9.2 ED integration candidate:** Start with [ED_INTEGRATION_README.md](ED_INTEGRATION_README.md). Older integration documentation is retained for history.

> **Integration candidate v0.9.1:** This file preserves the original v0.9.0 documentation. For changed model selection, availability, clinical confirmation, ED scope, diversion, launch and new test results, read [INTEGRATION_README.md](INTEGRATION_README.md).

# EpiLoad Platform v0.7

Regional hospital coordination for the Jeddah network: patient triage assistance (Model 1), occupancy forecasting and alerts (Model 2), and forecast-aware inter-hospital transfer coordination (Model 3), on a real transactional inventory.

**What is real:** the software. That means the database, accounts, roles, beds, staff rosters, equipment, transfers, reservations, the scheduler, forecasts, alerts and audit trail. Hospital **names** are real public Jeddah facilities.
**What is simulated:** every operational number and every patient. That covers capacity, staffing, equipment, specialties, occupancy and history (research scenario E002). It is **not for clinical use**. The frozen Model 1 itself only accepts synthetic `DEMO-` identifiers.

The frozen research v1.3 models are used unchanged. All 51 model and data files are SHA-256 verified at every start-up, and the app refuses to start if any changed.

---

## 1. Run it on your Mac (no database setup)

Requirements: **Python 3.13** (from python.org) and **libomp** (`brew install libomp`, needed by LightGBM). Node.js is *not* needed, because the built frontend is included.

```
cd EpiLoad_Platform_v0_7
./run_mac.sh
```

Open **http://127.0.0.1:8000**. The first run creates `backend/runtime/epiload.sqlite3` and writes the generated passwords to `backend/runtime/initial_credentials.txt`. Stop with Ctrl+C. Run `./run_mac.sh` again to restart; your data is kept.

To choose the passwords yourself, start it the first time like this (one line):
```
EPILOAD_ADMIN_PASSWORD='Your-Admin-Pass1' EPILOAD_DEMO_PASSWORD='Your-Demo-Pass1' ./run_mac.sh
```
To start over from a clean network: stop the server, delete `backend/runtime/`, and run again.

### Accounts
| Account | Role |
|---|---|
| `admin` | System administrator: hospitals, users, settings, system health |
| `regional` | Regional coordinator: network view, all transfers, alerts (no patient records) |

Each hospital's staff see **only their own hospital**. When ranking transfer destinations, other hospitals appear only as name, travel time and whether they can accept.
| `jed06-nurse` (staff nurse, ward), `jed06-icu-nurse` (staff nurse, ICU) | Bedside nurses of King Abdulaziz University Hospital (JED06) |
| `jed06-charge-nurse` | Charge nurse on the current ward shift: patient assignments |
| `jed06-head-nurse`, `jed06-icu-head-nurse` | Head nurses: unit roster, requests, staff, promotions to charge nurse |
| `jed06-cno` | Director of nursing: all nursing units, promotions up to head nurse |
| `jed06-clinician` (ward consultant), `jed06-icu-clinician` (ICU consultant) | Physicians with their own attending patients and clinics |
| `jed06-coordinator` | Transfer / patient-flow coordinator |
| `jed06-manager` | Hospital manager: beds, equipment, forecast, alerts, capacity review, physicians' records |
| `jed06-bed-manager` | Bed board: confirms incoming beds, prepares and releases cleaned beds |
| `jed06-resource-officer` | Transport equipment checks for transfers |
| `jed06-dispatcher` | Ambulance dispatch: assigns ambulance and crew, fleet status, ambulance return |
| `jed06-transport` | Ambulance crew / transport medical team: departure and en-route reports |
| same pattern for `jed02` … `jed08` | Staff of the other hospitals |

Demo accounts don't have to change their password. Accounts that the admin creates must change their password at first sign-in.

### Signing in (v0.4)
Staff sign in with their **username, work e-mail or staff ID** (for example the `jed06-nurse` account's nurse also signs in
with her staff ID or e-mail shown under *My schedule → My profile*).
- **Create / activate staff account:** any rostered nurse or physician without an account enters their staff ID and work
  e-mail exactly as on their staff record and chooses a password. The account stays *pending* until that hospital's manager
  approves it under **Staff & schedules → Sign-in requests** (the administrator sees all hospitals' requests under Administration → Users).
- **Forgot password:** sends a request to the hospital manager, who sets a temporary password that must be changed at sign-in.
  The answer is the same whether or not the account exists.

### Starting fresh after an update
If you ran an earlier version, delete `backend/runtime/` before starting v0.7 (needed for the new roster, blood groups and pregnancy data). Old databases
upgrade automatically: placeholder staff names are replaced with generated identities and a roster is published, but
patients created before v0.3 have no clinical records (vitals, medications, labs).

## Patient data
Every seeded patient comes from a **real, de-identified emergency visit** in the CDC's NHAMCS 2022 survey. That's the held-out
test split from your Model 1 archive: 7,470 cleaned adult visits, and no record is used twice. These fields come directly
from the record: age, sex, arrival vital signs, pain, chief complaint (shown as the admitting problem), chronic conditions,
arrival by ambulance and triage level.

De-identified data has no names, IDs, allergies or follow-up, so these are **generated** and labelled in the database
(`source` columns): names and Saudi-format national IDs for seeded patients, allergies, the vital signs after arrival, medication orders
derived from each patient's conditions, lab results, and intake/output. New patients registered in the app are entered
by staff in the normal way: full name, date of birth, sex and allergies (no national ID is required since v0.4).

## Staff, rosters and schedules (v0.4)
Every nurse and physician is a **staff record in the database** with a generated identity: full name (Saudi, Filipino,
Indian, Malaysian, Jordanian, Egyptian, Pakistani and Sudanese names, reflecting a typical Saudi hospital workforce), staff ID,
work e-mail (`@<hospital>.epiload.local`), mobile, gender, nationality, job title, SCFHS licence number and expiry, hire
date and certifications. These people and contact details are **fictional**. Names appear everywhere from this one
record, so when the manager edits a name, the patient boards, rosters and the person's sign-in account show the new name immediately.

**Nurses → My schedule**
- **My roster:** month calendar of Day (07–19) / Night (19–07) / Off / Leave / Education days, on-call days, totals and upcoming shifts.
  The roster is published for this month and next: up to 16 twelve-hour shifts per nurse per month, every shift filled to the
  unit's planned number of nurses, no day shift straight after a night, at most 3 shifts in a row, and planned vacation blocks.
  The team roster shows each day's day/night cover against the plan and the safe minimum (patients ÷ nurse ratio).
- **Requests:** day off, annual leave, shift change, shift swap with a colleague, on-call swap, and **monthly preference**
  for next month (due by the deadline day, default the 20th). Pending requests can be withdrawn.
- **On-call:** the unit's primary and backup on-call nurse for each day (drawn from nurses who are off that day).
- **Education day:** reserve a future date for a course (default 2 places per unit per day); the roster shows EDU and
  cancelling restores the original shift.
- **Team roster** and **My profile** (contact details are editable by the nurse; everything else by the manager).

**Managers → Staff & schedules:** approve or decline requests (approved changes are applied to the roster and on-call rota),
edit any roster cell from today onward, edit staff records, and handle sign-in requests. A roster change for **today**
updates the live duty board, so staffed beds and overload alerts follow it.

## Nurse shift board
Nurses sign in to a live shift board with:
- **My patients / whole unit** (the whole-unit view can switch between the ward and the ICU): room and bed, name, MRN, admitting problem, triage level, allergy / fall-risk / isolation /
  ventilator flags, and the NEWS2 early-warning score with its trend. Cards are colour-coded by the most urgent issue.
- **Patient chart:**
  - current vitals with NEWS2 threshold colours and trends, and a "Record vitals" form
  - a 48-hour flowsheet
  - the medication schedule (MAR) with Give / Hold and PRN doses
  - orders and tasks (acknowledge, mark done)
  - lab results (acknowledge)
  - intake/output with the 24-hour balance
- **Top strip:** meds due and overdue, NEWS2 ≥ 5, observations overdue, new orders, results to review.
- **Alerts feed and ward overview:** occupancy, admissions and discharges today, nurses on shift, patients per nurse,
  patients waiting in emergency.
- **Light and dark mode** (moon icon, top right).

Clinicians see the same chart from **Ward board** and can place medication and other orders. Allergy conflicts are blocked.

## 2. Run it with PostgreSQL (production-like)

**Docker:** `EPILOAD_ADMIN_PASSWORD=... EPILOAD_DEMO_PASSWORD=... docker compose up --build`, then open http://localhost:8000.
**Without Docker:** install PostgreSQL 16, create a database, then set `DATABASE_URL=postgresql://user:pass@localhost/epiload` before running `./run_mac.sh`.

Migrations (Alembic) run automatically at start-up.

## 3. Presentation walkthrough (about 10 minutes)

1. **`regional`** → Overview: network map. KAUH shows ICU 40/40 as **Critical (actual)**; this comes from live inventory, not AI. Then open Alerts.
2. **`jed06-manager`** → Forecasts → ICU: 14 days of history plus the 7-day Model 2 forecast and the weekly peak. Resources → rooms and beds, staff shifts.
3. **`jed06-nurse`** → Patients → Create encounter → *Fill synthetic stable example* → **Run Model 1**. This is actual inference.
4. **`jed06-clinician`** → open the patient → confirm or correct the level → **Start transfer review** (reason, e.g. current overload).
5. **`jed06-nurse`** → the patient → *Transfer review · nurse reassessment* → describe condition and care needs → **Send to physician**.
6. **`jed06-clinician`** → *Physician decision* → **Suitable**, receiving care, transport level, rationale → **Authorise as suitable**.
7. **`jed06-coordinator`** → the patient → **Rank receiving hospitals** (each row explains why) → **Request transfer**.
8. **Receiving hospital** (e.g. `jed03-clinician` → **Clinically accept**; `jed03-bed-manager` → **Confirm bed and reserve**).
   Preparation: `jed06-dispatcher` assigns the ambulance; `jed06-nurse`, `jed06-resource-officer`, `jed03-bed-manager` tick their
   tasks; `jed06-clinician` does the **Predeparture recheck**. `jed06-transport` → **Confirm departure** (blocked until all is done),
   optionally reports a delay. `jed03-coordinator` → **Confirm arrival and handover**. `jed06-dispatcher` → **Ambulance back at base**.
9. **Destination clinician** → open the patient → allocation history → **Record discharge** → Overview shows the updated occupancy. Forecasts refresh automatically within about a minute.
10. **`admin`** → Administration → add a hospital (rooms, beds, roster, ventilators and routes are generated), create a user, and view System (scheduler, artifact check).

If capacity shows **"Needs verification"** (counts not confirmed in 24 h), the manager presses *Confirm current capacity*, or `admin` presses *Re-verify all synthetic capacity* on the Overview.

## 4. Tests

```
cd backend && source .venv/bin/activate && pip install -r requirements-dev.txt
python -m pytest tests -q                                   # SQLite
EPILOAD_ALLOW_TEST_SCHEMA_RESET=YES EPILOAD_TEST_DATABASE_URL=postgresql://user:pass@localhost/epiload_test python -m pytest tests -q   # PostgreSQL (database is wiped)
```
For the browser end-to-end test, see `tests/e2e_browser.py` (needs Playwright and a fresh server). Results are in `VERIFICATION.md`.

## 5. Project layout
```
backend/epiload/     FastAPI app: routes, workflow (clinical + transfer state machine), inventory, forecasting + alerts,
                     scheduler, security, seed, Alembic migrations
backend/frozen/      Frozen research models + data (unchanged) and artifact_manifest.json
backend/seed_data/   hospitals.json: hospital registry with public sources and the travel-time formula
frontend/            React + TypeScript (Vite); frontend/dist is the built app served by the backend
tests/e2e_browser.py Real-browser workflow test
screenshots/         Screens captured by that test on the live server
```
See **ARCHITECTURE.md** for design decisions and **VERIFICATION.md** for evidence and open limitations.

## v0.9.7 stabilization candidate
See START_HERE_V097.md and REPORT_EVIDENCE/ACCEPTANCE.md. This candidate is not an accepted final release. Original v0.9.6 backup remains recoverable.
