@echo off
setlocal EnableExtensions
title Mazadak setup
rem Double-click to install everything Mazadak needs on Windows, then start the site.
rem Safe to run again: it skips what is already done.

cd /d "%~dp0"

echo.
echo  ===== Mazadak setup =====
echo.

rem --- 1. Find Python 3.12 or newer -----------------------------------------
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1 && set "PY=python"
)
if not defined PY goto :no_python
echo [1/4] Python found:
%PY% --version

rem --- 2. Virtual environment -------------------------------------------------
if exist "venv\Scripts\python.exe" (
    echo [2/4] Virtual environment already exists.
) else (
    echo [2/4] Creating the virtual environment...
    %PY% -m venv venv || goto :failed
)
set "VPY=venv\Scripts\python.exe"

rem --- 3. Packages -----------------------------------------------------------
echo [3/4] Installing packages. This can take a few minutes...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q || goto :failed
"%VPY%" -m pip install -r requirements.txt --disable-pip-version-check -q || goto :failed

rem --- 4. Database -----------------------------------------------------------
echo [4/4] Preparing the database...
"%VPY%" manage.py migrate --noinput || goto :failed

echo.
echo  Installation complete.
echo.

rem --- Optional steps ----------------------------------------------------------
set "ANSWER="
set /p "ANSWER=Create an administrator account now? (y/n): "
if /i "%ANSWER%"=="y" "%VPY%" manage.py createsuperuser

set "ANSWER="
set /p "ANSWER=Add demo accounts and auctions? (y/n): "
if /i "%ANSWER%"=="y" "%VPY%" manage.py seed_demo

set "ANSWER="
set /p "ANSWER=Close ended auctions automatically every minute (Windows scheduled task)? (y/n): "
if /i "%ANSWER%"=="y" (
    schtasks /Create /TN "Mazad close_auctions" /SC MINUTE /MO 1 /F /TR "\"%CD%\%VPY%\" \"%CD%\manage.py\" close_auctions"
)

set "ANSWER="
set /p "ANSWER=Start the site now? (y/n): "
if /i "%ANSWER%"=="y" (
    echo.
    echo  Mazadak is running at http://127.0.0.1:8000
    echo  Keep this window open. Press Ctrl+C to stop it.
    echo.
    start "" http://127.0.0.1:8000
    "%VPY%" manage.py runserver 127.0.0.1:8000
)
goto :end

:no_python
echo Python 3.12 or newer was not found.
set "ANSWER="
set /p "ANSWER=Install Python 3.13 now with winget? (y/n): "
if /i not "%ANSWER%"=="y" (
    echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^), then run setup.bat again.
    goto :end
)
winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements || goto :failed
echo.
echo Python is installed. Close this window and double-click setup.bat again.
goto :end

:failed
echo.
echo Setup stopped because of the error above.

:end
echo.
pause
endlocal
