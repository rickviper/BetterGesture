@echo off
REM BetterGesture Launcher with automatic model download
REM This script sets up the environment and runs BetterGesture

cd /d "%~dp0"

echo Starting BetterGesture...

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo Error: Python not found in PATH
    echo Please install Python 3.8+ from https://python.org
    pause
    exit /b 1
)

REM Check if uv is available, otherwise use pip
uv --version >nul 2>&1
if errorlevel 1 (
    echo uv not found, using pip...
    set USE_UV=0
) else (
    set USE_UV=1
)

REM Check if MediaPipe hand landmarker model exists
set MODEL_DIR=%LOCALAPPDATA%\Programs\Python\Python*\Lib\site-packages\mediapipe\modules\hand_landmark
set MODEL_PATH=%MODEL_DIR%\hand_landmarker.task
if not exist "%MODEL_PATH%" (
    echo Downloading MediaPipe hand landmarker model...
    python -c "import urllib.request, glob; import sys; paths = glob.glob(r'%LOCALAPPDATA%\Programs\Python\Python*\Lib\site-packages\mediapipe\modules\hand_landmark\hand_landmarker.task'); dest = paths[0] if paths else r'%LOCALAPPDATA%\BetterGesture\hand_landmarker.task'; urllib.request.urlretrieve('https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task', dest); print('Model downloaded successfully')"
    if errorlevel 1 (
        echo Failed to download model, continuing anyway...
    )
)

REM Check if dependencies are installed
python -c "import cv2, mediapipe, pyautogui, numpy, pynput, yaml, PIL, pystray" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    if %USE_UV%==1 (
        uv pip install -r requirements.txt
    ) else (
        pip install -r requirements.txt
    )
    if errorlevel 1 (
        echo Error: Failed to install dependencies
        pause
        exit /b 1
    )
)

REM Run BetterGesture
python main.py %*

if errorlevel 1 (
    echo.
    echo BetterGesture exited with error code %errorlevel%
    pause
)