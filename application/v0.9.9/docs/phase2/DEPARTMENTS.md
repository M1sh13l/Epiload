# Departments

## Model
* **Department** — organisational owner (staff belong to it).
* **Unit** — physical care area with rooms and beds that counts toward capacity.
* **Specialty** — clinical service a patient is under; Model 3 matches it against hospital capabilities.

## Today (v0.9.0, unchanged by Phase 2)
* Each hospital has two bed-capacity units in the `department` table: **General ward** and **ICU** (rooms, beds,
  isolation rooms, nurse ratio, nurses per shift). Model 2 forecasts exactly these two (adult general beds and ICU).
* Specialties are a configurable list per hospital (`capability` table, edited by the manager/administrator).
* Outpatient clinics exist as appointment clinics; they do not consume inpatient beds.
* Isolation is modelled as isolation rooms inside the ICU.

## Planned (and why not now)
| Department | Phase | Notes |
|---|---|---|
| Emergency Department (waiting room, triage, treatment bays) | 5 | ED occupancy shown as observed only; no Model 2 forecast (not validated for ED). |
| Outpatient clinics as configurable clinic departments | 4 | With receptionist workspace; outpatient visits never touch bed capacity. |
| Isolation unit as its own unit (not only ICU rooms) | 5–6 | Needs an allocation rule change; capacity accounting tests must be extended first. |
| Laboratory, radiology, pharmacy | later | Service departments: order queues, not beds. |
| Ambulance services, administration | live as roles | Dispatcher/crew and manager workspaces exist; no bed capacity. |

Configuration stays data-driven (a `department_type` catalogue per migration plan 0009); pages read the hospital's
enabled departments instead of hard-coding ward/ICU, so a hospital without a unit simply does not show it.
