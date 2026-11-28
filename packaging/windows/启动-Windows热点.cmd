@echo off
rem StereoBridge on the Windows Mobile Hotspot address only (192.168.137.1).
rem Turn on Mobile Hotspot first, connect the phones to it, then run this.
cd /d "%~dp0"
ipconfig | findstr /R /C:": 192.168.137.1$" >nul
if errorlevel 1 (
    echo [StereoBridge] Mobile Hotspot is not on: no adapter has 192.168.137.1 right now.
    echo [StereoBridge] Turn on Mobile Hotspot, wait a few seconds and run this again,
    echo [StereoBridge] or use the other launcher to listen on every network.
    pause
    exit /b 1
)
"%~dp0StereoBridge.exe" --host 192.168.137.1 %*
