# Security, privacy and disclosure

EpiLoad is an academic hospital decision-support prototype, not a deployed medical system.

**Never commit:** real patient identifiers or records, hospital credentials, API keys, database dumps, session tokens, private signatures, student IDs, internal grading/reviewer assessments, or unlicensed third-party data. Private repositories do not eliminate the risks of exposing these in git history.

Use environment variables and a local `.env` file (ignored by git), least-privilege database accounts, strong hashing and session controls, and strictly synthetic fixtures for demos.

Before importing old archives, inspect notebook output cells, logs, screenshots, model files and Git history for embedded secrets or identifying data. Confirm authorization and license terms for any datasets.

Potential security concerns should be raised privately with the maintainers; do not post real secrets or patient data in GitHub issues.

**Clinical safety:** Model outputs are advisory and require professional review. The system has no documented clinical validation or regulatory clearance.
