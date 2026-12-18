# EpiLoad — department hierarchy and sitemap

## 1. Department hierarchy (configurable per hospital)
```
Hospital (e.g. JED06 King Abdulaziz University Hospital)
├── Clinical divisions
│   ├── Emergency Department ............ unit: ED (triage, resuscitation, observation bays)
│   ├── Medicine ........................ specialties: Internal Medicine, Cardiology
│   │   └── units: General medical wards (beds)
│   ├── Surgery ......................... units: Surgical wards (beds)
│   ├── Paediatrics ..................... units: Paediatric ward (only where the hospital has one)
│   ├── Critical Care ................... units: ICU (beds + ventilators)
│   └── Outpatient clinics .............. clinics: Internal Medicine, Cardiology, Diabetes, Respiratory, Antenatal …
├── Diagnostic & support services
│   ├── Laboratory
│   ├── Radiology
│   ├── Pharmacy
│   └── Infection Control
├── Operations
│   ├── Reception & Admissions
│   ├── Bed Management
│   ├── Resource Management (equipment)
│   ├── Ambulance Services
│   └── Medical Records
└── Administration
    ├── Hospital Administration
    ├── Nursing Administration (Director of Nursing)
    └── Human Resources
```
* **Department** = organisational owner (staff belong to it). **Unit** = physical care area with rooms and beds that
  counts towards capacity. **Specialty** = clinical service a patient is under (used by Model 3 compatibility).
* Each hospital enables only what it has (e.g. no paediatric ward at a hospital that has none). Model 3 already reads
  hospital capabilities (`capability` table); these will be derived from the configured departments.
* **Capacity reporting** stays at the level the AI supports: Model 2 forecasts **adult general beds** (sum of general
  ward units) and **ICU**. Other units (ED, paediatrics, surgery) show observed occupancy only.

## 2. Sitemap (proposed)
Shared by everyone: Sign-in · Activate account · Forgot password · My profile · Notifications inbox · Change password.

| Workspace | Pages |
|---|---|
| **Reception** | Today (queue & arrivals) · Patient search · Register / update patient · Appointments (calendar per clinic/physician, book, reschedule, cancel, check-in) · Appointment history |
| **Emergency (triage)** | ED board (waiting, by priority) · Triage assessment · Reassessment due · Patient chart (ED view) |
| **Nursing (shift)** | My shift (assigned patients) · Patient chart (vitals, MAR, I-O, care tasks, notes, care team) · Handover · Unit assignments · My schedule |
| **Nursing management** | Unit overview · Assignments (charge) · Roster & requests · Staff & positions · Incidents · Staffing (director: all units) |
| **Physician** | Worklist · My patients · Department patients · Patient chart (diagnoses, orders, results, notes, care plans, clearance) · Clinic · Consultations · My rota |
| **Laboratory** | Work queue · Specimens · Result entry · Verification queue |
| **Pharmacy** | Order verification · Dispensing · Inventory |
| **Radiology** | Requests · Schedule · Exams · Reports to sign |
| **Admissions & beds** | Admission requests · Bed board (available / reserved / occupied / cleaning / blocked) · Patient movements · Discharges |
| **Resources** | Equipment inventory · Allocations · Maintenance |
| **Transfers** | Cleared candidates · Recommendations · Outgoing · Incoming · History |
| **Ambulance** | Fleet · Trips · Assignments |
| **Infection control** | Isolation board · Isolation capacity · Infection alerts · Outbreak monitor |
| **Hospital management** | Overview · Capacity & 7-day forecast · Patient flow (admissions/discharges/transfers) · Staffing · Resources · Alerts · Reports · Audit |
| **HR** | Staff directory · Staff record · Credentials & licences · Department assignment |
| **Regional command** | Network overview · Capacity comparison · Regional forecasts · Overload alerts · Transfers · Transport |
| **Administration** | Users & positions · Permissions · Hospitals · Departments & units · Routes · Settings · Audit · System health · *Technical (models, artifact verification, research metrics)* |

## 3. Navigation principle
One shell, one patient chart component, one search. A user sees only the workspaces their position grants; a user with
two positions (e.g. head nurse who also covers triage) gets both, never a free role switcher.
