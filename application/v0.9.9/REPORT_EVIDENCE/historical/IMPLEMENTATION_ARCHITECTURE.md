# Current implementation architecture (v0.9.7)
The existing four logical layers map to a modular monolith. React/TypeScript Vite app calls FastAPI JSON endpoints; SQLAlchemy/Alembic persists SQLite locally, configured PostgreSQL for hosted development. Windows starts one loopback process. No EHR integration. No third AI model.

```
Inputs: synthetic patient encounter + operational snapshots + hospital profiles
  -> clinical validation/selected_adapter.py and time-series preparation
  -> Model 1 (selected CatBoost/text), clinician review
  -> Model 2 (selected general/ICU ensemble + simulated ED Ridge branches)
  -> inventory.py current capacity, forecasting.py pressure + stale checks
  -> workflow.py / transfers.py rule-based filter/rank, human approval
  -> React staff workspaces, receiving acceptance, reservation, transport/handover
  -> database transaction, audit, updated inventory/forecast input
```

`routes.py` (network, patients, forecasts, inventory, administration, audits); `routes_clinical.py`, `routes_care.py` (charts, observations, orders, assignments, clinics); `routes_staff.py` (identity, rosters); `routes_transfer.py` (transfer center, tasks, bed board); `permissions.py`, `security.py`, `access_policy.py` (server role + hospital/unit/patient scope, not frontend authority); `ed_flow.py`, `ed_encounters.py` (daily aggregate plus tracked encounter reconciliation); `scheduler.py` (daily rollover, expiry, dirty forecast refresh). Tables/migrations in `backend/epiload/tables.py` and `migrations/versions`. No schema migration added in v0.9.7. Existing transaction/unique-index policy retained.

Operational capacity: staffed = min(in-service physical beds, active nurses on shift × beds-per-nurse); occupied/staffed is occupancy; staffed headroom = min(clean physical vacancy, max(0, staffed − occupied − reserved)). Admission-ready aggregate is zero/paused when stale; individual specialty, isolation, ventilation, transport and other mandatory constraints are still evaluated before ranking or actual reservation. A forecast never reserves capacity. `bed-board.summary.available` kept as legacy physical vacancy, explicit fields are used by current UI.

Historical research config: `backend/selected_models/manifest.json` hashes, triage configuration and selected model reports, `docs/selected_models` evidence. Model 1 historical temporal macro F1 0.42223 and high-urgency recall 0.69377; research metrics not clinical accuracy. Selected Model 2 retrospective general 5.49 pp/ICU 9.99 pp daily MAE and simulated ED stress 13.55 pp from development reports. The new backend parity tests assert direct-reference outputs, not new accuracy measurements. Historical architecture/implementation docs may use outdated “Model 3” terminology for the rule-based algorithm; this document and Assignment 3 supersede that naming. No third AI model is executed.
