@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\SitWell\SitWell.exe" (
    start "" "dist\SitWell\SitWell.exe" --demo
    exit /b
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py --demo
    if errorlevel 1 pause
    exit /b
)
echo 请先运行「安装依赖.bat」。
pause
