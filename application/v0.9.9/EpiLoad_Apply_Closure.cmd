@echo off
setlocal
set "ROOT=%USERPROFILE%\Downloads\EpiLoad_v0_9_9_Consolidated_Capstone_Candidate\EpiLoad_v0_9_9"
if exist "%~dp0backend\requirements.txt" set "ROOT=%~dp0."
if not exist "%ROOT%\backend\requirements.txt" (
 echo Existing installation not found at the expected path.
 echo Move this launcher into the main EpiLoad_v0_9_9 folder and run it there.
 goto blocked
)
set "PATCH=%ROOT%\EpiLoad_v099_Closure_Patch"
if not exist "%PATCH%\apply_patch.py" set "PATCH=%PATCH%\EpiLoad_v099_Closure_Patch"
if not exist "%PATCH%\apply_patch.py" (
 echo Closure patch not found. No files were changed.
 goto blocked
)
if not exist "%PATCH%\manifest.json" goto blocked
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
echo Stop any running EpiLoad server before proceeding.
echo This will update only the existing closure patch files and rebuild the frontend.
echo No dependency reinstall, database reset or full regression.
echo Application: "%ROOT%"
echo Patch: "%PATCH%"
set "OK="
set /p "OK=If the server is stopped, type APPLY and press Enter: "
if /i not "%OK%"=="APPLY" goto blocked
py -3.13 "%PATCH%\apply_patch.py" --root "%ROOT%" --build
if errorlevel 1 goto blocked
"%ROOT%\UI_VERIFY\.audit-venv\Scripts\python.exe" "%ROOT%\UI_VERIFY\targeted.py" --app-root "%ROOT%" --closure --role-timeout 180 %*
set "RC=%ERRORLEVEL%"
echo.
echo Verification exit code: %RC%
echo Review closure ZIP under "%ROOT%\UI_VERIFY\RESULTS".
pause
exit /b %RC%
:blocked
echo Stopped. Do not reinstall or delete files. Send the error above.
pause
exit /b 2
