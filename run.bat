@echo off
setlocal
cd /d "%~dp0"
if not defined BG_ENV set "BG_ENV=.venv"
set "PYTHON=%BG_ENV%\Scripts\python.exe"
if not exist "%PYTHON%" goto setup
"%PYTHON%" -c "import cv2, numpy, pyautogui, pynput, yaml, PIL, pystray, psutil, PyQt6.QtWidgets; from importlib.util import find_spec; assert find_spec('mediapipe')" >nul 2>&1
if not errorlevel 1 goto launch

:setup
call setup.bat
if errorlevel 1 (
    echo Setup failed. Check the errors above and run setup.bat to retry.
    exit /b 1
)

:launch
"%PYTHON%" main.py %*
exit /b %errorlevel%
