# v0.9.8 — focused security acceptance increment
- Preserve v0.9.7 baseline and successful team-reported build evidence.
- Migration 0011 adds `transport_assignment` linking existing trip and staff IDs with assigned-by/at. Existing trips not implicitly assigned; dispatch-authorized employee can repair the missing link with reason.
- `transfers.py`: require assignment for transport account visibility and direct actions, validate active approved employee and hospital, recheck at departure, audit assignment changes, apply existing clinical unit boundaries to referral visibility and actions. Existing compatible ambulance selection, bed reservations, handover and transport state logic retained. A single eligible transport account may be selected automatically for backward-compatible demo API calls; multiple accounts require explicit selection.
- `routes_transfer.py`, `routes.py`: scope referral reviews, list serialization, fleet and assignment options; expose eligible account IDs only to authorized dispatch roles.
- `Transfers.tsx`, `types.ts`: choose authorized reporting employee, optional descriptive crew notes remain non-authoritative; reassignment button requires reason.
- `test_v098_transport_scope.py`, `scripts/verify_v098_transport_minimal.py`: isolated API/migration tests. Updated historical smoke and targeted browser runner version gate. PostgreSQL test reset guard and disposable CI opt-in added; no PG execution here.
- No new clinical privilege roles, no new AI, no model/threshold/ranking changes. No new dependencies.
- References: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html ; https://www.postgresql.org/docs/current/explicit-locking.html .
