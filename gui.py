"""
Main GUI application for BetterGesture.
Provides user-friendly interface for gesture customization and monitoring.
"""
import sys
from collections import deque
from copy import deepcopy
from dataclasses import replace
import time
import logging
from typing import Optional, Dict, Any
from pathlib import Path

import cv2
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QComboBox, QCheckBox,
    QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit, QGroupBox,
    QFormLayout, QGridLayout, QSplitter, QMessageBox, QDialog, QDialogButtonBox,
    QListWidget, QListWidgetItem, QStatusBar, QAbstractItemView, QStyle,
    QStyledItemDelegate, QSizePolicy
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QSettings, QEvent, QSize, QRect, QThreadPool
from PyQt6.QtGui import (
    QIcon, QImage, QColor, QPalette, QPainter, QAction, QCloseEvent, QKeySequence
)

from config import get_config, ConfigManager, GestureConfig, POSES
from gesture_service import GestureService, ServiceStats
from keymap import KeyMapper, get_key_mapper
from system_tray import SystemTray

import theme


# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    """Advanced settings dialog."""

    camera_tested = pyqtSignal(bool, str)

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.config = deepcopy(config_manager.config)
        self.applied = False
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.resize(560, 465)
        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Tabs
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # Camera tab
        camera_tab = QWidget()
        camera_layout = QFormLayout(camera_tab)

        self.camera_index = QSpinBox()
        self.camera_index.setRange(0, 10)
        camera_layout.addRow("Camera Index:", self.camera_index)

        self.camera_width = QSpinBox()
        self.camera_width.setRange(320, 1920)
        self.camera_width.setSingleStep(10)
        camera_layout.addRow("Width:", self.camera_width)

        self.camera_height = QSpinBox()
        self.camera_height.setRange(240, 1080)
        self.camera_height.setSingleStep(10)
        camera_layout.addRow("Height:", self.camera_height)

        self.camera_fps = QSpinBox()
        self.camera_fps.setRange(15, 60)
        camera_layout.addRow("Target FPS:", self.camera_fps)

        self.camera_backend = QComboBox()
        self.camera_backend.addItems(["CAP_DSHOW", "CAP_MSMF", "CAP_V4L2", "CAP_ANY"])
        camera_layout.addRow("Backend:", self.camera_backend)

        # Test Camera button
        self.test_camera_btn = QPushButton("Test Camera")
        self.test_camera_btn.clicked.connect(self._test_camera)
        self.camera_tested.connect(self._camera_test_done)
        camera_layout.addRow("", self.test_camera_btn)

        tabs.addTab(camera_tab, "Camera")

        # Tracking tab
        tracking_tab = QWidget()
        tracking_layout = QFormLayout(tracking_tab)

        self.max_hands = QSpinBox()
        self.max_hands.setRange(1, 2)
        tracking_layout.addRow("Max Hands:", self.max_hands)

        self.detection_conf = QDoubleSpinBox()
        self.detection_conf.setRange(0.1, 1.0)
        self.detection_conf.setSingleStep(0.05)
        self.detection_conf.setDecimals(2)
        tracking_layout.addRow("Detection Confidence:", self.detection_conf)

        self.tracking_conf = QDoubleSpinBox()
        self.tracking_conf.setRange(0.1, 1.0)
        self.tracking_conf.setSingleStep(0.05)
        self.tracking_conf.setDecimals(2)
        tracking_layout.addRow("Tracking Confidence:", self.tracking_conf)

        tracking_layout.addRow("Model", theme.label("MediaPipe Hand Landmarker"))

        tabs.addTab(tracking_tab, "Tracking")

        # Mouse tab
        mouse_tab = QWidget()
        mouse_layout = QFormLayout(mouse_tab)

        self.mouse_enabled = QCheckBox()
        mouse_layout.addRow("Enable Mouse Control:", self.mouse_enabled)

        self.smoothing = QDoubleSpinBox()
        self.smoothing.setRange(0.05, 0.9)
        self.smoothing.setSingleStep(0.05)
        self.smoothing.setDecimals(2)
        mouse_layout.addRow("Smoothing Factor:", self.smoothing)

        self.click_threshold = QDoubleSpinBox()
        self.click_threshold.setRange(0.02, 0.1)
        self.click_threshold.setSingleStep(0.005)
        self.click_threshold.setDecimals(3)
        mouse_layout.addRow("Click Threshold:", self.click_threshold)

        self.click_frames = QSpinBox()
        self.click_frames.setRange(1, 10)
        mouse_layout.addRow("Click Frames Required:", self.click_frames)

        self.scroll_sensitivity = QDoubleSpinBox()
        self.scroll_sensitivity.setRange(0.1, 5.0)
        self.scroll_sensitivity.setSingleStep(0.1)
        self.scroll_sensitivity.setDecimals(1)
        mouse_layout.addRow("Scroll Sensitivity:", self.scroll_sensitivity)

        self.dead_zone = QDoubleSpinBox()
        self.dead_zone.setRange(0.0, 0.1)
        self.dead_zone.setSingleStep(0.005)
        self.dead_zone.setDecimals(3)
        mouse_layout.addRow("Dead Zone:", self.dead_zone)

        tabs.addTab(mouse_tab, "Mouse")

        # UI tab
        ui_tab = QWidget()
        ui_layout = QFormLayout(ui_tab)

        self.show_preview = QCheckBox()
        ui_layout.addRow("Show Preview:", self.show_preview)

        self.show_landmarks = QCheckBox()
        ui_layout.addRow("Show Landmarks:", self.show_landmarks)

        self.show_gesture = QCheckBox()
        ui_layout.addRow("Show Gesture Name:", self.show_gesture)

        self.show_fps = QCheckBox()
        ui_layout.addRow("Show FPS:", self.show_fps)

        self.preview_scale = QDoubleSpinBox()
        self.preview_scale.setRange(0.3, 1.5)
        self.preview_scale.setSingleStep(0.1)
        self.preview_scale.setDecimals(1)
        ui_layout.addRow("Preview Scale:", self.preview_scale)

        tabs.addTab(ui_tab, "UI")

        # Advanced tab
        adv_tab = QWidget()
        adv_layout = QFormLayout(adv_tab)

        self.run_background = QCheckBox()
        adv_layout.addRow("Run in Background:", self.run_background)

        self.minimize_tray = QCheckBox()
        adv_layout.addRow("Minimize to Tray:", self.minimize_tray)

        self.start_minimized = QCheckBox()
        adv_layout.addRow("Start Minimized:", self.start_minimized)

        self.performance_mode = QCheckBox()
        adv_layout.addRow("Performance Mode:", self.performance_mode)

        self.log_level = QComboBox()
        self.log_level.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        adv_layout.addRow("Log Level:", self.log_level)

        tabs.addTab(adv_tab, "Advanced")

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.Apply |
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._on_apply)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._on_restore_defaults)
        layout.addWidget(buttons)

    def _load_settings(self):
        """Load current settings into UI."""
        cam = self.config.camera
        self.camera_index.setValue(cam.device_index)
        self.camera_width.setValue(cam.width)
        self.camera_height.setValue(cam.height)
        self.camera_fps.setValue(cam.fps)
        self.camera_backend.setCurrentText(cam.backend)

        track = self.config.tracking
        self.max_hands.setValue(track.max_hands)
        self.detection_conf.setValue(track.min_detection_confidence)
        self.tracking_conf.setValue(track.min_tracking_confidence)

        mouse = self.config.mouse
        self.mouse_enabled.setChecked(mouse.enabled)
        self.smoothing.setValue(mouse.smoothing_factor)
        self.click_threshold.setValue(mouse.click_threshold)
        self.click_frames.setValue(mouse.click_frames_required)
        self.scroll_sensitivity.setValue(mouse.scroll_sensitivity)
        self.dead_zone.setValue(mouse.dead_zone)

        ui = self.config.ui
        self.show_preview.setChecked(ui.show_preview)
        self.show_landmarks.setChecked(ui.show_landmarks)
        self.show_gesture.setChecked(ui.show_gesture_name)
        self.show_fps.setChecked(ui.show_fps)
        self.preview_scale.setValue(ui.preview_scale)

        self.run_background.setChecked(self.config.run_in_background)
        self.minimize_tray.setChecked(self.config.minimize_to_tray)
        self.start_minimized.setChecked(self.config.start_minimized)
        self.performance_mode.setChecked(self.config.performance_mode)
        self.log_level.setCurrentText(self.config.log_level)

    def _collect_settings(self):
        """Collect settings from UI to config."""
        self.config.camera.device_index = self.camera_index.value()
        self.config.camera.width = self.camera_width.value()
        self.config.camera.height = self.camera_height.value()
        self.config.camera.fps = self.camera_fps.value()
        self.config.camera.backend = self.camera_backend.currentText()

        self.config.tracking.max_hands = self.max_hands.value()
        self.config.tracking.min_detection_confidence = self.detection_conf.value()
        self.config.tracking.min_tracking_confidence = self.tracking_conf.value()

        self.config.mouse.enabled = self.mouse_enabled.isChecked()
        self.config.mouse.smoothing_factor = self.smoothing.value()
        self.config.mouse.click_threshold = self.click_threshold.value()
        self.config.mouse.click_frames_required = self.click_frames.value()
        self.config.mouse.scroll_sensitivity = self.scroll_sensitivity.value()
        self.config.mouse.dead_zone = self.dead_zone.value()

        self.config.ui.show_preview = self.show_preview.isChecked()
        self.config.ui.show_landmarks = self.show_landmarks.isChecked()
        self.config.ui.show_gesture_name = self.show_gesture.isChecked()
        self.config.ui.show_fps = self.show_fps.isChecked()
        self.config.ui.preview_scale = self.preview_scale.value()

        self.config.run_in_background = self.run_background.isChecked()
        self.config.minimize_to_tray = self.minimize_tray.isChecked()
        self.config.start_minimized = self.start_minimized.isChecked()
        self.config.performance_mode = self.performance_mode.isChecked()
        self.config.log_level = self.log_level.currentText()

    def _on_accept(self):
        if self._on_apply():
            self.accept()

    def _on_apply(self):
        self._collect_settings()
        previous = self.config_manager.config
        self.config_manager.config = deepcopy(self.config)
        if self.config_manager.save():
            self.applied = True
            return True
        self.config_manager.config = previous
        QMessageBox.warning(self, "Error", "Failed to save settings")
        return False

    def _on_restore_defaults(self):
        reply = QMessageBox.question(
            self, "Restore Defaults",
            "Reset all settings to defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config = self.config_manager._create_default()
            self._load_settings()

    def _test_camera(self):
        """Test the selected camera configuration."""
        backend = self.camera_backend.currentText()
        index = self.camera_index.value()
        width = self.camera_width.value()
        height = self.camera_height.value()
        self.test_camera_btn.setEnabled(False)
        self.test_camera_btn.setText("Testing...")

        def probe():
            cap = None
            try:
                cap = cv2.VideoCapture(index, getattr(cv2, backend))
                if not cap.isOpened():
                    raise RuntimeError(f"Cannot open camera {index}. Check if it is in use.")
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                ok, frame = cap.read()
                if not ok or frame is None:
                    raise RuntimeError("No frame received. Try another resolution or backend.")
                self.camera_tested.emit(True, f"Camera {index} / {frame.shape[1]} x {frame.shape[0]} / {backend}")
            except Exception as error:
                self.camera_tested.emit(False, str(error))
            finally:
                if cap is not None:
                    cap.release()

        QThreadPool.globalInstance().start(probe)

    def _camera_test_done(self, success, message):
        self.test_camera_btn.setEnabled(True)
        self.test_camera_btn.setText("Test camera")
        if self.isVisible():
            if success:
                QMessageBox.information(self, "Camera ready", message)
            else:
                QMessageBox.warning(self, "Camera unavailable", message)


class GestureEditorDialog(QDialog):
    """Dialog for editing a single gesture mapping."""

    def __init__(self, gesture_name: str, gesture_config: GestureConfig,
                 config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.gesture_name = gesture_name
        self.gesture_config = replace(gesture_config)
        self.config_manager = config_manager
        self.setWindowTitle(f"Edit Gesture: {gesture_config.name}")
        self.setModal(True)
        self.resize(570, 610)
        self._setup_ui()
        self.key_edit.textChanged.connect(self._update_behavior)
        self._load_config()
        self._update_behavior()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Info section
        info_group = QGroupBox("Gesture Information")
        info_layout = QFormLayout(info_group)

        self.name_label = QLabel()
        info_layout.addRow("Name:", self.name_label)

        self.pose_combo = QComboBox()
        self.pose_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pose_combo.setMinimumContentsLength(28)
        for pose, label in POSES.items():
            owner = self.config_manager.pose_owner(pose, self.gesture_name)
            if owner:
                label += f" (swap with {self.config_manager.get_gesture(owner).name})"
            self.pose_combo.addItem(label, pose)
        info_layout.addRow("Hand pose:", self.pose_combo)

        self.desc_edit = QTextEdit()
        self.desc_edit.setMaximumHeight(60)
        info_layout.addRow("Description:", self.desc_edit)

        layout.addWidget(info_group)

        # Mapping section
        map_group = QGroupBox("Key Mapping")
        map_layout = QFormLayout(map_group)

        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("e.g., ctrl+shift+t, space, alt+tab")
        map_layout.addRow("Key Combination:", self.key_edit)

        self.key_hint = theme.label("Type a shortcut or use Capture Keys")
        self.key_hint.setStyleSheet("color: #a6ada7; font-size: 11px;")
        map_layout.addRow("", self.key_hint)

        # Key capture button
        self.capture_btn = QPushButton("Capture Keys")
        self.capture_btn.clicked.connect(self._start_capture)
        map_layout.addRow("", self.capture_btn)

        self.test_btn = QPushButton("Test Mapping")
        self.test_btn.clicked.connect(self._test_mapping)
        map_layout.addRow("", self.test_btn)

        layout.addWidget(map_group)

        # Behavior section
        behavior_group = QGroupBox("Behavior")
        behavior_layout = QFormLayout(behavior_group)

        self.enabled_check = QCheckBox()
        behavior_layout.addRow("Enabled:", self.enabled_check)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["Static (One-shot)", "Hold (Continuous)", "Toggle (On/Off)"])
        self.type_combo.currentIndexChanged.connect(self._update_behavior)
        behavior_layout.addRow("Type:", self.type_combo)

        self.cooldown_spin = QDoubleSpinBox()
        self.cooldown_spin.setRange(0.1, 10.0)
        self.cooldown_spin.setSingleStep(0.1)
        self.cooldown_spin.setDecimals(1)
        self.cooldown_spin.setSuffix(" s")
        behavior_layout.addRow("Cooldown:", self.cooldown_spin)

        self.sensitivity_spin = QDoubleSpinBox()
        self.sensitivity_spin.setToolTip("Higher sensitivity requires fewer consecutive frames.")
        self.sensitivity_spin.setRange(0.1, 1.0)
        self.sensitivity_spin.setSingleStep(0.05)
        self.sensitivity_spin.setDecimals(2)
        behavior_layout.addRow("Sensitivity:", self.sensitivity_spin)

        layout.addWidget(behavior_group)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._on_restore_defaults)
        layout.addWidget(buttons)

        # Key capture state
        self._capturing = False
        self._captured_keys = []

    def _update_behavior(self):
        # The built-in pointer actions have fixed semantics when no shortcut is set.
        builtin = {"mouse_mode": 2, "scroll_mode": 1}.get(self.gesture_name)
        if builtin is not None and not self.key_edit.text().strip():
            self.type_combo.setCurrentIndex(builtin)
            self.type_combo.setEnabled(False)
        else:
            self.type_combo.setEnabled(True)

    def _load_config(self):
        g = self.gesture_config
        self.name_label.setText(g.name)
        self.pose_combo.setCurrentIndex(self.pose_combo.findData(g.pose))
        self.desc_edit.setPlainText(g.description)
        self.key_edit.setText(g.key_mapping)
        self.enabled_check.setChecked(g.enabled)

        type_map = {"static": 0, "hold": 1, "toggle": 2}
        self.type_combo.setCurrentIndex(type_map.get(g.gesture_type, 0))

        self.cooldown_spin.setValue(g.cooldown)
        self.sensitivity_spin.setValue(g.sensitivity)

    def _start_capture(self):
        """Start capturing key presses."""
        if self._capturing:
            self._stop_capture()
            return

        self._capturing = True
        self._captured_keys = []
        self.capture_btn.setText("Stop Capture")
        self.key_hint.setText("Press key combination... (Esc to cancel)")
        self.key_hint.setStyleSheet("color: #ff995c; font-size: 11px;")
        self._previous_mapping = self.key_edit.text()
        self.key_edit.clear()

        # Install event filter for key capture
        QApplication.instance().installEventFilter(self)

    def _stop_capture(self):
        """Stop capturing keys."""
        self._capturing = False
        QApplication.instance().removeEventFilter(self)
        self.capture_btn.setText("Capture Keys")

        if self._captured_keys:
            # Format captured keys
            mapping = '+'.join(self._captured_keys)
            self.key_edit.setText(mapping)
            self.key_hint.setText(f"Captured: {KeyMapper.get_key_display_name(mapping)}")
            self.key_hint.setStyleSheet("color: #95dfb6; font-size: 11px;")
        else:
            self.key_edit.setText(self._previous_mapping)
            self.key_hint.setText("Press keys to capture...")
            self.key_hint.setStyleSheet("color: #a6ada7; font-size: 11px;")

    def done(self, result):
        if self._capturing:
            self._stop_capture()
        super().done(result)

    def eventFilter(self, obj, event):
        """Filter for key capture."""
        if self._capturing and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            modifiers = event.modifiers()

            # Ignore standalone modifiers
            if key in (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta):
                return True

            if key == Qt.Key.Key_Escape:
                self._captured_keys = []
                self._stop_capture()
                return True

            # Build key list
            keys = []
            if modifiers & Qt.KeyboardModifier.ControlModifier:
                keys.append("ctrl")
            if modifiers & Qt.KeyboardModifier.AltModifier:
                keys.append("alt")
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                keys.append("shift")
            if modifiers & Qt.KeyboardModifier.MetaModifier:
                keys.append("win")

            # Get key name
            key_name = self._key_to_string(key)
            if key_name:
                keys.append(key_name)

                self._captured_keys = keys
                self._stop_capture()
            return True

        return super().eventFilter(obj, event)

    def _key_to_string(self, key: int) -> str:
        """Convert Qt key to string."""
        key_map = {
            Qt.Key.Key_Space: "space",
            Qt.Key.Key_Tab: "tab",
            Qt.Key.Key_Return: "enter",
            Qt.Key.Key_Enter: "enter",
            Qt.Key.Key_Escape: "escape",
            Qt.Key.Key_Backspace: "backspace",
            Qt.Key.Key_Delete: "delete",
            Qt.Key.Key_Home: "home",
            Qt.Key.Key_End: "end",
            Qt.Key.Key_PageUp: "pageup",
            Qt.Key.Key_PageDown: "pagedown",
            Qt.Key.Key_Up: "up",
            Qt.Key.Key_Down: "down",
            Qt.Key.Key_Left: "left",
            Qt.Key.Key_Right: "right",
            Qt.Key.Key_Insert: "insert",
            Qt.Key.Key_CapsLock: "capslock",
            Qt.Key.Key_NumLock: "numlock",
            Qt.Key.Key_Print: "printscreen",
            Qt.Key.Key_ScrollLock: "scrolllock",
            Qt.Key.Key_Pause: "pause",
            Qt.Key.Key_F1: "f1", Qt.Key.Key_F2: "f2", Qt.Key.Key_F3: "f3",
            Qt.Key.Key_F4: "f4", Qt.Key.Key_F5: "f5", Qt.Key.Key_F6: "f6",
            Qt.Key.Key_F7: "f7", Qt.Key.Key_F8: "f8", Qt.Key.Key_F9: "f9",
            Qt.Key.Key_F10: "f10", Qt.Key.Key_F11: "f11", Qt.Key.Key_F12: "f12",
            Qt.Key.Key_VolumeUp: "volumeup",
            Qt.Key.Key_VolumeDown: "volumedown",
            Qt.Key.Key_VolumeMute: "volumemute",
            Qt.Key.Key_MediaPlay: "playpause",
            Qt.Key.Key_MediaNext: "nexttrack",
            Qt.Key.Key_MediaPrevious: "prevtrack",
        }

        if key in key_map:
            return key_map[key]

        # Handle letters and numbers
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return chr(key - Qt.Key.Key_A + ord('a'))
        if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            return chr(key - Qt.Key.Key_0 + ord('0'))
        if Qt.Key.Key_F13 <= key <= Qt.Key.Key_F24:
            return f"f{key - Qt.Key.Key_F13 + 13}"

        return ""

    def _test_mapping(self):
        """Test the current key mapping."""
        mapping = self.key_edit.text().strip()
        if not mapping:
            QMessageBox.information(self, "Test", "No key mapping to test")
            return

        valid, error = KeyMapper.validate_mapping(mapping)
        if not valid:
            QMessageBox.warning(self, "Invalid Mapping", error)
            return

        # Execute the mapping
        mapper = get_key_mapper()
        success = mapper.execute_key_mapping(mapping)

        if success:
            QMessageBox.information(self, "Test", f"Successfully executed: {KeyMapper.get_key_display_name(mapping)}")
        else:
            QMessageBox.warning(self, "Test", "Failed to execute mapping")

    def _on_accept(self):
        if self._capturing:
            self._stop_capture()
        valid, error = KeyMapper.validate_mapping(self.key_edit.text().strip())
        if not valid:
            QMessageBox.warning(self, "Invalid Mapping", error)
            return
        pose = self.pose_combo.currentData()
        if not pose:
            QMessageBox.warning(self, "Hand pose", "Choose a hand pose.")
            return
        owner = self.config_manager.pose_owner(pose, self.gesture_name)
        if owner:
            other = self.config_manager.get_gesture(owner)
            reply = QMessageBox.question(
                self, "Swap hand poses",
                f"Swap hand poses with {other.name}? Both actions will keep their shortcuts.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.gesture_config.pose = pose
        self.gesture_config.name = self.name_label.text()
        self.gesture_config.description = self.desc_edit.toPlainText()
        self.gesture_config.key_mapping = self.key_edit.text().strip()
        self.gesture_config.enabled = self.enabled_check.isChecked()

        type_map = ["static", "hold", "toggle"]
        self.gesture_config.gesture_type = type_map[self.type_combo.currentIndex()]

        self.gesture_config.cooldown = self.cooldown_spin.value()
        self.gesture_config.sensitivity = self.sensitivity_spin.value()

        # Save
        if self.config_manager.update_gesture(self.gesture_name, self.gesture_config, swap=bool(owner)):
            self.accept()
        else:
            QMessageBox.warning(self, "Error", "Failed to save gesture configuration")

    def _on_restore_defaults(self):
        reply = QMessageBox.question(
            self, "Restore Defaults",
            "Reset this gesture to default settings?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            default = self.config_manager.DEFAULT_GESTURES.get(self.gesture_name)
            if default:
                self.gesture_config = replace(default)
                self._load_config()


class GestureDelegate(QStyledItemDelegate):
    """Compact two-line rows, with right-aligned shortcut labels."""

    def sizeHint(self, option, index):
        return QSize(320, 49)

    def paint(self, painter, option, index):
        painter.save()
        r = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.fillRect(r, QColor("#3c3026" if selected else "#292d2a"))
        if selected:
            painter.fillRect(r.left(), r.top(), 3, r.height(), QColor(theme.ORANGE))
        painter.setPen(QColor(theme.LINE))
        painter.drawLine(r.bottomLeft(), r.bottomRight())
        name, pose, mapping, enabled = index.data(Qt.ItemDataRole.UserRole + 1)
        accent = theme.ORANGE if selected else theme.MUTED
        painter.setPen(QColor(accent))
        painter.setFont(theme.font(12, mono=True))
        painter.drawText(r.left() + 13, r.top() + 29, f"{index.row() + 1:02}")
        shortcut = mapping if enabled else "OFF"
        width = min(painter.fontMetrics().horizontalAdvance(shortcut) + 14, r.width() // 3)
        box = QRect(r.right() - width - 12, r.top() + 12, width, 24)
        painter.fillRect(box, QColor("#151716"))
        painter.setPen(QColor(theme.MINT if enabled else theme.MUTED))
        align = Qt.TextElideMode.ElideRight
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter,
                         painter.fontMetrics().elidedText(shortcut, align, width - 6))
        x = r.left() + 42
        for text, y, size, bold in [(name, 20, 14, True), (pose, 37, 12, False)]:
            painter.setFont(theme.font(size, bold))
            painter.setPen(QColor(theme.TEXT if enabled and bold else theme.MUTED))
            text = painter.fontMetrics().elidedText(text, align, box.left() - x - 6)
            painter.drawText(x, r.top() + y, text)
        painter.restore()


class GestureListWidget(QListWidget):
    """Custom list widget for gesture management."""

    gesture_edited = pyqtSignal(str)
    gesture_toggled = pyqtSignal(str, bool)

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.setItemDelegate(GestureDelegate(self))
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setMinimumWidth(340)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.itemActivated.connect(self._on_double_click)
        self._populate()

    def _populate(self):
        self.clear()
        for name, gesture in self.config_manager.config.gestures.items():
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, name)
            self._update_item(item, gesture)
            self.addItem(item)

    def _update_item(self, item: QListWidgetItem, gesture: GestureConfig):
        """Update item display."""
        mapping = KeyMapper.get_key_display_name(gesture.key_mapping).replace(" + ", "+")
        if not gesture.key_mapping:
            mapping = gesture.gesture_type.upper()
        pose = POSES.get(gesture.pose, gesture.pose)
        item.setData(Qt.ItemDataRole.UserRole + 1, (gesture.name, pose, mapping, gesture.enabled))
        status = "Enabled" if gesture.enabled else "Disabled"
        item.setText(f"{gesture.name} - {pose} - {mapping} - {status}")
        item.setToolTip(f"{pose}\\n{mapping} / {gesture.gesture_type} / {gesture.cooldown:g}s")

    def _on_double_click(self, item: QListWidgetItem):
        name = item.data(Qt.ItemDataRole.UserRole)
        self.gesture_edited.emit(name)

    def refresh(self):
        """Refresh the list."""
        if self.count() != len(self.config_manager.config.gestures):
            self._populate()
            return
        for i in range(self.count()):
            item = self.item(i)
            name = item.data(Qt.ItemDataRole.UserRole)
            gesture = self.config_manager.get_gesture(name)
            if gesture:
                self._update_item(item, gesture)

    def toggle_gesture(self, name: str, enabled: bool):
        """Toggle gesture enabled state."""
        gesture = self.config_manager.get_gesture(name)
        if gesture:
            gesture.enabled = enabled
            self.config_manager.update_gesture(name, gesture)
            self.refresh()


class PreviewWidget(QWidget):
    """Paint the most recent frame directly, with no scaled pixmap cache."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.mark = theme.palm(5)
        self.frame = None
        self.message = "Camera offline"

    def clear(self, message="Camera offline"):
        self.frame = None
        self.message = message
        self.update()

    def update_frame(self, frame):
        self.frame = frame
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#101311"))
        w, h = self.width(), self.height()
        if self.frame is not None:
            frame = self.frame
            image = QImage(frame.data, frame.shape[1], frame.shape[0], frame.strides[0],
                           QImage.Format.Format_BGR888)
            size = image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(self.rect().center())
            painter.drawImage(target, image)
        else:
            painter.setPen(QColor("#303630"))
            for x in range(w // 2 % 20, w, 20):
                for y in range(h // 2 % 20, h, 20):
                    painter.drawPoint(x, y)
            painter.drawPixmap((w - self.mark.width()) // 2, h // 2 - 74, self.mark)
            painter.setFont(theme.font(19, True))
            painter.setPen(QColor(theme.TEXT))
            painter.drawText(QRect(0, h // 2 + 29, w, 30), Qt.AlignmentFlag.AlignCenter, self.message)
            if self.message == "Camera offline":
                painter.setPen(QColor(theme.MUTED))
                painter.setFont(theme.font(13))
                painter.drawText(QRect(0, h // 2 + 62, w, 22), Qt.AlignmentFlag.AlignCenter,
                                 "Start the service to see your hand here")
        painter.setPen(QColor("#68726b"))
        for x, dx in [(14, 16), (w - 15, -16)]:
            for y, dy in [(14, 16), (h - 15, -16)]:
                painter.drawLine(x, y, x + dx, y)
                painter.drawLine(x, y, x, y + dy)
        painter.end()


class StatsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("readout")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QGridLayout(self)
        layout.setContentsMargins(18, 12, 18, 14)
        layout.setVerticalSpacing(4)
        for i, (key, title) in enumerate([
            ("fps", "FPS / AVG"), ("frames", "FRAMES"), ("gestures", "TRIGGERED"),
            ("uptime", "UPTIME"), ("mode", "INPUT"), ("errors", "ERRORS"),
        ]):
            row, col = divmod(i, 3)
            value = theme.label("", "metric")
            setattr(self, key + "_label", value)
            layout.addWidget(theme.label(title), row * 2, col)
            layout.addWidget(value, row * 2 + 1, col)
            layout.setColumnStretch(col, 1)
        self.update_stats(ServiceStats(), False)

    def update_stats(self, stats: ServiceStats, mouse_mode: bool):
        """Update displayed statistics."""
        self.fps_label.setText(f"{stats.last_fps:.0f} / {stats.avg_fps:.0f}")
        self.frames_label.setText(str(stats.frames_processed))
        self.gestures_label.setText(str(stats.gestures_triggered))
        self.errors_label.setText(str(stats.errors))

        # Uptime
        elapsed = time.time() - stats.start_time if stats.start_time > 0 else 0
        mins = int(elapsed // 60)
        secs = int(elapsed % 60)
        self.uptime_label.setText(f"{mins}:{secs:02d}")

        self.mode_label.setText("Mouse" if mouse_mode else "Keyboard")


class MainWindow(QMainWindow):
    """Main application window."""

    startup_finished = pyqtSignal(bool)
    shutdown_finished = pyqtSignal()
    gesture_received = pyqtSignal(dict)
    stats_received = pyqtSignal(object)
    error_received = pyqtSignal(str)
    tray_show = pyqtSignal()
    tray_pause = pyqtSignal(bool)
    tray_quit = pyqtSignal()
    tray_settings = pyqtSignal()

    def __init__(self, config_manager: Optional[ConfigManager] = None):
        super().__init__()
        self.config_manager = config_manager or get_config()
        self.tray: Optional[SystemTray] = None
        self._closing = False

        self.setWindowTitle("BetterGesture")
        self._busy = False
        self._frames = deque(maxlen=1)
        self._restart = False
        self.resize(1080, 740)
        self._setup_ui()
        self._setup_tray()
        self._setup_service()
        self._apply_theme()

        # Restore window state
        self._restore_state()

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(22, 14, 22, 16)
        layout.setSpacing(16)
        header = QHBoxLayout()
        header.setSpacing(9)
        mark = QLabel()
        mark.setPixmap(theme.palm(2))
        header.addWidget(mark)
        header.addWidget(theme.label("BetterGesture", "brand"))
        header.addStretch()
        self.status_label = theme.label("OFFLINE")
        header.addWidget(self.status_label)
        header.addSpacing(8)
        self.start_btn = QPushButton("Start service")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._toggle_service)
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.settings_btn = QPushButton("Settings")
        self.settings_btn.clicked.connect(self._show_settings)
        for button in (self.start_btn, self.pause_btn, self.settings_btn):
            header.addWidget(button)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(18)
        layout.addWidget(splitter, 1)
        left = QWidget()
        gestures = QVBoxLayout(left)
        gestures.setContentsMargins(0, 0, 0, 0)
        gestures.setSpacing(10)
        gestures.addWidget(theme.label("GESTURE MAPPINGS", "section"))
        self.gesture_list = GestureListWidget(self.config_manager)
        self.gesture_list.gesture_edited.connect(self._edit_gesture)
        self.gesture_list.setCurrentRow(0)
        gestures.addWidget(self.gesture_list, 1)
        actions = QHBoxLayout()
        self.edit_btn = QPushButton("Edit gesture")
        self.edit_btn.clicked.connect(self._edit_selected_gesture)
        self.toggle_btn = QPushButton("Toggle")
        self.toggle_btn.clicked.connect(self._toggle_selected_gesture)
        self.reset_btn = QPushButton("Reset all")
        self.reset_btn.clicked.connect(self._reset_all_gestures)
        for button in (self.edit_btn, self.toggle_btn, self.reset_btn):
            actions.addWidget(button)
        gestures.addLayout(actions)
        splitter.addWidget(left)

        right = QWidget()
        monitor = QVBoxLayout(right)
        monitor.setContentsMargins(0, 0, 0, 0)
        monitor.setSpacing(10)
        monitor.addWidget(theme.label("CAMERA PREVIEW", "section"))
        self.preview = PreviewWidget()
        monitor.addWidget(self.preview, 1)
        self.stats_widget = StatsWidget()
        monitor.addWidget(self.stats_widget)
        splitter.addWidget(right)
        splitter.setSizes([390, 610])
        splitter.setStretchFactor(1, 1)
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.addWidget(theme.label("  Double-click a gesture to edit its pose and shortcut"))
        self.status_bar.addPermanentWidget(theme.label("BG / 2.0  ", "accent"))
        self._create_menu_bar()

    def _create_menu_bar(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")
        settings_action = QAction("&Settings", self)
        settings_action.setShortcut(QKeySequence.StandardKey.Preferences)
        settings_action.triggered.connect(self._show_settings)
        file_menu.addAction(settings_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self._on_tray_quit)
        file_menu.addAction(exit_action)

        # View menu
        view_menu = menubar.addMenu("&View")
        tray_action = QAction("&Minimize to Tray", self)
        tray_action.triggered.connect(self._minimize_to_tray)
        view_menu.addAction(tray_action)

        # Gestures menu
        gestures_menu = menubar.addMenu("&Gestures")
        edit_action = QAction("&Edit Selected", self)
        edit_action.triggered.connect(self._edit_selected_gesture)
        gestures_menu.addAction(edit_action)
        toggle_action = QAction("&Toggle Selected", self)
        toggle_action.triggered.connect(self._toggle_selected_gesture)
        gestures_menu.addAction(toggle_action)
        gestures_menu.addSeparator()
        reset_action = QAction("&Reset All to Defaults", self)
        reset_action.triggered.connect(self._reset_all_gestures)
        gestures_menu.addAction(reset_action)

        # Help menu
        help_menu = menubar.addMenu("&Help")
        docs_action = QAction("&Documentation", self)
        docs_action.triggered.connect(self._show_docs)
        help_menu.addAction(docs_action)
        about_action = QAction("&About", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _setup_tray(self):
        """Setup system tray."""
        self.tray_show.connect(self.showNormal)
        self.tray_pause.connect(self._on_tray_toggle_pause)
        self.tray_quit.connect(self._on_tray_quit)
        self.tray_settings.connect(self._show_settings)
        self.tray = SystemTray(
            app_name="BetterGesture",
            on_show=self.tray_show.emit,
            on_toggle_pause=self.tray_pause.emit,
            on_quit=self.tray_quit.emit,
            on_settings=self.tray_settings.emit,
        )
        if not self.tray.start():
            self.tray = None

    def _setup_service(self):
        """Queue every worker callback on the GUI thread."""
        self.startup_finished.connect(self._started)
        self.shutdown_finished.connect(self._stopped)
        self.preview_timer = QTimer(self)
        self.preview_timer.timeout.connect(self._refresh_preview)
        self.gesture_received.connect(self._on_gesture_triggered)
        self.stats_received.connect(self._on_stats_update)
        self.error_received.connect(self._on_service_error)
        self.service = GestureService(
            config_manager=self.config_manager,
            on_gesture=self.gesture_received.emit,
            on_stats=self.stats_received.emit,
            on_error=self.error_received.emit,
        )
        self.service.set_frame_callback(self._frames.append)

    def _refresh_preview(self):
        if self._frames and self.isVisible() and not self.isMinimized():
            self.preview.update_frame(self._frames.pop())

    def _apply_theme(self):
        app = QApplication.instance()
        app.setStyle("Fusion")
        palette = app.palette()
        for role, color in (
            (QPalette.ColorRole.Button, theme.LINE),
            (QPalette.ColorRole.ButtonText, theme.TEXT),
            (QPalette.ColorRole.Text, theme.TEXT),
            (QPalette.ColorRole.Base, theme.SURFACE),
            (QPalette.ColorRole.Highlight, theme.ORANGE),
            (QPalette.ColorRole.WindowText, theme.TEXT),
        ):
            palette.setColor(role, QColor(color))
        app.setPalette(palette)
        app.setStyleSheet(theme.STYLE)

    def _toggle_service(self):
        """Start or stop the gesture service."""
        if self.service.is_running():
            self._stop_service()
        else:
            self._start_service()

    def _set_busy(self, busy):
        self._busy = busy
        self.start_btn.setEnabled(not busy)
        self.settings_btn.setEnabled(not busy)
        self.pause_btn.setEnabled(not busy and self.service.is_running())

    def _start_service(self):
        if self._busy or self._closing or self.service.is_running():
            return
        self._set_busy(True)
        self.status_bar.clearMessage()
        self.status_label.setText("STARTING")
        self.preview.clear("Connecting to camera...")
        QThreadPool.globalInstance().start(self._open_camera)

    def _open_camera(self):
        self.startup_finished.emit(self.service.start())

    def _started(self, success):
        self._set_busy(False)
        if self._closing:
            self.close()
            return
        if not success:
            self.status_label.setText("OFFLINE")
            self.preview.clear("Camera unavailable")
            return
        self.start_btn.setText("Stop service")
        self.status_label.setText("LIVE")
        self.status_label.setStyleSheet("color: #95dfb6")
        self.preview.clear("Waiting for frames" if self.config_manager.config.ui.show_preview
                           else "Preview disabled")
        self.preview_timer.start(66 if self.config_manager.config.performance_mode else 33)
        self.status_bar.showMessage("Service started", 2000)

    def _stop_service(self):
        if self._busy:
            return
        self._set_busy(True)
        self.preview_timer.stop()
        self.status_label.setText("STOPPING")
        QThreadPool.globalInstance().start(self._close_camera)

    def _close_camera(self):
        self.service.stop()
        self.shutdown_finished.emit()

    def _stopped(self):
        if self.service.is_running():
            QTimer.singleShot(100, self._stopped)
            return
        self._set_busy(False)
        if self.tray:
            self.tray.set_paused(False)
        self._frames.clear()
        self.preview.clear()
        self.start_btn.setText("Start service")
        self.pause_btn.setText("Pause")
        self.status_label.setText("OFFLINE")
        self.status_label.setStyleSheet("")
        self.status_bar.showMessage("Service stopped", 2000)
        if self._closing:
            self.close()
        elif self._restart:
            self._restart = False
            self._start_service()

    def _toggle_pause(self):
        self._on_tray_toggle_pause(not self.service.is_paused())

    def _on_tray_toggle_pause(self, paused: bool):
        if self._busy or not self.service.is_running():
            if self.tray:
                self.tray.set_paused(False)
            return
        if paused:
            self.service.pause()
        else:
            self.service.resume()
        self.pause_btn.setText("Resume" if paused else "Pause")
        self.status_label.setText("PAUSED" if paused else "LIVE")
        self.status_label.setStyleSheet("color: #ff995c" if paused else "color: #95dfb6")
        if self.tray:
            self.tray.set_paused(paused)

    def _on_tray_quit(self):
        """Handle quit from tray."""
        self._closing = True
        self.close()

    def _on_gesture_triggered(self, gesture_data: Dict[str, Any]):
        """Handle gesture triggered."""
        name = gesture_data['name']
        keys = gesture_data['key_mapping']
        logger.info(f"Gesture triggered: {name} -> {keys}")
        self.status_bar.showMessage(f"Triggered: {name} ({KeyMapper.get_key_display_name(keys)})", 3000)

    def _on_stats_update(self, stats: ServiceStats):
        """Handle stats update."""
        self.stats_widget.update_stats(stats, self.service.get_mouse_mode())

    def _on_service_error(self, error: str):
        """Handle service error."""
        logger.error(f"Service error: {error}")
        self.status_bar.showMessage(f"Error: {error}")

    def _edit_gesture(self, name: str):
        """Open gesture editor dialog."""
        gesture = self.config_manager.get_gesture(name)
        if gesture:
            dialog = GestureEditorDialog(name, gesture, self.config_manager, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.gesture_list.refresh()
                self.service.reset_actions()

    def _edit_selected_gesture(self):
        """Edit currently selected gesture."""
        item = self.gesture_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            self._edit_gesture(name)

    def _toggle_selected_gesture(self):
        item = self.gesture_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            gesture = self.config_manager.get_gesture(name)
            if gesture:
                updated = replace(gesture, enabled=not gesture.enabled)
                if not self.config_manager.update_gesture(name, updated):
                    QMessageBox.warning(self, "Gesture", "Could not save this gesture.")
                    return
                self.service.reset_actions()
                self.gesture_list.refresh()

    def _reset_all_gestures(self):
        """Reset all gestures to defaults."""
        reply = QMessageBox.question(
            self, "Reset All Gestures",
            "Reset all 10 gestures to their default key mappings and settings?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            if not self.config_manager.reset_all_gestures():
                QMessageBox.warning(self, "Gesture", "Could not save the default gestures.")
                return
            self.service.reset_actions()
            self.gesture_list.refresh()
            self.status_bar.showMessage("All gestures reset to defaults", 3000)

    def _show_settings(self):
        """Show advanced settings dialog."""
        if self._busy:
            return
        dialog = SettingsDialog(self.config_manager, self)
        dialog.exec()
        if dialog.applied:
            self.gesture_list.refresh()
            # Restart service if running to apply camera/tracking changes
            was_running = self.service.is_running()
            if was_running:
                self._restart = True
                self._stop_service()
            self.status_bar.showMessage("Settings saved", 2000)

    def _minimize_to_tray(self):
        """Minimize window to system tray."""
        if not self.tray:
            self.showMinimized()
            return
        self.hide()
        if self.tray:
            self.tray.notify("BetterGesture", "Running in background. Click tray icon to restore.")

    def _show_docs(self):
        lines = [f"{g.name} - {POSES.get(g.pose, g.pose)}"
                 for g in self.config_manager.config.gestures.values()]
        QMessageBox.information(
            self, "Your gestures",
            "Face your palm toward the camera. Hold each pose briefly, then release.\\n\\n"
            + "\\n".join(lines)
            + "\\n\\nIn mouse mode, pinch thumb to middle to left-click or ring to right-click."
              " Double-click a mapping to change its pose or shortcut."
        )

    def _show_about(self):
        """Show about dialog."""
        QMessageBox.about(
            self, "About BetterGesture",
            "BetterGesture v2.0\n\n"
            "Advanced hand gesture control for Windows.\n"
            "Uses MediaPipe for hand tracking.\n\n"
            "Features:\n"
            "• 10 predefined customizable gestures\n"
            "• Background service with system tray\n"
            "• Mouse control with pinch gestures\n"
            "• Fully configurable key mappings\n"
            "• Real-time camera preview\n\n"
            "Built with Python, PyQt6, MediaPipe, OpenCV"
        )

    def _restore_state(self):
        """Restore window geometry and state."""
        settings = QSettings("BetterGesture", "BetterGesture")
        geometry = settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        # Check start settings
        if self.config_manager.config.start_minimized:
            QTimer.singleShot(100, self._minimize_to_tray)
        if self.config_manager.config.run_in_background and not self.service.is_running():
            QTimer.singleShot(500, self._start_service)

    def _save_state(self):
        """Save window geometry and state."""
        settings = QSettings("BetterGesture", "BetterGesture")
        settings.setValue("geometry", self.saveGeometry())

    def closeEvent(self, event: QCloseEvent):
        """Handle window close."""
        if self.tray and self.config_manager.config.minimize_to_tray and not self._closing:
            # Minimize to tray instead of closing
            event.ignore()
            self._minimize_to_tray()
        else:
            # Actually closing - always stop service and clean up
            self._closing = True
            if self._busy or self.service.is_running():
                event.ignore()
                if not self._busy:
                    self._stop_service()
                return
            self._save_state()
            if self.tray:
                self.tray.stop()
            event.accept()


def main(config_manager=None):
    """Main entry point."""
    # Enable high DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    # Set DPI awareness for Windows (before creating QApplication)
    if sys.platform == 'win32':
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("BetterGesture")
    app.setApplicationVersion("2.0")
    app.setOrganizationName("BetterGesture")
    app.setQuitOnLastWindowClosed(True)

    # Set application icon
    icon_path = Path(__file__).parent / "icon.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    else:
        app.setWindowIcon(QIcon(theme.palm(3)))

    # Create and show main window
    window = MainWindow(config_manager)
    window.show()

    # Run application
    return app.exec()


if __name__ == "__main__":
    main()