> **Integration candidate v0.9.1:** This file preserves the original v0.9.0 documentation. For changed model selection, availability, clinical confirmation, ED scope, diversion, launch and new test results, read [INTEGRATION_README.md](INTEGRATION_README.md).

# EpiLoad Platform v0.7: verification (2026-12-02)

## v0.7 results
| Check | Result |
|---|---|
| Backend tests, PostgreSQL and SQLite | **53/53** each (45 previous + 8 new) |
| Real-browser E2E (PostgreSQL and SQLite) | **44/44 steps** each, 0 JS errors, 0 HTTP 5xx |
| Migration 0006 | upgrade/downgrade/upgrade on PostgreSQL (no drift) and SQLite |
| Model 1 on the 7,470 seed records | 7,470 results, 0 errors. Suggested levels: L1 21, L2 333, L3 3,556, L4 1,327, L5 2,233. Safety-screen actions: routine 1,844, review required 3,047, priority review 2,579 |

The Model 1 counts describe what the frozen model output on these records; they are not an accuracy measurement.

---


## v0.6 results
| Check | Result |
|---|---|
| Backend tests, PostgreSQL | **45/45** (39 previous with 2 updated, + 6 new: leadership positions, charge-nurse assignments, promotion rules, physician attending + care plan with recurring task, outpatient clinic flow, transfer handover + pressure band) |
| Backend tests, SQLite | **45/45** |
| Real-browser E2E (PostgreSQL and SQLite) | **43/43 steps** each, 0 JS errors, 0 HTTP 5xx |
| Migration 0005 | upgrade/downgrade/upgrade on PostgreSQL (no drift) and SQLite |

Updated tests: nurse schedule/staff actions are now approved by nursing leadership instead of the hospital manager; the
hospital-isolation test now allows the Model 3 score and the forecast pressure band (raw occupancy, staffing and the exact
forecast peak of other hospitals are still not shared). These are software test counts, not model accuracy.

---


## v0.5 results
| Check | Result |
|---|---|
| Backend tests, PostgreSQL | **39/39** (33 previous, 3 adjusted, + 6 new: identifier/obstetric registration rules, pregnancy medicine block + justification, DAR/SOAP notes with incident, care-team messages and acknowledgement, roster balance and rest rules, explained clearance block) |
| Backend tests, SQLite | **39/39** |
| Real-browser E2E (PostgreSQL and SQLite) | **39/39 steps** each, 0 JS errors, 0 HTTP 5xx |
| Migration 0004 | upgrade/downgrade/upgrade on PostgreSQL (no drift) and SQLite |

Adjusted tests: the medication test no longer depends on the time of day; registration now validates the ID again (by type) as requested;
the ID-duplicate test passes the ID type explicitly. These are software test counts, not model accuracy.

---


