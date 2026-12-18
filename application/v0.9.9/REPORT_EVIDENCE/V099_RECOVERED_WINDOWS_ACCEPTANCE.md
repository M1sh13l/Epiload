# EpiLoad v0.9.9 — Recovered local acceptance evidence
Date of local acceptance: 15 December 2026

## Scope and evidence
Reconstructed independently from progress.json, checkpoint.json, all 15 parts/*.json files, screenshots.zip, and previously supplied local build and regression logs. This is a partial acceptance review, not a new executed test run.
Build fingerprint from checkpoint: `92482e06d03496eafa4bfb54b0075139dc29bc1ab7d6a2681d5f55a2d3381cdf`.
Snapshot fingerprint (all 15 part files): `ddec3bc96c62666687d84549d5fdf70f84b1b1648792043dfa7c445b7f791548`.

## Local build and backend
- Python and npm dependency installation succeeded; npm installed 74 packages in 15 seconds.
- TypeScript and Vite production build succeeded (68 modules; Vite build 4.67 seconds).
- Backend regression: 145 passed, 1 dependency deprecation warning, 276.47 seconds, no failed tests.
- Isolated synthetic database snapshot and separate server startup recorded PASS in progress.json.

## Browser evidence
- 526 recorded per-persona checks: 486 PASS, 16 FAIL, 17 REVIEW, 7 BLOCKED.
- Setup checks are separate: 2 PASS and 5 BLOCKED account-worker summaries; do not double-count them as individual failures.
- All 15 personas logged in successfully and matched the expected permission contract. Ten traversals completed; five did not.
- 16 representative screenshots supplied, covering 13 distinct accounts; no specialist or regional screenshot. Screenshots are home pages, not a complete visual audit.

| Persona | Traversal completed | Pass | Fail | Review | Blocked | Screenshots |
|---|---|---:|---:|---:|---:|---:|
| admin | Yes | 42 | 1 | 1 | 0 | 1 |
| bed_manager | No | 31 | 1 | 1 | 1 | 1 |
| charge_nurse | Yes | 33 | 1 | 2 | 0 | 1 |
| consultant | Yes | 34 | 1 | 1 | 0 | 1 |
| coordinator | Yes | 36 | 1 | 1 | 0 | 1 |
| director_of_nursing | Yes | 34 | 1 | 1 | 1 | 1 |
| dispatcher | Yes | 32 | 1 | 1 | 0 | 1 |
| head_nurse | Yes | 34 | 1 | 1 | 1 | 1 |
| manager | Yes | 45 | 2 | 2 | 0 | 2 |
| regional | No | 12 | 0 | 0 | 1 | 0 |
| resident | Yes | 34 | 1 | 1 | 0 | 1 |
| resource_officer | No | 27 | 1 | 1 | 1 | 1 |
| specialist | No | 19 | 0 | 0 | 1 | 0 |
| staff_nurse | Yes | 45 | 3 | 3 | 0 | 3 |
| transport | No | 28 | 1 | 1 | 1 | 1 |

## Positive checks
| Check | Passed |
|---|---:|
| persona login | 15 |
| permission contract | 15 |
| API authorization | 90 |
| direct route permission | 77 |
| capacity formula | 43 |
| cross-hospital denial | 39 |
| cross-dashboard capacity API parity | 4 |
| noninteractive bed status visibility | 2 |
| sidebar identity readability | 16 |
| horizontal overflow | 16 |
| shared title mapping | 42 |
| visible error panels | 42 |

## Open findings
- All 16 FAIL outcomes are axe-core scans. Across scans, 94 color-contrast node occurrences, 3 landmark-unique occurrences, and 2 heading-order occurrences were recorded. These are repeated observations, not 99 distinct defects. Incomplete scans require manual review; exact selectors were not exported.
- All 16 tested representative layouts passed horizontal-overflow checks; all 16 sidebar-readability checks passed. Two resource-page checks (admin and manager) passed noninteractive bed visibility/label assertions. No resource-page screenshot was supplied.
- Ward loading: director_of_nursing and head_nurse each have a BLOCKED page-completion check but also a later PASS Ward-loading check. Charge nurse home page has one persistent-loading REVIEW. Reproduce before declaring a defect resolved or failed.
- Five incomplete traversals (specialist, bed_manager, resource_officer, transport, regional) each recorded an account-traversal PermissionError; the underlying worker exception detail was suppressed. These are not proven application defects.
- Parent cleanup raised WinError 32 on the temporary SQLite file before report export; this was observed in the user's terminal. Cleanup failure does not invalidate the recorded part checks, and cleanup success is not established.
- Browser mutations and exhaustive routes/tabs/states were explicitly outside the targeted verifier's scope. A short synthetic end-to-end demonstration remains necessary.
- No clinical validation or production security certification is implied.

## Recommended next action
Retain v0.9.9 and all raw evidence. Correct verification utility shutdown/export handling; preserve incremental results even on cleanup failure. Fix shared contrast and semantics where reproducible. Verify incomplete personas and Ward behavior only, and perform an isolated demonstration of the core workflow. Do not repeat the full overnight audit or rebuild the research models.
