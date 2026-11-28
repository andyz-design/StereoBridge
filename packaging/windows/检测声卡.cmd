@echo off
rem List playback devices and channel counts; tells whether real 4.0 / 5.1 is available.
cd /d "%~dp0"
"%~dp0StereoBridge.exe" --probe %*
pause
