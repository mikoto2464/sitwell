@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 优先用 uv 从源码运行；没有 uv 时使用打包好的便携版。
where uv >nul 2>nul
if not errorlevel 1 (
    uv run sitwell --demo
    if errorlevel 1 pause
    exit /b
)
if exist "dist\SitWell\SitWell.exe" (
    start "" "dist\SitWell\SitWell.exe" --demo
    exit /b
)
echo 请先运行「安装依赖.bat」（需要 uv：https://docs.astral.sh/uv/），或使用打包好的 SitWell.exe。
pause
