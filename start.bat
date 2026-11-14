@echo off
setlocal EnableExtensions
cd /d "%~dp0"

title VALERIA SHOES - Start
echo ================================================
echo              VALERIA SHOES
echo ================================================
echo.

set "PY_EXE="
call :find_python

if not defined PY_EXE (
    echo Python 3.11+ was not found. Trying to install Python 3.13 with winget...
    where winget >nul 2>nul
    if errorlevel 1 goto :python_missing
    winget install --id Python.Python.3.13 -e --scope user --silent --accept-package-agreements --accept-source-agreements
    if errorlevel 1 goto :python_missing
    call :find_python
)

if not defined PY_EXE goto :python_missing

echo Using Python:
"%PY_EXE%" --version
if errorlevel 1 goto :python_missing

set "VENV_DIR=%CD%\.venv"
set "VPY=%VENV_DIR%\Scripts\python.exe"

if not exist "%VPY%" (
    echo.
    echo Creating the project virtual environment...
    "%PY_EXE%" -m venv "%VENV_DIR%"
    if errorlevel 1 goto :venv_error
)

if not exist "%VPY%" goto :venv_error

"%VPY%" -c "import flask, flask_sqlalchemy; from PySide6.QtWidgets import QApplication" >nul 2>nul
if errorlevel 1 (
    echo.
    echo Installing missing project packages. This is normally needed only once...
    "%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto :install_error
) else (
    echo Project packages are already installed. Skipping pip.
)

echo.
echo Starting VALERIA SHOES...
"%VPY%" "%CD%\VALERIA_SHOES.py"
if errorlevel 1 (
    echo.
    echo The application exited with an error. See the details above.
    pause
    exit /b 1
)
exit /b 0

:find_python
set "PY_EXE="

rem 1. Prefer the Python launcher.
where py >nul 2>nul
if not errorlevel 1 (
    for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PY_EXE=%%P"
    call :validate_python
    if defined PY_EXE exit /b 0
)

rem 2. Try python from PATH.
for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY_EXE set "PY_EXE=%%P"
if defined PY_EXE (
    call :validate_python
    if defined PY_EXE exit /b 0
)

rem 3. Try python3 from PATH.
for /f "delims=" %%P in ('where python3 2^>nul') do if not defined PY_EXE set "PY_EXE=%%P"
if defined PY_EXE (
    call :validate_python
    if defined PY_EXE exit /b 0
)

rem 4. Common install directories.
call :try_python "%LocalAppData%\Programs\Python\Python314\python.exe"
if defined PY_EXE exit /b 0
call :try_python "%LocalAppData%\Programs\Python\Python313\python.exe"
if defined PY_EXE exit /b 0
call :try_python "%LocalAppData%\Programs\Python\Python312\python.exe"
if defined PY_EXE exit /b 0
call :try_python "%LocalAppData%\Programs\Python\Python311\python.exe"
if defined PY_EXE exit /b 0
call :try_python "%ProgramFiles%\Python314\python.exe"
if defined PY_EXE exit /b 0
call :try_python "%ProgramFiles%\Python313\python.exe"
if defined PY_EXE exit /b 0
call :try_python "C:\Python314\python.exe"
if defined PY_EXE exit /b 0
call :try_python "C:\Python313\python.exe"
if defined PY_EXE exit /b 0
exit /b 0

:validate_python
if not defined PY_EXE exit /b 0
"%PY_EXE%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if errorlevel 1 set "PY_EXE="
exit /b 0

:try_python
if not exist "%~1" exit /b 0
set "PY_EXE=%~1"
call :validate_python
exit /b 0

:python_missing
echo.
echo Python 3.11 or newer could not be located or installed.
echo Install Python from https://www.python.org/downloads/windows/
echo During setup, enable the option to add Python to PATH, then run start.bat again.
pause
exit /b 1

:venv_error
echo.
echo Could not create the .venv environment. Check that Python includes the venv module.
pause
exit /b 1

:install_error
echo.
echo Package installation failed. Check your internet connection and try again.
pause
exit /b 1
