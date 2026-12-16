#!/usr/bin/env python3
"""
BetterGesture - Advanced Hand Gesture Control for Windows

Main entry point. Supports both GUI and headless/background modes.
"""
import sys
import os
import argparse
import logging
import threading
from pathlib import Path

# Add current directory to path
sys.path.insert(0, str(Path(__file__).parent))

from config import get_config, ConfigManager
from gesture_service import GestureService, get_service, stop_service
from system_tray import SystemTray


def setup_logging(level: str = "INFO", log_file: str = None):
    """Configure logging."""
    handlers = [logging.StreamHandler(sys.stdout)]

    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding='utf-8'))

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=handlers
    )


def run_headless(config_manager: ConfigManager, args):
    """Run in headless/background mode without GUI."""
    logger = logging.getLogger(__name__)

    # Setup service
    service = get_service(config_manager=config_manager)
    shutdown_event = threading.Event()

    # Setup system tray
    tray = SystemTray(
        app_name="BetterGesture",
        on_show=lambda: None,  # No GUI to show
        on_hide=lambda: None,
        on_toggle_pause=lambda paused: service.pause() if paused else service.resume(),
        on_quit=lambda: (service.stop(), tray.stop(), shutdown_event.set()),
        on_settings=lambda: None
    )

    tray.start()

    # Start service
    if not service.start():
        logger.error("Failed to start gesture service")
        tray.stop()
        return 1

    logger.info("BetterGesture running in background mode")
    logger.info("Press Ctrl+C to stop")

    try:
        # Keep running - wait for shutdown signal
        while not shutdown_event.is_set():
            shutdown_event.wait(timeout=1.0)
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    finally:
        # Clean shutdown
        service.stop()
        tray.stop()
        # Give threads time to finish
        import time
        time.sleep(0.5)

    return 0


def run_gui(config_manager: ConfigManager, args):
    """Run with GUI."""
    import os
    # Set DPI awareness for Windows
    if os.name == 'nt':
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
        except Exception:
            pass
    
    from gui import main as gui_main
    return gui_main()


def list_gestures(config_manager: ConfigManager):
    """List all configured gestures."""
    print("\nConfigured Gestures:")
    print("-" * 80)
    for name, gesture in config_manager.config.gestures.items():
        status = "ENABLED" if gesture.enabled else "DISABLED"
        keys = KeyMapper.get_key_display_name(gesture.key_mapping) if gesture.key_mapping else "None"
        print(f"  {name}:")
        print(f"    Name: {gesture.name}")
        print(f"    Description: {gesture.description}")
        print(f"    Status: {status}")
        print(f"    Keys: {keys}")
        print(f"    Type: {gesture.gesture_type}")
        print(f"    Cooldown: {gesture.cooldown}s")
        print(f"    Sensitivity: {gesture.sensitivity}")
        print()


# Need to import KeyMapper here for list_gestures
from keymap import KeyMapper


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="BetterGesture - Hand Gesture Control",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    # Run with GUI
  python main.py --headless         # Run in background (no GUI)
  python main.py --list-gestures    # List all configured gestures
  python main.py --reset-config     # Reset configuration to defaults
        """
    )

    parser.add_argument(
        '--headless', '-H',
        action='store_true',
        help='Run in headless/background mode without GUI'
    )

    parser.add_argument(
        '--list-gestures',
        action='store_true',
        help='List all configured gestures and exit'
    )

    parser.add_argument(
        '--reset-config',
        action='store_true',
        help='Reset configuration to defaults'
    )

    parser.add_argument(
        '--config',
        type=str,
        help='Path to custom config file'
    )

    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Set logging level'
    )

    parser.add_argument(
        '--log-file',
        type=str,
        help='Log to file'
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(args.log_level, args.log_file)

    # Load config
    config_manager = ConfigManager(args.config) if args.config else get_config()

    # Handle special commands
    if args.reset_config:
        config_manager.config = config_manager._create_default()
        config_manager.save()
        print("Configuration reset to defaults")
        return 0

    if args.list_gestures:
        list_gestures(config_manager)
        return 0

    # Run application
    if args.headless:
        return run_headless(config_manager, args)
    else:
        return run_gui(config_manager, args)


if __name__ == "__main__":
    sys.exit(main())