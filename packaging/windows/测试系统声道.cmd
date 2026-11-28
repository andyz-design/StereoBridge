@echo off
rem Play about 1 s on each physical channel of the Windows default output (FL, FR, BL, BR, ...).
cd /d "%~dp0"
"%~dp0StereoBridge.exe" --play-test %*
pause
