@echo off
rem Holy Diver: install the Python libraries it needs (once).
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Python not found. Install Python 3.11+ from python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
python -m pip install --user -r requirements.txt
if errorlevel 1 (
    echo Could not install the libraries. See the messages above.
    pause
    exit /b 1
)
echo Done. Start holydiver.bat next.
pause