## v0.4 results
| Check | Result |
|---|---|
| Backend tests, PostgreSQL | **33/33** (25 previous, 2 updated for the v0.4 behaviour changes, + 8 new: staff identities and name changes reaching the sign-in account, sign-in by staff ID / e-mail, activation pending → manager approval with hospital scoping, forgot-password → temporary password, roster / on-call / day-off approval / shift swap / withdrawal, today's roster change updating staffed capacity, education-day booking and cancellation, registration without national ID) |
| Backend tests, SQLite | **33/33** |
| Real-browser E2E (live server, PostgreSQL and SQLite) | **37/37 steps** on each, 0 JS errors, 0 HTTP 5xx (adds whole-unit ICU view, roster, day-off request, on-call, education booking, profile, manager approval, unit roster, account activation and approval, e-mail sign-in) |
| Migration 0003 | upgrade/downgrade/upgrade on PostgreSQL with no model drift; upgrade on SQLite; a database seeded by v0.3.1 upgraded and backfilled |
| Frozen artifacts | 51/51 SHA-256 verified at start-up |

Updated tests: the v0.3.1 test that a nurse could *not* open the ICU under "Whole unit" now asserts the opposite, as
requested; the test that rejected a national ID with a bad check digit now asserts the ID is optional and unchecked.
These are software test counts, not model accuracy.

---


## v0.3 results
| Check | Result |
|---|---|
| Backend tests, PostgreSQL | **25/25** (18 previous + 7 new: NEWS2 reference values, real-source patients with no record reused, shift board scoping, vitals → NEWS2 alert, medication administration incl. duplicate/hold rules, orders/labs/I&O and allergy block, admission → nurse assignment and **immediate overload alert without a scheduler tick**, discharge stops medications) |
| Backend tests, SQLite | **25/25** |
| Real-browser E2E (live PostgreSQL server) | **26/26 steps**, 0 JS errors, 0 HTTP 5xx (adds nurse board, recording vitals, giving a due dose, full-identity registration) |
| Frozen artifacts | 51/51 unchanged |
| Seed | 1,853 admitted + 36 waiting patients from 7,470 cleaned NHAMCS 2022 adult test-split visits; about 9 s on SQLite |

Data cleaning applied to the NHAMCS seed file: adults only; complete vital signs and complaint; plausible ranges (HR 35–190,
SBP 70–240, DBP 30–140 and below SBP, RR 8–45, SpO₂ ≥ 80, temperature 34–41.5 °C); 10 rows removed where SpO₂ < 90 equalled the
heart rate (suspected transcription error).

Bug found and fixed during v0.3: on SQLite, timestamps carrying the Riyadh time zone were stored as wall-clock digits and read
back as UTC (3-hour shift). All timestamps now pass through a UTC column type. PostgreSQL was not affected.

---
## v0.2 record

Environment: Linux, Python 3.13.18, PostgreSQL 16.15, Node 22, Chromium 1243 (headless). **Not yet run on the user's Mac.**

## Results
| Check | Result |
|---|---|
| Frozen research artifacts (SHA-256 vs manifest) | **51/51 unchanged**; also checked automatically at every start-up |
| Backend integration tests on **PostgreSQL** (`backend/tests`) | **18/18 pass** (incl. hospital data isolation) |
| Same tests on **SQLite** | **18/18 pass** |
| Real-browser E2E, live server on PostgreSQL (`tests/e2e_browser.py`) | **24/24 steps**, 0 JavaScript errors, 0 HTTP 5xx (run with `EPILOAD_LOGIN_RATE_PER_MINUTE=500`; the default limit of 20 sign-ins/min/IP correctly blocks back-to-back automated runs) (`tests/e2e_result.log`, `screenshots/`) |
| TypeScript strict type-check + production build | Pass (JS 351 kB / 109 kB gzipped) |
| `run_mac.sh` from a clean copy (no env vars) | Venv created, pinned packages installed, started on SQLite, credentials file created with mode 600, `/api/health` OK. Tested on Linux, not macOS |
| Docker image / docker-compose | **Not tested**: no Docker daemon in the build environment |

What the 17 tests assert:
- seed equals research E002 counts for JED02–05
- Model 2 output and model types; alert deduplication
- authentication, lockout, forced password change, deactivation
- cross-hospital and role isolation; managers can't see raw intake
- full lifecycle with **exact inventory deltas** at each step
- ICU + ventilator + isolation transfer: reserve → assign → release
- decline → alternative destination; clinical hold; reassessment cancels a request; accepted transfer blocks reassessment
- safety gate (immediate escalation blocks clearance) and malformed-input 422s
- seed-census discharge releases bed and ventilator
- reservation expiry releases bed, ventilator and ambulance
- **parallel last-bed race: exactly one acceptance succeeds** (PostgreSQL row locks)
- staff shortage → actual critical alert **with Model 2 forced to fail**
- staleness blocking and verification
- snapshot roll-over carry-forward
- admin creates a hospital (routes estimated, forecast unavailable until 14 days, ranked after forecast-available hospitals; deactivation removes it from ranking)
- settings and audit scoping

## Issues found and fixed during the build
1. The frozen Model 1 rejects non-`DEMO-` identifiers. The platform now passes a `DEMO-` alias; frozen code is untouched.
2. Seed used 96 nurses for King Fahd general instead of the research roster's 98. It now uses the research count. Staffed beds were unaffected (480 both ways, capped by physical beds).
3. An expired reservation detected during a user action was rolled back together with the error. The release is now committed before the error is returned.
4. The coordinator's Transfers page opened on Incoming only and hid their own outgoing transfer awaiting departure. The default is now "All my hospital's transfers".
5. UI: map labels overlapped for nearby hospitals (King Fahd / KFSH, KAUH / East Jeddah), and a chart label overlapped. Both fixed.

## Research metrics shown in the app
- **Model 1:** 53.55% / 48.99% (held-out-hospital accuracy / macro F1) verified in `frozen/vendor/triage/README.md`. Emergency screen 91.84% recall / 36% precision / 50% alert rate verified in `epiload_unified/screen_training.json`.
- **Model 3 / system:** 157 vs 160 transfers, 42 vs 35 Level 2 transfers, 24 vs 37 high-pressure destinations (−35.14%), pressure 2194.7 vs 2254.0 / 2220.2 (−2.63% / −1.15%). Verified in research v1.3 `results/summary.csv`.
- **Model 2:** the MAE and warning figures come from the project research document. The Model 2 result archives weren't among the uploaded files, so **these are not re-verified here**.
- Note: `frozen/vendor/triage/epiload_final/final_metrics.json` contains a *different* evaluation (NHAMCS ML-only, accuracy 45.5%, macro F1 30.5%). Present it with its own scope if asked.

## v0.2.1 changes (same day)
- **Hospital data isolation:** hospital staff receive only their own hospital from every endpoint (network, forecasts, staff, equipment, alerts, audit). Transfer ranking shows other hospitals only as name, travel time, rank and whether they can accept; their occupancy, staffing and forecasts aren't disclosed. Only regional and admin see the network.
- **Role home screens:** nurse (queue, registration), clinician (confirmations, rechecks, decisions), coordinator (incoming/outgoing actions, cleared patients), manager (capacity, forecast, equipment, alerts), regional/admin (network).
- **Navigation per role;** the models page is admin-only.
- **Interface text:** banners, disclaimers and explanatory subtitles removed.
- **Model 1's internal `synthetic` flag** is now set by the server (required by the frozen schema), not sent by the browser.

## Open limitations
Not clinically validated; all operations and patients are synthetic · Model 2 trained on New York data, with no Saudi validation · travel times estimated · seed history is the shifted synthetic E002 scenario · login rate limiter is per-process · no MFA/SSO, no email or push notifications · Docker path untested · macOS run pending (needs `brew install libomp`).
