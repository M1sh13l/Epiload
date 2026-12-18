# EpiLoad — Final slide handover and examiner review

**Effat University · Senior Project II · 17 December 2026**

This guide follows the actual final presentation and Dr. Naila Marir's Senior PPT Guideline, time budget, What Makes a Powerful Senior Project, Q&A guide, final checklist and official review prompt. It accompanies the editable `EpiLoad_Final_Presentation.pptx` and its matching PDF. The speaker cues are also embedded in the PowerPoint notes. Slides 1–12 are the timed presentation; slides 13–22 are backup material.

## 1. Timing and proposed team allocation

| Slide | Speaker (suggested) | Time | Cumulative |
|---|---|---:|---:|
| 1 Cover | Sarah | 0:25 | 0:25 |
| 2 Problem | Sarah | 0:55 | 1:20 |
| 3 Gap | Sarah | 0:55 | 2:15 |
| 4 Solution/objectives | Sarah | 0:55 | 3:10 |
| 5 Methodology | Seifeldin | 0:55 | 4:05 |
| 6 Architecture | Seifeldin | 0:55 | 5:00 |
| 7 Implementation | Mashael | 0:20 | 5:20 |
| 8 Demonstration | Mashael | 1:40 | 7:00 |
| 9 Triage evaluation | Seifeldin | 0:45 | 7:45 |
| 10 Forecast and software evaluation | Seifeldin | 0:45 | 8:30 |
| 11 SDG contribution | Mashael | 0:30 | 9:00 |
| 12 Conclusion | Sarah | 0:30 | **9:30** |

The implementation and demo together take exactly two minutes. The last 30 seconds are contingency time. Avoid an agenda slide, a references presentation and any backup slide during the timed presentation. Suggested handoffs are Sarah to Seifeldin after slide 4, Seifeldin to Mashael after slide 6, Mashael to Seifeldin after the demo, Seifeldin to Mashael after slide 10, and Mashael to Sarah for the conclusion. Adjust speaker allocation to the team's real contributions, not merely the suggested split.

## 2. Main slides, one at a time

All main slides retain the midterm's white, navy and light blue/pastel palette, Georgia and Aptos typography, numbered headings, Effat logo and visual identity. The original cover artwork is retained and reframed. Authored body text is at least 20 pt and titles at least 28 pt. Small citation footers, page numbers and text inside supplied images are exceptions; use the large captions and explain the detail aloud. The screenshots are the team's supplied application captures, not mockups or newly generated evidence.

### Slide 1 — EpiLoad

**Exact cover subtitle:** AI-Assisted Hospital Load Management & Inter-Hospital Coordination

**Exact slide content**

- Effat University; Effat College of Engineering; Department of Computer Science.
- EpiLoad supports patient urgency assessment, capacity forecasts and human-authorized referrals.
- Team members: Mashael Saeed, Sarah Elshiaty, Seifeldin Elshiaty.
- Supervisor: Dr. Naila Marir. CS4177 Senior Project II. Fall 2026. 17 December 2026.

**Edit from the midterm:** Retain the logo, original title/subtitle, exact midterm team names, hospital artwork and theme. Replace the midterm date and introduction. No separate agenda. The team specifically confirmed the midterm cover wording and date. Before submission, reconcile the differing report title and expanded Sarah name noted in the handover; the deck deliberately follows the team's confirmation.

**Visual and citation:** Original midterm cover art and university logo. No external factual statistic. Internal source: the midterm cover and handover.

**Say (0:25):** “EpiLoad is an academic decision-support prototype that brings together patient urgency assessment, seven-day hospital pressure forecasts and human-authorized referral coordination. We focus on the capacity pressures that can complicate patient transfers.”

### Slide 2 — Uneven hospital pressure complicates referrals

**Exact slide content**

- Outbreak surges can exceed local capacity.
- Teams need current capacity and future pressure estimates.
- Delayed patient flow threatens safety [1].
- Simulated network with uneven pressure.

