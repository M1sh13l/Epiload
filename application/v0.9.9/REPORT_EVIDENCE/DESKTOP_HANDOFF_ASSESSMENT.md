# EpiLoad v0.9.9 — Desktop handover assessment (15 December 2026)

Scope: frozen academic synthetic prototype; closure and final contrast corrections incorporated. This is a source consolidation, not a new application version. No backend, research model, or seed dataset changes.

## Evidence
- Local Windows baseline regression: 145 passed, 1 deprecation warning (276.47 seconds); see LOCAL_FINAL_REGRESSION.txt. This run predates UI-only patches.
- Local final CSS build: PASS; SHA-256 matches packaged frontend/src/styles.css.
- Local source-matched contrast fixture: 14 PASS, 0 FAIL; not WCAG certification or a whole-site scan.
- Desktop handoff: 964 checks, 961 PASS, 0 FAIL, 1 REVIEW, 2 UNTESTED. All 15 persona sessions completed. 121 indexed 1440x900 viewport screenshots plus 11 contact sheets. Desktop/light only; isolated copy of synthetic data, read-only traversal. 159 direct route permissions, 90 API authorizations, 39 cross-hospital denials, 54 capacity formulas, 4 cross-dashboard capacity checks, 9 forecast tabs, 6 Ward readiness and 6 chart loading checks passed. One admin GET /api/forecasts/:id cancellation or network failure remains REVIEW (also noted in closure). No cause established.
- The desktop audit did NOT exercise browser clinical mutations or exhaustive tabs/dialogs/states. A successful backend lifecycle test is not a completed live browser rehearsal. Do not add historical run totals together or recategorize previous failures as passes.
- Package integrity: 155/155 closure-protected baseline files matched, 28/28 closure replacement files matched prior to the final CSS overlay; stylesheet matches final Windows build receipt. This is archive inspection, not a fresh installation/build or live deployment by the packager.

## Remaining gates
1. Rehearse one successful synthetic transfer (registration, Model 1, clinician review, local capacity, forecasts, recommendation, acceptance/reservation, dispatch, departure, arrival/handover), and one rejection or shortage case, per FINAL_DEMONSTRATION.md. Use a disposable synthetic demo database. Record actual outcomes only.
2. Check administrator forecast navigation once; investigate only if the cancellation reproduces as a visible error.
3. Reconcile original deferred requirements with supervisor; do not claim approval absent evidence. Dedicated ED/registration, laboratory, infection control and broader outbreak features remain incomplete/deferred. Not clinically validated, production-certified or fully accessibility-tested.
4. Hosted deployment is not executed or approved. Follow docs/validation/DEPLOYMENT.md. Use new secrets, restricted access, persistent database/runtime, HTTPS, hosted startup/health checks, database and authorization verification; never publish existing passwords or live databases. Public landing page may be separately indexed; operational application should remain access-controlled.

The separate screenshot collection is a starting point for presentation preparation, not a completed slide deck or evidence of a successful browser transfer. Original screenshots contain masking (pink rectangles) on marked fields. Synthetic identities only; review before sharing. Do not use profiles, raw audit logs, credentials or sensitive data on public slides.
