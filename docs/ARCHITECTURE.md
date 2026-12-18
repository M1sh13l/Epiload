# Architecture and data flow

## Technology documented in previous project snapshots
- Frontend: React, React Router, Vite, role-based clinical and operations views.
- Backend: Python, FastAPI, Uvicorn; request validation and role-dependent authorization.
- Persistence: MySQL operational records; earlier synthetic hospital history/profiles in CSV/JSON.
- ML research and inference: scikit-learn, Pandas, NumPy, joblib; Jupyter/Colab.

These are documented technologies, **not a claim that all source files are checked into this repository**.

## Logical service boundaries
```text
frontend/
  clinical intake and review
  hospital capacity dashboard
  regional command center
backend/
  authentication and role checks
  patients and triage
  occupancy and forecasting
  referrals and transfer lifecycle
models/
  triage artifacts and metadata
  capacity forecasting artifacts and metadata
data/
  synthetic fixture schemas (no real patient data)
tests/
  unit, integration, permission, lifecycle, data validation
```

The directory names above are a suggested eventual structure, not currently implemented folders.

## Core flow
1. Staff member authenticates and is authorized for an action.
2. The frontend sends a typed request to FastAPI.
3. Patient input is validated; extreme/unrealistic vital signs should be rejected or flagged.
4. Advisory model or rule-based service responds with output and limitations.
5. Staff reviews results and makes decisions.
6. Referral service verifies clinical, specialty, bed, staffing, equipment, ambulance and travel constraints.
7. Transfer state updates use explicit authorization and prevent double-counting.
8. Actual census and forecasts remain separate fields.

## Implementation cautions
- Use explicit versioned model metadata, feature schemas, training source, threshold and calibration details.
- Apply transaction-safe bed accounting, audit events and idempotency for transfer state changes.
- Protect credentials and personal data using environment secrets and access controls.
- The earlier code snapshot concentrated service behavior in `backend/main.py`; split into routers/services only after preserving behavior with tests.
- Document actual request/response contracts from imported source code rather than inventing endpoint schemas.
