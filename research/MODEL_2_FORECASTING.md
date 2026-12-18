# Model 2 — Seven-day hospital load forecasting

## Goal
Provide next-week hospital demand/capacity predictions and threshold warnings to support advance planning. Earlier prototypes used 24/48/72-hour views; the later project scope emphasizes **seven-day forecasting**.

## Research data
- NHS seasonal/winter operational occupancy from the 2020–2023 period was considered.
- Simulated hospital profiles/histories supported architecture and testing.
- New York / US hospital data was considered for out-of-distribution evaluation, with exact coverage requiring confirmation against archived evidence.
- General beds, ICU and ED should not be conflated; their targets and reporting periods vary.

## Methods explored
Tabular/time-series baselines and improved forecasting engines, including a noise-aware LightGBM research direction, occupancy peaks and warning thresholds, backtesting and sensitivity to delayed operational reporting.

## Historical warning assessment
A previously discussed research checkpoint reported the following (values are **historical**, not independently verified here):

| Category | Precision | Recall |
| --- | ---: | ---: |
| General Watch | 45.18% | 91.37% |
| General Warning | 51.78% | 84.65% |
| ICU Watch | 64.87% | 88.01% |
| ICU Warning | 68.27% | 82.72% |

Historical false-warning-window counts were described as:
- General: **2,950 → 2,326** after one research revision.
- ICU: **1,520 → 1,407**.

Do not publish these as final prospective or clinical evaluation. The exact benchmark split, threshold definitions, support, denominators and operational consequences must be traceable to original CSVs/notebooks.

## Evaluation requirements
- Seven-day horizon and per-facility target definitions.
- MAE (and optional additional error metrics) on strictly held-out chronological periods.
- Alert precision, recall, lead time, false-positive burden and calibration.
- Comparison with naïve/persistence baselines and seasonal shifts.
- Independent assessment for Saudi transferability and changes in staffed capacity.

## Known limitations
NHS-trained behavior cannot automatically generalize to Saudi facilities. Admissions/discharges and staffing may be absent from some research datasets. Final-season evaluation and external tests should be explicitly documented rather than assumed successful. ICU warning precision and false alarms deserve additional scrutiny.

## Evidence
Original `EpiLoad_Model2_Forecasting_Research.ipynb`, model-code archives, evaluation CSVs and updated development reports should be added only after checking their provenance and sensitivity.