**Edit:** Retain the midterm problem and motivation. Remove generic AI background and broad claims. Replace with a specific operational problem, affected hospital teams and the need for current and predicted capacity.

**Visual:** `01_MAIN_SLIDE_ASSETS/S02_network_overview.jpg`. Keep it large; the caption makes clear it is a simulated network. If a fresh capture is necessary, sign in with a regional coordinator role, open Network and capture the network map with pressure legend and a selected hospital card. Do not imply those hospital figures are actual hospital statistics.

**Citation:** [1] Franklin et al. (2022), scoping review of capacity command centers and patient flow/safety; [6] supplied v0.9.9 application capture.

**Say (0:55):** Explain why a hospital's total bed count is not its immediately usable capacity. During surges, patients and hospital teams may need to coordinate referrals when one facility is pressured. The screen illustrates uneven pressure in the synthetic seven-hospital network, not measured conditions in Jeddah.

### Slide 3 — Existing approaches motivate an integrated workflow

**Exact slide content**

| Existing approach | Established capability | EpiLoad’s focus |
|---|---|---|
| Capacity command centers [1] | Patient flow and capacity coordination | Advisory urgency plus future load in a simulated workflow |
| Saudi MOH unified referral platform [2] | Electronic referrals and hospital capability visibility | Forecast-aware ranking with explicit human approval |

Gap addressed here is integrated prediction and referral support.

**Edit:** Replace the broad midterm recap of existing work with this editable two-row comparison. Avoid claiming the reviewed platforms lack AI, forecasts or any capability that was not established by the sources. The gap is the scope EpiLoad addresses in the selected prototype, not a universal market absence or proven superiority.

**Visual:** Editable native PowerPoint table, using the midterm's navy table header and pale-blue rows.

**Citation:** [1] Franklin et al.; [2] Saudi Ministry of Health official launch announcement, May 2024.

**Say (0:55):** Capacity command centers help coordinate patient flow. The Saudi referral platform provides electronic referral and hospital capability visibility. Our research contribution is the integrated workflow combining the two evaluated prediction models with resource-based recommendation and accountable human approval in an academic prototype.

### Slide 4 — EpiLoad connects prediction and referral decisions

**Exact slide content**

- Patient triage. Predict recorded levels 1–5. Measure macro F1 and urgent recall.
- Hospital forecasts. Forecast ED, ICU and general ward occupancy for days 1–7. Measure MAE.
- Rule-based referral ranking. Filter eligible hospitals by current resources and rank feasible destinations.
- Human-authorized transfers. Verify transfer lifecycle, access rules and capacity consistency.

Two AI models with transparent rules and authorized clinical decisions.

**Edit:** Retain the objectives and modular approach from the midterm recap; replace obsolete 24/48/72-hour forecast scope with seven days. Remove “third AI model” language. The four cards provide measurable evaluation or functional verification criteria. No arbitrary target accuracy is invented.

**Visual:** Four editable theme-colored objective cards. No additional imagery needed.

**Citation:** [4–6] supplied selected model development reports, architecture and acceptance evidence.

**Say (0:55):** Introduce each objective and its test. Triage predicts recorded urgency levels, not a diagnosis. Forecasting estimates future departmental pressure. A separate eligibility and ranking algorithm uses operational constraints and model forecasts. Healthcare professionals retain decision authority. Handoff to methodology.

### Slide 5 — Iterative development and separate evaluations

**Exact slide content**

- Diagram: requirements and literature → data preparation and experiments → iterative system implementation → integration and evaluation; evidence-driven refinement.
- Research evaluation: NHAMCS triage encounters; New York retrospective hospital histories; simulated ED stress tests.
- Software evaluation: synthetic seven-hospital network; regression and role checks; integrated lifecycle tests.

**Edit:** Retain the iterative development approach from midterm methodology. Replace the previous methodology figure and old dataset-only narrative. Distinguish research model evaluation from software verification.

**Visual:** `01_MAIN_SLIDE_ASSETS/S05_methodology.png` (matching SVG supplied for future scalable editing). Keep it wide.

