@echo off
rem StereoBridge with an English console: capture the real system sound and listen on every network.
rem Scan the QR code shown in this window with a phone camera to join.
cd /d "%~dp0"
"%~dp0StereoBridge.exe" --lang en %*
