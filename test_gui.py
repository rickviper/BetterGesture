"""Native Qt integration tests, isolated from camera, tray, and saved settings."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QThreadPool
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from config import ConfigManager
from gui import GestureEditorDialog, MainWindow, SettingsDialog


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.manager = ConfigManager(str(Path(folder.name) / "test.yaml"))
        self.manager.config.run_in_background = False
        with patch("gui.SystemTray.start", return_value=False), patch.object(MainWindow, "_restore_state"):
            self.window = MainWindow(self.manager)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        with patch.object(MainWindow, "_save_state"):
            self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_capture_cancel_and_swap(self):
        manager = self.manager
        editor = GestureEditorDialog("play_pause", manager.get_gesture("play_pause"), manager, self.window)
        editor.show()
        editor.capture_btn.click()
        QTest.keyClick(editor.key_edit, Qt.Key.Key_Escape)
        self.assertEqual(editor.key_edit.text(), "space")
        editor.capture_btn.click()
        QTest.keyClick(editor.key_edit, Qt.Key.Key_F23, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(editor.key_edit.text(), "ctrl+f23")
        editor.pose_combo.setCurrentIndex(editor.pose_combo.findData("peace"))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            editor._on_accept()
        saved = ConfigManager(str(manager.config_path))
        self.assertEqual(saved.get_gesture("play_pause").pose, "peace")
        self.assertEqual(saved.get_gesture("next_track").pose, "open_palm")
        self.assertEqual(saved.get_gesture("play_pause").key_mapping, "ctrl+f23")

    def test_settings_cancel_and_apply(self):
        dialog = SettingsDialog(self.manager, self.window)
        self.assertTrue(dialog.minimize_tray.isChecked())
        dialog.camera_index.setValue(3)
        dialog._on_apply()
        dialog.camera_index.setValue(4)
        dialog.reject()
        self.assertEqual(self.manager.config.camera.device_index, 3)
        self.assertFalse(self.manager.config.run_in_background)

    def test_start_pause_resume_stop(self):
        window = self.window
        service = window.service

        def start():
            service.running = True
            return True

        def stop():
            service.running = False

        with patch.object(service, "start", start), patch.object(service, "stop", stop):
            window.start_btn.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(3000))
            self.app.processEvents()
            self.assertTrue(window.pause_btn.isEnabled())
            window.pause_btn.click()
            self.assertTrue(service.is_paused())
            window.pause_btn.click()
            self.assertFalse(service.is_paused())
            window.start_btn.click()
            self.assertTrue(QThreadPool.globalInstance().waitForDone(3000))
            self.app.processEvents()
            self.assertEqual(window.status_label.text(), "OFFLINE")
            self.assertFalse(window.pause_btn.isEnabled())
