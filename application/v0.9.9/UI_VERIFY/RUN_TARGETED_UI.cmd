@echo off
setlocal
cd /d "%~dp0"
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
set "AUDIT_STAGE=Python or Node detection"
where py >nul 2>&1 || (echo Python launcher not found. & goto fail)
where npm >nul 2>&1 || (echo Node.js/npm not found. & goto fail)
set "AUDIT_STAGE=Python virtual environment"
if not exist ".audit-venv\Scripts\python.exe" py -3.13 -m venv .audit-venv
if errorlevel 1 goto fail
set "AUDIT_STAGE=Playwright and Pillow dependency install"
".audit-venv\Scripts\python.exe" -c "import playwright, PIL" >nul 2>&1
if errorlevel 1 ".audit-venv\Scripts\python.exe" -m pip install --disable-pip-version-check --timeout 30 --retries 1 -r requirements.txt
if errorlevel 1 goto fail
set "AUDIT_STAGE=axe-core dependency install"
if not exist "node_modules\axe-core\axe.min.js" call npm install --ignore-scripts --no-audit --no-fund --fetch-retries=1 --fetch-timeout=30000
if errorlevel 1 goto fail
rem Prefer installed Edge; Chromium is downloaded only if Edge is unavailable.
".audit-venv\Scripts\python.exe" targeted.py %*
set "RC=%ERRORLEVEL%"
echo.
echo Audit exit code: %RC%. 0=completed without recorded failures, 1=completed with findings or gaps, 2=setup/runtime blocker.
echo Review the report and ZIP under RESULTS. Only upload the ZIP after reviewing screenshots.
pause
exit /b %RC%
:fail
echo Audit setup failed. No successful audit is implied. Check the error above.
powershell -NoProfile -Command "$d=Join-Path (Get-Location) ('RESULTS\SETUP_BLOCKED_'+(Get-Date -Format 'yyyyMMdd_HHmmss')); $null=New-Item -ItemType Directory -Force -Path $d; Set-Content -Path (Join-Path $d 'SETUP_BLOCKED.txt') -Value ('BLOCKED: '+$env:AUDIT_STAGE+'. Targeted browser verification not executed. No application checks verified. Raw logs omitted.'); Compress-Archive -Path (Join-Path $d 'SETUP_BLOCKED.txt') -DestinationPath ($d+'.zip') -Force; Write-Host ('Setup report: '+$d+'.zip')"
pause
exit /b 2
