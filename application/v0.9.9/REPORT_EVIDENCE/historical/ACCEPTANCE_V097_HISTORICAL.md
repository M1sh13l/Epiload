# Release acceptance — current decision: HOLD (local synthetic QA only)

| Gate | Status / evidence |
|---|---|
| Production frontend build + TypeScript typecheck | BLOCKED: npm registry EAI_AGAIN, 29 files parsed only |
| Backend regression | 141/141 combined full SQLite run passed in 156.07 s (`REGRESSION_FINAL.txt`); earlier 139 and 2 separate runs retained |
| Representative sign-in and authorization all 15 personas | Backend matrix tested, including two isolated physician fixtures. Current browser login/navigation untested |
| Essential patient/capacity/transfer workflow | Actual isolated backend lifecycle and negative scenarios tested. Browser E2E not run |
| No critical security/data-integrity issue | NOT CERTIFIED: transport task assignment, comprehensive access/privilege audit and multi-user release remain open |
| Light/dark styling | Source corrections only; no rendered acceptance |
| Capacity consistency | Bed Board/network API parity and independent allocation formula tested; visual values pending |
| Missing data, failures and unavailable resources | Backend negative tests; shared frontend loading/error handling corrected, browser not verified |
| Documented Windows startup | Existing v0.9.6 launched by user; v0.9.7 startup untested |
| Research artifact integrity | 88 protected files matched SHA256, no changed research/model/data files |
| PostgreSQL/concurrency, backup/restore | Pending target infrastructure; SQLite suite cannot establish this |
| Expert review and original scope closure | Pending supervisor and hospital consultation, SRS gaps listed |

Do not call this the final accepted prototype until required acceptance gates have actual evidence. No public or clinical deployment; synthetic data only. When local Windows verification succeeds and remaining high-priority defects/scope decisions are resolved, freeze the release, synchronize final report/diagrams/presentation, and retain versioned evidence.
