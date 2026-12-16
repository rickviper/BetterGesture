"""
Gesture recognition module for BetterGesture.
Improved accuracy with multiple detection methods and smoothing.
"""
import math
import time
from typing import List, Tuple, Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum
import numpy as np
import mediapipe as mp


class GestureType(Enum):
    """Types of gestures."""
    STATIC = "static"        # One-time trigger
    HOLD = "hold"            # Continuous while held
    TOGGLE = "toggle"        # Toggle state on/off
    DYNAMIC = "dynamic"      # Movement-based


@dataclass
class HandLandmarks:
    """Normalized hand landmarks for easier processing."""
    landmarks: List[Tuple[float, float, float]]  # (x, y, z) normalized 0-1
    handedness: str  # "Left" or "Right"
    confidence: float

    def get_point(self, index: int) -> Tuple[float, float, float]:
        """Get landmark by index."""
        if 0 <= index < len(self.landmarks):
            return self.landmarks[index]
        return (0.0, 0.0, 0.0)

    def distance(self, i: int, j: int) -> float:
        """Calculate 2D distance between two landmarks."""
        x1, y1, _ = self.get_point(i)
        x2, y2, _ = self.get_point(j)
        return math.hypot(x2 - x1, y2 - y1)

    def distance_3d(self, i: int, j: int) -> float:
        """Calculate 3D distance between two landmarks."""
        x1, y1, z1 = self.get_point(i)
        x2, y2, z2 = self.get_point(j)
        return math.sqrt((x2 - x1)**2 + (y2 - y1)**2 + (z2 - z1)**2)


@dataclass
class FingerState:
    """State of all five fingers."""
    thumb: bool
    index: bool
    middle: bool
    ring: bool
    pinky: bool

    def as_list(self) -> List[bool]:
        return [self.thumb, self.index, self.middle, self.ring, self.pinky]

    def count_extended(self) -> int:
        return sum(self.as_list())

    def is_fist(self) -> bool:
        return not any(self.as_list())

    def is_open_palm(self) -> bool:
        return all(self.as_list())

    def matches(self, pattern: List[Optional[bool]]) -> bool:
        """Check if finger state matches pattern (None = don't care)."""
        fingers = self.as_list()
        for i, expected in enumerate(pattern):
            if expected is not None and fingers[i] != expected:
                return False
        return True


