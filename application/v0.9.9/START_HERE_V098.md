# EpiLoad v0.9.8 — security acceptance candidate
Academic prototype; synthetic records only. No public hosting yet.

1. Keep the working v0.9.7 directory and its built assets/database unchanged. Stop its server with Ctrl+C. Extract this ZIP into a **separate directory**. Do not copy passwords or old database into this fresh demonstration instance.
2. Double-click START_WINDOWS.cmd. Python 3.13 and Node 22 already installed; no additional tools needed for startup. The existing dependency lockfile is unchanged. The new dispatcher selector needs the normal production build; v0.9.7 build passed but does not establish v0.9.8 build.
3. Open http://127.0.0.1:8000. Use generated demo passwords from backend/runtime/initial_credentials.txt. Never upload that file.
4. Run RUN_TARGETED_UI.cmd once, with synthetic confirmation. No exhaustive audit. If interrupted, RUN_TARGETED_UI.cmd --resume in CMD; only the same source/dist build can resume. Account workers bounded at 120 s each by default.
5. Rehearse the case in REPORT_EVIDENCE/DEMONSTRATION.md. In dispatcher Assign transport, choose authorized reporting employee (e.g. jed06-transport), then confirm vehicle. Crew notes do not grant access. If an existing trip lacks a link, use Assign / replace reporting employee with a reason.
6. Optional independent backend/build recheck: VERIFY_WINDOWS.cmd. It uses a fresh temporary SQLite database. PostgreSQL qualification is a separate future CI run, never point tests at live records.

For upgrade of a valuable synthetic database, take a consistent offline backup first and use a separate copy. Migration 0011 was tested on a minimal legacy-trip fixture, not your laptop's full local DB.
