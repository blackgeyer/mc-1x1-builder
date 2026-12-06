@echo off
setlocal
cd /d "%~dp0"

if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo Failed to create venv. Is Python installed and in PATH? Try to use "python3" instead of 'python' command
        pause
        exit /b 1
    )
)

call venv\Scripts\activate.bat
echo Installing requirements...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Failed to install requirements.
    pause
    exit /b 1
)

echo.
echo Done. Virtual environment is active in this window.
echo Run: python build_packs.py (or python3)
cmd /k