**Citation:** [4–6] reports and verification; team-created handover diagram.

**Say (0:55):** Describe the iterative workflow and evidence-driven refinements. Explain that real retrospective records were used for research and separate synthetic data for the local application, including ED simulated stress evaluation. Model comparisons use recorded outcomes or labels; regression and role checks verify software behaviour. No clinical users were recruited.

### Slide 6 — Two AI models inform human-controlled coordination

**Exact slide content:** The supplied architecture diagram is the primary content, with the title and source footer. ED means emergency department; ICU means intensive care unit.

**Edit:** Replace the old architecture with the supplied updated simplified architecture; keep the detailed four-layer version for slide 18. Do not add a third AI model or represent planned workflows as implemented.

**Visual:** `01_MAIN_SLIDE_ASSETS/S06_architecture.png` (SVG also provided).

**Citation:** [6] `IMPLEMENTATION_ARCHITECTURE.md` and team architecture.

**Say (0:55):** Follow data from role-based interfaces through the FastAPI backend to the service layer. Model 1 evaluates patient urgency, Model 2 forecasts departmental load, and resource and referral rules filter and rank eligible facilities. Keep current verified inventory separate from predicted occupancy. A modular backend supports consistent rules and audit trail while human authorization governs changes.

### Slide 7 — Working role-based implementation

**Exact slide content**

- Interface. React + TypeScript.
- Backend. Python + FastAPI.
- Persistence. SQLAlchemy + SQLite.
- Seven simulated hospitals; 15 representative personas.
- 9 general and 0 ICU admission-ready beds (simulated).

**Edit:** Condense the midterm technology stack, separate module screenshots and implementation slides into one clear representative screenshot and three technology cards. Keep detailed UI evidence for backup slides. Remove claims of live hospital integration.

**Visual:** `01_MAIN_SLIDE_ASSETS/S07_hospital_pressure.jpg`. If replaced, use `jed06-manager` → Home. Capture verified current general and ICU headroom together. The 9/0 caption applies to the supplied capture only; update it to the actual displayed values if a new capture is used.

**Citation:** [6] v0.9.9 implementation and representative desktop verification.

**Say (0:20):** React supports role-specific interfaces, FastAPI serves the Python model and transaction logic, and SQLite supports a reproducible local simulation through SQLAlchemy. Point at the admission-ready capacity, not just physical vacancies. Transition directly to the demo.

### Slide 8 — Demonstration of one synthetic patient journey

**Exact slide content**

1. Register and assess | Nurse and clinician
2. Check capacity and rank | Manager and coordinator
3. Accept and reserve | Receiving clinical and bed teams
4. Dispatch and hand over | Transport and receiving teams

Live or recorded demonstration using fictional data (1 min 40 s).

**Edit:** Replace the old midterm demonstration video with the new scenario plan. The slide honestly states that browser mutation rehearsal and completed journey capture are pending. Do not show the interim triage or transfer entry screen as proof of a completed journey.

**Visual:** Editable four-stage flow. No new fabricated screenshot or video. The team will add/run its actual short recording and present a completed state. The backup video must be saved locally, outside the presentation or embedded if tested.

**Citation:** [6] `FINAL_DEMONSTRATION.md` and supplied `FULL_REHEARSAL_PROTOCOL.md`.

**Capture and rehearsal instructions (only if needed):** Use the designated synthetic disposable SQLite demo copy. Never change an audit snapshot, use real patient details or share credentials.

