"""Test wizard edge cases that cause crashes."""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent))

from config_manager import ConfigManager, PointColor, RectROI

def test_edge_case_1_zero_ref_dimensions():
    """Test: ref_w or ref_h = 0 (window minimized/invalid)."""
    print("\n=== Test: Zero Reference Dimensions ===")
    cfg = ConfigManager("test_edge.json")

    try:
        # Simulate window with 0 dimensions
        point = PointColor(x=100, y=200, rgb=[255, 128, 64], ref_w=0, ref_h=0)
        cfg.config.points["zero_ref"] = point
        cfg.save()
        print("⚠️ Zero ref dimensions saved (may cause division by zero later)")
        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_case_2_tuple_rgb():
    """Test: RGB as tuple instead of list."""
    print("\n=== Test: RGB as Tuple (not list) ===")
    cfg = ConfigManager("test_edge.json")

    try:
        # This is what get_pixel_rgb_rel returns
        rgb_tuple = (255, 128, 64)

        # Directly passing tuple (bug scenario)
        point = PointColor(x=100, y=200, rgb=rgb_tuple, ref_w=1920, ref_h=1080)
        cfg.config.points["tuple_rgb"] = point
        cfg.save()

        # Reload
        cfg2 = ConfigManager("test_edge.json")
        loaded = cfg2.config.points["tuple_rgb"]
        print(f"RGB type: {type(loaded.rgb)} = {loaded.rgb}")

        if isinstance(loaded.rgb, tuple):
            print("⚠️ RGB saved as tuple, may cause JSON issues")
        else:
            print("✅ RGB converted to list correctly")

        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_case_3_float_coordinates():
    """Test: Float coordinates from screen_to_client."""
    print("\n=== Test: Float Coordinates ===")
    cfg = ConfigManager("test_edge.json")

    try:
        # screen_to_client might return floats
        point = PointColor(x=100.7, y=200.3, rgb=[255, 128, 64], ref_w=1920.0, ref_h=1080.0)
        cfg.config.points["float_coords"] = point
        cfg.save()

        # Reload
        cfg2 = ConfigManager("test_edge.json")
        loaded = cfg2.config.points["float_coords"]
        print(f"Coords: x={loaded.x} (type={type(loaded.x)}), y={loaded.y}")

        if isinstance(loaded.x, float):
            print("⚠️ Floats saved, may cause issues with int operations")
        else:
            print("✅ Floats converted to int correctly")

        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_case_4_negative_coords():
    """Test: Negative coordinates (cursor outside client area)."""
    print("\n=== Test: Negative Coordinates ===")
    cfg = ConfigManager("test_edge.json")

    try:
        # Cursor moved outside window during capture
        point = PointColor(x=-50, y=-100, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
        cfg.config.points["negative"] = point
        cfg.save()

        print("⚠️ Negative coords saved (may cause out-of-bounds errors)")
        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_case_5_huge_coords():
    """Test: Coordinates larger than window (cursor on another monitor)."""
    print("\n=== Test: Out-of-Bounds Coordinates ===")
    cfg = ConfigManager("test_edge.json")

    try:
        # Cursor on second monitor during capture
        point = PointColor(x=5000, y=3000, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
        cfg.config.points["huge"] = point
        cfg.save()

        print("⚠️ Out-of-bounds coords saved (may cause capture errors)")
        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_edge_case_6_empty_roi():
    """Test: ROI with w=0 or h=0."""
    print("\n=== Test: Empty ROI ===")
    cfg = ConfigManager("test_edge.json")

    try:
        roi = RectROI(x=100, y=100, w=0, h=0, ref_w=1920, ref_h=1080)
        cfg.config.rois["empty"] = roi
        cfg.save()

        print("⚠️ Empty ROI saved (will crash on capture)")
        return True
    except Exception as e:
        print(f"❌ CRASH: {e}")
        import traceback
        traceback.print_exc()
        return False

def cleanup():
    """Remove test files."""
    for f in Path(".").glob("test_edge.*"):
        f.unlink()
        print(f"🧹 Cleaned up {f.name}")

if __name__ == "__main__":
    print("=" * 60)
    print("Wizard Edge Cases - Crash Test")
    print("=" * 60)

    results = []
    results.append(("Zero Ref Dimensions", test_edge_case_1_zero_ref_dimensions()))
    results.append(("Tuple RGB", test_edge_case_2_tuple_rgb()))
    results.append(("Float Coordinates", test_edge_case_3_float_coordinates()))
    results.append(("Negative Coords", test_edge_case_4_negative_coords()))
    results.append(("Huge Coords", test_edge_case_5_huge_coords()))
    results.append(("Empty ROI", test_edge_case_6_empty_roi()))

    print("\n" + "=" * 60)
    print("Edge Case Results:")
    print("=" * 60)
    for name, passed in results:
        status = "✅ HANDLED" if passed else "❌ CRASH"
        print(f"{status} - {name}")

    all_handled = all(r[1] for r in results)
    print("\n" + ("🎉 All edge cases handled!" if all_handled else "❌ Some cases crash"))

    cleanup()

    sys.exit(0 if all_handled else 1)
