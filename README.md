# EpiLoad — AI-Assisted Hospital Management During Outbreaks

**Senior Project II · Effat University · Computer Science · Fall 2026**

**Project:** AI Technique Solution for Hospital Management Under Outbreak  
**Team:** Mashael Saeed, Sarah Medhat Elshiaty, Seifeldin Elshiaty  
**Supervisor:** Dr. Naila Marir

> Academic research and decision-support prototype. **Not clinically validated, not a medical device, and not intended for live patient-care decisions.** All triage assessments and transfers require authorized clinical review.

## Overview
EpiLoad integrates patient urgency assessment, seven-day hospital capacity forecasting, and hospital referral coordination to support outbreak response in a simulated hospital network.

| Component | Role | Technology / approach |
| --- | --- | --- |
| Patient triage (Model 1) | Advisory urgency classification (levels 1–5) | Python, scikit-learn, NHAMCS-derived research data |
| Hospital demand (Model 2) | Seven-day demand/capacity forecasts and warning levels | Time-series / tabular forecasting research, NHS and simulated histories |
| Hospital recommendation (Module 3) | Resource-aware receiving-hospital eligibility and ranking | Transparent rules and constraints; **not a third trained AI model** |
| Referral workflow | Human-authorized transfer request, acceptance, tracking, and capacity updates | React web interface, FastAPI backend, MySQL operational records in earlier implementation snapshot |

### Architecture
```text
React + Vite frontend (clinical / hospital / regional workspaces)
                 |
               JSON API
                 |
            Python FastAPI
       /         |            \
   Triage    Forecasting   Referral logic
   model      models       + authorization
       \         |            /
         MySQL + model artifacts
```

The architecture describes the EpiLoad prototype and research history; source-code availability in **this repository** is listed below, not implied by this diagram.

## Repository contents
- [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) — scope, objectives, features and limitations.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, expected interfaces and data flow.
- [research/MODEL_1_TRIAGE.md](research/MODEL_1_TRIAGE.md) — triage dataset, audit, experiments and reported metrics.
- [research/MODEL_2_FORECASTING.md](research/MODEL_2_FORECASTING.md) — forecast data, development and evaluation caveats.
- [research/MODULE_3_REFERRALS.md](research/MODULE_3_REFERRALS.md) — explainable hospital matching and human authorization.
- [docs/EVIDENCE_AND_SOURCE_INVENTORY.md](docs/EVIDENCE_AND_SOURCE_INVENTORY.md) — external project files identified for a later reviewed import.
- [docs/ROADMAP.md](docs/ROADMAP.md) — remaining engineering and validation work.
- [SECURITY.md](SECURITY.md) — safe handling of clinical, synthetic and proprietary data.

## Current publishing status
This repository began with only a README. The documents added in December 2026 consolidate **available research notes and prior project descriptions**. They are **not substitutes** for the actual application code, notebooks, archived experimental outputs, model binaries, reports or presentation files. These remain to be imported separately after review; see the [source inventory](docs/EVIDENCE_AND_SOURCE_INVENTORY.md). Do not treat any stated research metric as a certified final test result.

## Reproduction
An executable end-to-end environment cannot yet be reliably reproduced from this repository alone. After importing and reviewing the actual source snapshots, document the exact dependency versions, environment variables, database migrations, model artifact provenance, and test instructions.

## Ethics and data
Use only appropriately licensed, de-identified or synthetic datasets. Never commit credentials, private patient data, student IDs, personal signatures, or real hospital operational records. Treat model predictions as advisory only.

## Project status
Academic prototype; technical validation and clinical evaluation are distinct. See [roadmap](docs/ROADMAP.md).
