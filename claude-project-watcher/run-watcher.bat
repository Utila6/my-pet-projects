@echo off
REM Double-click this file to start the Claude Project Watcher on Windows.
REM It keeps running in this window until you close it or press Ctrl+C.

cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
    python watcher.py
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        py watcher.py
    ) else (
        echo Python was not found on your PATH.
        echo Install Python from https://www.python.org/downloads/ and tick
        echo "Add Python to PATH" during setup, then run this again.
    )
)

echo.
echo The watcher has stopped. Press any key to close this window.
pause >nul
