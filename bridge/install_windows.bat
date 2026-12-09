@echo off
chcp 65001 >nul
title X3LYZE Point-Cloud Console — Windows Telemetry Installer

echo.
echo ============================================================
echo   X3LYZE 4K Point-Cloud Console — Live Telemetry Setup
echo   Auto-detects CPU, GPU (NVIDIA/AMD/Intel), RAM, Net, Drives
echo ============================================================
echo.

set "BRIDGE_DIR=%~dp0"
set "SCRIPT=%BRIDGE_DIR%telemetry_bridge.py"
if not exist "%SCRIPT%" set "SCRIPT=%BRIDGE_DIR%telemetry_bridge.pyw"

where py >nul 2>&1 && (set "PY=py -3") || (
    where python >nul 2>&1 && (set "PY=python") || (
        echo [ERROR] Python 3 not found!
        echo Install Python 3 from https://www.python.org/downloads/
        echo Make sure to check "Add Python to PATH".
        echo.
        pause
        exit /b 1
    )
)

echo [1/3] Detecting your hardware and Wallpaper Engine folder...
echo.
%PY% "%SCRIPT%" --once
if errorlevel 1 (
    echo.
    echo [ERROR] Hardware test failed. Please check Python output above.
    pause
    exit /b 1
)

echo.
echo [2/3] Starting background telemetry bridge silently...
wscript.exe "%BRIDGE_DIR%Start_Live_Telemetry.vbs"
echo [OK] Telemetry bridge is now running in the background (~0%% CPU).

echo.
set /p AUTOSTART="[3/3] Add live telemetry to Windows Startup? (Y/N): "
if /I "%AUTOSTART%"=="Y" (
    set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
    powershell -NoProfile -Command "$ws=New-Object -ComObject WScript.Shell; $sc=$ws.CreateShortcut('%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\X3LYZE_Live_Telemetry.lnk'); $sc.TargetPath='wscript.exe'; $sc.Arguments='\"%BRIDGE_DIR%Start_Live_Telemetry.vbs\"'; $sc.WorkingDirectory='%BRIDGE_DIR%'; $sc.Save()"
    echo [OK] Added to Windows Startup!
) else (
    echo [SKIP] You can start it manually anytime via Start_Live_Telemetry.vbs
)

echo.
echo ============================================================
echo   Done! Reload the wallpaper in Wallpaper Engine to see
echo   your live hardware telemetry.
echo ============================================================
echo.
pause
