# EpiLoad v0.9.4 — workflow and requirements audit
12 December 2026 | Academic synthetic-data prototype | No clinical endorsement

Basis: original SRS, Assignment 3 and Phase 1 report recovered in `../original_requirements/`; actual v0.9.3 and v0.9.4 implementation and test evidence. No teammate consultation transcript or original interview records were recovered; do not attribute requirements to hospital personnel without obtaining those records. The Phase 1 architecture supersedes some broader SRS ambitions only where supervisor agreement is recorded; scope differences below require confirmation, not silent deletion.

## Traceability matrix
| Original requirement / workflow | Source basis | Implemented and verified | Remaining / consultation |
|---|---|---|---|
| FR-REG, FR-CLN: registration, triage and ED encounter | SRS; FHIR Encounter; hospital intake | ED encounter state, queue and slot ledger; register, reassess, admit, leave before treatment, discharge; backend tests | Dedicated clerk not implemented; verify registration roles, prioritization, ED boarding, cleaning and pediatric scope with experts |
| FR-AI, FR-REC: human review, failure and overrides | SRS; DECIDE-AI | Model 1 API parity, clinician confirmation; admission now physician-only and no automatic-review bypass | No clinical validation; review nurse triage authority and model escalation workflow; validate missing-feature and vital-sign range policy against local practice |
| FR-CAP: separate ED, ward, ICU load | SRS, architecture, WHO checklist | Separate treatment spaces/inpatient beds, simulated histories, capacity tests | NEDOCS cannot be computed honestly from available measures (including boarding and wait duration); no automated ED warnings; discharge cleaning gap; verify isolation bed availability in actual workflow |
| FR-PRD: hospital-specific daily predictions | SRS, architecture | All seven hospitals x three branches reference parity; stale inpatient forecast suppressed | External/local validation, ED warning policy, staff interpretation, chronological edge cases beyond current tests |
| FR-TRF-03/04/05: feasibility, coordinator review, receiving acceptance and reservation | SRS; Saudi MOH referral platform and Ehalati; FHIR ServiceRequest | Clinical review, mandatory constraints before scoring, receiver clinical acceptance, reservation, recheck, transport, handover and arrival; tests for rejected requests and resource conflicts | Validate actual responsibility split, cancellation/escalation and handover details with hospital professionals; simultaneous PostgreSQL reservations not executed |
| FR-OUT / FR-RES: outbreak pressures and redistribution | SRS; WHO hospital emergency response | Simulated occupancy, staffing, isolation/ventilator feasibility, resource constraints, transfer workflow | No epidemic surveillance, geographical hotspot inference, medication stock redistribution or validated outbreak surge prediction; obtain scope decision; dedicated sustained-surge stress scenarios not run |
| FR-AUTH, NFR-SEC, NFR-PRI | SRS; OWASP, PDPL | Account roles, employee linkage, hospital/unit permissions, transfer list redaction, registration identity guard in hosted mode | Regional case metadata remains visible; audit metadata/read disclosure review; historical/outpatient ACL, 15-minute inactivity, unique hosted-user secrets, free text, security assessment |
| NFR-SCA-01 | SRS | Seven-hospital synthetic dataset | 50 hospitals/500 users target not demonstrated; load tests and actual deployment verification outstanding |

## Role responsibility mapping (existing roles)
| Role / persona | Scope and intended work | Clinical authority / limits |
|---|---|---|
| Nurse, charge nurse, head nurse, director | Assignment and unit/leadership views, observations and triage inputs | No physician admission or transfer clearance; bedside defaults assigned; coverage permitted per unit policy |
| Physician (resident/specialist/consultant) | Review urgency, assess, admit/discharge and transfer suitability | Clinical decisions; consultant broader coverage; exact privilege levels need hospital confirmation |
| Hospital manager | Operational load, resources, staffing and forecasts | Does not replace physician judgement |
| Transfer coordinator | Referral request, review routing, resource coordination, acceptance workflow | No independent clinical approval; receiving physician acceptance required |
| Bed manager | Bed board, cleaning and allocation tasks | Capacity confirmation; no clinical decision |
| Resource officer | Equipment/resource transfer preparation | No independent clinical clearance |
| Ambulance dispatcher | Assign crew/vehicle | No independent clinical clearance |
| Transport team | Assigned transport tasks and handover | No network-wide chart access by default; verify specific data scope |
| Regional coordinator | Network pressure and coordination | Case-level operational records, no patient identity/clinical narrative in shared list; not strict aggregate-only access |
| System administrator | Account and operational configuration | Does not confer clinical authority; needs further audit of all record routes |

SRS-only personas (admission clerk, pharmacist, lab technician, outbreak analyst, supply-chain manager, IT officer, health authority) are not separately implemented; some operational responsibilities map to existing roles, others genuinely missing. Do not present those as working modules. Saudi institutional practices vary; role map is a prototype policy pending review, not a hospital SOP.

## External references and application
- Saudi MOH, [Unified Medical Referral Center platform, 21 May 2024](https://www.moh.gov.sa/en/ministry/mediacenter/news/pages/news-2024-05-21-001.aspx): facility specialty, personnel and beds inform referrals. [Ehalati FAQ](https://www.moh.gov.sa/en/ministry/structure/programs/referral/pages/faq.aspx): medical coordination departments. EpiLoad does not integrate with Ehalati.
- [HL7 FHIR Encounter](https://hl7.org/fhir/encounter.html) and [ServiceRequest](https://hl7.org/fhir/servicerequest.html): model encounters and requested services separately. Not a FHIR implementation or certification.
- [WHO Hospital emergency response checklist](https://www.who.int/publications/i/item/hospital-emergency-response-checklist): surge capacity, continuity, human resources, logistics, communication, infection prevention. Not a source for universal numerical thresholds.
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html): deny by default and verify permissions for each request.
- [DECIDE-AI](https://www.bmj.com/content/377/bmj-2022-070904), 2022: early-stage live clinical evaluation reporting, human factors and safety. Our proposed simulated expert evaluation is not live clinical evaluation.
- [SDAIA data governance portal](https://dgp.sdaia.gov.sa/) and [SFDA AI/ML device guidance](https://www.sfda.gov.sa/en/guide/guidance-artificial-intelligence-and-machine-learning-aiml-enabled-medical-devices-mds-%E2%80%93-g010): actual health-data processing and clinical intended use require separate legal/regulatory/ethical review. No compliance or approval claim. Obtain applicable CBAHI standards and local hospital SOPs with authorized experts; public consultation texts do not establish accreditation.
