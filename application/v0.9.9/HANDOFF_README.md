# EpiLoad — consolidated academic handoff

This archive contains EpiLoad v0.9.9 with both closure and final contrast changes already merged. There is no patch to apply. The source was assembled from the existing verified archives and checked against the final Windows CSS build receipt; a fresh installation from this exact ZIP has not been run here.

## On a new Windows laptop
1. Extract the whole ZIP, then open the EpiLoad_v0_9_9 folder.
2. Install Python 3.13 (with Windows Python launcher) and Node.js 22 LTS if not already installed.
3. Double-click START_WINDOWS.cmd. It creates/uses a local virtual environment, installs dependencies and builds the frontend. Initial setup needs internet. Keep the server terminal open during local use.
4. Once startup completes, open http://127.0.0.1:8000/ . The application initializes its own synthetic database; privately read backend/runtime/initial_credentials.txt for new demo credentials. Do not send that file or publish it. Do not use real patient information.
5. For the demo follow REPORT_EVIDENCE/FINAL_DEMONSTRATION.md. For results read REPORT_EVIDENCE/DESKTOP_HANDOFF_ASSESSMENT.md first, then the historical records.

No existing runtime database, installed dependencies, session cookies or generated local credential file is included. The copy on your current laptop remains unchanged. Do not overwrite your verified installation for the presentation.

## Online hosting
Dockerfile, Compose files and docs/validation/DEPLOYMENT.md are included as untested hosting preparation. Do not expose the app as-is to the public internet. Deployment requires a hosting account, configuration of secrets and access restrictions, persistent storage, and live verification. A new deployment has its own synthetic data and credentials. Keep source/data sharing private until licensing and privacy are reviewed. Historical reports may use older status labels; the current assessment above supersedes them where evidence changed.
