@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title VALERIA SHOES - Legacy Desktop

rem Legacy store window is kept as an optional, separate launcher.
set "PY_LAUNCHER="
where py >nul 2>nul
if errorlevel 1 goto :try_python
set "PY_LAUNCHER=py -3"
goto :python_found

:try_python
where python >nul 2>nul
if errorlevel 1 goto :python_missing
set "PY_LAUNCHER=python"

:python_found
%PY_LAUNCHER% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if errorlevel 1 goto :python_missing

set "VENV_DIR=%~dp0.venv"
set "VPY=%VENV_DIR%\Scripts\python.exe"
if exist "%VPY%" goto :check_legacy_deps
%PY_LAUNCHER% -m venv "%VENV_DIR%"
if errorlevel 1 goto :venv_error

:check_legacy_deps
if not exist "%VPY%" goto :venv_error
"%VPY%" -c "import flask, flask_sqlalchemy; from PySide6.QtWidgets import QApplication" >nul 2>nul
if not errorlevel 1 goto :run_legacy
"%VPY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.txt"
if errorlevel 1 goto :install_error

:run_legacy
set "VALERIA_LEGACY_DESKTOP=1"
"%VPY%" "%~dp0VALERIA_SHOES.py"
if errorlevel 1 goto :runtime_error
exit /b 0

:python_missing
echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/.
pause
exit /b 1

:venv_error
echo Could not create the legacy desktop virtual environment.
pause
exit /b 1

:install_error
echo Could not install desktop dependencies.
pause
exit /b 1

:runtime_error
echo Legacy desktop application stopped with an error.
pause
exit /b 1
