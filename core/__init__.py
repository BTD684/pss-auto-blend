"""Core automation modules for PSS Auto Blend & Resource Manager."""

from __future__ import annotations

from importlib import import_module
from typing import Any

_WIN_INPUT_EXPORTS = {
    "ClientRect",
    "WindowNotFoundError",
    "bring_to_foreground",
    "click_rel",
    "client_to_screen",
    "drag_rel",
    "fast_paste",
    "find_window",
    "get_client_rect_screen",
    "screen_to_client",
}

_VISION_EXPORTS = {
    "capture_client",
    "capture_roi",
    "find_template_matches",
    "get_pixel_rgb_rel",
    "is_color_match",
    "parse_fraction",
    "parse_int",
    "read_roi_text",
}

__all__ = sorted(_WIN_INPUT_EXPORTS | _VISION_EXPORTS)


def __getattr__(name: str) -> Any:
    if name in _WIN_INPUT_EXPORTS:
        return getattr(import_module("core.win_input"), name)
    if name in _VISION_EXPORTS:
        return getattr(import_module("core.vision"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
