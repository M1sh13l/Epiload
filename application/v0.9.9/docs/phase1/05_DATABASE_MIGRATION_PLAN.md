# EpiLoad — database migration plan

All migrations are additive first (new tables/columns, back-filled from existing rows), then switch reads, and only then
drop or constrain old columns. Each migration is tested upgrade → downgrade → upgrade on PostgreSQL and SQLite, and a
database created by the previous version is upgraded and checked (no record lost). Existing 35 tables stay.

| Migration | Change | Back-fill from existing data | Phase |
|---|---|---|---|
| 0007 permissions | `staff.profession` (from `staff.role`); `position` extended to 25 values; `account.positions` (JSON, for dual posts) | nurse→nurse, physician→physician; existing accounts mapped: nurse→their staff position, clinician→their physician grade, manager→hospital_manager, coordinator→transfer_coordinator, regional→regional_coordinator, admin→system_administrator | 2 |
| 0008 encounters | New `encounter` (id, patient_id, hospital_id, type `outpatient/emergency/inpatient`, status, opened_at/by, closed_at/by, disposition, source_appointment_id); `encounter_id` on assessment, allocation, transfer, vital_sign, med_order, clinical_order, lab_result, progress_note, care_plan, intake_output, appointment; `patient_identity_history` (old→new values, who, when) | One encounter per existing patient row from its status and timestamps; all clinical rows linked to it. Duplicate identities (same ID number) listed for medical-records review, never auto-merged | 2 |
| 0009 departments | `department` generalised: `kind` free list (ed, ward, icu, clinic, lab, radiology, pharmacy, support …), `parent_id`, `specialty`, `enabled`; new `unit` for capacity-bearing areas; `room.unit_id` | Existing `general`→"General medical ward" unit, `icu`→"ICU" unit; forecasting keeps reading the general/ICU aggregates | 3–4 |
| 0010 admissions & beds | `admission_request`, `bed_event` (allocate/move/release/clean/block, who, when), bed status `cleaning`, `blocked` reasons | Existing allocations → `bed_event` history | 3–4 |
| 0011 notifications | `notification` (recipient position/user, kind, entity, action, status new/acknowledged/resolved/escalated, dedup key) | Open alerts and unacknowledged care messages copied as notifications | 5 |
| 0012 service events | `service_event` (type, payload, idempotency key, status, attempts, last_error) for model/coordination communication | none | 5 |
| 0013 lab / imaging | `lab_request`, `specimen`, `lab_result` gains `verified_by/at`, `status`; `imaging_request`, `imaging_report` | Existing lab_result rows marked `verified` with author `seed` | 6 |
| 0014 pharmacy | `medication_item` (formulary/stock), `dispense`, `med_order.verified_by/at` | Existing active orders marked verified by `pre-pharmacy` | 6 |
| 0015 ambulance trips | `ambulance_trip` (transfer_id, ambulance_id, status assigned/en_route/arrived/returned, times) | Existing transfers in transit/arrived → trips | 6 |
| 0016 infection control | `isolation_episode` (patient, organism/reason, precautions, start/end), unit isolation capacity | Patients with `needs_isolation` → open episodes | 6 |

Integrity rules kept or added: one active bed allocation per patient and per bed (partial unique indexes), one active
transfer per patient, non-negative stock, reservation expiry, appointment slot uniqueness per physician, encounter
status transitions validated in the service layer.
