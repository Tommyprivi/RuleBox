@echo off
REM Run RuleBox from source (for development). Use build.bat to make the .exe.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run build.bat first to set everything up.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" main.py
