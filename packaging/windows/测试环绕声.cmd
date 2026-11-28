@echo off
rem Four independent test tones (FL 440 / FR 660 / SL 880 / SR 1320 Hz): checks the devices
rem without needing a multi-channel sound card.
cd /d "%~dp0"
"%~dp0StereoBridge.exe" --demo4 %*
