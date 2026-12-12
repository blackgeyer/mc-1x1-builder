@echo off
setlocal
cd /d "%~dp0"

if not exist venv (
    python -m venv venv || (echo Failed to create venv. Is Python in PATH? & pause & exit /b 1)
)
venv\Scripts\python.exe -m pip install -q -r requirements.txt || (echo Failed to install requirements. & pause & exit /b 1)
venv\Scripts\python.exe general.py %*
pause
