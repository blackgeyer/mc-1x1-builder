#!/usr/bin/env bash
# Usage:
#   ./start.sh      interactive TUI
#   ./start.sh -s   automatic mode (builds projects without prompts)
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"

if [ ! -x venv/bin/python ]; then
    echo "Creating virtual environment..."
    "$PY" -m venv venv || { echo "Failed to create venv. Install python3-venv."; exit 1; }
fi
venv/bin/python -m pip install -q --upgrade pip
venv/bin/python -m pip install -q -r requirements.txt || { echo "Failed to install requirements."; exit 1; }

exec venv/bin/python general.py "$@"
