# EpiLoad — Integrated AI Framework for Hospital Load Management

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
- [docs/EVIDENCE_AND_SOURCE_INVENTORY.md](docs/EVIDENCE_AND_SOURCE_INVENTORY.md) — historical inventory of external project files, superseded by the import status below.
- [docs/ROADMAP.md](docs/ROADMAP.md) — remaining engineering and validation work.
- [SECURITY.md](SECURITY.md) — safe handling of clinical, synthetic and proprietary data.

## Original project files — reviewed import (December 18, 2026)
- [Current application v0.9.9](application/v0.9.9/) — actual backend, frontend, model artifacts, configuration, documentation, seed data and test code.
- [Historical application snapshots](application/history/) — retained versions in independent ZIP parts.
- [Research](research/) — original experiment scripts, notebooks, evaluation outputs, research archives and earlier work.
- [Reports](reports/) — report files and evidence packages.
- [Presentations](presentations/) — slide decks and presentation materials.

See [import status](docs/IMPORT_STATUS.md), the [verified file manifest](docs/VERIFIED_IMPORT_MANIFEST.csv), and the [exclusion log](docs/IMPORT_EXCLUSIONS.csv). The import contains actual files, not just summaries. It is a reviewed subset, not an assertion that every historical attachment was retrieved or that every dependency or dataset is present.

## Reproduction
Start with the instructions and dependency/configuration files in [application/v0.9.9](application/v0.9.9/). Use synthetic or appropriately authorized data. Existing test code was imported, but the application and tests have not been executed or independently validated during the import. Historical ZIP parts are separate archives: extract each part to the same destination for its version, rather than concatenating the ZIP bytes.

## Ethics and data
Use only appropriately licensed, de-identified or synthetic datasets. Never commit credentials, private patient data, student IDs, personal signatures, or real hospital operational records. Treat model predictions as advisory only.

## Project status
Academic prototype; technical validation and clinical evaluation are distinct. See [roadmap](docs/ROADMAP.md).