- `jed06-manager` → Home, then Capacity forecast → General beds, ICU beds and Emergency department. Capture actual verified headroom and available seven-day forecast with input date. Existing screenshots are already suitable for slides 2, 7 and 16.
- `jed06-nurse` → Patients → Add patient → Emergency (triage now). Register a fictional patient using the provided rehearsal scenario. Run triage assessment; capture the actual advisory level, uncertainty/safety flags and fictional patient ID.
- `jed06-clinician` → generated patient → Clinician confirmation. Document the simulated review rationale. Admit and allocate only if policy permits. `jed06-charge-nurse` → Assignments → assign and publish. Do not override blocked capacity.
- `jed06-coordinator` → patient → Transfer review → Start transfer review. Nurse reassessment and clinician clearance must happen in the authorized roles. Capture eligible and excluded hospitals with ranking reasons; select an actually eligible destination and request transfer.
- Receiving `jedxx-clinician` → Transfers → Clinically accept. Permitted receiving coordinator/bed manager → Confirm bed and reserve. Capture reservation state; verify the origin bed has not been released.
- `jed06-dispatcher` → Transfers → Assign transport. Complete authorized preparation and physician recheck. `jed06-transport` → Confirm departure. Receiving `jedxx-coordinator` → verify fictional identifiers and handover → Confirm arrival. Capture completed handover and destination occupied/reservation update, with origin bed cleaning state. Do not force success if the workflow is blocked; rehearse a genuine allowed test case.

**Say (1:40):** Show one complete scenario, not every menu. Allocate roughly 25 seconds to triage and clinician confirmation, 25 seconds to current headroom/forecast and ranking, 25 seconds to acceptance and reservation, and 25 seconds to dispatch, arrival and updated state. For a recording, show actual outputs and clearly label synthetic data. Paused or speed-edited portions should remain honest and intelligible. If an action fails during a live demonstration, switch immediately to the genuine backup recording. Only remove the pending footer after the successful rehearsal and evidence capture.

### Slide 9 — Triage improves macro F1 and urgent recall

**Exact slide content:** The chart compares weighted logistic regression, balanced random forest and selected CatBoost plus complaint-text model. Selected exact Level 1 recall is only 19.42%. Clinical review remains essential.

| Model | Macro F1 | L1/L2 combined recall |
|---|---:|---:|
| Weighted logistic regression | 36.14% | 38.75% |
| Balanced random forest | 29.70% | 61.01% |
| Selected CatBoost + NLP | 42.22% | 69.38% |

**Edit:** Replace midterm dataset-statistics-only results with the actual selected model versus baselines. Move confusion matrix, expanded experiments and further metrics to slides 13–14. Retain the explicit L1 limitation.

**Visual:** `01_MAIN_SLIDE_ASSETS/S09_model1_results.png`.

**Citation:** [4] `Slide_model1_comparison.csv`, `verified_results.csv`, `verified_confusion.csv`, Model 1 Development Report Updated. NHAMCS 2022, 10,207 previously examined encounters, temporal benchmark, not independent clinical validation.

**Say (0:45):** Macro F1 balances class performance rather than letting common classes dominate. The selected CatBoost plus complaint-text model improves macro F1 from 36.14% and 29.70% to 42.22%, and combined L1/L2 recall reaches 69.38%. However, exact L1 recall is 19.42%, only 27 of 139 cases. The model is advisory and not a clinically validated triage replacement.

### Slide 10 — Forecast error falls against selected baselines

**Exact slide content:** Chart (daily mean absolute error, percentage points; lower is better).

| Evaluation cohort | Comparison MAE | Selected MAE |
|---|---:|---:|
| General proxy, NY retrospective | 6.36 | 5.49 |
| ICU, NY retrospective | 11.65 | 9.99 |
| ED, simulated stress | 15.63 | 13.55 |

145/145 backend passed. Desktop 961 pass, 0 fail, 1 review, 2 untested.

**Edit:** Replace dataset totals as the primary result with actual baseline comparisons. Retain software testing as a separately labelled bottom callout. Do not claim zero issues or clinical validation.

**Visual:** `01_MAIN_SLIDE_ASSETS/S10_model2_results.png`.

**Citation:** [5] `Slide_model2_comparison.csv`, `forecast_metrics.csv`, `ed_replay.csv`, Model 2 Development Report Updated; [6] separate archived regression and desktop verification evidence.

