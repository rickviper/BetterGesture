"""
Key mapping and input execution module for BetterGesture.
Handles parsing key combinations and executing them via pyautogui/pynput.
"""
import pyautogui
from pynput import keyboard
from typing import Iterable, List, Tuple, Optional
import time


class KeyMapper:
    """
    Handles parsing and execution of key mappings.
    Supports single keys, combinations, and special keys.
    """

    # Special key mappings
    SPECIAL_KEYS = {
        # Modifiers
        'ctrl': 'ctrl',
        'control': 'ctrl',
        'alt': 'alt',
        'shift': 'shift',
        'win': 'win',
        'windows': 'win',
        'cmd': 'win',
        'command': 'win',
        'meta': 'win',

        # Navigation
        'tab': 'tab',
        'enter': 'enter',
        'return': 'enter',
        'space': 'space',
        'esc': 'escape',
        'escape': 'escape',
        'backspace': 'backspace',
        'delete': 'delete',
        'del': 'delete',
        'home': 'home',
        'end': 'end',
        'pageup': 'pageup',
        'pagedown': 'pagedown',
        'pgup': 'pageup',
        'pgdn': 'pagedown',
        'up': 'up',
        'down': 'down',
        'left': 'left',
        'right': 'right',

        # Function keys
        'f1': 'f1', 'f2': 'f2', 'f3': 'f3', 'f4': 'f4',
        'f5': 'f5', 'f6': 'f6', 'f7': 'f7', 'f8': 'f8',
        'f9': 'f9', 'f10': 'f10', 'f11': 'f11', 'f12': 'f12',

        # Media keys
        'volumeup': 'volumeup',
        'volumedown': 'volumedown',
        'volumemute': 'volumemute',
        'playpause': 'playpause',
        'nexttrack': 'nexttrack',
        'prevtrack': 'prevtrack',
        'stop': 'stop',

        # Other
        'printscreen': 'printscreen',
        'prtsc': 'printscreen',
        'insert': 'insert',
        'ins': 'insert',
        'scrolllock': 'scrolllock',
        'pause': 'pause',
        'break': 'pause',
        'capslock': 'capslock',
        'numlock': 'numlock',
    }

    def __init__(self):
        self.controller = keyboard.Controller()
        self._pressed_keys: List[str] = []

    def parse_key_mapping(self, mapping: str) -> List[str]:
        """
        Parse a key mapping string into a list of normalized key names.
        Examples:
            "ctrl+shift+t" -> ["ctrl", "shift", "t"]
            "space" -> ["space"]
            "alt+tab" -> ["alt", "tab"]
            "win+shift+s" -> ["win", "shift", "s"]
        """
        if not mapping or not self.validate_mapping(mapping)[0]:
            return []
        keys = [part.strip().lower() for part in mapping.split("+")]
        return [self.SPECIAL_KEYS.get(key, key) for key in keys]

    def execute_key_mapping(self, mapping: str) -> bool:
        """Tap keys, releasing temporary modifiers even on a failed press."""
        keys = self.parse_key_mapping(mapping)
        if not keys:
            return False

        modifiers = [key for key in keys if key in ("ctrl", "alt", "shift", "win")]
        held = self._pressed_keys.copy()
        if not self._set_pressed(held + modifiers):
            return False
        try:
            for key in keys:
                if key not in modifiers:
                    pyautogui.press(key, _pause=False)
        except Exception as error:
            print(f"Error executing key mapping '{mapping}': {error}")
            return False
        finally:
            released = self._set_pressed(held)
        return released

    def _set_pressed(self, desired: List[str]) -> bool:
        """Release in reverse order and preserve modifiers shared between actions."""
        success = True
        for key in reversed(self._pressed_keys.copy()):
            if key not in desired:
                try:
                    pyautogui.keyUp(key, _pause=False)
                    self._pressed_keys.remove(key)
                except Exception as error:
                    print(f"Error releasing '{key}': {error}")
                    success = False

        previous = self._pressed_keys.copy()
        try:
            for key in desired:
                if key not in self._pressed_keys:
                    pyautogui.keyDown(key, _pause=False)
                    self._pressed_keys.append(key)
        except Exception as error:
            print(f"Error holding keys: {error}")
            self._set_pressed(previous)
            return False
        return success

    def sync_held_mappings(self, mappings: Iterable[str]) -> bool:
        return self._set_pressed([key for mapping in mappings
                                  for key in self.parse_key_mapping(mapping)])

    def hold_key_mapping(self, mapping: str, hold: bool = True) -> bool:
        keys = self.parse_key_mapping(mapping)
        if not keys:
            return False
        if hold:
            return self._set_pressed(self._pressed_keys + keys)
        return self._set_pressed([key for key in self._pressed_keys if key not in keys])

    def release_all(self):
        """Release all currently held keys."""
        self._set_pressed([])

    def type_text(self, text: str, interval: float = 0.01):
        """Type a string of text."""
        pyautogui.write(text, interval=interval)

    @staticmethod
    def get_key_display_name(mapping: str) -> str:
        """Get a human-readable display name for a key mapping."""
        if not mapping:
            return "None"

        keys = mapping.lower().strip().split('+')
        display_parts = []

        for part in keys:
            part = part.strip()
            # Capitalize special keys nicely
            if part in ('ctrl', 'control'):
                display_parts.append('Ctrl')
            elif part in ('alt',):
                display_parts.append('Alt')
            elif part in ('shift',):
                display_parts.append('Shift')
            elif part in ('win', 'windows', 'cmd', 'command', 'meta'):
                display_parts.append('Win')
            elif part in ('space',):
                display_parts.append('Space')
            elif part in ('enter', 'return'):
                display_parts.append('Enter')
            elif part in ('tab',):
                display_parts.append('Tab')
            elif part in ('escape', 'esc'):
                display_parts.append('Esc')
            elif part.startswith('f') and part[1:].isdigit():
                display_parts.append(part.upper())
            elif part in ('volumeup', 'volumedown', 'volumemute', 'playpause', 'nexttrack', 'prevtrack'):
                display_parts.append(part.replace('volume', 'Volume ').replace('playpause', 'Play/Pause').replace('nexttrack', 'Next Track').replace('prevtrack', 'Prev Track'))
            else:
                display_parts.append(part.capitalize())

        return ' + '.join(display_parts)

    @staticmethod
    def validate_mapping(mapping: str) -> Tuple[bool, str]:
        """
        Validate a key mapping string.
        Returns (is_valid, error_message).
        """
        if not mapping or not mapping.strip():
            return True, ""  # Empty is valid (no action)

        keys = mapping.lower().strip().split('+')

        for key in keys:
            key = key.strip()
            if not key:
                return False, "Empty key in combination"

            # Check if it's a known special key
            if key in KeyMapper.SPECIAL_KEYS:
                continue

            # Check if it's a single alphanumeric character
            if len(key) == 1 and key.isascii() and key.isalnum():
                continue

            # Check if it's a function key
            if key in {f'f{num}' for num in range(1, 25)}:
                continue

            return False, f"Unknown key: '{key}'"

        return True, ""


