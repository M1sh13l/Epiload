@echo off
cd /d "%~dp0UI_VERIFY"
call RUN_TARGETED_UI.cmd %*
exit /b %ERRORLEVEL%
