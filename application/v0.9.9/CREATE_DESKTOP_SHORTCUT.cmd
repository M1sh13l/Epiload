@echo off
setlocal
set "EPILOAD_ROOT=%~dp0"
powershell -NoProfile -Command "$root=$env:EPILOAD_ROOT; $desktop=[Environment]::GetFolderPath('Desktop'); $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path $desktop 'EpiLoad.lnk')); $s.TargetPath=$env:ComSpec; $s.Arguments='/c ""'+(Join-Path $root 'START_WINDOWS.cmd')+'""'; $s.WorkingDirectory=$root; $s.IconLocation=(Join-Path $root 'frontend\public\brand\epiload.ico'); $s.Description='EpiLoad academic simulation'; $s.Save()"
if errorlevel 1 (echo Shortcut creation failed. & pause & exit /b 1)
echo EpiLoad shortcut created on your desktop. Launch the application then open http://127.0.0.1:8000.
pause
