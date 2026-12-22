"""Synthetic camera, input and persistence tests. No physical input is sent."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from config import ConfigManager, POSES
from gesture_service import GestureService
from gestures import GestureEngine, HandLandmarks
from keymap import KeyMapper


# Each fixture describes an independent pose rather than using the classifier table.
EXTENDED = {
    "open_palm": "timrp", "pointing": "i", "thumbs_up": "", "thumbs_down": "",
    "fist": "", "peace": "im", "three_fingers": "imr", "pinch_three": "",
    "call_sign": "tp", "pinch_grab": "mrp", "rock_on": "ip",
    "four_fingers": "imrp", "finger_gun": "ti",
}


def hand(pose, side="Right", scale=1.0):
    points = [(0.5, 0.7)] * 21
    raised = EXTENDED[pose]
    for i, finger in enumerate("imrp"):
        x = 0.43 + i * 0.055
        points[5 + 4 * i:9 + 4 * i] = [
            (x, 0.5), (x, 0.40), (x, 0.35), (x, 0.26 if finger in raised else 0.57)
        ]
    points[3] = (0.39, 0.52)
    points[4] = (0.29, 0.49) if "t" in raised else (0.49, 0.52)
    if pose in ("thumbs_up", "thumbs_down"):
        points[4] = (0.39, 0.36 if pose == "thumbs_up" else 0.68)
    if pose.startswith("pinch"):
        points[4], points[8] = (0.42, 0.42), (0.43, 0.41)
        if pose == "pinch_three":
            points[12] = (0.44, 0.42)
    direction = 1 if side == "Right" else -1
    return HandLandmarks([(0.5 + direction * scale * (x - 0.5), 0.5 + scale * (y - 0.5), 0)
                          for x, y in points], side, 0.98)


def detect(engine, *hands, frames=6):
    return [g["name"] for _ in range(frames)
            for g in engine.detect_frame(list(hands))["triggered"]]


class GestureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.yaml"
        self.manager = ConfigManager(str(self.path))
        self.engine = GestureEngine(self.manager)

    def test_presets_are_unique_and_exclusive(self):
        defaults = self.manager.config.gestures
        self.assertEqual(len({g.pose for g in defaults.values()}), 10)
        self.assertEqual(set(POSES), set(EXTENDED))
        for name, gesture in defaults.items():
            for side in ("Left", "Right"):
                for scale in (0.5, 1, 1.8):
                    with self.subTest(name=name, side=side, scale=scale):
                        self.engine.reset()
                        sample = hand(gesture.pose, side, scale)
                        self.assertEqual(detect(self.engine, sample), [name])

    def test_transitions_and_degenerate_hands_do_not_trigger(self):
        for pose in ["pointing", "peace", "open_palm", "call_sign"] * 4:
            self.assertEqual(detect(self.engine, hand(pose), frames=1), [])
        self.assertEqual(detect(self.engine, hand("fist", scale=0)), [])
        self.assertEqual(detect(self.engine, hand("open_palm")), ["play_pause"])

    def test_static_and_toggle_are_edge_triggered(self):
        for g in self.manager.config.gestures.values():
            g.cooldown = 0
        self.assertEqual(detect(self.engine, hand("open_palm")), ["play_pause"])
        self.assertEqual(detect(self.engine, hand("call_sign")), ["mouse_mode"])
        self.assertTrue(self.engine.detect_frame([])["toggle_state"])
        self.assertEqual(detect(self.engine, hand("pointing")), [])
        self.assertFalse(self.engine.active_mappings.get("alt_tab"))
        self.assertEqual(detect(self.engine, hand("call_sign")), ["mouse_mode"])
        self.assertFalse(self.engine.detect_frame([])["toggle_state"])

    def test_swapping_rebinding_and_round_trip(self):
        self.path.write_text("gestures:\n  play_pause:\n    key_mapping: ctrl+f23\n")
        manager = ConfigManager(str(self.path))
        self.assertEqual(manager.get_gesture("play_pause").pose, "open_palm")
        edit = replace(manager.get_gesture("play_pause"), pose="peace", gesture_type="hold")
        self.assertFalse(manager.update_gesture("play_pause", edit))
        self.assertTrue(manager.update_gesture("play_pause", edit, swap=True))
        manager = ConfigManager(str(self.path))
        self.assertEqual(manager.get_gesture("next_track").pose, "open_palm")
        engine = GestureEngine(manager)
        self.assertEqual(detect(engine, hand("peace")), ["play_pause"])
        self.assertEqual(engine.active_mappings, {"play_pause": "ctrl+f23"})
        engine.detect_frame([])
        self.assertEqual(engine.active_mappings, {})

    def test_alternative_poses_and_toggle_mapping(self):
        for pose in ("rock_on", "finger_gun", "four_fingers"):
            self.engine.reset()
            g = self.manager.get_gesture("mute")
            g.pose, g.gesture_type, g.cooldown = pose, "toggle", 0
            self.assertEqual(detect(self.engine, hand(pose)), ["mute"])
            self.engine.detect_frame([])
            self.assertEqual(self.engine.active_mappings, {"mute": "volumemute"})
            detect(self.engine, hand(pose))
            self.assertFalse(self.engine.active_mappings)

    def test_handedness_noise_does_not_change_an_open_palm(self):
        sample = hand("open_palm")
        for side in ["Left", "Right", "Left"]:
            sample.handedness = side
            result = self.engine.detect_gestures(sample)
        self.assertEqual([g["name"] for g in result["triggered"]], ["play_pause"])

    def test_two_hands_independent(self):
        self.manager.config.tracking.max_hands = 2
        detect(self.engine, hand("pointing"), hand("peace", "Left"))
        self.assertEqual(self.engine.active_mappings, {"alt_tab": "alt+tab"})
        self.engine.detect_frame([hand("peace", "Left")])
        self.assertFalse(self.engine.active_mappings)

    @patch("keymap.pyautogui")
    def test_hold_releases_on_tracking_loss_and_pause(self, keys):
        keys.size.return_value = (1000, 800)
        keys.position.return_value = (100, 100)
        service = GestureService(self.manager)
        service.key_mapper = KeyMapper()
        self.manager.get_gesture("alt_tab").cooldown = 0
        frame = np.zeros((16, 16, 3), dtype=np.uint8)
        points = [SimpleNamespace(x=x, y=y, z=z) for x, y, z in hand("pointing").landmarks]
        result = SimpleNamespace(hand_landmarks=[points], handedness=[])
        empty = SimpleNamespace(hand_landmarks=[], handedness=[])
        for action in (lambda: service._process_landmarks(frame, empty), service.pause):
            for _ in range(5):
                service._process_landmarks(frame, result)
            action()
            self.assertEqual([call.args[0] for call in keys.keyUp.call_args_list], ["tab", "alt"])
            keys.reset_mock()

    @patch("keymap.pyautogui")
    def test_invalid_key_and_press_failure(self, keys):
        mapper = KeyMapper()
        self.assertEqual(mapper.parse_key_mapping("Ctrl+F23"), ["ctrl", "f23"])
        self.assertFalse(mapper.execute_key_mapping("ctrl+"))
        keys.keyDown.assert_not_called()
        keys.press.side_effect = RuntimeError("simulated failure")
        self.assertFalse(mapper.execute_key_mapping("ctrl+t"))
        keys.keyUp.assert_called_once_with("ctrl", _pause=False)

    def test_failed_start_cleans_up(self):
        service = GestureService(self.manager)
        model = Mock()
        service.landmarker = model
        with patch.object(service, "_init_mediapipe"), patch.object(
            service, "_init_camera", return_value=False
        ):
            self.assertFalse(service.start())
        model.close.assert_called_once()
        self.assertFalse(service.is_running())
