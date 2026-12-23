@echo off
setlocal
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
if not exist "runtime\python.exe" goto missing
if not exist "app\koogle_errors.py" goto missing
"runtime\python.exe" -X utf8 -B "app\koogle_main.py" --check
if errorlevel 1 goto failed
"runtime\python.exe" -X utf8 -B -m unittest -v test_errors test_stock test_hub test_release test_external
if errorlevel 1 goto failed
echo KOOGLE CHECK OK
pause
exit /b 0
:missing
echo Please extract the complete ZIP to a new folder.
:failed
echo KOOGLE CHECK failed. See ERROR_GUIDE.txt.
pause
exit /b 1
