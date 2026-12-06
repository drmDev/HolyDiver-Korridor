@echo off
rem DEV ONLY (not in the release): starts the build helper (read-only) and the dev tools (they change game memory:
rem F9 boss, F10 invincible, F11 finish boss, F6 speed x10, 3 Rosaries per run). Extra arguments go to the helper.
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    echo Python not found. Install Python 3.11+ from python.org, then run install.bat.
    pause
    exit /b 1
)
start "" pythonw tools\build_helper.py %*
start "" pythonw tools\dev\devtools.py
