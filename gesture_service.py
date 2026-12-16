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
import sys
import os
from pathlib import Path
from typing import Optional, Callable, Dict, Any
from dataclasses import dataclass

from config import get_config, ConfigManager, AppConfig
from gestures import GestureRecognizer, GestureEngine, HandLandmarks
from keymap import get_key_mapper, get_mouse_controller, KeyMapper, MouseController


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
        self.recognizer = GestureRecognizer()
        self.engine = GestureEngine(self.config)
        self.key_mapper = get_key_mapper()
        self.mouse_controller = get_mouse_controller(self.config.config)

        # MediaPipe (new Tasks API)
        self.landmarker = None
        self.cap = None
        self._latest_result = None
        self._result_lock = threading.Lock()

        # Threading
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._lock = threading.Lock()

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
                running_mode=RunningMode.LIVE_STREAM,
                result_callback=self._on_landmark_result
            )

            self.landmarker = HandLandmarker.create_from_options(options)
            self._mp_drawing = None  # We'll draw manually for performance
            self._running_mode = RunningMode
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

        # Fallback: download or use default
        # For now, we'll use a relative path that might work
        return "hand_landmarker.task"

    def _on_landmark_result(self, result, image, timestamp_ms):
        """Callback for landmark detection results."""
        with self._result_lock:
            self._latest_result = result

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
            # Initialize MediaPipe
            self._init_mediapipe()

            # Initialize camera
            if not self._init_camera():
                error_msg = "No camera found. Please connect a webcam and ensure it's not being used by another application."
                self._log(error_msg, logging.ERROR)
                self._notify_error(error_msg)
                return False

            # Reset state
            self._stop_event.clear()
            self._pause_event.clear()
            self.stats = ServiceStats()
            self.stats.start_time = time.time()
            self._fps_start = time.time()
            self._fps_frames = 0

            # Start processing thread
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()

            self.running = True
            self._log("Gesture service started")
            return True

        except Exception as e:
            self._log(f"Failed to start service: {e}", logging.ERROR)
            self._notify_error(str(e))
            return False

    def stop(self):
        """Stop the gesture service."""
        if not self.running:
            return

        self._stop_event.set()

        # Release camera first to unblock cap.read() in the thread
        if self.cap:
            self.cap.release()
            self.cap = None

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

        self._cleanup()
        self.running = False
        self._log("Gesture service stopped")

    def pause(self):
        """Pause gesture processing (keep camera running)."""
        self.paused = True
        self._pause_event.set()
        self.key_mapper.release_all()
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

    def _cleanup(self):
        """Clean up resources."""
        self.key_mapper.release_all()

        if self.cap:
            self.cap.release()
            self.cap = None

        if self.landmarker:
            self.landmarker.close()
            self.landmarker = None

        cv2.destroyAllWindows()

    def _run_loop(self):
        """Main processing loop (runs in background thread)."""
        timestamp = 0

        while not self._stop_event.is_set():
            # Handle pause
            if self._pause_event.is_set():
                time.sleep(0.1)
                continue

            # Capture frame
            ret, frame = self.cap.read()
            if not ret:
                self._log("Failed to read frame", logging.WARNING)
                time.sleep(0.01)
                continue

            # Process frame
            try:
                # Convert to RGB for MediaPipe
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                # Create MediaPipe Image
                from mediapipe.tasks.python.vision import Image, ImageFormat
                mp_image = Image(ImageFormat.SRGB, rgb)

                # Send to landmarker (async)
                timestamp += 1
                self.landmarker.detect_async(mp_image, timestamp)

                # Get latest result
                with self._result_lock:
                    result = self._latest_result

                # Draw landmarks and process gestures
                if result and result.hand_landmarks:
                    frame = self._process_landmarks(frame, result)

                # Send frame to UI callback
                if self._frame_callback:
                    self._frame_callback(frame)

            except Exception as e:
                self.stats.errors += 1
                self._log(f"Frame processing error: {e}", logging.ERROR)

            # Update stats
            self._update_stats()

            # Small delay to prevent CPU spinning
            time.sleep(0.001)

    def _process_landmarks(self, frame: np.ndarray, result) -> np.ndarray:
        """Process hand landmarks and detect gestures."""
        # Flip for mirror view
        frame = cv2.flip(frame, 1)

        # Draw landmarks if enabled
        if self.config.config.ui.show_landmarks and result.hand_landmarks:
            self._draw_landmarks(frame, result.hand_landmarks)

        # Process each detected hand
        for hand_landmarks in result.hand_landmarks:
            # Get handedness
            handedness = "Right"
            if result.handedness:
                handedness = result.handedness[0][0].category_name

            confidence = 1.0
            if result.handedness:
                confidence = result.handedness[0][0].score

            # Convert to our format
            landmarks = []
            for lm in hand_landmarks:
                landmarks.append((lm.x, lm.y, lm.z))

            hand = HandLandmarks(
                landmarks=landmarks,
                handedness=handedness,
                confidence=confidence
            )

            # Detect gestures
            results_dict = self.engine.detect_gestures(hand)

            # Handle triggered gestures
            for triggered in results_dict['triggered']:
                self._execute_gesture(triggered)

            # Handle mouse mode toggle
            if 'toggle_state' in results_dict:
                self.mouse_mode = results_dict['toggle_state']
                if self._mode_callback:
                    self._mode_callback(self.mouse_mode)

            # Handle mouse control
            if self.mouse_mode:
                self._handle_mouse_control(hand, results_dict, frame)

            # Show gesture name on frame
            if self.config.config.ui.show_gesture_name and results_dict['static_gesture']:
                cv2.putText(frame, results_dict['static_gesture'],
                            (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # Show mode indicator
        if self.config.config.ui.show_gesture_name:
            mode_text = "Mouse Mode" if self.mouse_mode else "Keyboard Mode"
            color = (0, 255, 0) if self.mouse_mode else (255, 0, 0)
            cv2.putText(frame, mode_text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                        1, color, 2)

        # Show FPS
        if self.config.config.ui.show_fps:
            cv2.putText(frame, f"FPS: {self.stats.last_fps:.1f}",
                        (10, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (255, 255, 255), 1)

        self.stats.frames_processed += 1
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
            (0, 17), (5, 9), (9, 13), (13, 17)  # palm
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

        # Left click (thumb + middle pinch)
        if results['left_click']:
            if self.mouse_controller.click('left'):
                cv2.putText(frame, "LEFT CLICK", (10, 90),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

        # Right click (thumb + ring pinch)
        if results['right_click']:
            if self.mouse_controller.click('right'):
                cv2.putText(frame, "RIGHT CLICK", (10, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        # Scroll (pinch + vertical movement)
        if results['scroll_pinch'] and self.last_hand_y is not None:
            current_y = hand.get_point(8)[1]  # Index tip Y
            dy = (self.last_hand_y - current_y) * 10  # Invert and scale
            self.mouse_controller.scroll(dy)

        self.last_hand_y = hand.get_point(8)[1] if results['scroll_pinch'] else None

    def _execute_gesture(self, triggered: Dict[str, Any]):
        """Execute a triggered gesture action."""
        name = triggered['name']
        key_mapping = triggered['key_mapping']

        gesture_cfg = self.config.get_gesture(name)
        if not gesture_cfg:
            return

        self._log(f"Gesture triggered: {name} -> {key_mapping}")

        success = False

        if gesture_cfg.gesture_type == "hold":
            # For hold gestures, press and hold
            if key_mapping:
                success = self.key_mapper.hold_key_mapping(key_mapping, True)
        elif gesture_cfg.gesture_type == "toggle":
            # Toggle is handled separately
            pass
        else:
            # Static gesture - single press
            if key_mapping:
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
        self.recognizer.set_sensitivity(0.5)  # Will be updated per-gesture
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