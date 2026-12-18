@echo off
cd /d "%~dp0"
call RUN_FINAL_ACCEPTANCE.cmd
exit /b %ERRORLEVEL%
