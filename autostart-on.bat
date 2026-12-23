@echo off
rem Register auto start at logon (shortcut in the Startup folder, no admin rights)
set "APP_DIR=%~dp0"
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $py=(Get-Command pythonw.exe).Source; $link=Join-Path ([Environment]::GetFolderPath('Startup')) 'AI-TaskManager.lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($link); $s.TargetPath=$py; $s.Arguments='server.py'; $s.WorkingDirectory=$env:APP_DIR; $s.Save()"
if errorlevel 1 (echo FAILED) else (echo Auto start: ON)
pause
