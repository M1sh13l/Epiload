# EpiLoad — expert workflow and usability evaluation pack
Version 0.9.4 | Draft protocol, no participants or results collected

Purpose: assess whether the academic simulated decision-support workflow is understandable, role-appropriate, operationally plausible and clearly advisory. It is not a clinical trial, safety certification or clinical accuracy study. No real patient details, staff identifiers, records, or workplace screenshots. Obtain Dr. Naila's approval and institutional ethics/administrative determination before recruitment, recording or collecting research data; obtain relevant hospital permission. Confirm voluntary informed participation, withdrawal, de-identification, retention and storage rules. No audio/video without separate permission. Use local/private isolated demo with fabricated cases only. Do not conduct until browser and high-priority demo gates are satisfied.

## Session setup
Participant code: ______  Role: ______  Setting/experience (optional broad range): ______  Date: ______  Build: ______  Facilitator: ______
Provide participant an appropriate demo alias and privately generated password, never share admin credentials. Demonstrate advisory status, synthetic labels, independent clinical decision responsibility. Let participant complete tasks without coaching first; record assistance and time. Stop for any observed unsafe interpretation or misleading behavior. Do not ask participant to provide real clinical recommendations for a real patient.

| Role / account example | Synthetic scenario and task | Observable criteria / questions |
|---|---|---|
| ED nurse (`jed06-nurse`) | Register synthetic adult, record observations, review urgency suggestion, assign ED slot if available, reassess or record leaving before treatment | Does suggested urgency clearly differ from confirmed decision? Are waiting and treatment-space states realistic? Can unauthorized admission be attempted? |
| ED physician (`jed06-clinician`) | Review same case, confirm/override with justification, choose clinical admission requirements or discharge, review transfer suitability | Are inputs and uncertainty understandable? Who should approve admission locally? Are missing data and reassessment clear? |
| Bed manager (`jed06-bed-manager`) | Locate suitable bed, examine occupied/reserved/cleaning status; compare available and unavailable isolation | Are definitions reliable? What cleaning, staffing and isolation constraints are missing? |
| Medical coordinator (`jed06-coordinator`; receiving site alias) | Compare candidates under fictional surge, request referral; receiver clinically accepts or rejects, reserve, prepare, dispatch and verify handover | Are constraints and reasons adequate? Does rejection/cancellation leave correct resource status? Who owns each decision? |
| Informatics professional / manager (`jed06-manager`, `regional`) | View seven-day capacity and stale/unavailable state; compare sites; verify no unrelated clinical narrative | Are sources, units, timestamps and assumptions clear? Are roles and audit records adequate? What interoperability/security gaps remain? |

### Additional controlled scenarios (facilitator, not clinical prescriptions)
Normal demand; elevated synthetic arrivals; prolonged pressure; no isolation bed; last-bed contention; referral rejection; equipment unavailable; stale or incomplete forecasting history; ED leave-before-treatment; discharge and bed turnover. Prepare each in a separate disposable synthetic database. Do not fabricate successful outcomes: some are proposed tasks, not executed in this version. Keep a scenario manifest with exact inputs and version; no real patient identifiers.

### Blank observation form — repeat per task
Task ID: ____  Outcome (independent / assisted / failed / not attempted): ____  Time: ____  Error or confusion: ____  Assistance: ____  Expected workflow difference: ____  Potential harm/misinterpretation: ____  Proposed change: ____

Rate each 1 (strongly disagree) to 5 (strongly agree), or N/A. These are custom formative items, not a validated SUS scale.
| Item | Score | Comment |
|---|---|---|
| My workspace matches my role | | |
| Task navigation and terminology are clear | | |
| Operational data and bed states are understandable | | |
| AI output is recognizably advisory and limitations visible | | |
| Exceptions and errors are understandable | | |
| Required handover and approvals are clear | | |
| The interface supports efficient work | | |
| The simulation plausibly represents outbreak pressure | | |

Open questions: What would you change first? What differs from your institution? Which clinical/operational risks are unacceptable? Which role should have which permissions? What must never be automated? What additional information is needed?

### Analysis and follow-up
Record individual anonymized responses, role, task outcome and missing data; report counts and denominators rather than exaggerating generalizability. Summarize median/range for custom ratings descriptively, not as clinical validation. Log each recommendation with participant code, finding, severity, source, proposed action, decision, owner and regression/retest evidence. Retain dissenting views. No fake quotes, ratings, approval, or participant counts. Separate previous consultation (not recovered), expert opinion, simulation usability, software test evidence and clinical validation.

Reference: Vasey et al., [DECIDE-AI](https://doi.org/10.1136/bmj-2022-070904), BMJ 2022. It addresses early-stage live clinical evaluation; use its human-factors and safety-reporting principles here without claiming that this simulation is a DECIDE-AI clinical investigation.
