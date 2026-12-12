"""Entry point: DPI initialization, BotEngine + MainWindow setup."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtWidgets import QApplication

from config_manager import ConfigManager
from core.bot_engine import BotEngine


def enable_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness before QApplication."""
    user32 = ctypes.windll.user32
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except (AttributeError, OSError):
        pass


def main() -> int:
    enable_dpi_awareness()

    app = QApplication(sys.argv)
    app.setApplicationName("PSS Auto Blend & Resource Manager")
    app.setOrganizationName("PSS")

    config_manager = ConfigManager(Path("config.json"))
    bot_engine = BotEngine(config_manager.config)

    # Import here to avoid circular dependency and ensure DPI is set first
    from ui.main_window import MainWindow

    window = MainWindow(config_manager, bot_engine)
    window.show()

    return_code = app.exec()

    # Cleanup
    if bot_engine.isRunning():
        bot_engine.stop_event.set()
        bot_engine.wait(2000)
    try:
        import keyboard
        keyboard.unhook_all()
    except Exception:
        pass

    return return_code


if __name__ == "__main__":
    sys.exit(main())
