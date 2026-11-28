@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo ========================================
echo  识屏挂机助手 - Windows 环境安装
echo ========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 python。请先安装 Python 3.11+，并勾选 Add python.exe to PATH。
  echo 下载: https://www.python.org/downloads/
  pause
  exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
  echo [错误] 需要 Python 3.10 或更高版本。
  python --version
  pause
  exit /b 1
)

echo [1/3] 创建虚拟环境 .venv ...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 (
    echo [错误] 创建虚拟环境失败。
    pause
    exit /b 1
  )
) else (
  echo      已存在，跳过创建。
)

echo [2/3] 升级 pip ...
".venv\Scripts\python.exe" -m pip install --upgrade pip

echo [3/3] 安装依赖 requirements.txt ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [错误] 依赖安装失败。
  pause
  exit /b 1
)

echo.
echo 安装完成。请双击 scripts\run_gui.bat 启动界面。
echo 若游戏内按键无效，可右键「以管理员身份运行」run_gui.bat。
echo.
pause
endlocal
