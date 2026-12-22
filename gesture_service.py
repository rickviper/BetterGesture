"""
Background gesture service for BetterGesture.
Runs independently of the UI.
Uses MediaPipe Tasks API for hand landmark detection.
"""
import cv2
import numpy as np
import time
import threading
import logging
import tempfile
import urllib.request
import hashlib
import os
from pathlib import Path
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass

from config import get_config, ConfigManager
from gestures import GestureEngine, HandLandmarks
from keymap import get_key_mapper, MouseController


@dataclass
class ServiceStats:
    """Runtime statistics for the service."""
    frames_processed: int = 0
    gestures_triggered: int = 0
    errors: int = 0
    start_time: float = 0
    last_fps: float = 0.0
    avg_fps: float = 0.0


class GestureService:
    """
    Background service for gesture recognition.
    Runs in a separate thread, independent of UI.
    """

    def __init__(self, config_manager: ConfigManager = None,
                 on_gesture: Callable[[Dict[str, Any]], None] = None,
                 on_stats: Callable[[ServiceStats], None] = None,
                 on_error: Callable[[str], None] = None):
        self.config = config_manager or get_config()
        self.on_gesture = on_gesture
        self.on_stats = on_stats
        self.on_error = on_error

        # Components
        self.engine = GestureEngine(self.config)
        self.key_mapper = get_key_mapper()
        self.mouse_controller = MouseController(self.config.config)

        # MediaPipe (new Tasks API)
        self.landmarker = None
        self.cap = None
        self._click_frames = {"left": 0, "right": 0}

        # Threading
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._lock = threading.RLock()

        # State
        self.running = False
        self.paused = False
        self.mouse_mode = False
        self.stats = ServiceStats()
        self.last_hand_y = None

        # Camera
        self.camera_index = self.config.config.camera.device_index
        self.camera_width = self.config.config.camera.width
        self.camera_height = self.config.config.camera.height

        # FPS calculation
        self._fps_start = time.time()
        self._fps_frames = 0

        # Callbacks for UI updates
        self._frame_callback: Optional[Callable[[np.ndarray], None]] = None
        self._mode_callback: Optional[Callable[[bool], None]] = None

    def _init_mediapipe(self):
        """Initialize MediaPipe Hand Landmarker using Tasks API."""
        try:
            import mediapipe as mp
            self._mp = mp
            from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode
            from mediapipe.tasks.python import BaseOptions

            tracking = self.config.config.tracking

            # Model path - use built-in model
            model_path = self._get_model_path()

            options = HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path),
                num_hands=tracking.max_hands,
                min_hand_detection_confidence=tracking.min_detection_confidence,
                min_hand_presence_confidence=tracking.min_tracking_confidence,
                min_tracking_confidence=tracking.min_tracking_confidence,
                running_mode=RunningMode.VIDEO
            )

            self.landmarker = HandLandmarker.create_from_options(options)
            logging.info("MediaPipe Hand Landmarker initialized")

        except Exception as e:
            logging.error(f"Failed to initialize MediaPipe: {e}")
            raise

    def _get_model_path(self) -> str:
        """Get the path to the hand landmarker model."""
        # Try to find the model in the mediapipe modules directory
        import mediapipe
        base_path = Path(mediapipe.__file__).parent / "modules" / "hand_landmark"
        model_file = base_path / "hand_landmarker.task"

        if model_file.exists():
            return str(model_file)

        cache = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BetterGesture"
        for path in (Path("hand_landmarker.task"), cache / "hand_landmarker.task"):
            if path.is_file():
                return str(path.resolve())

        cache.mkdir(parents=True, exist_ok=True)
        url = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
               "hand_landmarker/float16/1/hand_landmarker.task")
        target = cache / "hand_landmarker.task"
        with urllib.request.urlopen(url, timeout=20) as response:
            model = response.read(8_000_000)
        if hashlib.sha256(model).hexdigest() != (
            "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
        ):
            raise ValueError("Downloaded hand landmarker model failed validation")
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
            tmp.write(model)
        Path(tmp.name).replace(target)
        return str(target)

    def _init_camera(self) -> bool:
        """Initialize camera capture with automatic backend fallback."""
        # Try configured backend first, then fallbacks
        backend_priority = [
            self.config.config.camera.backend,
            'CAP_DSHOW',  # Best for Windows
            'CAP_MSMF',   # Media Foundation
            'CAP_ANY',    # Auto-detect
        ]
        
        # Remove duplicates while preserving order
        seen = set()
        backend_priority = [b for b in backend_priority if not (b in seen or seen.add(b))]

        backend_map = {
            'CAP_DSHOW': cv2.CAP_DSHOW,
            'CAP_MSMF': cv2.CAP_MSMF,
            'CAP_V4L2': cv2.CAP_V4L2,
            'CAP_ANY': cv2.CAP_ANY,
        }

        # Try each backend with the configured camera index first
        for backend_name in backend_priority:
            backend = backend_map.get(backend_name, cv2.CAP_ANY)
            self._log(f"Trying camera {self.camera_index} with {backend_name}")
            self.cap = cv2.VideoCapture(self.camera_index, backend)

            if self.cap.isOpened():
                # Test if we can actually read a frame
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    self._log(f"Camera {self.camera_index} opened with {backend_name}")
                    break
                else:
                    self.cap.release()
                    self.cap = None
            else:
                if self.cap:
                    self.cap.release()
                    self.cap = None

        # If configured index failed, try other indices (0, 1, 2)
        if self.cap is None or not self.cap.isOpened():
            self._log(f"Configured camera {self.camera_index} failed, trying other indices...")
            for idx in [0, 1, 2]:
                if idx == self.camera_index:
                    continue  # Already tried
                for backend_name in backend_priority:
                    backend = backend_map.get(backend_name, cv2.CAP_ANY)
                    self._log(f"Trying camera {idx} with {backend_name}")
                    self.cap = cv2.VideoCapture(idx, backend)

                    if self.cap.isOpened():
                        ret, frame = self.cap.read()
                        if ret and frame is not None:
                            self._log(f"Camera {idx} opened with {backend_name}")
                            self.camera_index = idx
                            self.config.config.camera.device_index = idx
                            break
                        else:
                            self.cap.release()
                            self.cap = None
                    else:
                        if self.cap:
                            self.cap.release()
                            self.cap = None
                if self.cap and self.cap.isOpened():
                    break

        if self.cap is None or not self.cap.isOpened():
            self._log("Failed to open any camera", logging.ERROR)
            return False

        # Set camera properties
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.camera_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.camera_height)
        self.cap.set(cv2.CAP_PROP_FPS, self.config.config.camera.fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce latency

        # Verify settings
        actual_width = self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        actual_height = self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        actual_fps = self.cap.get(cv2.CAP_PROP_FPS)
        self._log(f"Camera initialized: {int(actual_width)}x{int(actual_height)} @ {actual_fps:.0f}fps")

        return True

    def start(self) -> bool:
        """Start the gesture service."""
        if self.running:
            return True

        try:
            self.update_config()
            # Initialize MediaPipe
            self._init_mediapipe()

            # Initialize camera
            if not self._init_camera():
                error_msg = "No camera found. Please connect a webcam and ensure it's not being used by another application."
                self._log(error_msg, logging.ERROR)
                self._cleanup()
                self._notify_error(error_msg)
                return False

            # Reset state
            self._stop_event.clear()
            self.paused = False
            self._pause_event.clear()
            self.stats = ServiceStats()
            self.stats.start_time = time.time()
            self._fps_start = time.time()
            self._fps_frames = 0

            # Start processing thread
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self.running = True
            self._thread.start()
            self._log("Gesture service started")
            return True

        except Exception as e:
            self._log(f"Failed to start service: {e}", logging.ERROR)
            self.running = False
            self._cleanup()
            self._notify_error(str(e))
            return False

    def stop(self):
        """Stop the gesture service."""
        if not self.running:
            return

        self._stop_event.set()

        with self._lock:
            self._reset_input()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)
            if self._thread.is_alive():
                self._log("Still waiting for camera shutdown", logging.WARNING)
                return
        self._log("Gesture service stopped")

    def pause(self):
        """Pause gesture processing (keep camera running)."""
        self.paused = True
        self._pause_event.set()
        with self._lock:
            self._reset_input()
        self._log("Gesture service paused")

    def resume(self):
        """Resume gesture processing."""
        self.paused = False
        self._pause_event.clear()
        self._log("Gesture service resumed")

    def toggle_pause(self):
        """Toggle pause state."""
        if self.paused:
            self.resume()
        else:
            self.pause()

    def set_frame_callback(self, callback: Callable[[np.ndarray], None]):
        """Set callback for processed frames (for UI preview)."""
        self._frame_callback = callback

    def set_mode_callback(self, callback: Callable[[bool], None]):
        """Set callback for mouse mode changes."""
        self._mode_callback = callback

    def reset_actions(self):
        with self._lock:
            self._reset_input()

    def _reset_input(self):
        self.key_mapper.release_all()
        self.engine.reset()
        self.mouse_mode = False
        self.last_hand_y = None
        self._click_frames = {"left": 0, "right": 0}

    def _cleanup(self):
        with self._lock:
            self._reset_input()
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self.landmarker is not None:
            self.landmarker.close()
            self.landmarker = None

    def _run_loop(self):
        """Keep capture and native resource cleanup on the same worker."""
        timestamp = -1
        try:
            while not self._stop_event.is_set():
                if self._pause_event.is_set():
                    self._stop_event.wait(0.05)
                    continue
                try:
                    ret, frame = self.cap.read()
                    if not ret or frame is None:
                        raise RuntimeError("Failed to read camera frame")
                    frame = cv2.flip(frame, 1)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
                    timestamp = max(timestamp + 1, time.monotonic_ns() // 1_000_000)
                    result = self.landmarker.detect_for_video(image, timestamp)
                    with self._lock:
                        if self._pause_event.is_set() or self._stop_event.is_set():
                            continue
                        self._process_landmarks(frame, result)
                    callback = self._frame_callback
                    if callback and self.config.config.ui.show_preview:
                        scale = self.config.config.ui.preview_scale
                        if scale != 1.0:
                            frame = cv2.resize(frame, None, fx=scale, fy=scale)
                        callback(frame)
                    self._update_stats()
                except Exception as error:
                    self.stats.errors += 1
                    with self._lock:
                        self._reset_input()
                    self._log(f"Frame processing error: {error}", logging.ERROR)
                    self._stop_event.wait(0.1)
        finally:
            self._cleanup()
            self.running = False

    def _process_landmarks(self, frame: np.ndarray, result) -> np.ndarray:
        """Dispatch actions once per camera frame, including frames with no hands."""
        hands = []
        for index, points in enumerate(result.hand_landmarks):
            labels = result.handedness[index] if index < len(result.handedness) else []
            hands.append(HandLandmarks(
                landmarks=[(lm.x, lm.y, lm.z) for lm in points],
                handedness=labels[0].category_name if labels else "Right",
                confidence=labels[0].score if labels else 1.0,
            ))

        actions = self.engine.detect_frame(hands)
        if actions["toggle_state"] != self.mouse_mode:
            self.mouse_mode = actions["toggle_state"]
            if self._mode_callback:
                self._mode_callback(self.mouse_mode)

        success = self.key_mapper.sync_held_mappings(self.engine.active_mappings.values())
        for triggered in actions["triggered"]:
            self._execute_gesture(triggered, success)

        if self.mouse_mode and "fingers" in actions:
            self._handle_mouse_control(hands[0], actions, frame)
        else:
            self.last_hand_y = None
            self._click_frames = {"left": 0, "right": 0}

        self.stats.frames_processed += 1
        ui = self.config.config.ui
        if not self._frame_callback or not ui.show_preview:
            return frame
        if ui.show_landmarks:
            self._draw_landmarks(frame, result.hand_landmarks)
        if ui.show_gesture_name:
            if actions["static_gesture"]:
                cv2.putText(frame, actions["static_gesture"], (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            mode = "Mouse Mode" if self.mouse_mode else "Keyboard Mode"
            cv2.putText(frame, mode, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        if ui.show_fps:
            cv2.putText(frame, f"FPS: {self.stats.last_fps:.1f}",
                        (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (255, 255, 255), 1)
        return frame

    def _draw_landmarks(self, frame: np.ndarray, hand_landmarks_list):
        """Draw hand landmarks on frame."""
        # Simple landmark drawing without mp.solutions.drawing_utils
        h, w = frame.shape[:2]

        # Connections for hand skeleton
        connections = [
            (0, 1), (1, 2), (2, 3), (3, 4),  # thumb
            (0, 5), (5, 6), (6, 7), (7, 8),  # index
            (5, 9), (9, 10), (10, 11), (11, 12),  # middle
            (9, 13), (13, 14), (14, 15), (15, 16),  # ring
            (13, 17), (17, 18), (18, 19), (19, 20),  # pinky
            (0, 17)  # palm
        ]

        for hand_landmarks in hand_landmarks_list:
            # Draw connections
            for start_idx, end_idx in connections:
                if start_idx < len(hand_landmarks) and end_idx < len(hand_landmarks):
                    start = hand_landmarks[start_idx]
                    end = hand_landmarks[end_idx]
                    x1, y1 = int(start.x * w), int(start.y * h)
                    x2, y2 = int(end.x * w), int(end.y * h)
                    cv2.line(frame, (x1, y1), (x2, y2), (255, 0, 0), 2)

            # Draw landmarks
            for lm in hand_landmarks:
                x, y = int(lm.x * w), int(lm.y * h)
                cv2.circle(frame, (x, y), 3, (0, 255, 0), -1)

    def _handle_mouse_control(self, hand: HandLandmarks, results: Dict, frame: np.ndarray):
        """Handle mouse movement and clicks in mouse mode."""
        mouse_cfg = self.config.config.mouse

        if not mouse_cfg.enabled:
            return

        # Move cursor with index finger
        index_tip = hand.get_point(8)  # INDEX_TIP
        self.mouse_controller.move_to(index_tip[0], index_tip[1])

        for button in self._click_frames:
            if results[button + "_click"] and not results["scroll_pinch"]:
                self._click_frames[button] += 1
                if self._click_frames[button] == mouse_cfg.click_frames_required:
                    self.mouse_controller.click(button)
            else:
                self._click_frames[button] = 0

        # Scroll (pinch + vertical movement)
        if results['scroll_pinch'] and self.last_hand_y is not None:
            current_y = hand.get_point(8)[1]  # Index tip Y
            dy = (self.last_hand_y - current_y) * 10  # Invert and scale
            self.mouse_controller.scroll(dy)

        self.last_hand_y = hand.get_point(8)[1] if results['scroll_pinch'] else None

    def _execute_gesture(self, triggered: Dict[str, Any], success: bool):
        """Execute a triggered gesture action."""
        name = triggered['name']
        key_mapping = triggered['key_mapping']

        gesture_cfg = self.config.get_gesture(name)
        if not gesture_cfg:
            return

        self._log(f"Gesture triggered: {name} -> {key_mapping}")

        if gesture_cfg.gesture_type == "static" and key_mapping:
            success = self.key_mapper.execute_key_mapping(key_mapping)

        if success:
            self.stats.gestures_triggered += 1

        # Notify UI
        if self.on_gesture:
            self.on_gesture(triggered)

    def _update_stats(self):
        """Update FPS statistics."""
        self._fps_frames += 1
        now = time.time()
        elapsed = now - self._fps_start

        if elapsed >= 1.0:
            self.stats.last_fps = self._fps_frames / elapsed
            self._fps_frames = 0
            self._fps_start = now

            # Calculate average FPS
            total_elapsed = now - self.stats.start_time
            if total_elapsed > 0:
                self.stats.avg_fps = self.stats.frames_processed / total_elapsed

            if self.on_stats:
                self.on_stats(self.stats)

    def _log(self, message: str, level: int = logging.INFO):
        """Log message."""
        logging.log(level, f"[GestureService] {message}")

    def _notify_error(self, error: str):
        """Notify error callback."""
        if self.on_error:
            self.on_error(error)

    def get_stats(self) -> ServiceStats:
        """Get current statistics."""
        return self.stats

    def is_running(self) -> bool:
        return self.running

    def is_paused(self) -> bool:
        return self.paused

    def get_mouse_mode(self) -> bool:
        return self.mouse_mode

    def set_camera(self, index: int):
        """Change camera (requires restart)."""
        self.camera_index = index
        self.config.config.camera.device_index = index
        self.config.save()

    def update_config(self):
        """Update internal config from manager."""
        camera = self.config.config.camera
        self.camera_index = camera.device_index
        self.camera_width = camera.width
        self.camera_height = camera.height
        self.mouse_controller.config = self.config.config


# Singleton instance
_service_instance: Optional[GestureService] = None


def get_service(config_manager: ConfigManager = None,
                on_gesture: Callable = None,
                on_stats: Callable = None,
                on_error: Callable = None) -> GestureService:
    """Get or create the global service instance."""
    global _service_instance
    if _service_instance is None:
        _service_instance = GestureService(config_manager, on_gesture, on_stats, on_error)
    return _service_instance


def stop_service():
    """Stop the global service instance."""
    global _service_instance
    if _service_instance:
        _service_instance.stop()
        _service_instance = None