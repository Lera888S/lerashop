@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
chcp 65001 >nul
set "PYTHONUTF8=1"
title VALERIA SHOES - website server for tunnel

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

set "VENV=%~dp0..\.venv"
set "VPY=%VENV%\Scripts\python.exe"
if exist "%VPY%" goto :check_dependencies
%PY_LAUNCHER% -m venv "%VENV%"
if errorlevel 1 goto :venv_error

:check_dependencies
"%VPY%" -c "import flask, flask_sqlalchemy, authlib, requests, dotenv, waitress" >nul 2>nul
if not errorlevel 1 goto :run_server
echo Installing website server dependencies...
"%VPY%" -m pip install --disable-pip-version-check -r "%~dp0..\requirements.txt"
if errorlevel 1 goto :install_error
"%VPY%" -c "import flask, flask_sqlalchemy, authlib, requests, dotenv, waitress" >nul 2>nul
if errorlevel 1 goto :dependency_error

:run_server
echo.
echo VALERIA SHOES website server started.
echo Customer website: http://127.0.0.1:5000/
echo Admin login:      http://127.0.0.1:5000/admin
echo Tunnel target:    127.0.0.1:5000
echo Keep this console window open while people use the website.
echo.
"%VPY%" "%~dp0..\run_web.py"
if errorlevel 1 goto :server_error
exit /b 0

:python_missing
echo Python 3.11 or newer was not found.
pause
exit /b 1
:python_old
echo Python 3.11 or newer is required.
pause
exit /b 1
:venv_error
echo Could not create the application Python environment.
pause
exit /b 1
:install_error
echo Could not install website requirements. Check internet access and retry.
pause
exit /b 1
:dependency_error
echo Some website dependencies are still unavailable. Check the error above.
pause
exit /b 1
:server_error
echo Website server stopped with an error. Read the details above.
pause
exit /b 1
