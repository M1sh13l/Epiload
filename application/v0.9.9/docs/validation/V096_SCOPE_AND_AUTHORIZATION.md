# v0.9.6 — Secure Integrated Healthcare Workflows, security increment
14 December 2026. Local synthetic test candidate, not a clinical or hosting release.

## Baseline and evidence
The source is the recovered v0.9.5 ZIP. The original SRS, Assignment 3 architecture, Phase 1 report, model reports, metrics and original model directories are retained. No laptop filesystem or post-download local patches were available. Prior conversation and file retrieval did not recover Mashael's actual consultation transcript; no conclusions are attributed to her or a hospital professional. Original project scope remains advisory triage, ED/ICU/general capacity, isolation and regional coordination. All facility operational data are simulated. The original study also emphasized privacy-aware aggregated coordination: transfer-specific disclosures here are prototype assumptions to validate with the supervisor and clinicians.

## Requirements classification
| Area | Classification | v0.9.6 state / acceptance gate |
|---|---|---|
| Login by username, employee number, work email; linked employee IDs | Already implemented | Retained account and staff validation. No new occupational roles or real identity verification. Test account lifecycle and privileges before hosting. |
| Staff nurse relationship for inpatient charts, clinical actions and generic patient detail | Mandatory correction | Implemented; direct API deny for unrelated bedside nurse; unit overview restricted; unassigned patient claim checks existing assignment under hospital lock. Shared ED and leadership coverage retained as prototype policy. Test delegation and discharge/history across all routes next. |
| Manager/coordinator clinical disclosure | Mandatory correction | Patient summary allowlist, no ID-document search, restricted assessments, own-hospital allocations; coordination still retains necessary internal case and MRN, confirmed urgency, explicit referral information exchange. Other endpoints require audit. |
| Transport task ownership | Mandatory correction | Not completed. Trip has free-text crew, not a stable authorized employee relationship. Must add explicit task/crew membership with assignment revocation, test actor-specific visibility/action and migrate; no claim of assigned-only access. |
| Audit access | Mandatory correction | Event metadata returned; entity and narrative withheld. Database evidence retained. Separate governance role, scope and clinical/security audit separation remain open. |
| Genuine inactivity | Mandatory correction | Normal requests no longer renew. Browser trusted visible interaction calls dedicated endpoint at most every 30 seconds. Server still enforces idle and absolute deadlines; cannot prove human presence cryptographically. Browser lock/logout and multiple-tab timing require live testing. |
| Login rate limiter | Partially implemented | Per-IP process memory and account failure lock exist. Shared durable limiter, trusted proxy rules and multi-worker validation mandatory before public hosting. |
| Physician rank and clinical privileges | Mandatory correction before expanded clinical deployment | Existing physician positions share privileges. No arbitrary claims about SCFHS-specific authority. Define explicit institution-granted privileges and supervision, validate with experts. |
| Diagnostic order completion | Mandatory correction | Generic completion restricted to nursing tasks. Lab/imaging acknowledgment still permitted. Full order-specimen-result validation/release/correction workflow is NOT implemented; prior seeded results remain. |
| Admission clerk, ED triage persona | Justified enhancement / SRS role reconciliation | Existing registration/triage shared among nurse and clinician roles; dedicated workspaces not activated. Design registration-only permissions and ED assignment scope. |
| Pharmacy, radiology, laboratory, IPC | Justified enhancement / lab is original SRS requirement | Planned personas retained. Do not create disconnected pages; only task-specific order, result, dispense or isolation workflows. Full LIS/PACS/pharmacy inventory not in scope. |
| Housekeeping, IT, governance | Justified enhancement | Cleaning exists through bed manager; narrow cleaning-only capability can be delegated later. Existing administrator is not a clinical decision-maker. Separate technical and privacy audit roles planned, not implemented. |
| Outbreak isolation, resource pressure, redistribution | Partially implemented | Existing shortage rules, separate ED/ICU/general and isolation feasibility retained. Full scenario stress and infection-control workspace not implemented. NEDOCS unavailable without required coherent inputs. |
| Recommendation and transfer state machine | Already implemented / further security mandatory | Existing eligibility and ranking unchanged; data minimization added. Clinical vs operational acceptance retained. Consent, assignment-specific handover, concurrency, cancellation and recovery need further tests. |
| Model artifacts and research | Already implemented | Byte comparison with prior ZIP; no retraining. Existing parity evidence retained; new run status in evidence. Dataset 3 not training data. |
| Future external exchange | Future extension | No real connection or FHIR conformance. See INTEGRATION_DESIGN_V096.md. |
| UI and release | Partially implemented | Changes to existing screens; syntax check not production build. Actual laptop browser, PostgreSQL, concurrency, load, backup/restore, shared rate limiter and expert evaluation pending. |

