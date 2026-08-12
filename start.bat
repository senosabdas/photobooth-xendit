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

:: digiCamControl is no longer launched here. The app launches it automatically
:: when the selected camera backend is Digicamcontrol (see Camera Settings),
:: and closes it when the backend is Canon EDSDK (it would block the SDK).

:: Start the app
echo [INFO] Starting Photobooth App on http://localhost:8000
echo [INFO] Press Ctrl+C to stop.
echo.
uv run photobooth

pause