**Say (0:45):** Compared with persistence for the retrospective New York general and ICU cohorts, selected model MAE falls to 5.49 and 9.99 percentage points. In simulated ED stress, the stress-trained Ridge model improves on original Ridge to 13.55 points. These are different cohorts, not a comparison of department difficulty. General is an acute-care proxy. Separately, the archived 145 backend checks passed and the desktop audit recorded 961 passes, no failures, one review and two untested checks. The untested browser mutations still require rehearsal.

### Slide 11 — EpiLoad supports SDG 3 Target 3.d

**Exact slide content**

- Target 3.d [3]. Strengthen early warning, risk reduction and management of health risks.
- Concrete contribution. Seven-day departmental forecasts and a shared view of resources across seven simulated hospitals.
- 13.7% relative reduction in general proxy forecast MAE.
- 6.36 to 5.49 percentage points vs persistence [5].
- No measured reduction in waiting, congestion or mortality.

**Edit:** Add this required impact slide using the existing theme. Do not imply national deployment, measured hospital impact or patient outcome improvement.

**Visual:** One large 13.7% callout with the baseline and selected values, and two short explanatory blocks. Derived from (6.36 − 5.49) / 6.36 × 100.

**Citation:** [3] official United Nations Goal 3 Target 3.d; [5] model evaluation. The result is an offline proxy forecast error improvement, not a direct SDG indicator improvement.

**Say (0:30):** Target 3.d concerns strengthening capacity for early warning, risk reduction and health-risk management. EpiLoad's seven-day forecasts and shared view of simulated availability are relevant to preparedness and coordination. The 13.7% relative MAE improvement is an offline research result; no waiting-time, congestion or mortality benefit was measured.

### Slide 12 — An integrated prototype with defined limitations

**Exact slide content**

- 42.22% macro F1; 5.49 pp general-proxy MAE.
- Implemented. Two advisory AI models, rule-based referral workflow and role-controlled records.
- Limitations. Low exact L1 recall, proxy and simulated data, deferred workflows. No clinical validation.
- Future work. Independent clinical evaluation, real ED histories, agreed scope and secure integration.
- Authorized healthcare professionals retain control of clinical and transfer decisions.

**Edit:** Replace midterm unfinished next steps/timeline with an evidence-based conclusion and honest remaining scope. No standalone thank-you slide. Leave these results visible for questions.

**Visual:** Editable theme-colored cards and two metric callouts.

**Citation:** [4–6] selected model and software evidence.

**Say (0:30):** We implemented an integrated prototype, evaluated its two AI models against baselines and verified defined software behaviours. The research shows progress but exact L1 performance, proxy/ED simulation and the absence of clinical validation restrict deployment. Future work is independent validation, richer real data and secure integration. End on the key result.

## 3. Backup slides (do not present in the timed session)

