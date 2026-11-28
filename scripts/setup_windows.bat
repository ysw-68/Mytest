@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
set "ROOT=%cd%"

echo ========================================
echo  Screen AFK Helper - Windows Setup
echo ========================================
echo Project root: %ROOT%
echo.

if not exist "%ROOT%\requirements.txt" (
  echo [ERROR] requirements.txt not found in:
  echo   %ROOT%
  echo.
  echo Make sure you unzipped the full project folder.
  echo You should see: requirements.txt, config.yaml, scripts, src, templates
  echo.
  pause
  exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] python not found in PATH.
  echo Install Python 3.10+ and check "Add python.exe to PATH".
  echo https://www.python.org/downloads/
  pause
  exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo [ERROR] Need Python 3.10 or newer.
  python --version
  pause
  exit /b 1
)

echo [1/3] Creating .venv ...
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  python -m venv "%ROOT%\.venv"
  if errorlevel 1 (
    echo [ERROR] Failed to create venv.
    pause
    exit /b 1
  )
) else (
  echo       .venv already exists.
)

echo [2/3] Upgrading pip ...
"%ROOT%\.venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo [ERROR] pip upgrade failed.
  pause
  exit /b 1
)

echo [3/3] Installing requirements.txt ...
"%ROOT%\.venv\Scripts\python.exe" -m pip install -r "%ROOT%\requirements.txt"
if errorlevel 1 (
  echo [ERROR] Dependency install failed.
  pause
  exit /b 1
)

echo.
echo Setup OK.
echo Next: double-click scripts\run_gui.bat
echo If in-game keys fail, right-click run_gui.bat - Run as administrator.
echo.
pause
endlocal
