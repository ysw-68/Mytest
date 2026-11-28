@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
set "ROOT=%cd%"

if not exist "%ROOT%\src\main.py" (
  echo [ERROR] src\main.py not found in:
  echo   %ROOT%
  echo Unzip the full project first.
  pause
  exit /b 1
)

if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo venv missing, running setup first...
  call "%~dp0setup_windows.bat"
  if not exist "%ROOT%\.venv\Scripts\python.exe" (
    echo [ERROR] Setup failed.
    pause
    exit /b 1
  )
)

echo Starting GUI from %ROOT% ...
"%ROOT%\.venv\Scripts\python.exe" -m src.main
if errorlevel 1 (
  echo.
  echo App exited with error. See messages above.
  pause
)
endlocal
