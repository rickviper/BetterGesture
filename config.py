"""
Configuration management for BetterGesture.
Handles loading, saving, and validating user settings.
"""
import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict, field


@dataclass
class GestureConfig:
    """Configuration for a single gesture mapping."""
    name: str
    description: str
    enabled: bool = True
    key_mapping: str = ""  # e.g., "ctrl+shift+t", "space", "alt+tab"
    gesture_type: str = "static"  # "static", "dynamic", "hold"
    cooldown: float = 1.0
    sensitivity: float = 0.5


@dataclass
class CameraConfig:
    """Camera configuration."""
    device_index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30
    backend: str = "CAP_DSHOW"  # CAP_DSHOW, CAP_MSMF, CAP_V4L2


@dataclass
class TrackingConfig:
    """Hand tracking configuration."""
    max_hands: int = 1
    min_detection_confidence: float = 0.7
    min_tracking_confidence: float = 0.5
    model_complexity: int = 1


@dataclass
class MouseConfig:
    """Mouse control configuration."""
    enabled: bool = True
    smoothing_factor: float = 0.25
    click_threshold: float = 0.045
    click_frames_required: int = 2
    scroll_sensitivity: float = 1.0
    dead_zone: float = 0.02


@dataclass
class UISettings:
    """UI display settings."""
    show_preview: bool = True
    show_landmarks: bool = True
    show_gesture_name: bool = True
    show_fps: bool = True
    preview_scale: float = 0.8
    theme: str = "dark"  # Fixed to dark theme


@dataclass
class AppConfig:
    """Main application configuration."""
    # Core settings
    run_in_background: bool = True
    minimize_to_tray: bool = True
    start_minimized: bool = False

    # Camera & Tracking
    camera: CameraConfig = field(default_factory=CameraConfig)
    tracking: TrackingConfig = field(default_factory=TrackingConfig)
    mouse: MouseConfig = field(default_factory=MouseConfig)

    # UI
    ui: UISettings = field(default_factory=UISettings)

    # Gestures (populated with defaults)
    gestures: Dict[str, GestureConfig] = field(default_factory=dict)

    # Advanced
    log_level: str = "INFO"
    log_file: str = "bettergesture.log"
    performance_mode: bool = False


