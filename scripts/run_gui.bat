@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
  echo 未检测到虚拟环境，正在先执行安装...
  call "%~dp0setup_windows.bat"
  if not exist ".venv\Scripts\python.exe" (
    echo 安装失败，无法启动。
    pause
    exit /b 1
  )
)

echo 启动识屏挂机助手 GUI ...
".venv\Scripts\python.exe" -m src.main
if errorlevel 1 (
  echo.
  echo 程序异常退出。可查看上方报错信息。
  pause
)
endlocal
