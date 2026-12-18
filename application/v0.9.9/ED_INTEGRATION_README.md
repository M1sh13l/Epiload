# EpiLoad v0.9.2 — Dataset 3 / ED integration candidate

**Academic synthetic demonstration only. Not for patient care or actual hospital operations.** This document supersedes ED-related statements in the older v0.9.1 documentation. The v0.9.1 archive is unchanged. Both selected AI model packages and the coordination model assets are preserved byte for byte.

## Launch and verification

1. Extract this ZIP into a new folder (do not overwrite the previous version). Use a fresh demo database, or back up the previous synthetic database before applying migrations. Never import real patient records.
2. Windows: install Python 3.13 with the `py` launcher and Node.js 22; double-click `START_WINDOWS.cmd`. An internet connection is required for dependency installation. Open `http://127.0.0.1:8000` after startup. First-run credentials are in `backend/runtime/initial_credentials.txt`. Initial seeding may take time.
3. Log in as a hospital manager or regional coordinator; open Forecasts and select Emergency department. Regional accounts can switch hospitals. The archived research example remains separately available.
4. Reproduce the focused tests: `cd backend`, install `requirements.txt` and `requirements-dev.txt` in the same virtual environment, then `python -m pytest -q tests/test_ed_flow.py`.
5. See `evidence/` for the actual run output, example ED history CSV and selected-model forecasts JSON, and `backend/scripts/verify_ed_integration.py` for a reproducible migration/inference check. These are **not** full-platform or clinical validation results.

## Design and data contract

- Retains the seven existing public-reference hospital identities JED02–JED08. No actual ED capacity or patient-flow data is claimed. Four hypothetical capacities match archived scenario capacities (18, 45, 120, 80); three new scenario assumptions are 45, 50 and 70. They are not derived from licensed or published hospital ED counts.
- New `ed_flow_snapshot` table and additive Alembic revision 0008: one row per hospital/date, foreign key, nonnegative counts, occupied <= staffed, exits include leaving before treatment. The table is deliberately separate from inpatient bed and transfer inventory. Downgrade removes ED history; take a backup first.
- 21 consecutive 08:00 local-time daily observations on initialization (147 rows). Before 08:00, the latest observation is yesterday. Daily scheduler advances the same aggregate simulation; startup fills missed days up to 365 days. Idempotent, no rewriting past history. No silent default for unconfigured new hospitals. Stable hash-derived random seed per hospital/date. The first row is generated from an assumed preceding state; later rows conserve patients.
- Hourly integer queue simulation with Poisson arrivals, binomial treatment completions and abandonment. Reference arrival intensity approximately 3.8 arrivals per space per day, hospital load multipliers, weekday and hourly variation; treatment completion hazards 0.19 or 0.23 per hour and abandonment hazard 0.16 per hour for remaining waiting patients. These are transparent engineering assumptions, **not a calibrated ED digital twin**. The source is `synthetic_ed_flow_v1`; the required frozen-model origin marker is supplied only to its internal input adapter for simulation compatibility. It does not establish that these records came from the original NHAMCS-based generator.
- Conservation check: prior occupied + prior waiting + arrivals - exits = current occupied + current waiting. Leaving before treatment is included in exits. Waiting does not consume a treatment space. Staffing is fixed in this initial simulation profile.
- ED view reads latest 21 observations and passes the latest 14 to the preserved stress-trained Ridge model. It validates recency, continuity, provenance, and conservation. It returns seven forecasts and an input SHA-256 fingerprint or an explicit Unavailable state; no fallback estimate. Forecasts computed on request from the latest stored data; ED forecasts are not cached in inpatient forecast_run.
- New authenticated endpoint `GET /api/forecasts/{hid}/ed`. Hospital-scoped accounts may read their own site only; regional/admin may read network sites. No ED write endpoint. No automatic ED alerts, transfer ranking, bed reservations, or clinical decisions use these simulated results. The maximum predicted daily snapshot is not an intraday peak. No calibrated ED uncertainty interval is available.
- Frontend source: new ED tab with occupancy, waiting, flow counts, history/forecast chart, 7-day table, and source labeling. **The aggregate simulated ED cohort is independent of patient-level registration/admission workflows**. The application waiting-status count is shown separately and is not used as an ED model input. Patient-level ED encounter ledger, treatment-space allocation and reconciliation with real-time registration/discharge events remain outstanding. The current ED aggregate and historical snapshots are internally consistent, not a unified patient-level census.

## Evidence and limitations

The seven focused tests use isolated SQLite fixtures and actual frozen-model inference. API access tests override authenticated identities for scope checks; the unauthenticated check uses the real dependency. Upgrade/downgrade checked on a minimal schema-0007 database with seven existing hospital records, not a full populated production database. PostgreSQL, full seeded platform, browser build, all-role workflow, regression suite and deployment are not verified. Offline npm dependency installation failed (missing yallist package); no claim of a successful frontend build. The example model outputs demonstrate execution only; no error metric or real-world validation is inferred from them. The ED model can underpredict severe pressure and is not an automatic warning mechanism.

## References for engineering practice

- Alembic migrations: https://alembic.sqlalchemy.org/en/latest/ (schema versioning).
- FastAPI testing dependency overrides: https://fastapi.tiangolo.com/advanced/testing-dependencies/ (isolated API authorization tests).
