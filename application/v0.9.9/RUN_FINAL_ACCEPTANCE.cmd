@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%CD%"
set "EPILOAD_TEST_DATABASE_URL="
set "DATABASE_URL="
set "EPILOAD_RUNTIME_DIR="
set "EPILOAD_HOSTED_DEMO=0"
set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
if not exist evidence mkdir evidence
where py >nul 2>&1 || goto failed
where npm >nul 2>&1 || goto failed
cd backend
if not exist .venv\Scripts\python.exe py -3.13 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install --disable-pip-version-check --timeout 30 --retries 1 -r requirements.txt -r requirements-dev.txt > ..\evidence\LOCAL_FINAL_PIP.txt 2>&1
if errorlevel 1 goto failed
cd ..\frontend
call npm ci --no-audit --no-fund --fetch-retries=1 --fetch-timeout=30000 > ..\evidence\LOCAL_FINAL_NPM.txt 2>&1
if errorlevel 1 goto failed
call npm run build > ..\evidence\LOCAL_FINAL_BUILD.txt 2>&1
if errorlevel 1 goto failed
cd ..\backend
.venv\Scripts\python.exe -m scripts.final_local_acceptance
set "RC=%ERRORLEVEL%"
cd /d "%ROOT%"
echo.
echo Acceptance exit code: %RC%. Review local evidence and any UI_VERIFY\RESULTS ZIP.
echo Do not upload raw logs containing credentials or patient identifiers.
pause
exit /b %RC%
:failed
cd /d "%ROOT%"
echo BLOCKED: installation or frontend build failed. > evidence\LOCAL_FINAL_STATUS.txt
echo Setup or build failed. See evidence\LOCAL_FINAL_PIP.txt, LOCAL_FINAL_NPM.txt, LOCAL_FINAL_BUILD.txt.
pause
exit /b 2
