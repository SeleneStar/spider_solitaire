@echo off
setlocal
cd /d "%~dp0"

if exist "dist\SpiderSolitaire\SpiderSolitaire.exe" (
    start "" "dist\SpiderSolitaire\SpiderSolitaire.exe"
    exit /b 0
)

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b 0
)

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m pip install -r requirements.txt
    py -3w main.py
    exit /b %errorlevel%
)

echo Python 3 was not found. Install Python 3.10 or newer first.
pause
exit /b 1
