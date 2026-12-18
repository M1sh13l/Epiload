# EpiLoad master project tracker — v0.9.4 (12 December 2026)
Status definitions: **verified** = actual executed test in stated environment; **implemented** = source present, not all behavior verified; **blocked/open** = unmet release gate. This file supersedes earlier tracker. See `docs/validation/` for detail.

| Component | Actual state / evidence | Remaining requirements |
|---|---|---|
| Dataset 1 | Retained research and model artifacts | Full raw input/notebook inventory, reproduction and distribution audit |
| Dataset 2 | Retained research and model artifacts | Full raw input/notebook inventory; local validation outside academic scope |
| Dataset 3 | ED and inpatient integration backend-tested on SQLite | Full outbreak scenario stress and PostgreSQL reconciliation |
| Model 1 | Frozen artifact; API/direct five-level score parity on two unit variants | Complete boundary and shift audit; no clinical validation |
| Model 2 General, ICU | Frozen; reference parity all seven sites; stale cache rejection verified | PostgreSQL and browser, chronology boundary tests |
| Model 2 ED | Frozen; reference parity all seven sites; warnings disabled | Surge stress, NEDOCS inputs and policy scope review |
| Recommendation | Existing rule-based algorithm retained; SQLite feasibility/conflict regressions | PostgreSQL concurrent requests and expert validation |
| Backend | 116 tests passed in SQLite (final full run) | Open high-priority defect register |
| Frontend | Changed admission permission, demo forms/banner; syntax parser 29 files | npm build/typecheck/browser UI/accessibility blocked |
| Staff / accounts | Existing roles and employee relationships; admission permission corrected | Full route read audit, idle expiry, unique secret policies, missing SRS roles scope |
| Patient workflows | Backend lifecycle and ED paths tested | Bed cleaning discharge gap; role verification and exceptions with experts |
| Coordination | SQLite transfer lifecycle, redaction, rejects and constraints tested | Full privacy audit and actual concurrent PostgreSQL testing |
| Testing | 109 baseline; 116 modified; model parity; artifact integrity | Browser E2E, PG, load, security, backup and recovery, Windows |
| Deployment | Private Compose overlay, startup guard, instructions | Build/run infrastructure, TLS, isolation, monitoring, restore, security |
| Expert evaluation | Draft task pack, no actual feedback | Recover teammate notes; approval and genuine participants |
| Report and UML | Original SRS, architecture, Phase 1 recovered and packaged | Synchronize after scope confirmation and technical validation |
| Presentation/demo | Existing brand/launcher and prior materials retained | Actual browser screenshots, recorded walkthrough, scripts after fixes |

Release decision: NOT ready for public deployment or clinical use. Do not select a provider as if all release gates are closed. Private synthetic hosting can be reconsidered after all relevant demo gates pass; wider access requires additional security review. See `docs/validation/DEFECT_REGISTER.md`.
