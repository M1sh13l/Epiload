# EpiLoad — proposed roles, positions and permission matrix

## 1. Identity model (separating the concepts the brief lists)
| Concept | Meaning | Stored on | Example |
|---|---|---|---|
| Hospital | Organisation the person works for | `account.hospital_id`, `staff.hospital_id` | JED06 KAUH |
| Profession | What they are trained as | `staff.profession` (extends today's `staff.role`) | nurse, physician, pharmacist, lab_scientist, radiographer, administrative |
| Position | Job/grade | `staff.position` (exists) | staff_nurse, charge_nurse, consultant |
| Department | Organisational department | `staff.department_id` → `department` | Internal Medicine, Laboratory |
| Assigned unit | Where they work this shift | roster / `unit_id` | Ward 3B, ICU, ED |
| Workspace | The screens they get | derived from position | Nursing, Physician, Reception … |
| Clinical privileges | Clinical acts allowed | derived from position + profession | confirm triage, prescribe, verify lab result |
| Permissions | Atomic actions checked by the API | central registry `permissions.py` | `patient.register`, `lab.verify` |

The API will check **permissions** (never role names directly). Positions map to permission sets in one file, so adding a
position is a configuration change, tested by an automatic matrix test that calls every endpoint as every position.

## 2. Positions (25) and their workspaces
| Group | Position | Workspace | Scope |
|---|---|---|---|
| Administrative | Receptionist | Reception | own hospital, outpatient + registration |
| | Admission officer | Admissions & beds | own hospital |
| | Medical records officer | Medical records | own hospital, read records, demographic corrections |
| | Hospital manager | Hospital management | own hospital, operational data only |
| | Department manager | Hospital management (department filter) | own department |
| | Human resources officer | HR | own hospital staff records |
| | System administrator | Administration + technical | all, no clinical acts |
| Clinical — nursing | Triage nurse | Emergency (triage) | ED |
| | Staff nurse | Nursing (shift) | assigned patients, own unit |
| | Charge nurse | Nursing (shift) + assignments | own unit, current shift |
| | Head nurse | Nursing management | own unit |
| | Director of nursing | Nursing management | all units of hospital |
| Clinical — medical | Resident physician | Physician | assigned/covered patients |
| | Specialist physician | Physician | department patients |
| | Consultant physician | Physician | department patients + approvals |
| Clinical — support | Pharmacist | Pharmacy | own hospital |
| | Laboratory technician | Laboratory | own hospital |
| | Radiology technician | Radiology | own hospital |
| | Radiologist | Radiology (+ report sign-off) | own hospital |
| Operational | Bed manager | Admissions & beds | own hospital |
| | Resource officer | Resources | own hospital |
| | Transfer coordinator | Transfers | own hospital + incoming requests |
| | Ambulance dispatcher | Ambulance | own hospital fleet |
| | Infection control officer | Infection control | own hospital |
| | Regional coordinator | Regional command | all hospitals, operational + authorised transfer details only |

Shared workspaces: lab technician/radiology technician share an "order queue" component; bed manager/admission officer
share "Admissions & beds"; hospital/department manager share "Hospital management".

## 3. Permission matrix
Legend: **F** full, **R** read, **O** own/assigned only, **A** approve/verify/sign-off, — none.
Columns: Rec = receptionist, AdmO = admission officer, MRO = medical records, HM = hospital manager, DM = department
manager, HR, SA = system admin, TN = triage nurse, SN = staff nurse, CN = charge nurse, HN = head nurse, DON = director
of nursing, Res/Spec/Cons = physicians, Ph = pharmacist, LT = lab tech, RT = radiology tech, Rad = radiologist,
BM = bed manager, RO = resource officer, TC = transfer coordinator, AD = ambulance dispatcher, IC = infection control,
RC = regional coordinator.

| Capability | Rec | AdmO | MRO | HM | DM | HR | SA | TN | SN | CN | HN | DON | Res | Spec | Cons | Ph | LT | RT | Rad | BM | RO | TC | AD | IC | RC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Register patient / edit demographics | F | F | F | — | — | — | — | F | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Search patient (identity only) | F | F | F | — | — | — | — | F | F | F | F | F | F | F | F | F | F | F | F | F | — | F | — | F | — |
| Book / reschedule / cancel appointment | F | — | — | — | — | — | — | — | — | — | — | — | O | O | O | — | — | — | — | — | — | — | — | — | — |
| Check-in / waiting queue | F | — | — | — | — | — | — | F | R | — | — | — | R | R | R | — | — | — | — | — | — | — | — | — | — |
| Clinical chart (read) | — | — | R | — | — | — | — | F | O | F | F | R | O | F | F | R¹ | R¹ | R¹ | R¹ | — | — | R² | — | R³ | — |
| Vitals / MAR / nursing notes / I-O | — | — | — | — | — | — | — | F | O | F | F | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Run triage (Model 1) / reassess | — | — | — | — | — | — | — | F | O | F | F | — | F | F | F | — | — | — | — | — | — | — | — | — | — |
| Confirm / override triage level | — | — | — | — | — | — | — | — | — | — | — | — | F | F | F | — | — | — | — | — | — | — | — | — | — |
| Diagnoses, physician notes, care plans | — | — | — | — | — | — | — | — | — | — | — | — | F | F | F | — | — | — | — | — | — | — | — | — | — |
| Order meds / labs / imaging | — | — | — | — | — | — | — | — | — | — | — | — | F⁴ | F | F | — | — | — | — | — | — | — | — | — | — |
| Admission decision | — | — | — | — | — | — | — | — | — | — | — | — | F⁵ | F | F | — | — | — | — | — | — | — | — | — | — |
| Allocate bed / move patient | — | F | — | — | — | — | — | — | — | R | R | — | — | — | — | — | — | — | — | F | — | — | — | — | — |
| Discharge decision / processing | — | F (process) | — | — | — | — | — | — | — | — | — | — | F⁵ | F | F | — | — | — | — | F (process) | — | — | — | — | — |
| Transfer clearance | — | — | — | — | — | — | — | — | — | — | — | — | — | F | F | — | — | — | — | — | — | — | — | — | — |
| Rank hospitals (Model 3) / request / accept | — | — | — | R | — | — | — | — | — | — | — | — | — | R | R | — | — | — | — | R | — | F | — | — | R |
| Ambulance trips | — | — | — | R | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | R | R | F | — | R |
| Verify / dispense medicines | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | F | — | — | — | — | — | — | — | — | — |
| Specimen → result → verify | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | F | — | — | — | — | — | — | — | — |
| Imaging exam / report sign-off | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | F | A | — | — | — | — | — | — |
| Patient assignments (nurses) | — | — | — | — | — | — | — | — | — | F | F | F | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Rosters / schedule approvals | — | — | — | — | R | R | — | — | O | O | A | A | O | O | A⁶ | O | O | O | O | — | — | — | — | — | — |
| Staff records / promotions | — | — | — | R | R | F | — | — | O | O | A (unit) | A (hospital) | O | O | O | O | O | O | O | — | — | — | — | — | — |
| Beds / equipment inventory & maintenance | — | R | — | R | R | — | — | — | — | — | R | R | — | — | — | — | — | — | — | F | F | R | R | R | — |
| Isolation capacity / outbreak monitor | — | — | — | R | — | — | — | — | — | — | R | R | — | — | R | — | — | — | — | R | — | R | — | F | R |
| Capacity & 7-day forecast (Model 2) | — | R | — | R | R | — | — | — | — | R | R | R | — | — | R | — | — | — | — | R | R | R | — | R | R (all) |
| Audit log | — | — | R (records) | R | — | — | F | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | R |
| Users, permissions, hospital & department config | — | — | — | — | — | — | F | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| Model versions, artifact verification, diagnostics | — | — | — | — | — | — | F | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

¹ Only the sections needed for the order being worked on (e.g. pharmacist: allergies, weight, pregnancy, medication orders).
² Handover summary of patients in an active transfer. ³ Isolation-relevant fields only.
⁴ Residents' orders for high-risk medicines require co-signature by a specialist/consultant (to be confirmed with you).
⁵ Resident admission/discharge decisions are recorded under the supervising consultant.
⁶ Physician rota approval by the department's consultant lead.

## 4. Enforcement rules
* Every endpoint declares its permission; the request is rejected with 403 before any data is read.
* Patient-level scope (own hospital, own unit, assigned/covered patients, active transfer) is applied in the query, not in
  the browser.
* The frontend uses the same permission list (sent with `/auth/me`) to show navigation, and every page route is guarded;
  hidden navigation is never the only protection.
* An automatic test signs in as each of the 25 demo positions and asserts the expected status code for every endpoint.
