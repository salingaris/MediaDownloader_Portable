@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

if not exist "Downloads" mkdir "Downloads"

set "PY_CMD="
where python >nul 2>&1 && set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>&1 && set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [ERROR] Python 3.10+ was not found on PATH.
    echo Install Python from https://www.python.org/ and run Start_Universal.bat again.
    pause
    exit /b 1
)

%PY_CMD% "Source\Universal_Manager.py"
if errorlevel 1 (
    echo.
    echo [ERROR] Universal_Manager.py exited with an error.
    pause
)
endlocal