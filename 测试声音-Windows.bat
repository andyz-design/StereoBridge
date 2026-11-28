@echo off
call "%~dp0run-stereo.cmd" --demo %*
if errorlevel 1 pause