## Role and purpose decisions
The generated `docs/phase2/PERMISSION_MATRIX.md` lists registry permissions (not full effective authorization); scope checks in access_policy.py and route handlers further restrict them. There are 10 account categories, 15 active personas and six planned personas. Occupational titles and privileges vary by hospital. The following groups are the proposed professional responsibility allocation, not verification of an institution's policy.

| Responsibility group | Existing / proposed | Appropriate scope and prohibited actions |
|---|---|---|
| Admission clerk / triage nurse | planned distinct persona; existing registration/triage by clinical accounts | clerk demographics and arrival, no urgency confirmation; triage nurse observations and advisory Model 1, no physician admission approval |
| Bedside / charge / head nurse / DON | four active nursing personas | assigned inpatient care vs unit allocation/leadership vs hospital nursing oversight; no prescribing, physician acceptance or transfer decision |
| Resident / specialist / consultant; ED and ICU specialties | three physician personas, departmental distinctions | assess, confirm, order, admit/discharge according to authorized privileges; actual supervision and specialty privileges must be defined, not inferred from title |
| Lab, imaging, pharmacy | planned | assigned order and necessary encounter identifiers only; separate collection, entry, validation/release and corrections; reporting by appropriately credentialed practitioner, not generic technician or nurse |
| IPC / public health | planned IPC; public health extension | isolation availability, aggregated infection indicators, authorized incident records; no invented diagnosis or epidemic predictions |
| Bed manager / housekeeping | active bed manager; housekeeping future narrow role | bed and cleaning status, reservations with approval; housekeeping no chart or clinical authorization |
| Referral coordinator / manager / resource officer | active | capacity and transfer task information; no unrelated detailed chart, no clinical acceptance by coordinator/manager; minimum necessary identity for explicit handover |
| Dispatcher / transport | active | fleet and task status; assigned medical crew handover only (assignment enforcement remains mandatory); no independent clinical acceptance |
| Regional command / public health personnel | regional active; wider surveillance extension | aggregate network status and referral metadata; no patient chart |
| IT / admin / privacy governance | admin active; separation future | account and configuration governance, no clinical decision authority; privacy auditing requires separately authorized access |

## Professional references (not evidence of compliance)
- OWASP Authorization: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html — deny by default; validate on every request.
- OWASP Session Management: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html — server-side timeouts and session lifecycle.
- SDAIA PDPL knowledge center: https://dgp.sdaia.gov.sa/ — minimum necessary health-data processing; real deployment requires formal review.
- Saudi MOH unified referral platform: https://www.moh.gov.sa/en/ministry/mediacenter/news/pages/news-2024-05-21-001.aspx — referral and bed/specialty/personnel capacity coordination.
- SCFHS professional classification: https://scfhs.org.sa/en/professional-classification-requirements — professional credential verification is distinct from application role labels.
- CBAHI national accreditation agency: https://my.gov.sa/en/agencies/17981 — quality and patient safety standards; no accreditation claim.
- HL7 diagnostic module: https://www.hl7.org/fhir/diagnostics-module.html — ServiceRequest, Observation and DiagnosticReport relationships; no conformance claim.
- NPHIES clinical standards: https://nphies.atlassian.net/wiki/spaces/NPHIES/pages/20545759/NPHIES-CS%2BStandards — relevant standards and privacy context; no integration or insurance claims implemented.
