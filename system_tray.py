"""
System tray integration for BetterGesture.
Allows running in background with tray icon and menu.
"""
import sys
import os
import threading
from typing import Optional, Callable, List
from pathlib import Path

try:
    import pystray
    from PIL import Image, ImageDraw
    PYSTRAY_AVAILABLE = True
except ImportError:
    PYSTRAY_AVAILABLE = False
    pystray = None
    Image = None
    ImageDraw = None


class SystemTray:
    """
    System tray icon and menu for background operation.
    """

    def __init__(self, app_name: str = "BetterGesture",
                 on_show: Callable = None,
                 on_hide: Callable = None,
                 on_toggle_pause: Callable = None,
                 on_quit: Callable = None,
                 on_settings: Callable = None):
        self.app_name = app_name
        self.on_show = on_show
        self.on_hide = on_hide
        self.on_toggle_pause = on_toggle_pause
        self.on_quit = on_quit
        self.on_settings = on_settings

        self.icon: Optional[pystray.Icon] = None
        self._running = False
        self._paused = False
        self._thread: Optional[threading.Thread] = None

        # Create default icon
        self._icon_image = self._create_default_icon()

    def _create_default_icon(self) -> "Image.Image":
        """Create a default icon programmatically."""
        if not PYSTRAY_AVAILABLE:
            return None

        # Create a 64x64 image with a hand gesture symbol
        img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Draw a simple hand/fist icon
        # Background circle
        draw.ellipse([4, 4, 60, 60], fill=(40, 40, 40, 255), outline=(100, 100, 100, 255), width=2)

        # Draw fingers (simplified)
        # Palm
        draw.rectangle([20, 30, 44, 55], fill=(200, 180, 160, 255))
        # Thumb
        draw.ellipse([16, 35, 28, 48], fill=(200, 180, 160, 255))
        # Fingers
        for i in range(4):
            x = 22 + i * 5
            draw.rectangle([x, 18, x + 4, 30], fill=(200, 180, 160, 255))

        return img

    def _create_paused_icon(self) -> "Image.Image":
        """Create paused state icon (with pause overlay)."""
        if not PYSTRAY_AVAILABLE:
            return None

        img = self._icon_image.copy()
        draw = ImageDraw.Draw(img)

        # Draw pause symbol (two vertical bars)
        draw.rectangle([26, 22, 30, 42], fill=(255, 100, 100, 255))
        draw.rectangle([34, 22, 38, 42], fill=(255, 100, 100, 255))

        return img

    def _create_active_icon(self) -> "Image.Image":
        """Create active state icon (with green indicator)."""
        if not PYSTRAY_AVAILABLE:
            return None

        img = self._icon_image.copy()
        draw = ImageDraw.Draw(img)

        # Draw green dot indicator
        draw.ellipse([50, 50, 60, 60], fill=(0, 255, 0, 255), outline=(0, 200, 0, 255), width=1)

        return img

    def start(self):
        """Start the system tray icon."""
        if not PYSTRAY_AVAILABLE:
            print("pystray not available, system tray disabled")
            return False

        if self._running:
            return True

        try:
            # Create menu
            menu = self._create_menu()

            # Create icon
            self.icon = pystray.Icon(
                name=self.app_name,
                icon=self._icon_image,
                title=f"{self.app_name} - Running",
                menu=menu
            )

            # Run in background thread
            self._thread = threading.Thread(target=self._run_icon, daemon=True)
            self._thread.start()

            self._running = True
            return True

        except Exception as e:
            print(f"Failed to start system tray: {e}")
            return False

    def _run_icon(self):
        """Run the icon event loop."""
        if self.icon:
            self.icon.run()

    def stop(self):
        """Stop the system tray icon."""
        if self.icon:
            self.icon.stop()
            self.icon = None
        self._running = False
        # Wait for the tray thread to finish
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _create_menu(self) -> "pystray.Menu":
        """Create the tray menu."""
        return pystray.Menu(
            pystray.MenuItem(
                "Show Window",
                self._on_show_click,
                default=True,
                visible=True
            ),
            pystray.MenuItem(
                "Pause/Resume",
                self._on_toggle_pause_click,
                checked=lambda item: self._paused
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Settings",
                self._on_settings_click
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Quit",
                self._on_quit_click
            )
        )

    def _on_show_click(self, icon=None, item=None):
        """Handle show window click."""
        if self.on_show:
            self.on_show()

    def _on_toggle_pause_click(self, icon=None, item=None):
        """Handle pause/resume click."""
        self._paused = not self._paused
        self.update_icon()
        if self.on_toggle_pause:
            self.on_toggle_pause(self._paused)

    def _on_settings_click(self, icon=None, item=None):
        """Handle settings click."""
        if self.on_settings:
            self.on_settings()

    def _on_quit_click(self, icon=None, item=None):
        """Handle quit click."""
        if self.on_quit:
            self.on_quit()

    def update_icon(self):
        """Update tray icon based on state."""
        if not self.icon or not PYSTRAY_AVAILABLE:
            return

        if self._paused:
            self.icon.icon = self._create_paused_icon()
            self.icon.title = f"{self.app_name} - Paused"
        else:
            self.icon.icon = self._create_active_icon()
            self.icon.title = f"{self.app_name} - Running"

    def set_paused(self, paused: bool):
        """Set paused state."""
        self._paused = paused
        self.update_icon()

    def notify(self, title: str, message: str, timeout: int = 5):
        """Show a notification (if supported)."""
        if self.icon and hasattr(self.icon, 'notify'):
            try:
                self.icon.notify(message, title)
            except:
                pass