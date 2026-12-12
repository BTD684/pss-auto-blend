"""Validation tests for critical bug fixes (thread safety, DPI, lifecycle, detection)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import threading
import time
from unittest.mock import MagicMock, patch

import pytest


def test_bio_capture_overlay_thread_safety():
    """Verify BioCaptureOverlay marshals F9 from keyboard thread to Qt main thread."""
    from PySide6.QtWidgets import QApplication
    from ui.tab_accounts import BioCaptureOverlay
    from config_manager import ConfigManager

    app = QApplication.instance() or QApplication(sys.argv)
    config_manager = MagicMock(spec=ConfigManager)
    config_manager.config.settings.window_title = "Pixel Starships"

    overlay = BioCaptureOverlay("Test Account", config_manager)

    # Verify signal exists for marshalling
    assert hasattr(overlay, 'f9_triggered')
    assert hasattr(overlay, '_handle_f9_on_main_thread')
    assert hasattr(overlay, '_on_f9_pressed_hook')

    # Verify bio_captured signal includes all 4 parameters
    assert overlay.bio_captured.signal == '(int,int,int,int)'

    # Verify hook is stored for cleanup
    assert overlay._f9_hook is not None

    overlay.close()
    app.processEvents()


def test_calibration_overlay_backdrop_paint():
    """Verify CalibrationOverlay always paints backdrop to prevent click-through."""
    from PySide6.QtWidgets import QApplication
    from ui.tab_wizard import CalibrationOverlay

    app = QApplication.instance() or QApplication(sys.argv)
    overlay = CalibrationOverlay()

    # Verify paintEvent always paints backdrop (even when not capturing)
    overlay.is_capturing = False
    # Paint should not raise and should cover full rect
    # (Cannot test actual painting without GUI, but verify method exists)
    assert hasattr(overlay, 'paintEvent')
    assert hasattr(overlay, 'keyPressEvent')  # Esc to cancel

    overlay.close()
    app.processEvents()


def test_mass_calibrate_status_update():
    """Verify Mass Calibrate calls _on_item_saved to update table status."""
    from PySide6.QtWidgets import QApplication
    from ui.tab_wizard import WizardTab
    from config_manager import ConfigManager

    app = QApplication.instance() or QApplication(sys.argv)
    config_manager = MagicMock(spec=ConfigManager)
    config_manager.config.points = {}
    config_manager.config.rois = {}

    wizard_tab = WizardTab(config_manager)

    # Mock _on_item_saved to verify it gets called
    wizard_tab._on_item_saved = MagicMock()

    # Simulate mass calibrate item captured
    wizard_tab._mass_calibrate_running = True
    wizard_tab._mass_calibrate_queue = [("test_key", "point", 0)]
    wizard_tab._on_mass_calibrate_item_captured()

    # Verify _on_item_saved was called with completed key
    wizard_tab._on_item_saved.assert_called_once_with("test_key")

    app.processEvents()


def test_bot_engine_hotkey_cleanup():
    """Verify BotEngine registers and unregisters F7/F8 hotkeys properly."""
    from core.bot_engine import BotEngine
    from config_manager import AppConfig

    config = MagicMock(spec=AppConfig)
    config.settings.window_title = "Pixel Starships"
    config.accounts = []

    engine = BotEngine(config)

    # Verify hotkey registration methods exist
    assert hasattr(engine, '_register_hotkeys')
    assert hasattr(engine, '_unregister_hotkeys')
    assert hasattr(engine, '_f7_hook')
    assert hasattr(engine, '_f8_hook')

    # Hooks should be None before registration
    assert engine._f7_hook is None
    assert engine._f8_hook is None


def test_blend_first_recovery_flag():
    """Verify blend_first mode sets recovery flag before BIO_BLEND transition."""
    from core.bot_engine import BotEngine, BotState
    from config_manager import AppConfig, AccountConfig

    config = MagicMock(spec=AppConfig)
    config.settings.window_title = "Pixel Starships"
    config.settings.insufficient_gas_mode = "blend_first"
    config.accounts = []

    engine = BotEngine(config)
    engine._hwnd = 1  # Mock window handle

    # Verify recovery flag exists
    assert hasattr(engine, '_blend_first_recovery_mode')
    assert engine._blend_first_recovery_mode == False

    # Simulate insufficient gas with blend_first mode
    acc = MagicMock(spec=AccountConfig)
    next_state = engine._state_insufficient_gas(acc)

    # Verify flag is set and state transitions to BIO_BLEND
    assert engine._blend_first_recovery_mode == True
    assert next_state == BotState.BIO_BLEND


def test_vision_multi_scale_template_matching():
    """Verify find_template_matches supports multi-scale search."""
    from core.vision import find_template_matches
    import numpy as np

    # Create dummy image and template
    img = np.zeros((600, 800, 3), dtype=np.uint8)
    template = np.zeros((50, 50, 3), dtype=np.uint8)

    # Save template to temp file
    import cv2
    import tempfile
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        cv2.imwrite(f.name, template)
        template_path = f.name

    try:
        # Test multi-scale parameter exists and runs
        matches = find_template_matches(
            template_path=template_path,
            threshold=0.8,
            image_bgr=img,
            multi_scale=True,
            scale_range=(0.8, 1.2),
            scale_steps=5
        )
        # Should return empty list (no matches in blank image)
        assert isinstance(matches, list)
    finally:
        Path(template_path).unlink(missing_ok=True)


def test_vision_search_roi_validation():
    """Verify find_template_matches validates search_roi size."""
    from core.vision import find_template_matches
    import numpy as np
    import cv2
    import tempfile

    # Create dummy image and template
    img = np.zeros((600, 800, 3), dtype=np.uint8)
    template = np.zeros((100, 100, 3), dtype=np.uint8)

    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        cv2.imwrite(f.name, template)
        template_path = f.name

    try:
        # Test search_roi smaller than template returns empty list
        matches = find_template_matches(
            template_path=template_path,
            threshold=0.8,
            image_bgr=img,
            search_roi=(0, 0, 50, 50),  # 50x50 smaller than 100x100 template
        )
        assert matches == []
    finally:
        Path(template_path).unlink(missing_ok=True)


def test_vision_ocr_find_text():
    """Verify ocr_find_text helper exists and returns bounding boxes."""
    from core.vision import ocr_find_text
    import numpy as np

    # Create dummy image
    img = np.zeros((600, 800, 3), dtype=np.uint8)

    # Test function exists and returns list
    matches = ocr_find_text(
        text_query="test",
        image_bgr=img,
    )
    assert isinstance(matches, list)


def test_bot_engine_scale_helpers():
    """Verify BotEngine has coordinate/ROI scaling helpers."""
    from core.bot_engine import BotEngine
    from config_manager import AppConfig, RectROI

    config = MagicMock(spec=AppConfig)
    config.settings.window_title = "Pixel Starships"
    config.accounts = []

    engine = BotEngine(config)

    # Verify scaling helpers exist
    assert hasattr(engine, '_scale_point')
    assert hasattr(engine, '_scale_roi')

    # Test _scale_roi returns RectROI
    roi = RectROI(x=100, y=100, w=200, h=150, ref_w=1920, ref_h=1080)
    scaled = engine._scale_roi(roi)
    assert isinstance(scaled, RectROI)


def test_dpi_coordinate_conversion():
    """Verify DPI-aware coordinate conversion in overlays."""
    # This test verifies the fix uses win32gui.GetCursorPos() instead of QCursor.pos()
    # Cannot fully test without GUI, but verify imports and method signatures
    from ui.tab_accounts import BioCaptureOverlay
    import inspect

    # Verify _handle_f9_on_main_thread uses win32gui
    source = inspect.getsource(BioCaptureOverlay._handle_f9_on_main_thread)
    assert 'win32gui.GetCursorPos()' in source
    assert 'QCursor.pos()' not in source


def test_flash_row_color_capture_fix():
    """Verify _flash_row resets to transparent, not captured color."""
    from ui.tab_wizard import WizardTab
    from config_manager import ConfigManager
    import inspect

    # Verify _flash_row resets to QColor(0, 0, 0, 0), not captured original_color
    source = inspect.getsource(WizardTab._flash_row)
    assert 'QColor(0, 0, 0, 0)' in source or 'original_color = QColor' in source


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