class ConfigManager:
    """Manages application configuration with persistence."""

    DEFAULT_GESTURES = {
        "play_pause": GestureConfig(
            name="Play/Pause",
            description="Open palm (all fingers extended) - Toggle media playback",
            key_mapping="space",
            gesture_type="static",
            cooldown=1.0,
            sensitivity=0.7
        ),
        "alt_tab": GestureConfig(
            name="Alt+Tab",
            description="Index finger only - Switch between windows",
            key_mapping="alt+tab",
            gesture_type="hold",
            cooldown=0.5,
            sensitivity=0.8
        ),
        "volume_up": GestureConfig(
            name="Volume Up",
            description="Thumb and index up (thumbs up) - Increase volume",
            key_mapping="volumeup",
            gesture_type="static",
            cooldown=0.5,
            sensitivity=0.7
        ),
        "volume_down": GestureConfig(
            name="Volume Down",
            description="Thumb down, index up - Decrease volume",
            key_mapping="volumedown",
            gesture_type="static",
            cooldown=0.5,
            sensitivity=0.7
        ),
        "mute": GestureConfig(
            name="Mute/Unmute",
            description="Fist (all fingers closed) - Toggle mute",
            key_mapping="volumemute",
            gesture_type="static",
            cooldown=1.0,
            sensitivity=0.8
        ),
        "next_track": GestureConfig(
            name="Next Track",
            description="Index and middle extended (peace sign) - Next media track",
            key_mapping="nexttrack",
            gesture_type="static",
            cooldown=1.0,
            sensitivity=0.7
        ),
        "prev_track": GestureConfig(
            name="Previous Track",
            description="Index, middle, ring extended - Previous media track",
            key_mapping="prevtrack",
            gesture_type="static",
            cooldown=1.0,
            sensitivity=0.7
        ),
        "screenshot": GestureConfig(
            name="Screenshot",
            description="Thumb, index, middle tips touching - Take screenshot",
            key_mapping="win+shift+s",
            gesture_type="static",
            cooldown=2.0,
            sensitivity=0.6
        ),
        "mouse_mode": GestureConfig(
            name="Mouse Mode Toggle",
            description="Call sign (thumb + pinky) - Toggle mouse control",
            key_mapping="",
            gesture_type="toggle",
            cooldown=1.5,
            sensitivity=0.8
        ),
        "scroll_mode": GestureConfig(
            name="Scroll Mode",
            description="Pinch (thumb + index) hold - Scroll with hand movement",
            key_mapping="",
            gesture_type="hold",
            cooldown=0.3,
            sensitivity=0.6
        ),
    }

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            # Use AppData folder for persistence
            appdata = os.environ.get('APPDATA', os.path.expanduser('~'))
            config_dir = Path(appdata) / 'BetterGesture'
            config_dir.mkdir(parents=True, exist_ok=True)
            config_path = config_dir / 'config.yaml'

        self.config_path = Path(config_path)
        self.config = self._load_or_create()

    def _load_or_create(self) -> AppConfig:
        """Load config from file or create default."""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    data = yaml.safe_load(f)
                return self._deserialize(data)
            except Exception as e:
                print(f"Error loading config: {e}. Creating default.")
                return self._create_default()
        return self._create_default()

    def _create_default(self) -> AppConfig:
        """Create default configuration with all gestures."""
        config = AppConfig()
        # Deep copy: recreate each GestureConfig to avoid shared mutable state
        config.gestures = {name: GestureConfig(**g.__dict__) for name, g in self.DEFAULT_GESTURES.items()}
        return config

    def _deserialize(self, data: Dict[str, Any]) -> AppConfig:
        """Deserialize YAML data to AppConfig."""
        config = AppConfig()

        # Simple fields
        for field_name in ['run_in_background', 'minimize_to_tray', 'start_minimized',
                           'log_level', 'log_file', 'performance_mode']:
            if field_name in data:
                setattr(config, field_name, data[field_name])

        # Nested configs
        if 'camera' in data:
            config.camera = CameraConfig(**data['camera'])
        if 'tracking' in data:
            config.tracking = TrackingConfig(**data['tracking'])
        if 'mouse' in data:
            config.mouse = MouseConfig(**data['mouse'])
        if 'ui' in data:
            config.ui = UISettings(**data['ui'])

        # Gestures
        if 'gestures' in data:
            for name, g_data in data['gestures'].items():
                config.gestures[name] = GestureConfig(**g_data)
        else:
            config.gestures = self.DEFAULT_GESTURES.copy()

        return config

    def save(self) -> bool:
        """Save configuration to file."""
        try:
            data = self._serialize(self.config)
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(data, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
            return True
        except Exception as e:
            print(f"Error saving config: {e}")
            return False

    def _serialize(self, config: AppConfig) -> Dict[str, Any]:
        """Serialize AppConfig to dictionary for YAML."""
        return {
            'run_in_background': config.run_in_background,
            'minimize_to_tray': config.minimize_to_tray,
            'start_minimized': config.start_minimized,
            'camera': asdict(config.camera),
            'tracking': asdict(config.tracking),
            'mouse': asdict(config.mouse),
            'ui': asdict(config.ui),
            'gestures': {name: asdict(g) for name, g in config.gestures.items()},
            'log_level': config.log_level,
            'log_file': config.log_file,
            'performance_mode': config.performance_mode,
        }

    def get_gesture(self, name: str) -> Optional[GestureConfig]:
        """Get a gesture configuration by name."""
        return self.config.gestures.get(name)

    def update_gesture(self, name: str, gesture: GestureConfig) -> bool:
        """Update a gesture configuration."""
        if name in self.config.gestures:
            self.config.gestures[name] = gesture
            return self.save()
        return False

    def reset_gesture(self, name: str) -> bool:
        """Reset a gesture to its default configuration."""
        if name in self.DEFAULT_GESTURES:
            default = self.DEFAULT_GESTURES[name]
            self.config.gestures[name] = GestureConfig(**default.__dict__)
            return self.save()
        return False

    def reset_all_gestures(self) -> bool:
        """Reset all gestures to defaults."""
        self.config.gestures = {name: GestureConfig(**g.__dict__) for name, g in self.DEFAULT_GESTURES.items()}
        return self.save()


# Global config instance
_config_manager: Optional[ConfigManager] = None


def get_config() -> ConfigManager:
    """Get the global config manager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def reload_config() -> ConfigManager:
    """Reload configuration from disk."""
    global _config_manager
    _config_manager = ConfigManager()
    return _config_manager