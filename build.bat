@echo off
REM ===========================================================================
REM  RuleBox - one-click Windows build
REM  Produces in the "release" folder:
REM    RuleBox-<ver>-Windows-Setup.exe      installer (needs Inno Setup 6)
REM    RuleBox-<ver>-Windows-Portable.exe   single portable .exe
REM ===========================================================================
setlocal
cd /d "%~dp0"
title Building RuleBox...
set "VERSION=1.0.0"

echo.
echo [1/6] Looking for Python...
set "PY="
if defined PYTHON set "PY=%PYTHON%"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo   Python was not found. Install Python 3.10+ from https://www.python.org/downloads/
  echo   and tick "Add python.exe to PATH" during setup.
  goto :fail
)

if not exist ".venv\Scripts\python.exe" (
  echo [2/6] Creating virtual environment...
  %PY% -m venv .venv || goto :fail
) else (
  echo [2/6] Virtual environment found.
)
set "VPY=.venv\Scripts\python.exe"

echo [3/6] Installing dependencies...
"%VPY%" -m pip install --quiet --upgrade pip || goto :fail
"%VPY%" -m pip install --quiet -r requirements-dev.txt || goto :fail

echo [4/6] Running tests...
if not defined RULEBOX_SKIP_TESTS "%VPY%" -m pytest -q || goto :fail

echo [5/6] Building with PyInstaller (a few minutes)...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist release rmdir /s /q release
mkdir release
set "RULEBOX_ONEFILE="
"%VPY%" -m PyInstaller --noconfirm --clean --log-level WARN rulebox.spec || goto :fail
set "RULEBOX_ONEFILE=1"
"%VPY%" -m PyInstaller --noconfirm --log-level WARN rulebox.spec || goto :fail
set "RULEBOX_ONEFILE="
copy /y "dist\RuleBox-Portable.exe" "release\RuleBox-%VERSION%-Windows-Portable.exe" >nul || goto :fail

echo [6/6] Creating the installer...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC (
  "%ISCC%" /Q installer\rulebox.iss || goto :fail
) else (
  echo   Inno Setup 6 not found - skipping the installer.
  echo   Get it with:  winget install JRSoftware.InnoSetup   then run build.bat again.
)

echo.
echo ===========================================================
echo  Done! Your files are in the "release" folder:
dir /b release
echo ===========================================================
if not defined RULEBOX_CI start "" explorer "%~dp0release"
if not defined RULEBOX_CI pause
exit /b 0

:fail
echo.
echo *** Build failed - see the messages above. ***
if not defined RULEBOX_CI pause
exit /b 1
