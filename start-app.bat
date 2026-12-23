@echo off
cd /d "%~dp0"
start "" pythonw server.py --open
if errorlevel 1 pause
