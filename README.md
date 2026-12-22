# BetterGesture

![Windows 10 and 11](https://img.shields.io/badge/Windows-10%20%7C%2011-3279b7?style=flat-square)
![Python 3.9 or newer](https://img.shields.io/badge/Python-3.9%2B-3776ab?style=flat-square&logo=python&logoColor=white)
![MediaPipe Hand Landmarker](https://img.shields.io/badge/MediaPipe-Hand%20Landmarker-28705a?style=flat-square)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-367344?style=flat-square&logo=qt&logoColor=white)
[![MIT license](https://img.shields.io/badge/License-MIT-fd995c?style=flat-square)](LICENSE)

Control a Windows PC with your webcam. Open your palm to pause a video, point to switch windows, or use a pinch to scroll. BetterGesture has ten actions and thirteen hand poses to choose from.

## See it in action

[![Recorded hand opening twice to pause and resume a sunset driving video](docs/images/demo.webp)](docs/bettergesture-demo.mp4)

[Watch or download the 13-second MP4](docs/bettergesture-demo.mp4)

The first open palm pauses playback. The second resumes it. The demo uses recorded hand footage in slow motion. MediaPipe extracts the landmarks, and BetterGesture recognizes the pose. Only Play/Pause is enabled. The demo sends its Space shortcut to an isolated Qt player through Qt Test, so it doesn't control other windows.

## Windows setup

You'll need a webcam and 64-bit Python 3.9 or newer on PATH. The first install needs internet access. From PowerShell in the project folder, run

```powershell
.\setup.bat
.\run.bat
```

You can also double-click **run.bat** to set up and launch the app in one step. Setup installs BetterGesture into `.venv`, checks the dependencies, and loads the hand tracking model without opening the camera. Run **setup.bat** again after updating the project to refresh the installed commands.

If the model is missing, BetterGesture downloads and verifies it, then caches it at `%LOCALAPPDATA%\BetterGesture\hand_landmarker.task`. For offline use, put a compatible `hand_landmarker.task` in the project directory before starting the service.

### First run

1. The service starts automatically by default. If the status reads **OFFLINE**, click **Start service**.
2. Focus a video player that uses Space for play and pause. Keep your hand visible, palm facing the camera with all five fingers spread.
3. Hold briefly, lower your hand, then repeat after the cooldown to resume. The shortcut goes to the focused application.
4. Select **Pause** to suspend recognition or **Stop service** to release the camera. Closing the window minimizes it to the tray by default. Choose **File → Exit** to quit.

## Interface

![BetterGesture dashboard with ten gesture mappings, service controls, camera preview and statistics](docs/images/dashboard.png)

| Gesture editor | Mouse settings |
| --- | --- |
| ![Editor for hand pose, shortcut, behavior, cooldown and sensitivity](docs/images/gesture-editor.png) | ![Mouse controls for smoothing, click distance, confirmation frames and scroll speed](docs/images/settings.png) |

Double-click a mapping to change its **Hand pose**. Choosing a pose already assigned to another action prompts you to swap the two poses. Their shortcuts stay in place. Three additional poses are available by default — index and pinky, four fingers with the thumb tucked, and thumb out with index up.

Enter a shortcut or select **Capture Keys** and press a combination. Escape cancels capture. **Test Mapping** sends the shortcut immediately. Select **OK** to save.

## Default gestures

| Action | Pose | Output |
| --- | --- | --- |
| Play/Pause | Open palm with all five fingers extended | Space |
| Switch windows | Index only | Hold Alt+Tab |
| Volume up | Thumb up, fingers curled | Volume Up |
| Volume down | Thumb down, fingers curled | Volume Down |
| Mute/Unmute | Closed fist with thumb tucked | Volume Mute |
| Next track | Index and middle only | Next Track |
| Previous track | Index, middle and ring only | Previous Track |
| Screenshot | Thumb, index and middle tips together, ring and pinky curled | Win+Shift+S |
| Mouse mode | Thumb and pinky only | Toggle pointer control |
| Scroll | Thumb and index touching, other three fingers raised | Move vertically in mouse mode |

In mouse mode, move your index fingertip to move the cursor. Pinch your thumb to your middle finger for a left click or to your ring finger for a right click. Repeat the thumb-and-pinky gesture to return to keyboard mode. Leave the two mouse actions' shortcuts blank to use their built-in behavior.

### Recognition and sensitivity

BetterGesture scales its thresholds to palm size and checks consecutive frames before triggering a pose. Higher **Sensitivity** reduces the number of frames needed. Lower it if brief movements trigger shortcuts. **Cooldown** sets the minimum time between activations.

- **Static** sends the shortcut once per distinct pose.
- **Hold** keeps the keys down while the pose is present and releases them on tracking loss.
- **Toggle** alternates between holding and releasing the shortcut on successive activations.

## Configuration and commands

Settings are saved in `%APPDATA%\BetterGesture\config.yaml`. Existing profiles without a `pose` field inherit the preset poses. Each pose should be assigned only once. For example, to change Play/Pause to the index-and-pinky pose, use this partial profile.

```yaml
gestures:
  play_pause:
    pose: rock_on
    key_mapping: ctrl+shift+p
    gesture_type: static
    cooldown: 1.0
    sensitivity: 0.7
```

Run these from the project folder. You can combine `--config` with other options.

```powershell
.\run.bat --list-gestures
.\run.bat --config my_config.yaml
.\run.bat --headless
.\run.bat --log-level DEBUG --log-file debug.log
```

To reset one profile, run `.\run.bat --config my_config.yaml --reset-config`. This overwrites the specified file. **Reset all** in the dashboard restores gesture defaults while retaining camera and UI settings.

## Troubleshooting

- **Camera unavailable** — Close other camera apps. Under **Settings → Camera**, check the device index and test another backend such as CAP_MSMF. Stop the service before running the camera test.
- **Slow preview** — Try 640×480 and one hand. **Settings → Advanced → Performance Mode** limits the preview to about 15 updates per second. Recognition continues on the processing thread.
- **Missed gestures** — Keep your wrist and fingertips in frame, face the camera, and use even lighting. Check that the action is enabled and the cooldown has elapsed.
- **Missing model** — Run `.\.venv\Scripts\python.exe test_install.py --model` to check dependencies and load the model without using the webcam.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe main.py
```

The tests use synthetic landmarks, temporary configuration files, isolated input calls, and offscreen Qt widgets. For hardware verification, check tracking, pause and resume, camera release, and tray exit on a Windows desktop with a webcam.

## License and demo credits

BetterGesture is available under the [MIT license](LICENSE). The demo uses a cropped, slowed and looped excerpt of [OpenCV Zoo's palm detection footage](https://github.com/opencv/opencv_zoo/tree/main/models/palm_detection_mediapipe/example_outputs) under the [Apache License 2.0](docs/OpenCV-LICENSE.txt). The detection boxes in that excerpt are part of the original footage.
