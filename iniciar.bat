@echo off
title AstroLauncher
chcp 65001 >nul

:: Buscar ejecutable de Python disponible
set "PYTHON_EXE="

py --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set "PYTHON_EXE=py"
    goto :found_python
)

python --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set "PYTHON_EXE=python"
    goto :found_python
)

if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    goto :found_python
)

if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    goto :found_python
)

if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    goto :found_python
)

if exist "%ProgramFiles%\Python313\python.exe" (
    set "PYTHON_EXE=%ProgramFiles%\Python313\python.exe"
    goto :found_python
)

if exist "%ProgramFiles%\Python312\python.exe" (
    set "PYTHON_EXE=%ProgramFiles%\Python312\python.exe"
    goto :found_python
)

echo [ERROR] No se pudo encontrar Python en el sistema.
echo Por favor, instala Python 3.10 o superior desde https://www.python.org
echo Recuerda marcar la casilla "Add python.exe to PATH" durante la instalacion.
echo.
pause
exit /b 1

:found_python
:: Ejecutar AstroLauncher
"%PYTHON_EXE%" "%~dp0astrolauncher.py" %*

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [AVISO] El programa se cerro con codigo de error %ERRORLEVEL%.
    pause
)
