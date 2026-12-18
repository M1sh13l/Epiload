# Private hosted demonstration preparation — not deployment approval
The Dockerfile and Compose overlay are supplied as an untested deployment candidate. No hosting provider selected. No public signup or real clinical data. Hosted registration restricts direct identifiers but other free-text fields remain; access must be limited to authorized supervised participants. The HTTPS setting is an assertion, not a TLS certificate or reverse-proxy configuration. Do not expose the application to the public Internet as-is.

## Local release gates first
From the project root (Windows PowerShell):
```
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q
cd ..\frontend
npm ci --no-audit --no-fund
npm run build
cd ..\backend
.\.venv\Scripts\python.exe -m uvicorn epiload.main:app --host 127.0.0.1 --port 8000
```
Visit http://127.0.0.1:8000 and read `backend/runtime/initial_credentials.txt` privately. Verify login, navigation and each role from START_HERE_V093.md (now physician-only admission). Confirm browser console/network requests, error states, screenshots, desktop/mobile layout, keyboard and contrast. From the project root in a second terminal, install Playwright with `backend\.venv\Scripts\python.exe -m pip install playwright`, install Chromium with `backend\.venv\Scripts\python.exe -m playwright install chromium`, then run `backend\.venv\Scripts\python.exe tests/role_smoke_v094.py` (password prompts; no credentials printed). The script is syntax-checked, not browser-executed. The older `tests/e2e_browser.py` is historical and must be reviewed against the new admission/access policies before running. Execute real form submissions and expert scenarios separately. Do not treat smoke as complete E2E. Record browser and build versions.

## Disposable PostgreSQL test database (never the demo or a live database)
The test harness drops and recreates the public schema. On a Docker-enabled test machine, launch a disposable container with a fresh random test-only password (hex recommended to avoid URL escaping):
```
docker run --rm --name epiload-pg-test -e POSTGRES_PASSWORD=REPLACE_WITH_TEST_ONLY_HEX -e POSTGRES_DB=epiload_test -p 127.0.0.1:55432:5432 -d postgres:16
docker exec epiload-pg-test pg_isready -U postgres -d epiload_test
```
In PowerShell from `backend`:
```
$env:EPILOAD_TEST_DATABASE_URL='postgresql://postgres:REPLACE_WITH_TEST_ONLY_HEX@127.0.0.1:55432/epiload_test'
$env:EPILOAD_ALLOW_TEST_SCHEMA_RESET='YES'
.\.venv\Scripts\python.exe -m pytest tests -q
Remove-Item Env:EPILOAD_TEST_DATABASE_URL
Remove-Item Env:EPILOAD_ALLOW_TEST_SCHEMA_RESET
docker stop epiload-pg-test
```
Verify database migrations from populated copies, rollback and two simultaneous reservation clients, plus restart/recovery. These gates were not executed here. Never reuse the test credentials or use a non-disposable database.

## Candidate hosted stack after gates pass
1. Use a private Linux host with Docker Compose, sufficient RAM for loaded models and build, persistent encrypted storage, firewall and a TLS reverse proxy. Measure resource usage/load before selecting sizing. Keep one app worker until rate limiting is shared and verified.
2. Generate three distinct long random secrets (e.g. `openssl rand -hex 32` three times). Store outside source in host secret configuration or local `.env` with file permissions 0600; set `POSTGRES_PASSWORD`, `EPILOAD_ADMIN_PASSWORD`, `EPILOAD_DEMO_PASSWORD`. Demo password is shared initially; use separate accounts and rotate credentials before each session, and require individual secrets before wider hosted evaluation. Never publish credentials, database or runtime folder.
3. Set `FORWARDED_ALLOW_IPS` only to the trusted proxy address observed by the app (do not use `*`). Configure reverse proxy for the chosen domain, TLS certificates and renewal, forwarding Host and HTTPS scheme; verify secure cookies and CSRF/session behavior. Only the reverse proxy should be externally reachable. Allowlist users by VPN/identity-aware access or IP firewall. Database has no public port; app binds host loopback.
4. Validate configuration and build: `docker compose -f docker-compose.yml -f docker-compose.hosted.yml config --quiet` and `docker compose -f docker-compose.yml -f docker-compose.hosted.yml up -d --build`. Run `docker compose -f docker-compose.yml -f docker-compose.hosted.yml ps` and `curl -f http://127.0.0.1:8000/api/health`. Verify HTTPS health and role separation via the external private entry point. Inspect logs for failures and sensitive data; set health monitoring and disk alerts. Do not enable public access on failure.
5. Persist database and runtime volumes. Backup before upgrading; use a restricted location and encrypt copies. Example (bash, with the candidate stack running): `umask 077; docker compose exec -T db pg_dump -U epiload -Fc epiload > epiload-demo.dump`. Store version, schema and date; verify checksum. Restore only into a new isolated database/container using `pg_restore --exit-on-error -U epiload -d epiload_restore` (create target and ensure role/permissions first). Verify record counts, integrity and health; document RTO/RPO after a real drill. Never use `down -v` on a database to keep.
6. Rollback: stop writes, retain failed environment for audit, restore validated pre-upgrade backup to a new database and redeploy prior image/version with matching schema, test privately then switch traffic. Do not assume downgrade preserves encounter histories. Maintain rollback and backup artifacts outside containers.

References: [Docker Compose](https://docs.docker.com/compose/), [PostgreSQL backup/restore](https://www.postgresql.org/docs/16/backup.html), [OWASP authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html). This is a preparation guide, not evidence of successful hosting or infrastructure security. Real clinical adoption needs institutional governance, Saudi PDPL/health data security review, SFDA intended-use/authorization determination, local clinical validation and change control.
