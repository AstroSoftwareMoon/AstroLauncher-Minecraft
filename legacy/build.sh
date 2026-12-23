#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "[ERROR] No se encontró Python 3." >&2
    exit 1
fi

"$PYTHON_BIN" -m venv .venv
BUILD_PYTHON=".venv/bin/python"
"$BUILD_PYTHON" -m pip install --upgrade pip
"$BUILD_PYTHON" -m pip install -r requirements.txt pyinstaller
"$BUILD_PYTHON" -m PyInstaller --noconfirm --onefile --windowed \
    --name AstroLauncher-Linux \
    --add-data "astrolc.png:." \
    --add-data "astrolc.ico:." \
    --add-data "fondo.jpg:." \
    --collect-all customtkinter \
    AstroLauncher.py

bash package_linux.sh
