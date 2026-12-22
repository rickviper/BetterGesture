@echo off
setlocal
cd /d "%~dp0"
if not defined BG_ENV set "BG_ENV=.venv"
if not exist "%BG_ENV%\Scripts\python.exe" (
    python -c "import sys; sys.exit(sys.version_info < (3, 9))"
    if errorlevel 1 (
        echo Install 64-bit Python 3.9 or newer and add Python to PATH.
        exit /b 1
    )
    python -m venv "%BG_ENV%"
    if errorlevel 1 exit /b 1
)
set "PYTHON=%BG_ENV%\Scripts\python.exe"
echo Installing BetterGesture into %BG_ENV% ...
"%PYTHON%" -m pip install .
if errorlevel 1 exit /b 1
"%PYTHON%" -m pip check
if errorlevel 1 exit /b 1
"%PYTHON%" test_install.py --model
if errorlevel 1 exit /b 1
echo Setup complete. Launch BetterGesture with run.bat.
exit /b 0
