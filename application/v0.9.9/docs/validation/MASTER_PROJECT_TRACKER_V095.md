# EpiLoad master project tracker — v0.9.5 (13 December 2026)
Status definitions: **verified** = actual executed test in stated environment; **implemented** = source present, not all behavior verified; **blocked/open** = unmet release gate. This file supersedes earlier tracker. See `docs/validation/` for detail.

| Component | Actual state / evidence | Remaining requirements |
|---|---|---|
| Dataset 1 | Retained research and model artifacts | Full raw input/notebook inventory, reproduction and distribution audit |
| Dataset 2 | Retained research and model artifacts | Full raw input/notebook inventory; local validation outside academic scope |
| Dataset 3 | ED and inpatient integration backend-tested on SQLite | Existing shortage and stale-capacity rules tested in small synthetic fixture; full outbreak scenarios and PostgreSQL pending |
| Model 1 | Frozen artifact; API/direct five-level score parity on two unit variants | Complete boundary and shift audit; no clinical validation |
| Model 2 General, ICU | Frozen; reference parity all seven sites; stale cache rejection verified | PostgreSQL and browser, chronology boundary tests |
| Model 2 ED | Frozen; reference parity all seven sites; warnings disabled | Surge stress, NEDOCS inputs and policy scope review |
| Recommendation | Existing rule-based algorithm retained; SQLite feasibility/conflict regressions | PostgreSQL concurrent requests and expert validation |
| Backend | v0.9.4: 116 tests recorded; v0.9.5: isolated migrated API smoke passed; full suite timed out | Open high-priority defect register |
| Frontend | Cleaning controls and messaging adjusted; 29 source files syntax parsed | npm build/typecheck/browser UI/accessibility blocked |
| Staff / accounts | Existing roles and employee relationships; admission permission corrected | 15-minute HTTP inactivity implemented/tested; remaining full route audit, human idle with polling, unique secrets, SRS role scope |
| Patient workflows | Backend lifecycle and ED paths tested | Discharge/transfer cleaning now shared; minimal discharge/authorization test passed; full workflow rerun and expert review |
| Coordination | SQLite transfer lifecycle, redaction, rejects and constraints tested | Full privacy audit and actual concurrent PostgreSQL testing |
| Testing | Historical v0.9.4 116 tests and parity; v0.9.5 minimal API + migration checks passed; 73 unchanged | Browser E2E, PG, load, security, backup and recovery, Windows |
| Deployment | Private Compose overlay, startup guard, instructions | Build/run infrastructure, TLS, isolation, monitoring, restore, security |
| Expert evaluation | Draft task pack, no actual feedback | Recover teammate notes; approval and genuine participants |
| Report and UML | Original SRS, architecture, Phase 1 recovered and packaged | Synchronize after scope confirmation and technical validation |
| Presentation/demo | Existing brand/launcher and prior materials retained | Actual browser screenshots, recorded walkthrough, scripts after fixes |

Release decision: NOT ready for public deployment or clinical use. Do not select a provider as if all release gates are closed. Private synthetic hosting can be reconsidered after all relevant demo gates pass; wider access requires additional security review. See `docs/validation/DEFECT_REGISTER.md`.
