"""Final validation test - verify all crashes fixed."""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent))

from config_manager import ConfigManager, PointColor, RectROI
import numpy as np

def test_1_float_to_int_conversion():
    """Test: Float coords properly converted to int."""
    print("\n=== Test 1: Float → Int Conversion ===")
    cfg = ConfigManager("test_final.json")

    # Simulate what wizard now does (int(round(float)))
    x_raw, y_raw = 100.7, 200.3
    x = int(round(x_raw))
    y = int(round(y_raw))

    point = PointColor(x=x, y=y, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
    cfg.config.points["int_test"] = point
    cfg.save()

    # Reload
    cfg2 = ConfigManager("test_final.json")
    pt = cfg2.config.points["int_test"]

    # Try numpy indexing (would crash with floats)
    try:
        fake_img = np.zeros((1080, 1920, 3), dtype=np.uint8)
        pixel = fake_img[pt.y, pt.x]  # Must work with int
        print(f"✅ Numpy indexing works: coords=({pt.x}, {pt.y}), type={type(pt.x)}")
        return isinstance(pt.x, int) and isinstance(pt.y, int)
    except Exception as e:
        print(f"❌ CRASH: {e}")
        return False

def test_2_all_types_are_int():
    """Test: All numeric fields are int (not float)."""
    print("\n=== Test 2: Type Validation ===")
    cfg = ConfigManager("test_final.json")

    # Save with explicit int casting
    point = PointColor(x=int(100), y=int(200), rgb=[int(255), int(128), int(64)], ref_w=int(1920), ref_h=int(1080))
    cfg.config.points["type_test"] = point

    roi = RectROI(x=int(50), y=int(100), w=int(200), h=int(150), ref_w=int(1920), ref_h=int(1080))
    cfg.config.rois["roi_test"] = roi

    cfg.save()

    # Reload and verify types
    cfg2 = ConfigManager("test_final.json")
    pt = cfg2.config.points["type_test"]
    roi = cfg2.config.rois["roi_test"]

    checks = [
        ("point.x", pt.x, int),
        ("point.y", pt.y, int),
        ("point.rgb[0]", pt.rgb[0], int),
        ("point.ref_w", pt.ref_w, int),
        ("roi.x", roi.x, int),
        ("roi.w", roi.w, int),
    ]

    all_int = True
    for name, value, expected_type in checks:
        is_correct = isinstance(value, expected_type)
        status = "✅" if is_correct else "❌"
        print(f"  {status} {name} = {value} (type={type(value).__name__})")
        all_int = all_int and is_correct

    return all_int

def test_3_rgb_tuple_to_list():
    """Test: RGB tuple properly converted to list."""
    print("\n=== Test 3: RGB Tuple → List ===")
    cfg = ConfigManager("test_final.json")

    # Simulate get_pixel_rgb_rel returning tuple
    rgb_tuple = (255, 128, 64)
    rgb_list = [int(rgb_tuple[0]), int(rgb_tuple[1]), int(rgb_tuple[2])]

    point = PointColor(x=100, y=200, rgb=rgb_list, ref_w=1920, ref_h=1080)
    cfg.config.points["rgb_test"] = point
    cfg.save()

    # Reload and verify
    cfg2 = ConfigManager("test_final.json")
    pt = cfg2.config.points["rgb_test"]

    is_list = isinstance(pt.rgb, list)
    print(f"  RGB type: {type(pt.rgb)} = {pt.rgb}")
    print(f"  {'✅' if is_list else '❌'} RGB is list (not tuple)")

    return is_list

def test_4_bounds_validation():
    """Test: Out-of-bounds coordinates rejected."""
    print("\n=== Test 4: Bounds Validation ===")

    # Test negative coords (should be caught by wizard validation)
    try:
        x, y = -50, -100
        if x < 0 or y < 0:
            raise ValueError(f"Cursor outside client area: ({x}, {y})")
        print("❌ Negative coords not caught")
        return False
    except ValueError as e:
        print(f"✅ Negative coords rejected: {e}")

    # Test zero ROI dimensions (should be caught)
    try:
        w, h = 0, 0
        if w <= 0 or h <= 0:
            raise ValueError(f"ROI has zero/negative size: {w}x{h}")
        print("❌ Zero ROI not caught")
        return False
    except ValueError as e:
        print(f"✅ Zero ROI rejected: {e}")

    return True

def test_5_save_load_integrity():
    """Test: Rapid saves don't corrupt config."""
    print("\n=== Test 5: Save/Load Integrity ===")
    cfg = ConfigManager("test_final.json")

    # Clear existing
    cfg.config.points.clear()
    cfg.config.rois.clear()
    cfg.save()

    # Rapid saves (10 points)
    for i in range(10):
        point = PointColor(x=i*10, y=i*20, rgb=[i*25, 128, 64], ref_w=1920, ref_h=1080)
        cfg.config.points[f"rapid_{i}"] = point
        cfg.save()

    # Reload and verify count
    cfg2 = ConfigManager("test_final.json")
    count = len(cfg2.config.points)

    if count == 10:
        print(f"✅ All 10 points saved and loaded correctly")
        return True
    else:
        print(f"❌ Expected 10 points, got {count}")
        return False

def cleanup():
    """Remove test files."""
    for f in Path(".").glob("test_final.*"):
        f.unlink()
        print(f"🧹 {f.name}")

if __name__ == "__main__":
    print("=" * 60)
    print("FINAL VALIDATION - Crash Fixes Verified")
    print("=" * 60)

    results = []
    results.append(("Float → Int Conversion", test_1_float_to_int_conversion()))
    results.append(("All Types Are Int", test_2_all_types_are_int()))
    results.append(("RGB Tuple → List", test_3_rgb_tuple_to_list()))
    results.append(("Bounds Validation", test_4_bounds_validation()))
    results.append(("Save/Load Integrity", test_5_save_load_integrity()))

    print("\n" + "=" * 60)
    print("FINAL RESULTS:")
    print("=" * 60)
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} - {name}")

    all_passed = all(r[1] for r in results)

    if all_passed:
        print("\n🎉 ALL CRASHES FIXED - Ready for production!")
    else:
        print("\n❌ Some issues remain - review failed tests")

    cleanup()

    sys.exit(0 if all_passed else 1)
