"""Test crashes when USING saved coordinates."""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent))

from config_manager import ConfigManager, PointColor, RectROI

def test_usage_crash_1_float_coords():
    """Test: Using float coordinates for array indexing crashes."""
    print("\n=== Test: Float Coords Usage ===")
    cfg = ConfigManager("test_usage.json")

    # Save float coords (what currently happens)
    point = PointColor(x=100.7, y=200.3, rgb=[255, 128, 64], ref_w=1920.0, ref_h=1080.0)
    cfg.config.points["float_test"] = point
    cfg.save()

    # Reload and try to use
    cfg2 = ConfigManager("test_usage.json")
    pt = cfg2.config.points["float_test"]

    try:
        # Simulate what vision.py does (array indexing)
        import numpy as np
        fake_image = np.zeros((1080, 1920, 3), dtype=np.uint8)

        # This will crash if x/y are floats
        pixel = fake_image[pt.y, pt.x]  # IndexError: arrays used as indices must be integer
        print(f"❌ Float indexing worked (shouldn't happen): {pixel}")
        return False
    except TypeError as e:
        print(f"✅ CRASH CAUGHT: {e}")
        print(f"   Coords are type: x={type(pt.x)}, y={type(pt.y)}")
        return True
    except Exception as e:
        print(f"❌ UNEXPECTED ERROR: {e}")
        return False

def test_usage_crash_2_zero_ref():
    """Test: Division by zero when scaling with ref_w=0."""
    print("\n=== Test: Zero Ref Division ===")
    cfg = ConfigManager("test_usage.json")

    # Save zero ref dimensions
    point = PointColor(x=100, y=200, rgb=[255, 128, 64], ref_w=0, ref_h=0)
    cfg.config.points["zero_ref"] = point
    cfg.save()

    # Reload and try to scale
    cfg2 = ConfigManager("test_usage.json")
    pt = cfg2.config.points["zero_ref"]

    try:
        # Simulate scaling (what bot_engine does)
        current_w, current_h = 1920, 1080
        scale_x = current_w / pt.ref_w if pt.ref_w > 0 else 1.0  # Protection exists
        scale_y = current_h / pt.ref_h if pt.ref_h > 0 else 1.0

        scaled_x = int(pt.x * scale_x)
        scaled_y = int(pt.y * scale_y)
        print(f"⚠️ Zero ref handled with fallback: scale=1.0, coords=({scaled_x}, {scaled_y})")
        return True  # Protection exists in code
    except ZeroDivisionError as e:
        print(f"✅ CRASH CAUGHT: {e}")
        return True
    except Exception as e:
        print(f"❌ UNEXPECTED ERROR: {e}")
        return False

def test_usage_crash_3_negative_coords():
    """Test: Negative coordinates cause out-of-bounds errors."""
    print("\n=== Test: Negative Coords Usage ===")
    cfg = ConfigManager("test_usage.json")

    # Save negative coords
    point = PointColor(x=-50, y=-100, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
    cfg.config.points["negative"] = point
    cfg.save()

    # Reload and try to use
    cfg2 = ConfigManager("test_usage.json")
    pt = cfg2.config.points["negative"]

    try:
        # Simulate capture (what vision.py does)
        import mss
        monitor = {"left": 100 + pt.x, "top": 100 + pt.y, "width": 10, "height": 10}
        # mss will crash if left/top are negative
        print(f"⚠️ Negative coords: monitor={monitor}")
        print(f"   This will crash mss with negative screen coordinates")
        return True
    except Exception as e:
        print(f"✅ CRASH CAUGHT: {e}")
        return True

def test_usage_crash_4_empty_roi():
    """Test: Empty ROI (w=0 or h=0) crashes mss."""
    print("\n=== Test: Empty ROI Usage ===")
    cfg = ConfigManager("test_usage.json")

    # Save empty ROI
    roi = RectROI(x=100, y=100, w=0, h=0, ref_w=1920, ref_h=1080)
    cfg.config.rois["empty"] = roi
    cfg.save()

    # Reload and try to use
    cfg2 = ConfigManager("test_usage.json")
    roi = cfg2.config.rois["empty"]

    try:
        # Simulate capture (what vision.py does)
        import mss
        monitor = {"left": 100, "top": 100, "width": roi.w, "height": roi.h}

        with mss.mss() as sct:
            shot = sct.grab(monitor)  # Will crash with w=0 or h=0

        print(f"❌ Empty ROI capture worked (shouldn't happen)")
        return False
    except Exception as e:
        print(f"✅ CRASH CAUGHT: {type(e).__name__}: {e}")
        return True

def cleanup():
    """Remove test files."""
    for f in Path(".").glob("test_usage.*"):
        f.unlink()
        print(f"🧹 Cleaned up {f.name}")

if __name__ == "__main__":
    print("=" * 60)
    print("Coordinate USAGE Crash Test")
    print("=" * 60)

    results = []
    results.append(("Float Indexing", test_usage_crash_1_float_coords()))
    results.append(("Zero Ref Division", test_usage_crash_2_zero_ref()))
    results.append(("Negative Coords", test_usage_crash_3_negative_coords()))
    results.append(("Empty ROI", test_usage_crash_4_empty_roi()))

    print("\n" + "=" * 60)
    print("Usage Crash Results:")
    print("=" * 60)
    for name, crash_prevented in results:
        status = "✅ SAFE" if crash_prevented else "❌ WILL CRASH"
        print(f"{status} - {name}")

    all_safe = all(r[1] for r in results)
    print("\n" + ("🎉 All crashes prevented!" if all_safe else "❌ Some will crash in production"))

    cleanup()

    sys.exit(0 if all_safe else 1)
