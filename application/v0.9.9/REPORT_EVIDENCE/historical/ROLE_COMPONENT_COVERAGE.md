# Role × component × permission verification
All 15 active personas have backend authorization coverage: 13 ordinary seeded sign-ins exercised by `test_permissions.py`; resident and specialist linked to existing synthetic physician Staff rows only in disposable test DB (`test_v097_personas.py`). Existing ICU nurse and consultant sign-ins also tested elsewhere. A login permission matrix checks declared protected routes and selected permitted lists; it is not a proof that all workflow states/fields are safe. No new live accounts created. All v0.9.7 browser checks are pending.

| Persona | Account or isolated fixture | Components | Key privileges and restrictions | Original audit reached | New backend evidence |
|---|---|---|---|---|---|
| Staff nurse | jed06-nurse | ShiftBoard, Patients, Outpatients, Assignments, MySchedule, PatientChart | assigned inpatient charts, shared ED, assessments; no admission/confirmation | No | test_permissions, test_v096_policy, test_v097_stabilization, lifecycle |
| Charge nurse | jed06-charge-nurse | ShiftBoard, Assignments, MySchedule | edit unit assignments, incidents; no physician clearance | Yes | matrix, roster and assignment tests |
| Head nurse | jed06-head-nurse | Nursing, ShiftBoard, StaffSchedules | own-unit leadership, no independent clinical decision | Yes | matrix, nursing and staff tests |
| Director of nursing | jed06-cno | Nursing, Assignments, StaffSchedules | hospital nursing, staff account approvals, not physician authority | Yes | matrix, account/profile tests |
| Resident | qa-resident (clone only) | PhysicianHome, PhysicianPatients, PhysicianRota, PatientDetail | physician permissions; explicit supervision still missing | No | test_v097_personas |
| Specialist | qa-specialist (clone only) | PhysicianHome, PhysicianPatients, PhysicianRota, PatientDetail | physician permissions; own-unit patient scope, privilege refinement open | No | test_v097_personas |
| Consultant | jed06-clinician | PhysicianHome, PhysicianPatients, PhysicianRota, Transfers | clinical confirmation/admit/discharge/clearance, broader hospital coverage | Yes | matrix, lifecycle, parity and clinical tests |
| Coordinator | jed06-coordinator | Transfers, Patients, BedBoard, Overview | referral/ranking/operational confirmation, not clinical acceptance | Yes | matrix, full transfer lifecycle, capacity parity |
| Manager | jed06-manager | Overview, Forecasts, Resources, BedBoard, StaffSchedules, Alerts, Audit | operational management, not clinical chart or clinical approval | No | matrix, model parity, staffing and capacity tests |
| Bed manager | jed06-bed-manager | BedBoard, Transfers | reservations, cleaning, bed management; not physician acceptance | Yes | matrix, cleaning, lifecycle, parity |
| Resource officer | jed06-resource-officer | Transfers, BedBoard | operational preparation tasks, no chart | No | matrix, transfer tasks, capacity parity |
| Dispatcher | jed06-dispatcher | Transfers | transport assignment/departure/return; no chart | Yes | matrix, lifecycle, dispatch tests |
| Transport crew | jed06-transport | Transfers | transport updates and handover; no unrelated chart; assigned reporting employee scope implemented; browser and complete crew staffing validation pending | No | matrix, lifecycle, transit tests, V098_TRANSPORT_MINIMAL.txt |
| Regional coordinator | regional | Overview, Transfers, Forecasts, Alerts, Audit | aggregate monitoring and restricted case metadata; no clinical chart | No | matrix, privacy and hospital-scope tests |
| System admin | admin | Overview, Admin, Resources, Forecasts, Alerts, Audit, ModelInfo | configuration and audit; no independent clinical authorization | Yes | matrix, accounts/settings, data minimization tests |

Shared dependencies: App shell/route contract, ui.tsx Table/Card/Tabs/Modal/useApi, api.ts auth and errors, styles.css, inventory.dept_state. The generated exact registry matrix is `PERMISSION_MATRIX.md`. Frontend route contracts restrict navigation and direct URLs; backend remains authoritative. Six planned personas (receptionist, triage nurse, pharmacist, lab technician, radiology technician, infection control) are not active. No independent new roles or privileges introduced. Targeted runner opens representative home and role-specific routes, direct negative routes, actual API permissions, and selected dark/mobile/tablet states; it cannot replace human review or exhaustive authorization.

Combined regression result: 141 passed on a fresh SQLite database; 15 persona identities checked.

V0.9.8 follow-up: transfer review and referral visibility now respect clinical unit restrictions. Full professional privilege/supervision and same-unit task assignment audit remain open. Browser checks remain pending for all 15 personas.
