# Personas and workspaces

Status: **live** = accounts and screens exist; **planned** = defined in the permission registry, built in the phase shown.

| Persona | Typical day | Needs most | Workspace (home) | Navigation | Status |
|---|---|---|---|---|---|
| Staff nurse | 4–6 assigned patients on a 12-h shift | Who is mine, what is due, vitals/MAR, escalation | My shift | My shift · All patients · Outpatients · Unit assignments · Transfer tasks · My schedule | live |
| Charge nurse | Runs the shift on one unit | Assignments, unit board, incidents | My shift | + Assignments (edit) | live |
| Head nurse | Unit staffing and roster | Staffing safety, requests, roster | Nursing management | Nursing · Inpatients · Assignments · All patients | live |
| Director of nursing | Hospital nursing oversight | All units' staffing, approvals | Nursing management | same, all units | live |
| Resident / specialist / consultant | Rounds, clinic, admissions | Worklist, triage confirmation, orders, transfer decisions | Worklist | Worklist · My patients · All patients · Clinic · My rota · Transfers | live |
| Transfer coordinator | Moves patients between hospitals | Queue of actions, ranking, requests, arrivals | Transfer center | Transfer center · Patients · Beds · Hospital overview | live |
| Hospital manager | Capacity and resources | Occupancy now vs forecast, warnings, staffing | Hospital overview | Home · Transfers · Beds · Staff · Capacity forecast · Resources · Alerts · Audit log | live |
| Bed manager | Beds and cleaning | Incoming reservations, beds to clean | Bed board | Bed board · Transfers | live |
| Resource officer | Equipment readiness | Transfer equipment tasks | Transfer tasks | Transfer tasks · Bed board | live |
| Ambulance dispatcher | Fleet and trips | Jobs to assign, fleet status, returns | Dispatch | Dispatch | live |
| Ambulance crew / transport team | Carries the patient | Handover packet, departure, en-route reports | My transports | My transports | live |
| Regional coordinator | Network picture | Hospital status, transfers, alerts (no patient identity) | Network | Network · Transfers · Forecasts · Alerts · Audit log | live |
| System administrator | Accounts and configuration | Users, hospitals, settings, model integrity | Network | Network · Administration · Resources · Forecasts · Alerts · Audit log · Models | live |
| Receptionist | Front desk | Find/register patient, book, check in, queues | Reception | Reception · Appointments · Patients | planned — Phase 4 |
| Emergency triage nurse | ED triage | Waiting queue, Model 1 assessment, escalation | ED triage | ED queue · Patients | planned — Phase 5 |
| Pharmacist, lab and radiology technicians, infection control officer | Service departments | Their order queues / isolation picture | Service queue | — | planned — later phases |

## Shared shell (all personas)
Sidebar with the persona's navigation · page title and hospital/department context · profile card (name, position,
staff ID, unit) · light/dark mode · sign out. Phase 3 adds breadcrumbs, the notification centre and authorised global search.

## Rules that shape every page
- A page appears in the navigation only if the persona holds its permission; the server checks again on every call.
- Every queue item shows **what stage it is at, who acts next, and the next permitted action** for this user.
- AI output is always marked (violet "AI · Model n" chip) and shown next to the human decision it supports.
