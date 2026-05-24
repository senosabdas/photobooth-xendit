@echo off
title Photobooth App

:: Check if uv is installed
where uv >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] uv not found. Installing uv...
    powershell -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install uv. Please install manually: https://docs.astral.sh/uv/getting-started/installation/
        pause
        exit /b 1
    )
    echo [OK] uv installed successfully.
)

:: Sync dependencies
echo [INFO] Syncing dependencies...
uv sync --no-dev
if %errorlevel% neq 0 (
    echo [ERROR] Failed to sync dependencies.
    pause
    exit /b 1
)

:: Kill any process already using port 8000
echo [INFO] Checking port 8000...
powershell -Command "$c = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue; if ($c -and $c.OwningProcess) { Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue }"
echo [INFO] Port 8000 cleared.

:: Launch digiCamControl if installed and not already running
set "DCC_EXE=C:\Program Files (x86)\digiCamControl\CameraControl.exe"
if exist "%DCC_EXE%" (
    tasklist /FI "IMAGENAME eq CameraControl.exe" 2>nul | find /I "CameraControl.exe" >nul
    if %errorlevel% neq 0 (
        echo [INFO] Starting digiCamControl minimized...
        start /min "" "%DCC_EXE%"
        :: Wait 5 seconds for digiCamControl to initialize and start web server
        timeout /t 5 /nobreak >nul
        echo [INFO] digiCamControl started.
    ) else (
        echo [INFO] digiCamControl already running.
    )
) else (
    echo [INFO] digiCamControl not found at default path, skipping.
)

:: Start the app
echo [INFO] Starting Photobooth App on http://localhost:8000
echo [INFO] Press Ctrl+C to stop.
echo.
uv run photobooth

pause
