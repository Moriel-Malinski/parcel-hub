@echo off
cd /d "%~dp0"
title ParcelHub
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist .venv (
  echo Creating Python environment, first run only...
  %PY% -m venv .venv || goto :nopython
)
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python run.py %*
pause
exit /b
:nopython
echo Python 3.10+ is needed: https://www.python.org/downloads/  (tick "Add python.exe to PATH")
pause
