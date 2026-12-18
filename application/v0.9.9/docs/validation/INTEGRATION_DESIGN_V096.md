# Future hospital-integrated mode — design only
EpiLoad complements the hospital's HIS/EHR, LIS, imaging and medication systems. Current local synthetic mode remains standalone. No real endpoints, real patient data or network credentials are included. The future exchange needs institution-approved contracts, a consent/legal-basis assessment, privacy and security governance, clinical safety assessment, and interoperability conformance testing. A local mock adapter is not yet implemented.

| Data | Authoritative source in a future integration | Proposed exchange (FHIR-inspired mapping, not implemented FHIR) |
|---|---|---|
| Patient identifiers | EHR/master patient index | Patient with scoped identifier system and value, not employee or national ID as database key |
| Encounter/ADT | EHR/ADT | Encounter state and timestamp; source facility and encounter identity |
| Clinical measurements | EHR/device gateway | Observation with unit, effective time, author and provenance; validate allowed model inputs separately |
| Diagnostics | LIS/RIS | ServiceRequest linked to specimen and Observation / DiagnosticReport; status and amendments immutable in history |
| Medication | EHR/pharmacy | MedicationRequest and MedicationAdministration/Dispense where authorized; no independent prescribing authority implied |
| Capacity | hospital bed-management service | validated staffed, occupied, reserved, cleaning and isolation records per unit, with timestamps and definition version |
| Transfer | hospital/referral system | referral identifier, explicit clinical acceptance and operational reservation, task state, controlled handover and outcome |

Use stable `(source_system, external_id)` keys, version and event IDs to deduplicate; reject unknown hospital/department mapping. Stage validated events, then apply within transactions, retain source timestamp and provenance, and audit outcomes. Out-of-order/conflicting events enter a reconciliation queue; retries are idempotent and quarantined failures do not overwrite authoritative state. An integration identity gets narrowly scoped credentials and no interactive clinical privileges. Separate operational snapshots from clinical identifiers; exchange minimum necessary data under authorization. Do not train models on imported operational data or add new input features silently. Before any FHIR claim: choose the institution's supported FHIR release/profile, implement required resources and capability statement, validate against published profiles and execute conformance/security tests.
