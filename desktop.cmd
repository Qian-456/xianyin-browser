@echo off
setlocal
cd /d "%~dp0"
set "XY_PY=%USERPROFILE%\.cache\xuntian-prototype\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "XY_PY=%CD%\.venv\Scripts\python.exe"
if not exist "%XY_PY%" (
    echo Install requirements in .venv first. See README.md.
    pause
    exit /b 1
)
"%XY_PY%" -B app.py
if errorlevel 1 pause
