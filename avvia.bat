@echo off
rem Ad Library Insights - 1-click launcher and self-healing installer (Windows).
rem Checks Python 3.10+, repairs incomplete or moved environments, verifies Chromium, then opens the app.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Ad Library Insights

set "VENV_PY=.venv\Scripts\python.exe"

if exist "%VENV_PY%" goto check_pkg

echo First installation: this takes a few minutes and requires an internet connection.
echo.

set "SYS_PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if %errorlevel%==0 (
    set "SYS_PY=py -3"
) else (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
    if !errorlevel!==0 (
        set "SYS_PY=python"
    )
)

if "%SYS_PY%"=="" (
    echo Python 3.10 or newer was not found on this PC.
    echo Download it from https://www.python.org/downloads/release/python-31317/ ^(choose "Windows installer (64-bit)" and check "Add python.exe to PATH"^), then run avvia.bat again.
    pause
    exit /b 1
)

echo Creating local virtual environment...
%SYS_PY% -m venv .venv
if not exist "%VENV_PY%" goto failed

:check_pkg
"%VENV_PY%" -c "import ad_library_insights" >nul 2>nul
if %errorlevel%==0 goto check_browser

echo Installing or repairing Ad Library Insights packages...
"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 goto failed
"%VENV_PY%" -m pip install -e .
if errorlevel 1 goto failed

:check_browser
"%VENV_PY%" -c "import os, sys; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); exe = p.chromium.executable_path; p.stop(); sys.exit(0 if exe and os.path.exists(exe) else 1)" >nul 2>nul
if %errorlevel%==0 goto run

echo Installing Playwright Chromium browser ^(one-time download^)...
"%VENV_PY%" -m playwright install chromium
if errorlevel 1 goto failed

:run
echo.
echo Ad Library Studio is starting and will open in your browser.
echo To stop the app, simply close this window.
echo.
"%VENV_PY%" -m ad_library_insights app
if errorlevel 1 (
    echo.
    echo Ad Library Studio exited with an error.
    pause
)
exit /b 0

:failed
echo.
echo Setup failed. Check your internet connection or firewall/proxy settings and run avvia.bat again.
pause
exit /b 1
