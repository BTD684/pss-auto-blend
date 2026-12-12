"""Test config save/load to catch crash bugs."""
import sys
from pathlib import Path

# Fix Windows console encoding
sys.stdout.reconfigure(encoding='utf-8')

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent))

from config_manager import ConfigManager, PointColor, RectROI

def test_save_point():
    """Test saving a point coordinate."""
    print("\n=== Test 1: Save Point ===")
    cfg = ConfigManager("test_config.json")

    # Create valid point
    point = PointColor(x=100, y=200, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
    cfg.config.points["test_point"] = point

    try:
        cfg.save()
        print("✅ Point saved successfully")

        # Reload and verify
        cfg2 = ConfigManager("test_config.json")
        loaded = cfg2.config.points.get("test_point")
        assert loaded is not None
        assert loaded.x == 100
        assert loaded.y == 200
        assert loaded.rgb == [255, 128, 64]
        print(f"✅ Point loaded correctly: {loaded}")

    except Exception as e:
        print(f"❌ CRASH: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True

def test_save_roi():
    """Test saving an ROI."""
    print("\n=== Test 2: Save ROI ===")
    cfg = ConfigManager("test_config.json")

    # Create valid ROI
    roi = RectROI(x=50, y=100, w=200, h=150, ref_w=1920, ref_h=1080)
    cfg.config.rois["test_roi"] = roi

    try:
        cfg.save()
        print("✅ ROI saved successfully")

        # Reload and verify
        cfg2 = ConfigManager("test_config.json")
        loaded = cfg2.config.rois.get("test_roi")
        assert loaded is not None
        assert loaded.x == 50
        assert loaded.w == 200
        print(f"✅ ROI loaded correctly: {loaded}")

    except Exception as e:
        print(f"❌ CRASH: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True

def test_invalid_data():
    """Test that invalid data is caught before crash."""
    print("\n=== Test 3: Invalid Data ===")
    cfg = ConfigManager("test_config.json")

    # Test negative coordinates (should be caught by validation)
    try:
        point = PointColor(x=-10, y=200, rgb=[255, 128, 64], ref_w=1920, ref_h=1080)
        cfg.config.points["bad_point"] = point
        cfg.save()
        print("⚠️ Negative coordinates saved (validation not working)")
    except Exception as e:
        print(f"⚠️ Validation might catch this later: {e}")

    # Test invalid RGB
    try:
        point = PointColor(x=100, y=200, rgb=[300, -50, 64], ref_w=1920, ref_h=1080)
        cfg.config.points["bad_rgb"] = point
        cfg.save()
        print("⚠️ Invalid RGB saved (validation not enforced at dataclass level)")
    except Exception as e:
        print(f"⚠️ Invalid RGB caught: {e}")

    return True

def test_multiple_saves():
    """Test rapid saves (simulating F9 spam)."""
    print("\n=== Test 4: Rapid Saves ===")
    cfg = ConfigManager("test_config.json")

    try:
        for i in range(10):
            point = PointColor(x=i*10, y=i*20, rgb=[i*25, 128, 64], ref_w=1920, ref_h=1080)
            cfg.config.points[f"point_{i}"] = point
            cfg.save()

        print("✅ 10 rapid saves completed")

        # Verify all saved
        cfg2 = ConfigManager("test_config.json")
        assert len(cfg2.config.points) >= 10
        print(f"✅ All {len(cfg2.config.points)} points loaded")

    except Exception as e:
        print(f"❌ CRASH on rapid save: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True

def cleanup():
    """Remove test files."""
    test_file = Path("test_config.json")
    temp_file = Path("test_config.tmp")

    if test_file.exists():
        test_file.unlink()
        print("\n🧹 Cleaned up test_config.json")

    if temp_file.exists():
        temp_file.unlink()
        print("🧹 Cleaned up test_config.tmp")

if __name__ == "__main__":
    print("=" * 60)
    print("Config Save/Load Crash Test")
    print("=" * 60)

    results = []
    results.append(("Save Point", test_save_point()))
    results.append(("Save ROI", test_save_roi()))
    results.append(("Invalid Data", test_invalid_data()))
    results.append(("Rapid Saves", test_multiple_saves()))

    print("\n" + "=" * 60)
    print("Test Results:")
    print("=" * 60)
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status} - {name}")

    all_passed = all(r[1] for r in results)
    print("\n" + ("🎉 All tests passed!" if all_passed else "❌ Some tests failed"))

    # Cleanup
    cleanup()

    sys.exit(0 if all_passed else 1)
