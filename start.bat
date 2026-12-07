@echo off
cd /d "%~dp0"
title ParcelHub
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopython

rem Use a private environment if it can be created; otherwise use the main Python.
if not exist ".venv\Scripts\python.exe" (
  if exist ".venv" rmdir /s /q ".venv"
  echo Creating Python environment, first run only...
  %PY% -m venv .venv >nul 2>nul
)
if exist ".venv\Scripts\python.exe" (
  set "RUN=.venv\Scripts\python.exe"
) else (
  echo Could not create a private environment, using your main Python.
  set "RUN=%PY%"
)
%RUN% -m pip install -q --disable-pip-version-check --no-cache-dir -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make-shortcut.ps1"
%RUN% run.py %*
pause
exit /b

:nopython
echo Python 3.10+ is needed: https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" in the installer, then run this again.
pause
