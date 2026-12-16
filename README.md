# BetterGesture

**Advanced Hand Gesture Control for Windows**

Control your computer with hand gestures using your webcam. BetterGesture uses MediaPipe for accurate hand tracking and provides 10 predefined gestures that you can customize to any key combination.

![Python](https://img.shields.io/badge/Python-3.8+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6?style=for-the-badge&logo=windows&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)
![MediaPipe](https://img.shields.io/badge/MediaPipe-Hand%20Tracking-4CAF50?style=for-the-badge)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6-41CD52?style=for-the-badge&logo=qt&logoColor=white)

## Screenshots

![BetterGesture Main Window](screenshots/main-window.png)
![Gesture Editor](screenshots/gesture-editor.png)
![Settings Panel](screenshots/settings-panel.png)

> 📸 Screenshots coming soon! Add your own screenshots to the `screenshots/` folder.

## Features

- **10 Predefined Gestures** - Ready to use out of the box
- **Fully Customizable** - Map any gesture to any key combination
- **Background Service** - Runs even when UI is closed
- **System Tray Integration** - Minimize to tray, pause/resume from menu
- **Auto-start** - Launch automatically with Windows
- **Mouse Control** - Control cursor with pinch gestures
- **Real-time Preview** - See camera feed with landmark overlay
- **Advanced Settings** - Camera, tracking, mouse, UI customization
- **Cross-platform Core** - Works on Windows, Linux, macOS (GUI Windows-only)

## Predefined Gestures

| Gesture | Hand Pose | Default Action | Type |
|---------|-----------|----------------|------|
| Play/Pause | Open palm (all fingers extended) | Space | Static |
| Alt+Tab | Index finger only (pointing) | Alt+Tab | Hold |
| Volume Up | Thumb up (thumbs up) | Volume Up | Static |
| Volume Down | Thumb down | Volume Down | Static |
| Mute | Fist (all fingers closed) | Volume Mute | Static |
| Next Track | Peace sign (index + middle) | Next Track | Static |
| Previous Track | Three fingers (index, middle, ring) | Previous Track | Static |
| Screenshot | Thumb + index + middle tips touching | Win+Shift+S | Static |
| Mouse Mode Toggle | Call sign (thumb + pinky) | Toggle Mouse Mode | Toggle |
| Scroll Mode | Pinch (thumb + index) hold | Scroll with hand movement | Hold |

## Installation

### Requirements

- Python 3.8+
- Windows 10/11
- Webcam

### Quick Start

```bash
# Clone or download the repository
cd BetterGesture

# Install dependencies
pip install -r requirements.txt

# Run with GUI
python main.py

# Or use the Windows launcher
run.bat
```

### Development Install

```bash
# Create virtual environment
python -m venv venv
venv\Scripts\activate

# Install in development mode
pip install -e .
```

## Usage

### GUI Mode (Default)

Run `python main.py` to launch the graphical interface:

1. **Start Service** - Begin gesture recognition
2. **Camera Preview** - See your hand with landmarks
3. **Gesture List** - Double-click any gesture to customize
4. **Statistics** - Monitor FPS, triggered gestures, uptime
5. **Settings** - Configure camera, tracking, mouse, UI

### Background/Headless Mode

Run without GUI for minimal resource usage:

```bash
python main.py --headless
```

The service runs in the background with system tray icon.

### Other Commands

```bash
# List all gestures
python main.py --list-gestures

# Reset configuration
python main.py --reset-config

# Custom config file
python main.py --config my_config.yaml

# Debug logging
python main.py --log-level DEBUG --log-file debug.log
```

## Customizing Gestures

### Via GUI

1. Open BetterGesture
2. Go to the **Gestures** panel on the left
3. Double-click any gesture to edit
4. Click **Capture Keys** and press your desired key combination
5. Adjust behavior (Static/Hold/Toggle), cooldown, sensitivity
6. Click **OK** to save

### Via Config File

Edit `config.yaml` (located in `%APPDATA%\BetterGesture\`):

```yaml
gestures:
  play_pause:
    name: "Play/Pause"
    description: "Open palm - Toggle media playback"
    enabled: true
    key_mapping: "space"
    gesture_type: "static"
    cooldown: 1.0
    sensitivity: 0.7
```

### Key Mapping Format

- Single key: `space`, `enter`, `tab`, `escape`
- Combinations: `ctrl+shift+t`, `alt+tab`, `win+shift+s`
- Special keys: `volumeup`, `volumedown`, `volumemute`, `playpause`, `nexttrack`, `prevtrack`
- Function keys: `f1` through `f24`

### Gesture Types

- **Static** - Triggers once when gesture is detected
- **Hold** - Continuously triggers while gesture is held
- **Toggle** - Switches on/off each time gesture is detected

## Advanced Configuration

### Camera Settings

```yaml
camera:
  device_index: 0        # Camera index (0 = default)
  width: 640             # Frame width
  height: 480            # Frame height
  fps: 30                # Target FPS
  backend: "CAP_DSHOW"   # Camera backend (CAP_DSHOW, CAP_MSMF, CAP_V4L2)
```

### Tracking Settings

```yaml
tracking:
  max_hands: 1                    # Number of hands to track
  min_detection_confidence: 0.7   # Detection confidence threshold
  min_tracking_confidence: 0.5    # Tracking confidence threshold
  model_complexity: 1             # 0=Light, 1=Full, 2=Heavy
```

### Mouse Control Settings

```yaml
mouse:
  enabled: true               # Enable mouse control
  smoothing_factor: 0.25      # Cursor smoothing (0.1-0.9)
  click_threshold: 0.045      # Pinch distance for click
  click_frames_required: 2    # Frames to confirm click
  scroll_sensitivity: 1.0     # Scroll speed multiplier
  dead_zone: 0.02             # Center dead zone
```

### UI Settings

```yaml
ui:
  show_preview: true      # Show camera preview
  show_landmarks: true    # Show hand landmarks
  show_gesture_name: true # Show detected gesture name
  show_fps: true          # Show FPS counter
  preview_scale: 0.8      # Preview window scale
  theme: "dark"           # dark, light, system
```

## System Tray

When minimized, BetterGesture runs in the system tray:

- **Left-click** - Restore window
- **Right-click** - Context menu:
  - Show Window
  - Pause/Resume
  - Settings
  - Quit

## Performance Tips

1. **Lower camera resolution** (640x480 or 320x240) for better FPS
2. **Use CAP_DSHOW backend** on Windows for lowest latency
3. **Enable Performance Mode** in settings for reduced processing
4. **Adjust detection confidence** - higher = more accurate but slower
5. **Close other camera applications** to avoid conflicts

## Troubleshooting

### Camera not detected
- Check camera index in settings (try 0, 1, 2...)
- Ensure no other app is using the camera
- Try different backend (CAP_MSMF, CAP_V4L2)

### Low FPS / Lag
- Reduce camera resolution
- Lower model complexity to 0 (Light)
- Enable Performance Mode
- Check CPU usage in Task Manager

### Gestures not triggering
- Ensure good lighting
- Keep hand clearly visible in frame
- Adjust sensitivity in gesture settings
- Check cooldown isn't too long

### Keys not working
- Some apps block simulated keys (run as admin)
- Test with "Test Mapping" button in gesture editor
- Check key mapping format

### Auto-start not working
- Run as administrator once to create shortcut
- Check Windows Startup folder: `shell:startup`
- Verify shortcut target is correct

## Architecture

```
BetterGesture/
├── main.py              # Entry point
├── config.py            # Configuration management
├── gestures.py          # Gesture recognition engine
├── keymap.py            # Key mapping & execution
├── gesture_service.py   # Background service
├── system_tray.py       # System tray integration
├── gui.py               # PyQt6 GUI application
├── requirements.txt     # Dependencies
└── run.bat             # Windows launcher
```

### Core Components

- **ConfigManager** - YAML-based configuration with defaults
- **GestureRecognizer** - MediaPipe-based hand landmark analysis
- **GestureEngine** - High-level gesture detection with cooldowns
- **KeyMapper** - Parses and executes key combinations
- **MouseController** - Smooth cursor control with pinch gestures
- **GestureService** - Threaded background processing
- **SystemTray** - Windows system tray integration

## Building Executable

```bash
# Install PyInstaller
pip install pyinstaller

# Build single executable
pyinstaller --onefile --windowed --icon=icon.ico \
  --add-data "config.py;." \
  --add-data "gestures.py;." \
  --add-data "keymap.py;." \
  --add-data "gesture_service.py;." \
  --add-data "system_tray.py;." \
  --add-data "gui.py;." \
  main.py

# Output: dist/main.exe
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## License

MIT License - See LICENSE file for details.

## Acknowledgments

- [MediaPipe](https://mediapipe.dev/) - Hand tracking
- [OpenCV](https://opencv.org/) - Computer vision
- [PyAutoGUI](https://pyautogui.readthedocs.io/) - Input automation
- [PyQt6](https://www.qt.io/) - GUI framework
- [pystray](https://github.com/moses-palmer/pystray) - System tray

## Support

- **Issues**: GitHub Issues
- **Discussions**: GitHub Discussions
- **Documentation**: This README

---

**BetterGesture** - Control your computer with a wave of your hand! ✋