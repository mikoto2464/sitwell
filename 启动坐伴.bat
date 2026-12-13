@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist "dist\SitWell\SitWell.exe" (
    start "" "dist\SitWell\SitWell.exe"
    exit /b
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" app.py
    if errorlevel 1 pause
    exit /b
)
echo 请先运行「安装依赖.bat」，或使用打包好的 SitWell.exe。
pause
