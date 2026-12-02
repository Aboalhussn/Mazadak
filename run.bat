@echo off
setlocal EnableExtensions
title Mazadak
rem Double-click to start Mazadak and open it in the browser. Run setup.bat once first.

cd /d "%~dp0"
set "VPY=venv\Scripts\python.exe"

if not exist "%VPY%" (
    echo Mazadak is not installed yet. Double-click setup.bat first.
    echo.
    pause
    exit /b 1
)

rem Already running (for example, double-clicked twice): just open the browser.
netstat -ano | findstr /r /c:"127\.0\.0\.1:8000 .*LISTENING" >nul && (
    echo Mazadak is already running. Opening http://127.0.0.1:8000
    start "" http://127.0.0.1:8000
    exit /b 0
)

rem Apply any new database changes, e.g. after "git pull".
"%VPY%" manage.py migrate --noinput >nul || (
    echo The database could not be updated. See the error above.
    pause
    exit /b 1
)

echo.
echo  Mazadak is running at http://127.0.0.1:8000
echo  Keep this window open. Close it or press Ctrl+C to stop the site.
echo.

rem Open the browser a few seconds from now, once the server is listening.
start "" /min cmd /c "timeout /t 3 /nobreak >nul & start "" http://127.0.0.1:8000"
"%VPY%" manage.py runserver 127.0.0.1:8000

endlocal