class GestureRecognizer:
    """
    Advanced gesture recognition with improved accuracy.
    Uses multiple detection strategies and temporal smoothing.
    """

    # MediaPipe landmark indices
    WRIST = 0
    THUMB_CMC = 1
    THUMB_MCP = 2
    THUMB_IP = 3
    THUMB_TIP = 4
    INDEX_MCP = 5
    INDEX_PIP = 6
    INDEX_DIP = 7
    INDEX_TIP = 8
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_DIP = 11
    MIDDLE_TIP = 12
    RING_MCP = 13
    RING_PIP = 14
    RING_DIP = 15
    RING_TIP = 16
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_DIP = 19
    PINKY_TIP = 20

    def __init__(self, sensitivity: float = 0.5):
        self.sensitivity = sensitivity
        self.history: List[FingerState] = []
        self.max_history = 5

        # Adaptive thresholds based on sensitivity
        self._update_thresholds()

    def _update_thresholds(self):
        """Update detection thresholds based on sensitivity."""
        base_extension = 0.03
        base_flexion = 0.025
        base_pinch = 0.05

        # Higher sensitivity = easier to trigger
        factor = 1.0 + (self.sensitivity - 0.5) * 0.5

        self.extension_threshold = base_extension * factor
        self.flexion_threshold = base_flexion * factor
        self.pinch_threshold = base_pinch / factor  # Lower threshold = easier pinch
        self.scroll_pinch_threshold = self.pinch_threshold * 1.2

    def set_sensitivity(self, sensitivity: float):
        """Update sensitivity and recalculate thresholds."""
        self.sensitivity = max(0.1, min(1.0, sensitivity))
        self._update_thresholds()

    def process_landmarks(self, mp_landmarks, handedness: str, confidence: float) -> HandLandmarks:
        """Convert MediaPipe landmarks to our format."""
        landmarks = []
        for lm in mp_landmarks.landmark:
            landmarks.append((lm.x, lm.y, lm.z))
        return HandLandmarks(landmarks, handedness, confidence)

    def get_finger_state(self, hand: HandLandmarks) -> FingerState:
        """
        Determine which fingers are extended using multiple detection methods.
        More robust than simple tip vs pip comparison.
        """
        # Method 1: Tip vs PIP joint (primary)
        # Method 2: Tip vs MCP joint (secondary)
        # Method 3: Angle-based detection (for edge cases)

        # Thumb: special case - compare tip to IP joint horizontally
        # For right hand: tip.x < ip.x means extended
        # For left hand: tip.x > ip.x means extended
        thumb_tip = hand.get_point(self.THUMB_TIP)
        thumb_ip = hand.get_point(self.THUMB_IP)
        thumb_mcp = hand.get_point(self.THUMB_MCP)

        if hand.handedness == "Right":
            thumb_extended = thumb_tip[0] < thumb_ip[0] - self.extension_threshold
        else:
            thumb_extended = thumb_tip[0] > thumb_ip[0] + self.extension_threshold

        # Other fingers: tip.y < pip.y means extended (y is inverted in image coords)
        index_extended = hand.get_point(self.INDEX_TIP)[1] < hand.get_point(self.INDEX_PIP)[1] - self.extension_threshold
        middle_extended = hand.get_point(self.MIDDLE_TIP)[1] < hand.get_point(self.MIDDLE_PIP)[1] - self.extension_threshold
        ring_extended = hand.get_point(self.RING_TIP)[1] < hand.get_point(self.RING_PIP)[1] - self.extension_threshold
        pinky_extended = hand.get_point(self.PINKY_TIP)[1] < hand.get_point(self.PINKY_PIP)[1] - self.extension_threshold

        # Secondary check: tip vs MCP for confirmation
        index_confirmed = hand.get_point(self.INDEX_TIP)[1] < hand.get_point(self.INDEX_MCP)[1] - self.flexion_threshold
        middle_confirmed = hand.get_point(self.MIDDLE_TIP)[1] < hand.get_point(self.MIDDLE_MCP)[1] - self.flexion_threshold
        ring_confirmed = hand.get_point(self.RING_TIP)[1] < hand.get_point(self.RING_MCP)[1] - self.flexion_threshold
        pinky_confirmed = hand.get_point(self.PINKY_TIP)[1] < hand.get_point(self.PINKY_MCP)[1] - self.flexion_threshold

        # Combine: require both primary and secondary for robustness
        return FingerState(
            thumb=thumb_extended,
            index=index_extended and index_confirmed,
            middle=middle_extended and middle_confirmed,
            ring=ring_extended and ring_confirmed,
            pinky=pinky_extended and pinky_confirmed
        )

    def is_pinch(self, hand: HandLandmarks, thumb_finger: int = 8) -> bool:
        """Check if thumb and specified finger are pinching."""
        return hand.distance(self.THUMB_TIP, thumb_finger) < self.pinch_threshold

    def is_pinch_grab(self, hand: HandLandmarks) -> bool:
        """Check for pinch grab (thumb + index)."""
        return self.is_pinch(hand, self.INDEX_TIP)

    def is_left_click(self, hand: HandLandmarks) -> bool:
        """Check for left click gesture (thumb + middle)."""
        return self.is_pinch(hand, self.MIDDLE_TIP)

    def is_right_click(self, hand: HandLandmarks) -> bool:
        """Check for right click gesture (thumb + ring)."""
        return self.is_pinch(hand, self.RING_TIP)

    def is_scroll_pinch(self, hand: HandLandmarks) -> bool:
        """Check for scroll pinch (slightly larger threshold)."""
        return hand.distance(self.THUMB_TIP, self.INDEX_TIP) < self.scroll_pinch_threshold

    def classify_static_gesture(self, fingers: FingerState) -> Optional[str]:
        """
        Classify static hand poses into named gestures.
        Returns gesture name or None.
        """
        # Fist - all closed
        if fingers.is_fist():
            return "fist"

        # Open palm - all extended
        if fingers.is_open_palm():
            return "open_palm"

        # Index only (pointing)
        if fingers.matches([False, True, False, False, False]):
            return "pointing"

        # Thumb up
        if fingers.matches([True, False, False, False, False]):
            return "thumbs_up"

        # Thumb down - thumb extended pointing down, others closed
        if fingers.matches([True, False, False, False, False]):
            # Check thumb orientation: tip below IP means pointing down
            thumb_tip = hand.get_point(self.THUMB_TIP)
            thumb_ip = hand.get_point(self.THUMB_IP)
            if thumb_tip[1] > thumb_ip[1] + self.flexion_threshold:
                return "thumbs_down"

        # Peace sign / Victory
        if fingers.matches([False, True, True, False, False]):
            return "peace"

        # Three fingers (index, middle, ring)
        if fingers.matches([False, True, True, True, False]):
            return "three_fingers"

        # Four fingers (no thumb)
        if fingers.matches([False, True, True, True, True]):
            return "four_fingers"

        # Call sign (thumb + pinky)
        if fingers.matches([True, False, False, False, True]):
            return "call_sign"

        # OK sign / Screenshot (thumb + index + middle tips touching)
        # Check if thumb tip is close to both index and middle tips
        thumb_tip = hand.get_point(self.THUMB_TIP)
        index_tip = hand.get_point(self.INDEX_TIP)
        middle_tip = hand.get_point(self.MIDDLE_TIP)
        thumb_index_dist = math.hypot(index_tip[0] - thumb_tip[0], index_tip[1] - thumb_tip[1])
        thumb_middle_dist = math.hypot(middle_tip[0] - thumb_tip[0], middle_tip[1] - thumb_tip[1])
        if thumb_index_dist < self.pinch_threshold * 1.5 and thumb_middle_dist < self.pinch_threshold * 1.5:
            if fingers.matches([True, True, True, False, False]):
                return "pinch_three"

        # Rock on (index + pinky)
        if fingers.matches([False, True, False, False, True]):
            return "rock_on"

        # OK sign (thumb + index circle, others extended)
        # Hard to detect with just landmarks, skip for now

        # Gun (thumb + index extended, others closed)
        if fingers.matches([True, True, False, False, False]):
            return "finger_gun"

        return None

    def smooth_finger_state(self, current: FingerState) -> FingerState:
        """Apply temporal smoothing to finger state."""
        self.history.append(current)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        # Majority vote over history
        if len(self.history) < 2:
            return current

        smoothed = FingerState(
            thumb=sum(f.thumb for f in self.history) > len(self.history) / 2,
            index=sum(f.index for f in self.history) > len(self.history) / 2,
            middle=sum(f.middle for f in self.history) > len(self.history) / 2,
            ring=sum(f.ring for f in self.history) > len(self.history) / 2,
            pinky=sum(f.pinky for f in self.history) > len(self.history) / 2,
        )
        return smoothed

    def get_hand_center(self, hand: HandLandmarks) -> Tuple[float, float]:
        """Get palm center for cursor positioning."""
        # Average of wrist and MCP joints
        wrist = hand.get_point(self.WRIST)
        index_mcp = hand.get_point(self.INDEX_MCP)
        middle_mcp = hand.get_point(self.MIDDLE_MCP)
        ring_mcp = hand.get_point(self.RING_MCP)
        pinky_mcp = hand.get_point(self.PINKY_MCP)

        cx = (wrist[0] + index_mcp[0] + middle_mcp[0] + ring_mcp[0] + pinky_mcp[0]) / 5
        cy = (wrist[1] + index_mcp[1] + middle_mcp[1] + ring_mcp[1] + pinky_mcp[1]) / 5
        return (cx, cy)

    def get_palm_normal(self, hand: HandLandmarks) -> Tuple[float, float, float]:
        """Estimate palm normal vector for 3D orientation."""
        # Vector from wrist to middle MCP
        wrist = np.array(hand.get_point(self.WRIST))
        middle_mcp = np.array(hand.get_point(self.MIDDLE_MCP))
        index_mcp = np.array(hand.get_point(self.INDEX_MCP))

        v1 = middle_mcp - wrist
        v2 = index_mcp - wrist

        # Cross product gives normal
        normal = np.cross(v1, v2)
        norm = np.linalg.norm(normal)
        if norm > 0:
            normal = normal / norm
        return tuple(normal)


