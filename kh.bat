@echo off
rem KORRIDOR Helper: build advice + in-game overlay + difficulty (writes game memory).
rem Runs in this console window so startup errors stay visible. Extra arguments go to the helper (e.g. --selftest).
cd /d "%~dp0"
python tools\build_helper.py %*
pause
