@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist python\python.exe (echo Extract the whole .zip first: right click, Extract all. & pause & exit /b)
set PYTHONDONTWRITEBYTECODE=1
python\python.exe install.py --remove
pause
