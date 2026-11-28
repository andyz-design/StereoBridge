@echo off
setlocal EnableExtensions
rem StereoBridge 4.0 - start on the Windows hotspot / ICS address.
rem Usage: StereoBridge-4.0-WiFi.cmd [host]     default host: 192.168.137.1
rem   host 0.0.0.0 = listen on every network (the PIN still protects it)
cd /d "%~dp0"
set "HOST=%~1"
if not defined HOST set "HOST=192.168.137.1"
set "PORT=8765"

rem --- 1. find the project: next to this file, or ..\work\StereoBridge-4.0 ---
set "APP=%~dp0"
if exist "%APP%server.py" goto have_app
set "APP=%~dp0..\work\StereoBridge-4.0\"
if exist "%APP%server.py" goto have_app
echo [StereoBridge] server.py was not found next to this file or in ..\work\StereoBridge-4.0
pause
exit /b 1

:have_app
rem --- 2. is the address really up? (hotspot switched off = bind error) ---
if "%HOST%"=="0.0.0.0" goto pick_python
if "%HOST%"=="127.0.0.1" goto pick_python
ipconfig | findstr /R /C:": %HOST%$" >nul
if errorlevel 1 (
    echo [StereoBridge] No network adapter has the address %HOST% right now.
    echo [StereoBridge] Turn on Mobile Hotspot or USB tethering first, wait a few seconds, then run this again.
    echo [StereoBridge] Or start with another address: %~nx0 0.0.0.0
    pause
    exit /b 1
)

:pick_python
rem --- 3. reuse an existing venv only if it already has all dependencies ---
set "PY="
rem The old v0.1 venv comes first: the firewall already allows that exact python.exe path.
if exist "%APP%..\StereoBridge-v0.1\.venv\Scripts\python.exe" set "PY=%APP%..\StereoBridge-v0.1\.venv\Scripts\python.exe"
if not defined PY if exist "%APP%..\work\StereoBridge-v0.1\.venv\Scripts\python.exe" set "PY=%APP%..\work\StereoBridge-v0.1\.venv\Scripts\python.exe"
if not defined PY if exist "%APP%.venv\Scripts\python.exe" set "PY=%APP%.venv\Scripts\python.exe"
if not defined PY goto fallback
"%PY%" -B -c "import aiohttp, numpy, soundcard" >nul 2>&1
if errorlevel 1 goto fallback

"%PY%" -B -u "%APP%server.py" --host %HOST% --port %PORT%
if errorlevel 1 pause
exit /b

:fallback
rem run-stereo.cmd creates .venv and installs requirements.txt when needed
call "%APP%run-stereo.cmd" --host %HOST% --port %PORT%
if errorlevel 1 pause
exit /b
