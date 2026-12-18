@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1 || (echo Install Python 3.13 with the Windows Python launcher. & pause & exit /b 1)
rem The installer can leave an existing Explorer session with stale PATH.
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
where node >nul 2>&1 || (echo Install Node.js 22 LTS. & pause & exit /b 1)
where npm >nul 2>&1 || (echo Node.js npm was not found. Repair Node.js installation. & pause & exit /b 1)
node --version
call npm --version
cd backend
if not exist .venv\Scripts\python.exe py -3.13 -m venv .venv
if errorlevel 1 goto error
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
cd ..\frontend
call npm ci --no-audit --no-fund
if errorlevel 1 goto error
call npm run build
if errorlevel 1 goto error
cd ..\backend
echo Open http://127.0.0.1:8000 when the startup completes.
echo Initial demo credentials: backend\runtime\initial_credentials.txt
.venv\Scripts\python.exe -m uvicorn epiload.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto error
exit /b 0
:error
echo Setup failed. Save the displayed error for troubleshooting.
pause
exit /b 1
