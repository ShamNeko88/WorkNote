@echo off
rem Unregister auto start (removes only the shortcut made by autostart-on.bat)
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $link=Join-Path ([Environment]::GetFolderPath('Startup')) 'AI-TaskManager.lnk'; if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }"
if errorlevel 1 (echo FAILED) else (echo Auto start: OFF)
pause
