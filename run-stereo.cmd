@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "APP_PY=%~dp0.venv\Scripts\python.exe"
set "BASE_PY="

if exist "%APP_PY%" goto check_dependencies

rem --- Find a usable Python 3.11-3.13 to create the virtual environment ---
rem 1) the "py" launcher, 2) python on PATH, 3) python.org per-user install locations.
for %%V in (3.12 3.13 3.11) do (
    if not defined BASE_PY call :probe "py -%%V"
)
if not defined BASE_PY call :probe "python"
for %%V in (312 313 311) do (
    if not defined BASE_PY if exist "%LocalAppData%\Programs\Python\Python%%V\python.exe" set "BASE_PY=%LocalAppData%\Programs\Python\Python%%V\python.exe"
)
if not defined BASE_PY (
    echo [StereoBridge] Python 3.11, 3.12 or 3.13 was not found.
    echo [StereoBridge] Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
    exit /b 1
)
echo [StereoBridge] Creating virtual environment with: %BASE_PY%
"%BASE_PY%" -m venv "%~dp0.venv"
if errorlevel 1 exit /b 1

:check_dependencies
"%APP_PY%" -B -c "import aiohttp, numpy, soundcard" >nul 2>&1
if not errorlevel 1 goto launch
"%APP_PY%" -m ensurepip --upgrade
if errorlevel 1 exit /b 1
"%APP_PY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 exit /b 1

:launch
"%APP_PY%" -B -u "%~dp0server.py" --host 127.0.0.1 %*
exit /b %errorlevel%

:probe
rem Sets BASE_PY to the interpreter's path if the command in %~1 runs Python 3.11-3.13; otherwise leaves it unset.
for /f "usebackq delims=" %%P in (`%~1 -c "import sys;v=sys.version_info;print(sys.executable) if v[0]==3 and 11<=v[1]<=13 else None" 2^>nul`) do set "BASE_PY=%%P"
exit /b 0
