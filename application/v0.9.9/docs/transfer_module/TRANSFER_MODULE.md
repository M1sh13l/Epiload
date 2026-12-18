# Inter-hospital transfer module (v0.8)

Research prototype on synthetic data. It has not been clinically validated. The AI gives decision support only: every
step that authorises or executes a transfer is a recorded human action.

## 1. Process

| # | Stage | Who | Server rule |
|---|-------|-----|-------------|
| 0 | Initiation | Manager, coordinator or physician | The reason is one of `predicted_overload`, `current_overload`, `medical_necessity` or `outbreak`. A capacity warning only opens the *Capacity review* list. Nothing moves automatically. |
| 1 | Eligibility review started | Same | One open review per patient. A nursing task ("Transfer review: reassess…") goes to the nursing worklist. |
| 2 | Nurse reassessment | Nurse | Needs observations newer than `review_obs_valid_minutes` (60) or recorded after the review started. Otherwise the nurse records a new assessment and Model 1 runs again. The nurse writes a summary of condition and care needs. |
| 3 | Physician decision | Physician | The clinical gates run first: latest level confirmed, stable, not L1, no unresolved Model 1 escalation, obstetric review at ≥ 20 weeks. The physician records suitable or not suitable with rationale. If suitable, they also record receiving care, transport level (BLS/ALS/critical care), escort and risks. The triage level is never the eligibility rule. |
| 4 | Ranking | Coordinator | Model 3 (pilot rule) ranks hospitals using live inventory and Model 2 forecasts. Mandatory constraints exclude a hospital: staffed bed, specialty, isolation, ventilator, compatible ambulance at origin, route, fresh capacity data. Ranking = minutes + max(0, peak − 80). A missing forecast ranks after hospitals that have one. Each row shows a plain-language explanation; other hospitals' occupancy is shown only as a pressure band. |
| 5 | Request | Coordinator | Needs a current suitable review. The request reserves nothing. |
| 6 | Receiving clinical review | Receiving physician | Clinically accept, request more information (answered by the sending physician or coordinator), or decline. |
| 7 | Operational confirmation | Receiving coordinator or bed manager | Allowed only after clinical acceptance. Atomically reserves the bed (plus isolation room and ventilator if needed) and creates the preparation tasks. The reservation expires after `reservation_ttl_minutes`. |
| 8 | Preparation | Nurse (patient), resource officer (equipment), receiving bed manager (bed), dispatcher (ambulance and crew), sending physician (recheck) | Departure is blocked while any requirement is unmet. The blockers are listed in plain language. |
| 9 | Departure | Transport team, dispatcher or coordinator | Releases the origin bed into **cleaning** (unavailable until the bed manager marks it ready). The reservation is protected during transport. |
| 10 | In transit | Transport team, dispatcher | Updates are reported (delay, incident, deterioration, note); there is no GPS. Contingencies: replace the ambulance, divert to another hospital (atomic release and re-reservation), or return to the sending hospital. |
| 11 | Arrival | Receiving coordinator, bed manager or physician | Identity confirmed with two identifiers and the handover recorded. The reservation becomes the allocation. Patient identity stays the same; a new admission starts at the receiving hospital. |
| 12 | Ambulance return | Dispatcher or coordinator | Tracked separately from transfer completion. |

## 2. States

`transfer.state`: `requested → accepted → in_transit → arrived`, or ends as `declined`, `cancelled` or `expired`.

While `requested`, `review_status` is one of `pending_review`, `info_requested` or `clinically_accepted`.

`outcome` is one of `completed`, `diverted_from:<id>` or `returned_to_origin`.

The trip status is one of `assigned`, `en_route`, `arrived`, `returned` or `aborted`.

The review status is one of `awaiting_nurse`, `awaiting_physician`, `suitable`, `not_suitable` or `cancelled`.

Bed status is one of available, occupied, reserved or out of service. Out-of-service beds carry a reason: `cleaning` or `maintenance`.

## 3. Backend guarantees

