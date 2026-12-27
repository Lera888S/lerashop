@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
title VALERIA SHOES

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
%PY_LAUNCHER% -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>nul
if errorlevel 1 goto :python_old

set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"
if exist "%VPY%" goto :check_dependencies

echo Creating VALERIA SHOES Python environment...
%PY_LAUNCHER% -m venv "%VENV%"
if errorlevel 1 goto :venv_error

:check_dependencies
if not exist "%VPY%" goto :venv_error
"%VPY%" -c "import flask, flask_sqlalchemy, authlib, requests, dotenv, waitress; from PySide6.QtWidgets import QApplication; from PySide6.QtWebEngineWidgets import QWebEngineView" >nul 2>nul
if not errorlevel 1 goto :run_app

echo Installing website, admin portal and embedded Chromium dependencies...
"%VPY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.txt"
if errorlevel 1 goto :install_error
"%VPY%" -c "import flask, flask_sqlalchemy, authlib, requests, dotenv, waitress; from PySide6.QtWidgets import QApplication; from PySide6.QtWebEngineWidgets import QWebEngineView" >nul 2>nul
if errorlevel 1 goto :dependency_error

:run_app
echo Starting VALERIA SHOES...
echo Customer website: http://127.0.0.1:5000/
echo Admin login:      http://127.0.0.1:5000/admin
echo Admin email:      admin@valeria.local
echo Admin password:   see ADMIN_PASSWORD in .env
echo Tunnel target:    127.0.0.1:5000
"%VPY%" "%~dp0site_launcher.py"
if errorlevel 1 goto :app_error
exit /b 0

:python_missing
echo Python 3.11 or newer was not found. Install from https://www.python.org/downloads/ and enable Add Python to PATH.
pause
exit /b 1

:python_old
echo Python 3.11 or newer is required.
pause
exit /b 1

:venv_error
echo Could not create the .venv Python environment.
pause
exit /b 1

:install_error
echo Could not install dependencies. Check your internet connection and run start.bat again.
pause
exit /b 1

:dependency_error
echo Required dependencies are still missing after installation. See the error above.
pause
exit /b 1

:app_error
echo VALERIA SHOES closed with an error. Read the Python traceback above.
pause
exit /b 1
