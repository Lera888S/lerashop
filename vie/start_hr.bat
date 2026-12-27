@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "HR_PORT=5001"
title HR - Employee Website Server (optional)

rem Select Python with simple labels and IF GOTO statements.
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
if errorlevel 1 goto :python_old

set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"
if exist "%VPY%" goto :check_requirements

echo Creating website Python environment...
%PY_LAUNCHER% -m venv "%VENV%"
if errorlevel 1 goto :venv_error

:check_requirements
if not exist "%VPY%" goto :venv_error
"%VPY%" -c "import flask, flask_sqlalchemy, dotenv, waitress, requests; from authlib.integrations.flask_client import OAuth" >nul 2>nul
if not errorlevel 1 goto :prepare_config

echo Installing website requirements. This is normally needed only once...
"%VPY%" -m pip install --disable-pip-version-check -r "%~dp0requirements.txt"
if errorlevel 1 goto :install_error
"%VPY%" -c "import flask, flask_sqlalchemy, dotenv, waitress, requests; from authlib.integrations.flask_client import OAuth" >nul 2>nul
if errorlevel 1 goto :import_error

:prepare_config
if exist "%~dp0.env" goto :start_server
copy "%~dp0.env.example" "%~dp0.env" >nul
if errorlevel 1 goto :config_error
echo Created vie\.env. Google OAuth can be configured there later.

:start_server
echo.
echo Starting the HR employee website server...
echo Local address: http://127.0.0.1:5001
echo Tunnel target: 127.0.0.1:5001
echo Keep this console window open while people use the website.
echo.
"%VPY%" "%~dp0app.py"
if errorlevel 1 goto :server_error
exit /b 0

:python_missing
echo Python 3.11 or newer was not found.
echo Install Python from https://www.python.org/downloads/ and enable Add Python to PATH.
pause
exit /b 1

:python_old
echo Python 3.11 or newer is required.
pause
exit /b 1

:venv_error
echo Could not create the website Python environment.
pause
exit /b 1

:install_error
echo Could not install website dependencies. Check your internet connection and try again.
pause
exit /b 1

:import_error
echo One or more website dependencies are still unavailable after installation.
"%VPY%" -m pip check
pause
exit /b 1

:config_error
echo Could not create vie\.env from vie\.env.example.
pause
exit /b 1

:server_error
echo Website server stopped with an error. Read the Python traceback above.
pause
exit /b 1
