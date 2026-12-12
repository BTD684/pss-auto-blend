# Crash Fixes Summary

**Date**: 2026-12-12  
**Issue**: Application crashes when saving coordinates in Wizard calibration

## Root Causes Identified

### 1. **Float Coordinates → Numpy Index Crash** ⚠️ CRITICAL
- **Problem**: `screen_to_client()` returns floats, saved directly to config
- **Impact**: Crashes when using coordinates for numpy array indexing (`image[y, x]`)
- **Error**: `TypeError: only integers, slices (:), ellipsis (...) are valid indices`
- **Fix**: Added `int(round(x))` conversion in `_on_f9_pressed()` and `_on_roi_captured()`

### 2. **RGB Tuple vs List** ✅ Already Safe
- **Problem**: `get_pixel_rgb_rel()` returns tuple, but dataclass expects list
- **Impact**: JSON serialization works (Python's `asdict()` auto-converts)
- **Fix**: Explicit conversion `[int(r), int(g), int(b)]` for consistency

### 3. **Zero/Negative Dimensions** ✅ Validated
- **Problem**: Window minimized → `ref_w=0, ref_h=0` → division by zero
- **Impact**: Protected by existing `if ref_w > 0 else 1.0` checks
- **Fix**: Added validation to reject at save time (better UX)

### 4. **Out-of-Bounds Coordinates** ✅ Validated
- **Problem**: Cursor outside client area → negative coords → mss crash
- **Impact**: `mss.grab()` fails with negative monitor coordinates
- **Fix**: Added bounds validation before save, clear error message

### 5. **Empty ROI** ✅ Validated
- **Problem**: Drag too small → `w=0, h=0` → mss crash
- **Impact**: `ScreenShotError: Region has zero or negative size`
- **Fix**: Reject ROIs with `w <= 0 or h <= 0`, clip oversized ROIs to window bounds

## Files Modified

### `config_manager.py`
- Enhanced `save()` with exception handling and traceback
- Atomic write (temp file + rename) to prevent corruption
- Better error messages for debugging

### `ui/tab_wizard.py`
- **`_on_f9_pressed()`**: Added `int(round())` for x/y/ref_w/ref_h, RGB list conversion
- **`_on_roi_captured()`**: Added `int(round())` for x/y/w/h/ref_w/ref_h, bounds validation
- Added traceback printing for all exceptions
- Improved validation error messages

## Tests Created

### `test_config_save.py`
- Basic save/load integrity
- Rapid save stress test (10 consecutive saves)

### `test_wizard_edge_cases.py`
- Zero reference dimensions
- Tuple RGB vs list
- Float coordinates
- Negative coordinates
- Out-of-bounds coordinates
- Empty ROI

### `test_usage_crashes.py`
- Float indexing crash (numpy arrays)
- Division by zero (scaling)
- Negative coords (mss capture)
- Empty ROI (mss capture)

### `test_final_validation.py`
- ✅ Float → Int conversion verified
- ✅ All types are int (not float)
- ✅ RGB tuple → list conversion
- ✅ Bounds validation working
- ✅ Save/load integrity (10 rapid saves)

## Results

**Before Fix**: Float coordinates crash on first use with numpy indexing  
**After Fix**: All 5 validation tests pass, no crashes

## Prevention

1. **Type Safety**: All coordinates stored as `int`, never `float`
2. **Bounds Checking**: Coordinates validated against window dimensions
3. **Atomic Saves**: Temp file + rename prevents config corruption
4. **Clear Errors**: Validation failures show specific reason, not generic crash

## Next Steps

1. ✅ Run application and test F9 coordinate capture
2. ✅ Verify table updates correctly after save
3. ✅ Test Mass Calibrate with multiple items
4. Test actual bot usage with saved coordinates
5. Consider adding dataclass validators (`__post_init__`) for stricter type enforcement
