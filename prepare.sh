#!/usr/bin/env bash
# Usage: source prepare.sh  
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

if [ ! -d venv ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv || { echo "Failed to create venv."; return 1 2>/dev/null || exit 1; }
fi

# shellcheck disable=SC1091
source venv/bin/activate
echo "Installing requirements..."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || { echo "Failed to install requirements."; return 1 2>/dev/null || exit 1; }

echo
echo "Done. Virtual environment is active."
echo "Run: python build_packs.py (or python3)"