| Slide and exact title | Content and change from midterm | Asset / source | Q&A use |
|---|---|---|---|
| 13. Model 1 results on the same 2022 benchmark | Editable comparison with weighted LR, balanced RF, selected CatBoost + NLP and expanded CatBoost. Accuracy, macro F1, urgent recall/precision and exact L1 recall; severe undertriage 2.29% (234/10,207). Replaces prior dataset-only evidence. | [4] `Slide_model1_comparison.csv` and Model 1 report | Selection trade-off, imbalance, class-specific results. |
| 14. Model 1 confusion matrix reveals rare-class errors | Confusion matrix; 139 true L1 and 27 exact L1 predictions. | [4] `02_BACKUP_ASSETS/APPENDIX_model1_confusion.png`, `verified_confusion.csv` | Why urgent recall and exact level 1 recall differ. |
| 15. Model 2 evaluation cohorts and forecast errors | Editable table: 15,412 general and 11,387 ICU NY retrospective windows; selected MAE and RMSE; separate simulated ED stress row. | [5] Model 2 report pp. 2–3 and `Slide_model2_comparison.csv` | Cohort sizes, persistence vs original Ridge, proxy limitation. |
| 16. Seven-day forecast interface evidence | Retain updated forecast screenshot rather than old forecast horizon. | [6] `02_BACKUP_ASSETS/08_ICU_forecast.jpg` | Interface evidence only, not proof of model performance. |
| 17. Verification covers defined software behaviors | 145/145 backend; 961 desktop pass, 0 fail, 1 review, 2 untested; 15 representative personas; 14/14 contrast pairs in fixture. | [6] regression log, desktop JSON, contrast JSON and acceptance | Difference between software verification, accessible contrast fixture and actual clinical usability. |
| 18. Detailed four-layer architecture | Updated detailed diagram, moved from main sequence. | [6] `02_BACKUP_ASSETS/04_architecture_updated_four_layers.png` | Role authorization, service layer, frozen models and transactional inventory. |
| 19. Role controls and verified operational inventory | Nursing workspace and bed inventory screenshots; staffed, clean and unreserved headroom. | [6] `10_nursing_workspace.jpg`, `APPENDIX_bed_inventory.jpg` | Current inventory vs forecast; role-scoped actions. |
| 20. Rules filter destinations before ranking | Updated transfer entry screen only; eligibility, ranking and human authorization. No completed transfer claimed. | [6] `S09_transfer_review_entry_ONLY.jpg` | Rule-based algorithm, constraints and safety. Replace with actual eligible-candidate/ranking capture only after rehearsal if useful. |
| 21. Datasets, implementation scope and future validation | 58,124 NHAMCS encounters; 37,422 train, 10,495 tuning/validation, 10,207 benchmark; 94,505 NY rows across 217 facilities; synthetic ED data; implemented/deferred distinction. | [4–6] reports and final acceptance | Provenance, temporal splits, external validation and technical limitations. |
| 22. References and evidence sources | Six numbered references with DOI, official sources and exact internal evidence. | [1–6] below | Source verification. |

## 4. Verified references and evidence

