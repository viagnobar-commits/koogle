@echo off
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
"runtime\python.exe" -X utf8 -B app\import_sim.py
pause
