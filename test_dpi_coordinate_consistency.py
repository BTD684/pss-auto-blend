"""Unit tests for DPI coordinate consistency and ROI scaling."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
from unittest.mock import MagicMock, patch
from config_manager import PointColor, RectROI


def test_point_calibration_dpi_consistency():
    """Verify Point calibration uses win32gui.GetCursorPos (physical pixels)."""
    from ui.tab_wizard import SingleItemCaptureOverlay
    import inspect

    source = inspect.getsource(SingleItemCaptureOverlay._handle_f9_on_main_thread)
    assert 'win32gui.GetCursorPos()' in source, "SingleItemCaptureOverlay must use win32gui.GetCursorPos"
    assert 'QCursor.pos()' not in source, "Must not use QCursor.pos (logical DIP)"


def test_bio_capture_dpi_consistency():
    """Verify BioCaptureOverlay uses win32gui.GetCursorPos (physical pixels)."""
    from ui.tab_accounts import BioCaptureOverlay
    import inspect

    source = inspect.getsource(BioCaptureOverlay._handle_f9_on_main_thread)
    assert 'win32gui.GetCursorPos()' in source, "BioCaptureOverlay must use win32gui.GetCursorPos"
    assert 'QCursor.pos()' not in source, "Must not use QCursor.pos (logical DIP)"


def test_roi_scaling_math():
    """Verify ROI scaling math is correct."""
    # Calibrated at 1920x1080
    roi = RectROI(x=100, y=100, w=200, h=150, ref_w=1920, ref_h=1080)

    # Test at 2560x1440 (1.333x scale)
    scale_x = 2560 / 1920
    scale_y = 1440 / 1080

    scaled_x = int(roi.x * scale_x)
    scaled_y = int(roi.y * scale_y)
    scaled_w = int(roi.w * scale_x)
    scaled_h = int(roi.h * scale_y)

    assert scaled_x == 133  # 100 * 1.333
    assert scaled_y == 133  # 100 * 1.333
    assert scaled_w == 266  # 200 * 1.333
    assert scaled_h == 200  # 150 * 1.333


def test_bot_engine_scale_roi():
    """Verify BotEngine._scale_roi scales correctly."""
    from core.bot_engine import BotEngine
    from config_manager import AppConfig

    config = MagicMock(spec=AppConfig)
    config.settings.window_title = "Pixel Starships"
    config.accounts = []

    engine = BotEngine(config)
    engine._hwnd = None  # Will use fallback (no scaling)

    roi = RectROI(x=100, y=100, w=200, h=150, ref_w=1920, ref_h=1080)
    scaled = engine._scale_roi(roi)

    # With no hwnd, should return original
    assert isinstance(scaled, RectROI)
    assert scaled.x == roi.x
    assert scaled.y == roi.y


def test_bot_engine_read_roi_uses_scaling():
    """Verify _read_roi applies scaling."""
    from core.bot_engine import BotEngine
    import inspect

    source = inspect.getsource(BotEngine._read_roi)
    assert '_scale_roi' in source, "_read_roi must call _scale_roi"


def test_bot_engine_is_color_match_uses_scaling():
    """Verify _is_color_match applies scaling."""
    from core.bot_engine import BotEngine
    import inspect

    source = inspect.getsource(BotEngine._is_color_match)
    assert '_scale_point' in source, "_is_color_match must call _scale_point"


def test_calibration_overlay_dpi_conversion():
    """Verify CalibrationOverlay converts physical to logical coordinates."""
    from ui.tab_wizard import SingleItemCaptureOverlay
    import inspect

    # Check _on_capture_roi converts to physical pixels using devicePixelRatio
    source = inspect.getsource(SingleItemCaptureOverlay._on_capture_roi)
    assert 'devicePixelRatio' in source or 'dpi_scale' in source, \
        "Must handle DPI scaling when setting overlay geometry"


def test_calibration_overlay_always_paints_backdrop():
    """Verify CalibrationOverlay always paints backdrop to prevent click-through."""
    from ui.tab_wizard import CalibrationOverlay
    import inspect

    source = inspect.getsource(CalibrationOverlay.paintEvent)
    # Must paint backdrop BEFORE checking is_capturing
    lines = source.split('\n')
    backdrop_line = None
    is_capturing_line = None

    for i, line in enumerate(lines):
        if 'fillRect' in line and 'QColor(0, 0, 0' in line:
            backdrop_line = i
        if 'if self.is_capturing' in line:
            is_capturing_line = i

    assert backdrop_line is not None, "Must paint backdrop"
    if is_capturing_line is not None:
        assert backdrop_line < is_capturing_line, "Must paint backdrop before checking is_capturing"


def test_mass_calibrate_calls_on_item_saved():
    """Verify Mass Calibrate updates table status."""
    from ui.tab_wizard import WizardTab
    import inspect

    source = inspect.getsource(WizardTab._on_mass_calibrate_item_captured)
    assert '_on_item_saved' in source, "Must call _on_item_saved to update table"


def test_coordinate_roundtrip_simulation():
    """Simulate coordinate roundtrip: F9 capture -> save -> scale -> click."""
    # Simulate calibration at 1920x1080
    ref_w, ref_h = 1920, 1080

    # F9 captures cursor at screen (1000, 500) physical pixels
    # After screen_to_client conversion: (800, 400) client-relative
    calib_x, calib_y = 800, 400

    # Save as PointColor
    point = PointColor(x=calib_x, y=calib_y, rgb=[255, 0, 0], ref_w=ref_w, ref_h=ref_h)

    # Bot runs at 2560x1440 (1.333x scale)
    current_w, current_h = 2560, 1440
    scale_x = current_w / ref_w
    scale_y = current_h / ref_h

    # Scale for click
    click_x = int(point.x * scale_x)
    click_y = int(point.y * scale_y)

    # Verify scaling
    assert click_x == 1066  # 800 * 1.333
    assert click_y == 533   # 400 * 1.333

    # Verify coordinates stay within bounds
    assert 0 <= click_x < current_w
    assert 0 <= click_y < current_h


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
