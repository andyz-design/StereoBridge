@echo off
rem StereoBridge: capture the real system sound and listen on every network of this PC.
rem Scan the QR code shown in this window with a phone camera to join.
cd /d "%~dp0"
"%~dp0StereoBridge.exe" %*
