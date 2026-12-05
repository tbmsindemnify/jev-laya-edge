@echo off
cd /d "%~dp0.."
if not exist ".venv\Scripts\pythonw.exe" (
  echo Create the virtual environment and install desktop requirements first. See README.md.
  pause
  exit /b 1
)
start "Jev for local Laya" ".venv\Scripts\pythonw.exe" "desktop\overlay.py"
