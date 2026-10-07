#!/usr/bin/env bash
set -e

echo "============================================================"
echo "  Compilando AstroLauncher para Linux / macOS"
echo "============================================================"

# Detectar python3
PYTHON_BIN="python3"
if ! command -v "$PYTHON_BIN" &> /dev/null; then
    if command -v python &> /dev/null; then
        PYTHON_BIN="python"
    else
        echo "[ERROR] No se encontró Python 3 instalado."
        exit 1
    fi
fi

echo "Instalando dependencias..."
$PYTHON_BIN -m pip install --upgrade pip
$PYTHON_BIN -m pip install -r requirements.txt

BINARY_NAME="AstroLauncher"
if [[ "$OSTYPE" == "darwin"* ]]; then
    BINARY_NAME="AstroLauncher-macos"
else
    BINARY_NAME="AstroLauncher-linux"
fi

echo "Ejecutando PyInstaller..."
$PYTHON_BIN -m PyInstaller --noconsole --onefile \
    --name "$BINARY_NAME" \
    --collect-all customtkinter \
    astrolauncher.py

chmod +x "dist/$BINARY_NAME"

echo "============================================================"
echo "  ¡Compilación exitosa!"
echo "  Ejecutable generado en: dist/$BINARY_NAME"
echo "============================================================"

