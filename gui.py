"""
Main GUI application for BetterGesture.
Provides user-friendly interface for gesture customization and monitoring.
"""
import sys
import os
import threading
import time
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

import cv2
import numpy as np
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLabel, QPushButton, QComboBox, QCheckBox,
    QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit, QGroupBox,
    QFormLayout, QGridLayout, QScrollArea, QFrame, QSplitter,
    QMessageBox, QSystemTrayIcon, QMenu, QStyle, QDialog,
    QDialogButtonBox, QListWidget, QListWidgetItem, QSlider,
    QProgressBar, QStatusBar, QToolBar, QFileDialog, QColorDialog,
    QFontDialog, QInputDialog, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import (
    Qt, QTimer, QThread, pyqtSignal, QObject, QSize, QRect,
    QSettings, QPoint, QEvent
)
from PyQt6.QtGui import (
    QIcon, QPixmap, QImage, QFont, QColor, QPalette, QAction,
    QCloseEvent, QKeySequence, QShortcut
)

from config import get_config, ConfigManager, GestureConfig, AppConfig
from gestures import GestureRecognizer, GestureEngine, HandLandmarks
from gesture_service import GestureService, get_service, stop_service, ServiceStats
from keymap import KeyMapper, get_key_mapper, MouseController
from system_tray import SystemTray


# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class FrameWorker(QObject):
    """Worker for processing camera frames in background."""
    frame_ready = pyqtSignal(np.ndarray)
    error_occurred = pyqtSignal(str)

    def __init__(self, service: GestureService):
        super().__init__()
        self.service = service
        self.running = False

    def start(self):
        self.running = True
        self.service.set_frame_callback(self._on_frame)

    def stop(self):
        self.running = False
        self.service.set_frame_callback(None)

    def _on_frame(self, frame: np.ndarray):
        if self.running:
            self.frame_ready.emit(frame)


