#!/usr/bin/env python3
"""
Test script to verify BetterGesture installation.
"""
import sys
import importlib


def check_imports():
    """Test all required imports."""
    modules = [
        ('cv2', 'opencv-contrib-python'),
        ('mediapipe', 'mediapipe'),
        ('pyautogui', 'pyautogui'),
        ('numpy', 'numpy'),
        ('pynput', 'pynput'),
        ('yaml', 'pyyaml'),
        ('PIL', 'pillow'),
        ('psutil', 'psutil'),
        ('PyQt6', 'PyQt6'),
        ('pystray', 'pystray'),
    ]

    print("Testing imports...")
    failed = []

    for module, package in modules:
        try:
            importlib.import_module(module)
            print(f"  [OK] {module} ({package})")
        except ImportError as e:
            print(f"  [FAIL] {module} ({package}) - {e}")
            failed.append(package)

    return failed


def check_config():
    """Test configuration system."""
    print("\nTesting configuration...")
    try:
        from config import get_config
        config = get_config()
        print("  [OK] Config loaded")
        print(f"  [OK] Gestures: {len(config.config.gestures)}")
        for name, g in config.config.gestures.items():
            print(f"    - {name}: {g.name} -> {g.key_mapping}")
        return True
    except Exception as e:
        print(f"  [FAIL] Config error: {e}")
        return False


def check_gestures():
    """Test gesture recognition."""
    print("\nTesting gesture recognition...")
    try:
        from gestures import GestureRecognizer
        GestureRecognizer()
        print("  [OK] GestureRecognizer created")
        return True
    except Exception as e:
        print(f"  [FAIL] Gesture error: {e}")
        return False


def check_keymap():
    """Test key mapping."""
    print("\nTesting key mapping...")
    try:
        from keymap import KeyMapper
        mapper = KeyMapper()

        # Test parsing
        test_cases = [
            "space",
            "ctrl+shift+t",
            "alt+tab",
            "win+shift+s",
            "volumeup",
            "f1",
        ]

        for case in test_cases:
            parsed = mapper.parse_key_mapping(case)
            display = mapper.get_key_display_name(case)
            valid, error = mapper.validate_mapping(case)
            if not valid or not parsed:
                raise ValueError(error or case)
            print(f"  [OK] '{case}' -> {parsed} -> '{display}' (valid: {valid})")

        return True
    except Exception as e:
        print(f"  [FAIL] KeyMap error: {e}")
        return False


def check_service():
    """Test service creation."""
    print("\nTesting service...")
    try:
        from gesture_service import GestureService
        from config import ConfigManager
        config = ConfigManager()
        service = GestureService(config_manager=config)
        if "--model" in sys.argv:
            try:
                service._init_mediapipe()
                print("  [OK] Hand landmarker loaded")
            finally:
                service._cleanup()
        print("  [OK] GestureService created")
        return True
    except Exception as e:
        print(f"  [FAIL] Service error: {e}")
        return False


def main():
    print("=" * 50)
    print("BetterGesture Installation Test")
    print("=" * 50)

    all_passed = True

    # Test imports
    failed = check_imports()
    if failed:
        print(f"\nMissing packages: {', '.join(failed)}")
        print("Run: pip install -r requirements.txt")
        all_passed = False

    # Test modules
    all_passed &= check_config()
    all_passed &= check_gestures()
    all_passed &= check_keymap()
    all_passed &= check_service()

    print("\n" + "=" * 50)
    if all_passed:
        print("[OK] All tests passed!")
        print("You can now run: python main.py")
    else:
        print("[FAIL] Some tests failed")
        sys.exit(1)
    print("=" * 50)


if __name__ == "__main__":
    main()