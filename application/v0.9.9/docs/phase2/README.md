# Phase 2 — users, permissions, departments, information architecture, design system

| Document | Content |
|---|---|
| [PERMISSION_MATRIX.md](PERMISSION_MATRIX.md) | Generated from the registry the API enforces (75 permissions × 21 personas) |
| [PERSONAS_AND_WORKSPACES.md](PERSONAS_AND_WORKSPACES.md) | Who uses EpiLoad, what each person needs, their workspace and navigation |
| [DEPARTMENTS.md](DEPARTMENTS.md) | Department model, what is configurable now, what follows in later phases |
| [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) | Colours, type, components, status language, AI labelling, writing rules |

## What changed in the code (v0.9.0)
- `backend/epiload/permissions.py`: one registry of permissions and personas. Persona = account role + staff position
  (staff nurse … director of nursing, resident/specialist/consultant, coordinator, manager, bed manager, resource officer,
  dispatcher, ambulance crew, regional coordinator, administrator). Receptionist, emergency triage nurse, pharmacist,
  laboratory and radiology technicians and infection control are defined and reviewed but have no accounts yet.
- Every protected endpoint declares its permission (`Depends(allow("…"))`), checked before the request body is used.
  The ~70 scattered role-name checks, nurse-rank checks and transfer role tuples were replaced; hospital, unit and
  patient scope still apply on top.
- `/api/auth/me` and the login response return the persona and its permissions; the web app guards every page and builds
  the navigation from the same list. Hidden navigation is never the only protection.
- Navy/teal design tokens applied; decorative gradients removed; AI marker is a solid violet chip.

## Decisions taken in this phase
1. **Role + position, not 25 separate roles.** Nurses and physicians keep one account role; their position decides the
   persona. This keeps one application with role-specific workspaces (brief §4: no duplicate apps).
2. **Hospital manager sees patient identity, not charts.** Needed to nominate patients in the capacity review; chart
   endpoints require `patient.chart`, which managers do not have.
3. **Physician grades share one permission set for now.** Resident co-signature rules (phase 1 matrix, note ⁴) are a
   proposal awaiting your confirmation; nothing is enforced that was not agreed.
4. **Departments stay bed-capacity units (general ward, ICU) in the database** until Phase 5/6 adds ED, outpatient and
   service departments (see DEPARTMENTS.md); Model 2 remains limited to adult general and ICU beds.

## Verification (actual, 2026-12-07)
- Backend: 85 tests passed on SQLite and on PostgreSQL 16 (16 new in `tests/test_permissions.py`: every protected endpoint
  × 13 demo personas; separation-of-duties checks).
- Frontend: type check and production build pass. Browser end-to-end: see CHANGELOG / `tests/e2e_result.log`.