class SettingsDialog(QDialog):
    """Advanced settings dialog."""

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.config = config_manager.config
        self.setWindowTitle("Advanced Settings")
        self.setModal(True)
        self.resize(500, 600)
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

        self.model_complexity = QComboBox()
        self.model_complexity.addItems(["Light (0)", "Full (1)", "Heavy (2)"])
        tracking_layout.addRow("Model Complexity:", self.model_complexity)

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
        self.model_complexity.setCurrentIndex(track.model_complexity)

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
        self.config.tracking.model_complexity = self.model_complexity.currentIndex()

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
        self._collect_settings()
        if self.config_manager.save():
            self.accept()
        else:
            QMessageBox.warning(self, "Error", "Failed to save settings")

    def _on_apply(self):
        self._collect_settings()
        self.config_manager.save()

    def _on_restore_defaults(self):
        reply = QMessageBox.question(
            self, "Restore Defaults",
            "Reset all settings to defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config_manager.config = self.config_manager._create_default()
            self._load_settings()

    def _test_camera(self):
        """Test the selected camera configuration."""
        import cv2
        backend_map = {
            'CAP_DSHOW': cv2.CAP_DSHOW,
            'CAP_MSMF': cv2.CAP_MSMF,
            'CAP_V4L2': cv2.CAP_V4L2,
            'CAP_ANY': cv2.CAP_ANY,
        }
        backend = backend_map.get(self.camera_backend.currentText(), cv2.CAP_DSHOW)
        idx = self.camera_index.value()
        width = self.camera_width.value()
        height = self.camera_height.value()

        self.test_camera_btn.setEnabled(False)
        self.test_camera_btn.setText("Testing...")
        QApplication.processEvents()

        cap = cv2.VideoCapture(idx, backend)
        if not cap.isOpened():
            self.test_camera_btn.setEnabled(True)
            self.test_camera_btn.setText("Test Camera")
            QMessageBox.warning(self, "Camera Test Failed", 
                f"Could not open camera {idx} with {self.camera_backend.currentText()}.\n\n"
                "Please check:\n"
                "• Camera is connected and not in use by another app\n"
                "• Try a different camera index (0, 1, 2...)\n"
                "• Try a different backend (CAP_DSHOW, CAP_MSMF)")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

        ret, frame = cap.read()
        actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()

        self.test_camera_btn.setEnabled(True)
        self.test_camera_btn.setText("Test Camera")

        if ret and frame is not None:
            QMessageBox.information(self, "Camera Test Successful",
                f"Camera {idx} is working!\n\n"
                f"Requested: {width}x{height}\n"
                f"Actual: {actual_w}x{actual_h}\n"
                f"Backend: {self.camera_backend.currentText()}")
        else:
            QMessageBox.warning(self, "Camera Test Failed",
                f"Camera opened but could not capture frame.\n\n"
                f"Try a different resolution or backend.")


class GestureEditorDialog(QDialog):
    """Dialog for editing a single gesture mapping."""

    def __init__(self, gesture_name: str, gesture_config: GestureConfig,
                 config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.gesture_name = gesture_name
        self.gesture_config = gesture_config
        self.config_manager = config_manager
        self.setWindowTitle(f"Edit Gesture: {gesture_config.name}")
        self.setModal(True)
        self.resize(450, 400)
        self._setup_ui()
        self._load_config()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Info section
        info_group = QGroupBox("Gesture Information")
        info_layout = QFormLayout(info_group)

        self.name_label = QLabel()
        info_layout.addRow("Name:", self.name_label)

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

        self.key_hint = QLabel("Press keys to capture...")
        self.key_hint.setStyleSheet("color: gray; font-size: 11px;")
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
        behavior_layout.addRow("Type:", self.type_combo)

        self.cooldown_spin = QDoubleSpinBox()
        self.cooldown_spin.setRange(0.1, 10.0)
        self.cooldown_spin.setSingleStep(0.1)
        self.cooldown_spin.setDecimals(1)
        self.cooldown_spin.setSuffix(" s")
        behavior_layout.addRow("Cooldown:", self.cooldown_spin)

        self.sensitivity_spin = QDoubleSpinBox()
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

    def _load_config(self):
        g = self.gesture_config
        self.name_label.setText(g.name)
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
        self.key_hint.setStyleSheet("color: blue; font-size: 11px;")
        self.key_edit.setText("")

        # Install event filter for key capture
        self.installEventFilter(self)

    def _stop_capture(self):
        """Stop capturing keys."""
        self._capturing = False
        self.removeEventFilter(self)
        self.capture_btn.setText("Capture Keys")

        if self._captured_keys:
            # Format captured keys
            mapping = '+'.join(self._captured_keys)
            self.key_edit.setText(mapping)
            self.key_hint.setText(f"Captured: {KeyMapper.get_key_display_name(mapping)}")
            self.key_hint.setStyleSheet("color: green; font-size: 11px;")
        else:
            self.key_hint.setText("Press keys to capture...")
            self.key_hint.setStyleSheet("color: gray; font-size: 11px;")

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
            self.key_edit.setText('+'.join(keys))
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
            Qt.Key.Key_MediaVolumeUp: "volumeup",
            Qt.Key.Key_MediaVolumeDown: "volumedown",
            Qt.Key.Key_MediaVolumeMute: "volumemute",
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
        # Update config
        self.gesture_config.name = self.name_label.text()
        self.gesture_config.description = self.desc_edit.toPlainText()
        self.gesture_config.key_mapping = self.key_edit.text().strip()
        self.gesture_config.enabled = self.enabled_check.isChecked()

        type_map = ["static", "hold", "toggle"]
        self.gesture_config.gesture_type = type_map[self.type_combo.currentIndex()]

        self.gesture_config.cooldown = self.cooldown_spin.value()
        self.gesture_config.sensitivity = self.sensitivity_spin.value()

        # Save
        if self.config_manager.update_gesture(self.gesture_name, self.gesture_config):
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
                self.gesture_config = default
                self._load_config()


class GestureListWidget(QListWidget):
    """Custom list widget for gesture management."""

    gesture_edited = pyqtSignal(str)
    gesture_toggled = pyqtSignal(str, bool)

    def __init__(self, config_manager: ConfigManager, parent=None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.itemDoubleClicked.connect(self._on_double_click)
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
        status = "✓" if gesture.enabled else "✗"
        key_display = KeyMapper.get_key_display_name(gesture.key_mapping) if gesture.key_mapping else "None"
        type_display = gesture.gesture_type.capitalize()

        item.setText(f"{status}  {gesture.name}")
        item.setToolTip(
            f"{gesture.description}\n"
            f"Keys: {key_display}\n"
            f"Type: {type_display}\n"
            f"Cooldown: {gesture.cooldown}s"
        )

        # Color code - use theme-aware colors
        if gesture.enabled:
            item.setForeground(Qt.GlobalColor.white)
        else:
            item.setForeground(Qt.GlobalColor.gray)

    def _on_double_click(self, item: QListWidgetItem):
        name = item.data(Qt.ItemDataRole.UserRole)
        self.gesture_edited.emit(name)

    def refresh(self):
        """Refresh the list."""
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


class PreviewWidget(QLabel):
    """Widget for displaying camera preview."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                background-color: #1a1a1a;
                border: 2px solid #333;
                border-radius: 8px;
                color: #888;
            }
        """)
        self.setText("Camera Preview\n(Start service to begin)")
        self.setScaledContents(False)
        self._current_pixmap = None

    def update_frame(self, frame: np.ndarray):
        """Update with new frame."""
        if frame is None:
            return

        # Convert BGR to RGB
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w

        # Create QImage
        qimg = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)

        # Scale to fit widget
        pixmap = QPixmap.fromImage(qimg)
        scaled = pixmap.scaled(
            self.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        self.setPixmap(scaled)
        self._current_pixmap = scaled

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._current_pixmap:
            scaled = self._current_pixmap.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.setPixmap(scaled)


class StatsWidget(QWidget):
    """Widget for displaying service statistics."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)

        # Stats labels
        self.fps_label = QLabel("FPS: --")
        self.frames_label = QLabel("Frames: 0")
        self.gestures_label = QLabel("Gestures: 0")
        self.errors_label = QLabel("Errors: 0")
        self.uptime_label = QLabel("Uptime: 0:00")
        self.mode_label = QLabel("Mode: Keyboard")

        # Style
        for label in [self.fps_label, self.frames_label, self.gestures_label,
                      self.errors_label, self.uptime_label, self.mode_label]:
            label.setStyleSheet("font-family: monospace; font-size: 12px;")

        layout.addWidget(QLabel("FPS:"), 0, 0)
        layout.addWidget(self.fps_label, 0, 1)
        layout.addWidget(QLabel("Frames:"), 1, 0)
        layout.addWidget(self.frames_label, 1, 1)
        layout.addWidget(QLabel("Triggered:"), 2, 0)
        layout.addWidget(self.gestures_label, 2, 1)
        layout.addWidget(QLabel("Errors:"), 3, 0)
        layout.addWidget(self.errors_label, 3, 1)
        layout.addWidget(QLabel("Uptime:"), 4, 0)
        layout.addWidget(self.uptime_label, 4, 1)
        layout.addWidget(QLabel("Mode:"), 5, 0)
        layout.addWidget(self.mode_label, 5, 1)

        layout.setColumnStretch(1, 1)

    def update_stats(self, stats: ServiceStats, mouse_mode: bool):
        """Update displayed statistics."""
        self.fps_label.setText(f"{stats.last_fps:.1f} (avg {stats.avg_fps:.1f})")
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

    def __init__(self):
        super().__init__()
        self.config_manager = get_config()
        self.service: Optional[GestureService] = None
        self.frame_worker: Optional[FrameWorker] = None
        self.worker_thread: Optional[QThread] = None
        self.tray: Optional[SystemTray] = None
        self._closing = False

        self.setWindowTitle("BetterGesture")
        self.resize(1000, 700)
        self._setup_ui()
        self._setup_tray()
        self._setup_service()
        self._apply_theme()

        # Restore window state
        self._restore_state()

    def _setup_ui(self):
        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)

        # Splitter for resizable panels
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main_layout.addWidget(splitter)

        # Left panel - Controls
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_panel.setMaximumWidth(400)

        # Service controls
        control_group = QGroupBox("Service Control")
        control_layout = QVBoxLayout(control_group)

        self.start_btn = QPushButton("Start Service")
        self.start_btn.setMinimumHeight(40)
        self.start_btn.clicked.connect(self._toggle_service)
        control_layout.addWidget(self.start_btn)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self._toggle_pause)
        control_layout.addWidget(self.pause_btn)

        # Status
        self.status_label = QLabel("Status: Stopped")
        self.status_label.setStyleSheet("font-weight: bold; padding: 5px; color: #e74c3c;")
        control_layout.addWidget(self.status_label)

        left_layout.addWidget(control_group)

        # Gesture list
        gesture_group = QGroupBox("Gestures (10 Predefined)")
        gesture_layout = QVBoxLayout(gesture_group)

        self.gesture_list = GestureListWidget(self.config_manager)
        self.gesture_list.gesture_edited.connect(self._edit_gesture)
        gesture_layout.addWidget(self.gesture_list)

        # Gesture buttons
        btn_layout = QHBoxLayout()
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.clicked.connect(self._edit_selected_gesture)
        btn_layout.addWidget(self.edit_btn)

        self.toggle_btn = QPushButton("Toggle")
        self.toggle_btn.clicked.connect(self._toggle_selected_gesture)
        btn_layout.addWidget(self.toggle_btn)

        self.reset_btn = QPushButton("Reset All")
        self.reset_btn.clicked.connect(self._reset_all_gestures)
        btn_layout.addWidget(self.reset_btn)

        gesture_layout.addLayout(btn_layout)
        left_layout.addWidget(gesture_group)

        # Settings button
        self.settings_btn = QPushButton("Advanced Settings")
        self.settings_btn.clicked.connect(self._show_settings)
        left_layout.addWidget(self.settings_btn)

        splitter.addWidget(left_panel)

        # Right panel - Preview and Stats
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)

        # Preview
        preview_group = QGroupBox("Camera Preview")
        preview_layout = QVBoxLayout(preview_group)

        self.preview = PreviewWidget()
        preview_layout.addWidget(self.preview)

        right_layout.addWidget(preview_group)

        # Stats
        stats_group = QGroupBox("Statistics")
        stats_layout = QVBoxLayout(stats_group)

        self.stats_widget = StatsWidget()
        stats_layout.addWidget(self.stats_widget)

        right_layout.addWidget(stats_group)

        splitter.addWidget(right_panel)

        # Set splitter proportions
        splitter.setSizes([350, 650])

        # Status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

        # Menu bar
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
        exit_action.triggered.connect(self.close)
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
        self.tray = SystemTray(
            app_name="BetterGesture",
            on_show=self.show,
            on_hide=self.hide,
            on_toggle_pause=self._on_tray_toggle_pause,
            on_quit=self._on_tray_quit,
            on_settings=self._show_settings
        )

        # Try to start tray
        if not self.tray.start():
            self.tray = None

    def _setup_service(self):
        """Setup gesture service."""
        self.service = get_service(
            config_manager=self.config_manager,
            on_gesture=self._on_gesture_triggered,
            on_stats=self._on_stats_update,
            on_error=self._on_service_error
        )

        # Setup frame worker
        self.worker_thread = QThread()
        self.frame_worker = FrameWorker(self.service)
        self.frame_worker.moveToThread(self.worker_thread)
        self.frame_worker.frame_ready.connect(self.preview.update_frame)
        self.frame_worker.error_occurred.connect(self._on_frame_error)

        self.worker_thread.started.connect(self.frame_worker.start)
        self.worker_thread.finished.connect(self.frame_worker.stop)

    def _apply_theme(self):
        """Apply dark theme."""
        self._apply_dark_theme()

    def _apply_dark_theme(self):
        """Apply dark theme with high contrast text."""
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(28, 28, 28))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(235, 235, 235))
        palette.setColor(QPalette.ColorRole.Base, QColor(20, 20, 20))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(38, 38, 38))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(28, 28, 28))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor(235, 235, 235))
        palette.setColor(QPalette.ColorRole.Text, QColor(235, 235, 235))
        palette.setColor(QPalette.ColorRole.Button, QColor(42, 42, 42))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(235, 235, 235))
        palette.setColor(QPalette.ColorRole.BrightText, QColor(255, 100, 100))
        palette.setColor(QPalette.ColorRole.Link, QColor(90, 170, 255))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(55, 115, 195))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(130, 130, 130))
        QApplication.instance().setPalette(palette)

        self.setStyleSheet("""
            /* Base text color for all widgets */
            QWidget {
                color: #ebebeb;
            }
            QLabel {
                color: #ebebeb;
            }
            QGroupBox {
                border: 1px solid #555;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: bold;
                color: #ebebeb;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #ebebeb;
            }
            QPushButton {
                background-color: #3a3a3a;
                border: 1px solid #666;
                border-radius: 4px;
                padding: 8px 16px;
                color: #ebebeb;
            }
            QPushButton:hover {
                background-color: #484848;
                border-color: #888;
            }
            QPushButton:pressed {
                background-color: #2e2e2e;
            }
            QPushButton:disabled {
                background-color: #282828;
                color: #777;
                border-color: #444;
            }
            QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
                background-color: #1c1c1c;
                border: 1px solid #555;
                border-radius: 4px;
                padding: 4px;
                color: #ebebeb;
                selection-background-color: #3a70a0;
            }
            QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
                border-color: #3a70a0;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #ebebeb;
                margin-right: 5px;
            }
            QListWidget {
                background-color: #161616;
                border: 1px solid #444;
                border-radius: 4px;
                color: #ebebeb;
            }
            QListWidget::item {
                padding: 4px;
                border-bottom: 1px solid #2a2a2a;
            }
            QListWidget::item:selected {
                background-color: #3a70a0;
                color: white;
            }
            QListWidget::item:hover:!selected {
                background-color: #2a2a2a;
            }
            QTabWidget::pane {
                border: 1px solid #444;
                background-color: #1c1c1c;
            }
            QTabBar::tab {
                background: #282828;
                border: 1px solid #444;
                border-bottom: none;
                padding: 8px 16px;
                margin-right: 2px;
                color: #ebebeb;
            }
            QTabBar::tab:selected {
                background: #1c1c1c;
                border-bottom: 1px solid #1c1c1c;
            }
            QTabBar::tab:hover:!selected {
                background: #333;
            }
            QStatusBar {
                background-color: #1c1c1c;
                color: #bbb;
                border-top: 1px solid #444;
            }
            QMenuBar {
                background-color: #1c1c1c;
                color: #ebebeb;
            }
            QMenuBar::item:selected {
                background-color: #3a70a0;
            }
            QMenu {
                background-color: #1c1c1c;
                border: 1px solid #444;
                color: #ebebeb;
            }
            QMenu::item:selected {
                background-color: #3a70a0;
            }
            QScrollBar:vertical {
                background: #1c1c1c;
                width: 10px;
                border: none;
            }
            QScrollBar::handle:vertical {
                background: #555;
                border-radius: 4px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: #777;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
            QToolTip {
                background-color: #282828;
                color: #ebebeb;
                border: 1px solid #555;
                padding: 4px;
            }
        """)

    def _toggle_service(self):
        """Start or stop the gesture service."""
        if self.service.is_running():
            self._stop_service()
        else:
            self._start_service()

    def _start_service(self):
        """Start the gesture service."""
        # Theme-aware status colors
        RUNNING_COLOR = "#2ecc71"
        STOPPED_COLOR = "#e74c3c"
        PAUSED_COLOR = "#f39c12"

        if self.service.start():
            self.worker_thread.start()
            self.start_btn.setText("Stop Service")
            self.pause_btn.setEnabled(True)
            self.status_label.setText("Status: Running")
            self.status_label.setStyleSheet(f"color: {RUNNING_COLOR}; font-weight: bold; padding: 5px;")
            self.status_bar.showMessage("Service started")
            logger.info("Gesture service started")
        else:
            QMessageBox.critical(self, "Error", "Failed to start gesture service")
            self.status_bar.showMessage("Failed to start service")

    def _stop_service(self):
        """Stop the gesture service."""
        if self.service and self.service.is_running():
            self.frame_worker.stop()
            self.service.stop()
            # Worker thread will be stopped by service.stop() via _cleanup
            if self.worker_thread and self.worker_thread.isRunning():
                self.worker_thread.quit()
                self.worker_thread.wait(2000)

        self.start_btn.setText("Start Service")
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause")
        self.status_label.setText("Status: Stopped")
        self.status_label.setStyleSheet(f"color: {STOPPED_COLOR}; font-weight: bold; padding: 5px;")
        self.status_bar.showMessage("Service stopped")
        logger.info("Gesture service stopped")

    def _toggle_pause(self):
        """Pause or resume the service."""
        if self.service.is_paused():
            self.service.resume()
            self.pause_btn.setText("Pause")
            self.status_label.setText("Status: Running")
            self.status_label.setStyleSheet(f"color: {RUNNING_COLOR}; font-weight: bold; padding: 5px;")
            if self.tray:
                self.tray.set_paused(False)
        else:
            self.service.pause()
            self.pause_btn.setText("Resume")
            self.status_label.setText("Status: Paused")
            self.status_label.setStyleSheet(f"color: {PAUSED_COLOR}; font-weight: bold; padding: 5px;")
            if self.tray:
                self.tray.set_paused(True)

    def _on_tray_toggle_pause(self, paused: bool):
        """Handle pause toggle from tray."""
        if paused:
            self.service.pause()
            self.pause_btn.setText("Resume")
            self.status_label.setText("Status: Paused")
            self.status_label.setStyleSheet(f"color: {PAUSED_COLOR}; font-weight: bold; padding: 5px;")
        else:
            self.service.resume()
            self.pause_btn.setText("Pause")
            self.status_label.setText("Status: Running")
            self.status_label.setStyleSheet(f"color: {RUNNING_COLOR}; font-weight: bold; padding: 5px;")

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
        self.status_bar.showMessage(f"Error: {error}", 5000)

    def _on_frame_error(self, error: str):
        """Handle frame processing error."""
        logger.error(f"Frame error: {error}")

    def _edit_gesture(self, name: str):
        """Open gesture editor dialog."""
        gesture = self.config_manager.get_gesture(name)
        if gesture:
            dialog = GestureEditorDialog(name, gesture, self.config_manager, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.gesture_list.refresh()
                # Update service recognizer sensitivity
                if self.service:
                    self.service.engine.recognizer.set_sensitivity(gesture.sensitivity)

    def _edit_selected_gesture(self):
        """Edit currently selected gesture."""
        item = self.gesture_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            self._edit_gesture(name)

    def _toggle_selected_gesture(self):
        """Toggle enabled state of selected gesture."""
        item = self.gesture_list.currentItem()
        if item:
            name = item.data(Qt.ItemDataRole.UserRole)
            gesture = self.config_manager.get_gesture(name)
            if gesture:
                gesture.enabled = not gesture.enabled
                self.config_manager.update_gesture(name, gesture)
                self.gesture_list.refresh()

    def _toggle_gesture(self, name: str, enabled: bool):
        """Toggle gesture from list."""
        gesture = self.config_manager.get_gesture(name)
        if gesture:
            gesture.enabled = enabled
            self.config_manager.update_gesture(name, gesture)
            self.gesture_list.refresh()

    def _reset_all_gestures(self):
        """Reset all gestures to defaults."""
        reply = QMessageBox.question(
            self, "Reset All Gestures",
            "Reset all 10 gestures to their default key mappings and settings?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.config_manager.reset_all_gestures()
            self.gesture_list.refresh()
            self.status_bar.showMessage("All gestures reset to defaults", 3000)

    def _show_settings(self):
        """Show advanced settings dialog."""
        dialog = SettingsDialog(self.config_manager, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            # Restart service if running to apply camera/tracking changes
            was_running = self.service.is_running()
            if was_running:
                self._stop_service()
                time.sleep(0.5)
                self._start_service()
            self._apply_theme()
            self.status_bar.showMessage("Settings saved", 2000)

    def _minimize_to_tray(self):
        """Minimize window to system tray."""
        self.hide()
        if self.tray:
            self.tray.notify("BetterGesture", "Running in background. Click tray icon to restore.")

    def _show_docs(self):
        """Show documentation."""
        QMessageBox.information(
            self, "Documentation",
            "BetterGesture - Hand Gesture Control\n\n"
            "Predefined Gestures:\n"
            "1. Play/Pause (Open Palm) → Space\n"
            "2. Alt+Tab (Index Only) → Alt+Tab\n"
            "3. Volume Up (Thumb Up) → Volume Up\n"
            "4. Volume Down (Thumb Down) → Volume Down\n"
            "5. Mute (Fist) → Volume Mute\n"
            "6. Next Track (Peace Sign) → Next Track\n"
            "7. Previous Track (3 Fingers) → Prev Track\n"
            "8. Screenshot (Pinch 3) → Win+Shift+S\n"
            "9. Mouse Mode Toggle (Call Sign) → Toggle\n"
            "10. Scroll Mode (Pinch Hold) → Scroll\n\n"
            "Edit gestures by double-clicking in the list.\n"
            "Use 'Capture Keys' to easily set key combinations.\n\n"
            "GitHub: https://github.com/yourusername/BetterGesture"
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
        elif self.config_manager.config.run_in_background and not self.service.is_running():
            QTimer.singleShot(500, self._start_service)

    def _save_state(self):
        """Save window geometry and state."""
        settings = QSettings("BetterGesture", "BetterGesture")
        settings.setValue("geometry", self.saveGeometry())

    def closeEvent(self, event: QCloseEvent):
        """Handle window close."""
        if self.config_manager.config.minimize_to_tray and not self._closing:
            # Minimize to tray instead of closing
            event.ignore()
            self._minimize_to_tray()
        else:
            # Actually closing - always stop service and clean up
            self._closing = True
            self._save_state()
            
            # Stop gesture service if running
            if self.service and self.service.is_running():
                self._stop_service()
            
            # Ensure worker thread is stopped
            if self.worker_thread and self.worker_thread.isRunning():
                self.worker_thread.quit()
                if not self.worker_thread.wait(2000):
                    logger.warning("Worker thread did not stop gracefully, terminating")
                    self.worker_thread.terminate()
                    self.worker_thread.wait(1000)
            
            # Stop system tray and wait for its thread
            if self.tray:
                self.tray.stop()
                # The tray runs in a daemon thread, but give it a moment to clean up
                if self.tray._thread and self.tray._thread.is_alive():
                    self.tray._thread.join(timeout=1.0)
            
            event.accept()


def main():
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
    app.setQuitOnLastWindowClosed(False)  # Keep running in tray

    # Set application icon
    icon_path = Path(__file__).parent / "icon.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    else:
        app.setWindowIcon(QIcon.fromTheme("input-gaming"))

    # Create and show main window
    window = MainWindow()
    window.show()

    # Run application
    sys.exit(app.exec())


if __name__ == "__main__":
    main()