- **Permissions:** a permission table (`transfers.PERMS`) maps each action to the side that owns it (sending or receiving hospital), the roles allowed and the states allowed. The server checks it on every call. `GET /api/transfer-center` returns only the actions this user may take now.
- **Concurrency:** every action takes per-hospital locks (origin, destination and any diversion target), re-reads the transfer, then applies the change in one transaction. Partial unique indexes prevent duplicate active transfers and double bed use.
- **Idempotency:** a client sends `idempotency_key` (or an `Idempotency-Key` header). A replay returns the current state without applying the action again. A repeated action without a key is rejected by the state machine (409).
- **Expiry:** the scheduler releases expired reservations and closes the related tasks and ambulance trip.
- **Events and audit:** each action writes a `transfer_event` row and an audit row.
- **Inventory:** after each change, `touch()` recomputes capacity and alerts. Model 2 forecasts are marked for refresh. Model 3 always reads live inventory.
- **Model limits:** forecasts never change actual occupancy. If Model 1 fails, the API returns 503 and records or changes nothing.

New tables (migration 0007): `transfer_review`, `transfer_task`, `transfer_event`, `ambulance_trip`. There are also new columns on `transfer` and `bed`.

Existing transfers are migrated:
- Waiting requests become `pending_review`.
- Transfers that already hold an ambulance get a trip row.

## 4. Roles and demo accounts

- New hospital roles: `bed_manager`, `resource_officer`, `dispatcher`, `transport`.
- Demo accounts per hospital: `jedNN-bed-manager`, `jedNN-resource-officer`, `jedNN-dispatcher`, `jedNN-transport`. They are created at startup on existing databases too, with the same demo password as the coordinator.
- Operational roles cannot open patient charts. The transport team receives the clinical handover packet; the dispatcher receives the transport details only. The regional coordinator sees the network without patient identifiers.

| Role | Main page | Can do |
|------|-----------|--------|
| Physician (sending) | Patient page, Transfers | Start review, decide suitability, answer information requests, recheck, clinical hold, divert or return in transit |
| Physician (receiving) | Transfers | Clinically accept, request information, decline, confirm arrival |
| Nurse | Patient page, Transfer tasks | Reassessment step, patient preparation task |
| Coordinator (sending) | Transfer center | Rank, request, cancel, assign ambulance, depart, divert or return |
| Coordinator (receiving) | Transfer center | Confirm the bed (reservation), decline, confirm arrival |
| Bed manager | Bed board | Confirm the bed, prepare the bed (task), mark cleaned beds ready, confirm arrival |
| Resource officer | Transfer tasks | Transport equipment check |
| Dispatcher | Dispatch | Assign ambulance and crew, replace ambulance, depart, transit updates, ambulance return, fleet availability |
| Transport team | My transports | Depart, transit updates (delay, incident, deterioration) |
| Manager | Transfers, Capacity review | Start reviews from capacity warnings |
| Regional coordinator | Network transfers | Read-only, no patient identity |

## 5. Verification (actual results, 2026-12-07)

| Check | Result |
|-------|--------|
| Backend tests, SQLite | 69 passed (15 new in `tests/test_v08_transfers.py`) |
| Backend tests, PostgreSQL 16 | 69 passed |
| Browser end-to-end (Chromium) | 50 steps passed, 0 JavaScript errors. The full transfer is carried out by 9 different accounts across both hospitals. |

The new tests cover:
- Successful transfer with every role and inventory conservation.
- Physician refusal (and level ≠ eligibility).
- Stale observations.
- Information request and receiving refusal.
- Bed confirmation before clinical acceptance.
- Expired clearance or recheck.
- Expired reservation (bed, ventilator, ambulance, tasks and trip released).
- Ambulance unavailability.
- Duplicate actions (idempotent replay and 409).
- Concurrent ambulance assignment (exactly one succeeds).
- Unauthorised access (third hospital, wrong side, regional, operational roles).
- Model 1 and Model 2 outages.
- In-transit deterioration with diversion.
- Return to origin with ambulance replacement.

These are software test results. They are not model accuracy.

## 6. Limitations

- Transport updates are entered by people. There is no vehicle tracking, and times are planned route estimates.
- An emergency diversion reserves a bed at the new hospital without its prior acceptance. That hospital is notified through its queue and confirms on arrival.
- Notifications are delivered through role queues (polled every 15 s), not by push, SMS or e-mail.
- Encounter modelling: arrival creates a new admission (allocation and care assignment) at the receiving hospital under the same patient identity. A separate encounter table is planned (Phase 2, migration plan 0008).
- Model 3 is a pilot ranking rule, not a trained model. Length of stay, acceptance history and specialist rota are not factors.
- Model 2 covers adult general and ICU beds only.
- Accepted transfers created before v0.8 have no preparation tasks.
