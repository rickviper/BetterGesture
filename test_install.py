#!/usr/bin/env python3
"""
Test script to verify BetterGesture installation.
"""
import sys
import importlib


def test_imports():
    """Test all required imports."""
    modules = [
        ('cv2', 'opencv-python'),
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


def test_config():
    """Test configuration system."""
    print("\nTesting configuration...")
    try:
        from config import get_config, ConfigManager
        config = get_config()
        print(f"  [OK] Config loaded")
        print(f"  [OK] Gestures: {len(config.config.gestures)}")
        for name, g in config.config.gestures.items():
            print(f"    - {name}: {g.name} -> {g.key_mapping}")
        return True
    except Exception as e:
        print(f"  [FAIL] Config error: {e}")
        return False


def test_gestures():
    """Test gesture recognition."""
    print("\nTesting gesture recognition...")
    try:
        from gestures import GestureRecognizer, HandLandmarks, FingerState
        recognizer = GestureRecognizer()
        print(f"  [OK] GestureRecognizer created")
        return True
    except Exception as e:
        print(f"  [FAIL] Gesture error: {e}")
        return False


def test_keymap():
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
            print(f"  [OK] '{case}' -> {parsed} -> '{display}' (valid: {valid})")

        return True
    except Exception as e:
        print(f"  [FAIL] KeyMap error: {e}")
        return False


def test_service():
    """Test service creation."""
    print("\nTesting service...")
    try:
        from gesture_service import GestureService
        from config import ConfigManager
        config = ConfigManager()
        service = GestureService(config_manager=config)
        print(f"  [OK] GestureService created")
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
    failed = test_imports()
    if failed:
        print(f"\nMissing packages: {', '.join(failed)}")
        print("Run: pip install -r requirements.txt")
        all_passed = False

    # Test modules
    all_passed &= test_config()
    all_passed &= test_gestures()
    all_passed &= test_keymap()
    all_passed &= test_service()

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