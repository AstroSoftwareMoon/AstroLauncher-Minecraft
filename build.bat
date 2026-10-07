@echo off
echo ============================================================
echo   Compilando AstroLauncher para Windows (.exe)
echo ============================================================

REM Verificar Python
py --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set PY_CMD=py
) else (
    python --version >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        set PY_CMD=python
    ) else (
        echo [ERROR] No se encontro Python instalado en el sistema.
        pause
        exit /b 1
    )
)

echo Instalando dependencias de compilacion...
%PY_CMD% -m pip install --upgrade pip
%PY_CMD% -m pip install -r requirements.txt

echo.
echo Ejecutando PyInstaller...
%PY_CMD% -m PyInstaller --noconsole --onefile --name AstroLauncher --collect-all customtkinter astrolauncher.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ============================================================
    echo   Compilacion exitosa!
    echo   El ejecutable se encuentra en: dist\AstroLauncher.exe
    echo ============================================================
) else (
    echo.
    echo [ERROR] Ocurrio un fallo durante la compilacion.
)

pause

