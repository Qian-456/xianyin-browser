@echo off
setlocal
set "XY_PY=%USERPROFILE%\.cache\xuntian-prototype\Scripts\python.exe"
if exist "%~dp0.venv\Scripts\python.exe" set "XY_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%XY_PY%" set "XY_PY=python"
"%XY_PY%" -B -X utf8 "%~dp0xy.py" %*