class MouseController:
    """Advanced mouse control with smoothing and gestures."""

    def __init__(self, config):
        self.config = config
        self.screen_width, self.screen_height = pyautogui.size()
        self.smooth_x, self.smooth_y = pyautogui.position()
        self.last_click_time = 0
        self.click_cooldown = 0.3
        self.scroll_accumulator = 0.0
        self.last_hand_y = None

    def update_screen_size(self):
        """Update screen dimensions (e.g., after resolution change)."""
        self.screen_width, self.screen_height = pyautogui.size()

    def move_to(self, norm_x: float, norm_y: float, smoothing: float = None) -> Tuple[int, int]:
        """
        Move mouse to normalized coordinates (0-1).
        Returns actual screen coordinates.
        """
        if smoothing is None:
            smoothing = self.config.mouse.smoothing_factor

        # Clamp to 0-1 with dead zone
        dead_zone = self.config.mouse.dead_zone
        norm_x = max(dead_zone, min(1 - dead_zone, norm_x))
        norm_y = max(dead_zone, min(1 - dead_zone, norm_y))

        # Map to screen coordinates
        target_x = norm_x * self.screen_width
        target_y = norm_y * self.screen_height

        # Apply smoothing
        self.smooth_x = self.smooth_x * (1 - smoothing) + target_x * smoothing
        self.smooth_y = self.smooth_y * (1 - smoothing) + target_y * smoothing

        # Move mouse
        pyautogui.moveTo(int(self.smooth_x), int(self.smooth_y), _pause=False)

        return (int(self.smooth_x), int(self.smooth_y))

    def click(self, button: str = 'left') -> bool:
        """Perform a click with cooldown."""
        now = time.time()
        if now - self.last_click_time < self.click_cooldown:
            return False

        try:
            pyautogui.click(button=button, _pause=False)
            self.last_click_time = now
            return True
        except Exception as e:
            print(f"Click error: {e}")
            return False

    def scroll(self, dy: float):
        """Scroll vertically."""
        try:
            # Accumulate small scrolls for smoother feel
            self.scroll_accumulator += dy
            scroll_amount = int(self.scroll_accumulator * self.config.mouse.scroll_sensitivity)

            if scroll_amount != 0:
                pyautogui.scroll(scroll_amount, _pause=False)
                self.scroll_accumulator -= scroll_amount / self.config.mouse.scroll_sensitivity
        except Exception as e:
            print(f"Scroll error: {e}")

    def drag_start(self, button: str = 'left'):
        """Start dragging."""
        pyautogui.mouseDown(button=button)

    def drag_end(self, button: str = 'left'):
        """End dragging."""
        pyautogui.mouseUp(button=button)

    def get_position(self) -> Tuple[int, int]:
        """Get current mouse position."""
        return pyautogui.position()


# Global instances
_key_mapper: Optional[KeyMapper] = None
_mouse_controller: Optional[MouseController] = None


def get_key_mapper() -> KeyMapper:
    global _key_mapper
    if _key_mapper is None:
        _key_mapper = KeyMapper()
    return _key_mapper


def get_mouse_controller(config) -> MouseController:
    global _mouse_controller
    if _mouse_controller is None:
        _mouse_controller = MouseController(config)
    return _mouse_controller