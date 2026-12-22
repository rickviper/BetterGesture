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

from config import ConfigManager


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

        # Adaptive thresholds based on sensitivity
        self._update_thresholds()

    def _update_thresholds(self) -> None:
        """Update detection thresholds based on sensitivity."""
        base_extension = 0.03
        base_flexion = 0.025
        base_pinch = 0.05

        # Higher sensitivity = easier to trigger
        factor = 1.0 + (self.sensitivity - 0.5) * 0.5

        self.extension_threshold = base_extension / factor
        self.flexion_threshold = base_flexion / factor
        self.pinch_threshold = base_pinch * factor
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
        # Scale distances using the palm, which changes less than the fingertips.
        span = max(hand.distance(5, 17), hand.distance(0, 9))
        scale = max(0.25, min(2.5, span / 0.20))
        self._update_thresholds()
        self.extension_threshold *= scale
        self.flexion_threshold *= scale
        self.pinch_threshold *= scale
        self.scroll_pinch_threshold *= scale

        points = hand.landmarks
        # The handedness label can flip when the palm turns. Measure outward
        # extension relative to the index and pinky knuckles in the image.
        direction = 1 if points[5][0] > points[17][0] else -1
        thumb_x = direction * (points[4][0] - points[3][0])
        spread = direction * (points[4][0] - points[5][0])
        thumb = (thumb_x > self.extension_threshold and spread > self.extension_threshold
                 or spread > 2.5 * self.extension_threshold and thumb_x > 0)

        def raised(tip: int) -> bool:
            y = points[tip][1]
            return (y < points[tip - 2][1] - self.extension_threshold and
                    y < points[tip - 3][1] - self.flexion_threshold)

        return FingerState(thumb, raised(8), raised(12), raised(16), raised(20))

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

    def classify_static_gesture(self, fingers: FingerState, hand: Optional[HandLandmarks] = None) -> Optional[str]:
        """
        Classify static hand poses into named gestures.
        Returns gesture name or None.
        """
        if hand is not None:
            index_gap = hand.distance(4, 8)
            middle_gap = hand.distance(4, 12)
            if index_gap < self.pinch_threshold:
                # Only one pinch can win. Ignore the transition between them.
                if (fingers.middle and fingers.ring and fingers.pinky
                        and middle_gap > self.scroll_pinch_threshold):
                    return "pinch_grab"
                if (not fingers.ring and not fingers.pinky and
                        middle_gap < self.pinch_threshold and
                        hand.get_point(4)[1] < hand.get_point(9)[1] - self.extension_threshold):
                    return "pinch_three"
                if fingers.count_extended() or middle_gap < self.pinch_threshold:
                    return None

            if not (fingers.index or fingers.middle or fingers.ring or fingers.pinky):
                tip_y = hand.get_point(4)[1]
                dy = tip_y - hand.get_point(3)[1]
                knuckles = [hand.get_point(i)[1] for i in (5, 9, 13, 17)]
                if dy < -self.flexion_threshold and tip_y < min(knuckles) - self.extension_threshold:
                    return "thumbs_up"
                if dy > self.flexion_threshold and tip_y > max(knuckles) + self.extension_threshold:
                    return "thumbs_down"
                # A sideways thumb isn't evidence for either volume direction.
                return "fist" if not fingers.thumb else None

        return self.FINGER_POSES.get(tuple(fingers.as_list()))

    FINGER_POSES: Dict[Tuple[bool, ...], str] = {
        (False, False, False, False, False): "fist",
        (True, True, True, True, True): "open_palm",
        (False, True, False, False, False): "pointing",
        (False, True, True, False, False): "peace",
        (False, True, True, True, False): "three_fingers",
        (False, True, True, True, True): "four_fingers",
        (True, False, False, False, True): "call_sign",
        (False, True, False, False, True): "rock_on",
        (True, True, False, False, False): "finger_gun",
    }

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

    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        self.recognizer = GestureRecognizer()
        self.last_triggered: Dict[str, float] = {}
        self.detected: set[str] = set()
        self.active_mappings: Dict[str, str] = {}
        self.toggle_states: Dict[str, bool] = {}
        self._candidates: Dict[str, Tuple[Optional[str], int]] = {}

    def check_cooldown(self, gesture_name: str) -> bool:
        """Check if gesture is off cooldown."""
        gesture = self.config.get_gesture(gesture_name)
        if not gesture:
            return True

        last = self.last_triggered.get(gesture_name, -math.inf)
        elapsed = time.monotonic() - last
        return elapsed >= gesture.cooldown

    def trigger_gesture(self, gesture_name: str) -> bool:
        """Mark gesture as triggered and return True if action should execute."""
        if not self.check_cooldown(gesture_name):
            return False

        self.last_triggered[gesture_name] = time.monotonic()
        return True

    def detect_gestures(self, hand: HandLandmarks) -> Dict[str, Any]:
        return self.detect_frame([hand])

    def detect_frame(self, hands: List[HandLandmarks]) -> Dict[str, Any]:
        """Combine poses before updating actions so one hand cannot release the other."""
        cfg = self.config.config
        results: Dict[str, Any] = {"triggered": [], "static_gesture": None}
        poses = set()
        candidates = {}
        primary = None
        for index, hand in enumerate(hands):
            if len(hand.landmarks) != 21 or max(hand.distance(5, 17), hand.distance(0, 9)) < 0.04:
                continue
            fingers = self.recognizer.get_finger_state(hand)
            pose = self.recognizer.classify_static_gesture(fingers, hand)
            identity = hand.handedness if cfg.tracking.max_hands > 1 else str(index)
            previous, count = self._candidates.get(identity, (None, 0))
            count = count + 1 if previous == pose else 1
            candidates[identity] = (pose, count)
            if pose:
                poses.add(pose)
            if index == 0:
                primary = pose
                threshold = cfg.mouse.click_threshold * self.recognizer.pinch_threshold / 0.05
                left = hand.distance(4, 12) < threshold
                right = hand.distance(4, 16) < threshold
                results.update(
                    fingers=fingers, static_gesture=pose,
                    pinch_grab=pose == "pinch_grab",
                    left_click=left and not right and hand.distance(4, 8) > threshold,
                    right_click=right and not left and hand.distance(4, 8) > threshold,
                )
        self._candidates = candidates

        # Check mouse mode first so cursor movement never sends keyboard shortcuts.
        detected = set()
        gestures = cfg.gestures
        names = sorted(gestures, key=lambda key: key != "mouse_mode")
        mouse = gestures.get("mouse_mode")
        mouse_mode = bool(mouse and not mouse.key_mapping and mouse.enabled
                          and cfg.mouse.enabled and self.toggle_states.get("mouse_mode"))
        for name in names:
            gesture = gestures[name]
            allowed = gesture.enabled
            if name == "mouse_mode" and not gesture.key_mapping:
                allowed = allowed and cfg.mouse.enabled
            elif name not in ("scroll_mode", "mouse_mode") and mouse_mode:
                allowed = False

            if not allowed:
                self.toggle_states.pop(name, None)
                self.active_mappings.pop(name, None)
                continue

            present = gesture.pose in poses
            if gesture.gesture_type != "toggle":
                self.toggle_states.pop(name, None)
                if not present or gesture.gesture_type != "hold":
                    self.active_mappings.pop(name, None)
            if not present:
                continue

            # Confirm complete poses instead of voting on individual fingers.
            # Mixed finger votes can invent a third pose during a transition.
            required = 2 + round((1 - gesture.sensitivity) * 3)
            if not any(pose == gesture.pose and count >= required
                       for pose, count in candidates.values()):
                continue
            detected.add(name)
            if name in self.detected or not self.trigger_gesture(name):
                continue

            if gesture.gesture_type == "toggle":
                self.toggle_states[name] = not self.toggle_states.get(name, False)
                if name == "mouse_mode" and not gesture.key_mapping:
                    mouse_mode = self.toggle_states[name]
            if gesture.gesture_type == "hold" or self.toggle_states.get(name):
                self.active_mappings[name] = gesture.key_mapping
            else:
                self.active_mappings.pop(name, None)

            results["triggered"].append({
                "name": name, "key_mapping": gesture.key_mapping,
                "description": gesture.description,
            })

        self.detected = detected
        results["toggle_state"] = mouse_mode
        scroll = gestures.get("scroll_mode")
        results["scroll_pinch"] = bool(scroll and not scroll.key_mapping and scroll.pose == primary
                                       and "scroll_mode" in detected)
        return results

    def reset(self):
        """Reset all gesture states."""
        self.last_triggered.clear()
        self.detected.clear()
        self.active_mappings.clear()
        self.toggle_states.clear()
        self._candidates.clear()
