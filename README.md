# Gesture Mouse

Control your Windows mouse entirely through hand gestures detected by your webcam. Gesture Mouse uses MediaPipe for real-time hand tracking and PyAutoGUI to send standard mouse events to the operating system.

## Features

- **Real-time hand tracking** — 21 landmarks at 20+ FPS
- **Cursor control** — index finger drives the cursor with smoothing
- **Left click** — pinch thumb and index finger
- **Double click** — two quick pinches
- **Right click** — pinch thumb and middle finger
- **Drag and drop** — hold thumb-index pinch
- **Scroll** — two fingers extended, move up/down
- **Air Mouse mode** — amplified cursor range for distance control
- **Safety** — ESC emergency stop, pause/resume, cursor freeze on tracking loss
- **Settings GUI** — sensitivity, thresholds, camera selection, gesture toggles

## Requirements

- Windows 10/11
- Python 3.10 or newer
- Webcam
- Good lighting recommended

## Installation

1. Clone or download this project.

2. Create and activate a virtual environment (recommended):

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

1. Start the application:

```bash
python -m gesture_mouse.main
```

2. Click **Start** in the settings panel.
3. Hold your hand in front of the webcam with the palm facing the camera.
4. Extend your index finger to move the cursor.

### Gesture Cheat Sheet

| Gesture | Action |
|---------|--------|
| Index finger extended | Move cursor |
| Pinch thumb + index | Left click |
| Two quick pinches | Double click |
| Pinch thumb + middle | Right click |
| Hold thumb + index pinch | Drag and drop |
| Index + middle extended, move vertically | Scroll up/down |

### Safety Controls

| Key / Button | Action |
|--------------|--------|
| **ESC** | Emergency stop (pauses all mouse control) |
| **Pause** | Temporarily disable gestures |
| **Resume** | Re-enable gestures |
| **Stop** | Stop tracking and release camera |

When your hand leaves the camera frame, the cursor freezes in place.

## Settings Guide

| Setting | Description |
|---------|-------------|
| Cursor Sensitivity | How far the cursor moves relative to finger movement |
| Smoothing Level | Higher = smoother but slightly more latency |
| Pinch Threshold | How close thumb and finger must be to register a pinch |
| Right Pinch Threshold | Threshold for thumb-middle right click |
| Scroll Sensitivity | Scroll speed with two-finger gesture |
| Tracking Margin | Dead zone at camera edges (reduces jitter) |
| Air Mouse Boost | Extra sensitivity when hand is farther from camera |
| Air Mouse Mode | Enable distance-based cursor amplification |

Settings are saved automatically to `%USERPROFILE%\.gesture_mouse\settings.json`.

## Project Structure

```
gesture_mouse/
├── main.py               # Application entry point and frame loop
├── hand_tracker.py       # MediaPipe + OpenCV camera pipeline
├── gesture_recognizer.py # Gesture detection and state machine
├── mouse_controller.py   # Screen mapping and PyAutoGUI actions
├── utils.py              # Math, smoothing, FPS, drawing helpers
├── settings.py           # Settings dataclass and JSON persistence
└── gui.py                # CustomTkinter settings panel
```

## Performance Tips

- Use a well-lit room with a plain background behind your hand.
- Keep your hand 30–60 cm from the webcam for best tracking.
- Lower smoothing if you want snappier response; raise it if the cursor jitters.
- Reduce tracking margin if you need full-screen reach.
- Close other heavy camera applications to free bandwidth.
- A 640×480 camera resolution balances speed and accuracy.

## Building a Windows Executable

Install PyInstaller:

```bash
pip install pyinstaller
```

### Option A: One-folder build (recommended)

Faster startup and easier debugging:

```bash
pyinstaller build.spec
```

Output: `dist/GestureMouse/GestureMouse.exe`

### Option B: One-file build

```bash
pyinstaller --onefile --windowed --name GestureMouse gesture_mouse/main.py
```

### Notes

- First launch may take longer while Windows scans the executable.
- Allow camera access when Windows prompts you.
- Some antivirus tools flag PyInstaller bundles; add an exception if needed.
- Run as the same user session where you want to control the mouse.

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `mediapipe has no attribute 'solutions'` | Update to the latest project code; it uses the MediaPipe Tasks API |
| First run is slow | The hand model downloads once to `%USERPROFILE%\.gesture_mouse\` |
| Camera not found | Click **Refresh Cameras**, try a different index |
| Cursor jitters | Increase smoothing or tracking margin |
| Clicks not registering | Lower pinch threshold in settings |
| Too many accidental clicks | Raise pinch threshold or increase click cooldown |
| Low FPS | Ensure no other apps use the camera; close background apps |
| Mouse does not move | Click **Resume** if paused; confirm hand is visible |
| PyAutoGUI fails | Run the app in your normal desktop session (not elevated differently) |

## Future Extensions

- Presentation Mode (swipe for slides)
- Media Mode (play/pause, volume)
- On-screen virtual keyboard

## License

MIT — use freely for personal and educational projects.
