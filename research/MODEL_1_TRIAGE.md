# Model 1 — Patient urgency triage (research record)

## Goal
Predict an **advisory** five-level urgency category based on available patient-intake information. Clinical staff must confirm decisions; high-acuity misclassification is a major safety risk.

## Data and audit
- NHAMCS emergency-department public-use data were used in research; one earlier cleaned **2022** snapshot was described as **10,207 rows × 17 fields**.
- Reported class distribution for IMMEDR levels 1–5: **139, 1,595, 5,340, 2,826, 307**.
- Separate research considered expanding to multiple NHAMCS years (2018–2022), preventing target leakage, missing vital signs, inconsistent complaint terminology, and extreme/invalid physiological values.
- Investigations considered outcome-based acuity as a separate evaluation concept, not interchangeable with the original IMMEDR label.

## Investigated methods
- Baseline and candidate classifiers, linear regularization, ridge-style classification and QDA/RDA questions.
- Class-weighting, minority-class resampling (including SMOTE/ADASYN), under/oversampling, and grouped/hierarchical triage experiments.
- Multiclass evaluation and a possible high-acuity risk-screening stage before full-level prediction.
- Calibration, thresholding, feature investigation, imputation and data-quality correction.

**Important:** The list above includes investigated approaches and research questions; it does **not** establish that each was completed or that any one was selected as the frozen final model. Consult original notebooks and experiment logs before claiming that.

## Historical research snapshot (not final clinical performance)
One previously discussed validation snapshot (n=2,040) reported:

| Metric | Value |
| --- | ---: |
| Accuracy | 0.409 |
| Macro precision | 0.341 |
| Macro recall | 0.437 |
| Macro F1 | 0.319 |
| Level-1 support | 25 |
| Level-1 recall | 0.480 |
| Level-1 precision | 0.045 |

This snapshot was associated with a Ridge-family experiment. It should **not** be represented as final best-model performance, independent external validation, or evidence of clinical readiness.

## Core risks
Rare level-1 cases; no single vital sign reliably identifies all urgent cases; complaint coding and prior-history availability may differ at deployment; pediatric ranges differ; predictors must match fields genuinely available at intake. Report both minority-level and overall performance; improving urgent recall by flagging too many patients can create an unusable warning burden.

## Source archive candidates
See `docs/EVIDENCE_AND_SOURCE_INVENTORY.md` for the original notebooks, datasets, comparison ZIPs, and experimental evidence still awaiting repository import.

## Reproduction checklist
Record data provenance and permitted use; exact feature/target mapping; leakage audit; train/validation/test years and patient grouping; version-specific dependency files; frozen metrics, confusion matrices and per-level P/R/F1; confidence calibration; edge cases; independent external evaluation.