class GestureEngine:
    """
    High-level gesture engine that manages gesture detection,
    cooldowns, and action triggering.
    """

    def __init__(self, config_manager):
        self.config = config_manager
        self.recognizer = GestureRecognizer()
        self.last_triggered: Dict[str, float] = {}
        self.hold_states: Dict[str, bool] = {}
        self.toggle_states: Dict[str, bool] = {}

    def update_recognizer_sensitivity(self, gesture_name: str):
        """Update recognizer sensitivity for a specific gesture."""
        gesture = self.config.get_gesture(gesture_name)
        if gesture:
            self.recognizer.set_sensitivity(gesture.sensitivity)

    def check_cooldown(self, gesture_name: str) -> bool:
        """Check if gesture is off cooldown."""
        gesture = self.config.get_gesture(gesture_name)
        if not gesture:
            return True

        last = self.last_triggered.get(gesture_name, 0)
        elapsed = time.time() - last
        return elapsed >= gesture.cooldown

    def trigger_gesture(self, gesture_name: str) -> bool:
        """Mark gesture as triggered and return True if action should execute."""
        if not self.check_cooldown(gesture_name):
            return False

        self.last_triggered[gesture_name] = time.time()
        return True

    def process_hold_gesture(self, gesture_name: str, detected: bool) -> bool:
        """Process hold-type gesture (continuous while detected)."""
        gesture = self.config.get_gesture(gesture_name)
        if not gesture or gesture.gesture_type != "hold":
            return False

        was_holding = self.hold_states.get(gesture_name, False)

        if detected and not was_holding:
            self.hold_states[gesture_name] = True
            return self.trigger_gesture(gesture_name)
        elif not detected and was_holding:
            self.hold_states[gesture_name] = False

        return False

    def process_toggle_gesture(self, gesture_name: str, detected: bool) -> Optional[bool]:
        """Process toggle-type gesture (toggle on/off)."""
        gesture = self.config.get_gesture(gesture_name)
        if not gesture or gesture.gesture_type != "toggle":
            return None

        was_active = self.toggle_states.get(gesture_name, False)

        if detected and not was_active:
            self.toggle_states[gesture_name] = True
            if self.trigger_gesture(gesture_name):
                return True  # Toggled ON
        elif not detected and was_active:
            self.toggle_states[gesture_name] = False
            return False  # Toggled OFF

        return None  # No change

    def process_static_gesture(self, gesture_name: str, detected: bool) -> bool:
        """Process static gesture (one-time trigger)."""
        gesture = self.config.get_gesture(gesture_name)
        if not gesture or gesture.gesture_type != "static":
            return False

        if detected:
            return self.trigger_gesture(gesture_name)
        return False

    def detect_gestures(self, hand: HandLandmarks) -> Dict[str, Any]:
        """
        Detect all configured gestures from hand landmarks.
        Returns dict with detection results.
        """
        fingers = self.recognizer.get_finger_state(hand)
        fingers = self.recognizer.smooth_finger_state(fingers)

        static_gesture = self.recognizer.classify_static_gesture(fingers)

        results = {
            'fingers': fingers,
            'static_gesture': static_gesture,
            'pinch_grab': self.recognizer.is_pinch_grab(hand),
            'left_click': self.recognizer.is_left_click(hand),
            'right_click': self.recognizer.is_right_click(hand),
            'scroll_pinch': self.recognizer.is_scroll_pinch(hand),
            'hand_center': self.recognizer.get_hand_center(hand),
            'palm_normal': self.recognizer.get_palm_normal(hand),
            'triggered': []
        }

        # Check each configured gesture
        for name, gesture_config in self.config.config.gestures.items():
            if not gesture_config.enabled:
                continue

            triggered = False

            if gesture_config.gesture_type == "static":
                # Match static gesture name
                if static_gesture == self._gesture_name_to_static(name):
                    triggered = self.process_static_gesture(name, True)

            elif gesture_config.gesture_type == "hold":
                # For hold gestures, we check specific conditions
                hold_detected = self._check_hold_condition(name, hand, fingers, static_gesture)
                triggered = self.process_hold_gesture(name, hold_detected)

            elif gesture_config.gesture_type == "toggle":
                toggle_detected = self._check_toggle_condition(name, hand, fingers, static_gesture)
                toggle_result = self.process_toggle_gesture(name, toggle_detected)
                if toggle_result is not None:
                    triggered = True
                    results['toggle_state'] = toggle_result

            if triggered:
                results['triggered'].append({
                    'name': name,
                    'key_mapping': gesture_config.key_mapping,
                    'description': gesture_config.description
                })

        return results

    def _gesture_name_to_static(self, name: str) -> Optional[str]:
        """Map gesture config name to static gesture classification."""
        mapping = {
            "play_pause": "open_palm",
            "alt_tab": "pointing",
            "volume_up": "thumbs_up",
            "volume_down": "thumbs_down",
            "mute": "fist",
            "next_track": "peace",
            "prev_track": "three_fingers",
            "screenshot": "pinch_three",
            "mouse_mode": "call_sign",
            "scroll_mode": "pinch_grab",
        }
        return mapping.get(name)

    def _check_hold_condition(self, name: str, hand: HandLandmarks,
                              fingers: FingerState, static_gesture: Optional[str]) -> bool:
        """Check if hold condition is met for a gesture."""
        if name == "alt_tab":
            return static_gesture == "pointing"
        elif name == "scroll_mode":
            return self.recognizer.is_scroll_pinch(hand)
        return False

    def _check_toggle_condition(self, name: str, hand: HandLandmarks,
                                fingers: FingerState, static_gesture: Optional[str]) -> bool:
        """Check if toggle condition is met for a gesture."""
        if name == "mouse_mode":
            return static_gesture == "call_sign"
        return False

    def reset(self):
        """Reset all gesture states."""
        self.last_triggered.clear()
        self.hold_states.clear()
        self.toggle_states.clear()
        self.recognizer.history.clear()