[1] B. J. Franklin et al., “Use of Hospital Capacity Command Centers to Improve Patient Flow and Safety: A Scoping Review,” *Journal of Patient Safety*, 18(6), e912–e921, 2022. DOI: [10.1097/PTS.0000000000000976](https://doi.org/10.1097/PTS.0000000000000976). Capacity command center and patient-flow context, not evidence that EpiLoad is superior.

[2] Saudi Ministry of Health, “Vice Minister Witnesses Launch of Medical Referral Center Unified Platform,” May 2024 (official news). [Official announcement](https://www.moh.gov.sa/en/ministry/mediacenter/news/pages/news-2024-05-21-001.aspx). Established electronic referral and hospital-capability visibility; do not infer missing functionality beyond what the source documents.

[3] United Nations, [Sustainable Development Goal 3](https://sdgs.un.org/goals/goal3), Target 3.d. Early warning, risk reduction and management of national and global health risks.

[4] EpiLoad Model 1 Development Report Updated and verified comparison/evaluation/confusion CSVs, NHAMCS 2018–2022. Team-supplied project evidence.

[5] EpiLoad Model 2 Development Report Updated, baseline comparison, `forecast_metrics.csv` and `ed_replay.csv`. Team-supplied project evidence.

[6] EpiLoad v0.9.9 final acceptance, architecture, requirements traceability, local build/regression and desktop handoff verification (15 December 2026), supplied app and handover. Team-supplied software evidence.

---

## 5. Official Final Presentation Review Prompt

**Review basis:** final slides 1–22 and PowerPoint speaker notes. No presumed live demonstration, actual delivery or independent clinical validation. Backup slides supplement questions, not the timed narrative. This review is an evidence-based rehearsal assessment, not an examiner's awarded grade.

### Part 1. Essential Content Evaluation

| Criterion | Rating | Evidence (slide number) | Reviewer comment |
|---|---|---|---|
| P1. Problem and motivation | Met | 2 | Specific capacity pressure and referral problem affecting hospital teams. The patient-flow safety claim is cited, and the simulated network is labelled. |
| P2. Existing solutions and gap | Met | 3 | Two established approaches and their documented capabilities motivate the integrated EpiLoad scope. The comparison avoids unsupported superiority or absent-feature claims. |
| P3. Proposed solution and contribution | Met | 4, 6 | Four measurable objectives distinguish the two AI models and rule-based ranking. The integrated workflow and human approval are clear. |
| P4. Methodology and design | Met | 5, 6, 18 and notes | The iterative workflow and separate research/software evaluations are shown. The architecture and notes explain modular services, inventory separation and human authorization. |
| P5. Implementation evidence | Partly met | 7, 8, 16, 19, 20 | Real application captures and named technologies show the prototype. Slide 8 explicitly says the browser mutation rehearsal and completed journey capture are pending. Slide 20 is entry evidence only. |
| P6. Evaluation and results | Met | 9, 10, 13–15, 17 | Both AI models have numerical results and explicit baselines with evaluation boundaries. Separate software tests are documented. Exact L1 weakness and limited browser coverage are not concealed. |
| P7. Impact and SDG contribution | Met | 11 | Target 3.d is named and concretely tied to seven-day forecasts and shared resource visibility. The 13.7% relative general-proxy MAE improvement is not presented as measured societal or clinical benefit. |
| P8. Strength of the project | Met | 4, 6–10, 13–18 | The strongest quality is the technically integrated research and software workflow supported by baseline evaluations. The most underused quality is demonstrable end-to-end browser evidence and real-world user validation. The latter has not been established. |
| P9. Honesty and consistency | Partly met | 1, 4, 8–12, 20–22 and cover notes | Claims distinguish implemented, tested and deferred work. Results use consistent model names and caveats. The midterm cover wording is team-confirmed, but the title and name discrepancy with the report remains to be reconciled. |
| P10. Time feasibility | Met | 1–12 and timed notes | Twelve main slides and a planned 9:30 with a two-minute implementation/demo block. The results and conclusion are scheduled before ten minutes. Actual rehearsal timing is not yet proven. |

### Part 2. Slide Design and Language Evaluation

| Criterion | Yes / No | Identified issues |
|---|---|---|
| D1. Text density | Yes | No materially overloaded main slide. Slides 4, 5, 11 and 12 use grouped short phrases rather than paragraphs. Backup slides 13, 15, 21 and 22 intentionally carry more detail for questions rather than timed delivery. |
| D2. One message per slide | Yes | Main titles state their intended message. Slide 10's bottom software verification result is separate from the forecast chart, not another AI result. |
| D3. Figures and tables | No | Slides 2 and 7 contain authentic UI screenshots whose smaller embedded labels may not be readable from the back of the room, even though their main captions are large. Slide 18's detailed four-layer architecture is dense and belongs in backup. Test projector legibility and use focus or zoom if necessary. Model charts show comparative values and units. |
| D4. Tone, grammar and spelling | Yes | No material tone, spelling or grammar issue identified in authored slides. The language repeatedly qualifies the prototype, simulation and evaluation limits. |
| D5. Dashes and colons | Yes | No dash or colon within a running authored sentence was identified. Compound-word hyphens, source-footnote labels, technical notation, references and titles are not treated as violations. Embedded application screenshots are not rewritten. |
| D6. Citations | Yes | Slides 2, 3 and 11 cite the external claims where they appear. Slides 4–10 and 12 cite team evidence. Slide 22 contains the source list. The three external references were checked; internal results are verified against supplied materials, not independently reproduced. |

### Part 3. Overall Evaluation

**3.1 Overall judgment: Needs targeted revision**

The essential story is clear and the timing is feasible on paper. The largest remaining weakness is evidence of an actual end-to-end browser demonstration. This is not a missing model-result slide. The user-confirmed midterm cover and report discrepancy also require a final consistency check.

**3.2 Three priority improvements (ranked)**

1. Complete and record the genuine synthetic patient journey on slide 8. The entry screen and desktop audit do not establish browser mutation execution. Rehearse the full transfer under authorized roles, retain actual end-state evidence and prepare the local backup recording. Verify the 1:40 demo and only then remove the pending caveat.
2. Reconcile the cover with the final report before submission. The team requested the exact midterm subtitle and names, and those are present. The handover indicated a differing report title and expanded teammate name. Check the official report and supervisor's required naming rather than silently changing either file.
3. Check projection of the supplied screenshot and diagram labels, especially slides 2, 7 and 18. Small embedded text can be hard to read even though the captions are large. Use projector inspection and temporarily zoom the relevant detail or enlarge the supplied screenshot focus if needed. Avoid spending time redesigning or manually recapturing the rest.

### Part 4. Likely Examiner Questions

1. Why was the selected triage model preferred to the expanded CatBoost variant and the balanced random forest when exact Level 1 recall remains low?
2. How do the retrospective general proxy and ICU forecasting evaluations differ from simulated ED stress, and how far can the results generalize to actual Saudi hospitals?
3. How does the referral ranking algorithm reject an ineligible hospital, and which human approvals must occur before a patient is transferred?
4. Which software behaviours did the regression and desktop tests verify, and what does the final browser demonstration still need to establish?
5. How does the forecast improvement relate to SDG 3 Target 3.d, and what evidence would establish an actual patient or hospital benefit?

### Part 5. Final Feedback to the Team

The presentation provides a logical account of a specific hospital coordination problem, a distinctive integrated prototype and evidence from both AI models. The baseline comparisons and the explicit Level 1 limitation improve the strength of the evaluation. The supplied architecture and application captures communicate the technical contribution without claiming clinical deployment. The most important outstanding task is to demonstrate a complete synthetic patient journey in the browser and retain a genuine backup recording. Check that the cover agrees with the submitted report, test screenshot readability on the projector and rehearse all transitions. Aim to conclude at nine minutes and thirty seconds without relying on backup slides.

## 6. Grading rubric alignment

| Grading criterion | Evidence-based assessment | Before the presentation |
|---|---|---|
| Content mastery | Strong on problem, gap, two-model contribution, evaluation, SDG and limitations. The deck addresses the supervisor's midterm criticism about reporting dataset sizes instead of performance. | Every team member should explain the baseline, data provenance, rare-class errors, proxy and simulated data, and ranking logic. |
| Project demonstration | Partially evidenced. Existing screenshots and documented software verification support implementation, but the live browser lifecycle is not yet observed. | Complete the real synthetic journey and backup recording. Show workflow changes and authorized approvals. |
| Delivery and communication | A feasible 9:30 plan with a two-minute implementation/demo block and assigned speaking cues. Actual fluency, transitions, teamwork and time cannot be graded without rehearsal. | Two full timed rehearsals and one five-minute questioning practice. Keep answers short and evidence-based. |
| Visual presentation | Original branding and layout identity retained, with concise authored text, readable comparisons and supplied figures. Small embedded UI/diagram labels remain a projection risk. | Check projected slides and captions. Use backup only when requested. |

No numeric final grade is assigned. The team's midterm score of 88% is historical, not a prediction of the final assessment.

## 7. Rehearsal and final submission checklist

- [ ] Confirm official cover title, exact team names, course code and report consistency with the submitted report.
- [ ] Complete genuine synthetic journey from registration through arrival, and capture actual state changes.
- [ ] Record and test a local backup demo; update the pending note only after completion.
- [ ] Rehearse twice with timer. Start results by 7:00, SDG by 8:30 and conclusion by 9:00. Finish by 9:30.
- [ ] Confirm all speakers and transitions. All three should be ready to explain the whole project.
- [ ] Practice five likely examiner questions. Give a direct answer, cite a metric or design reason, and stop within roughly 45 seconds.
- [ ] Check projector readability of supplied screenshot/chart/diagram labels and verify the PPTX on the presentation laptop.
- [ ] Close notifications, preload demo/login contexts without showing credentials, check adapter/internet and local recording.
- [ ] Carry matching PPTX and PDF on laptop and USB drive. Export both again if the team changes the presentation after this handover.
- [ ] Submit the identical presentation version to Blackboard by the supervisor's deadline.

