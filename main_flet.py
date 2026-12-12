"""Flet entry point: DPI init, dark theme app shell, global hotkeys, 4 views + live log."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

import flet as ft

from config_manager import ConfigManager
from ui_flet.dashboard_view import DashboardView
from ui_flet.accounts_view import AccountsView
from ui_flet.wizard_view import WizardView
from ui_flet.templates_view import TemplatesView
from ui_flet.flet_compat import border_all


def enable_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness before Flet app starts."""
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


def main(page: ft.Page):
    """Flet main app: dark theme, 4-tab layout, shared live log."""
    page.title = "PSS Auto Blend & Resource Manager"
    page.theme_mode = ft.ThemeMode.DARK
    page.window_width = 1200
    page.window_height = 800
    page.window_min_width = 1000
    page.window_min_height = 700
    page.padding = 12
    page.spacing = 10

    # Dark slate color scheme (simplified for Flet 1.1.4)
    page.bgcolor = "#0F1419"
    page.theme = ft.Theme(
        color_scheme_seed="#60A5FA",
    )

    config_manager = ConfigManager(Path("config.json"))

    # Shared live log
    log_text = ft.TextField(
        value="",
        multiline=True,
        read_only=True,
        min_lines=8,
        max_lines=10,
        border_color="#475569",
        bgcolor="#1E293B",
        color="#F1F5F9",
        text_style=ft.TextStyle(font_family="Consolas", size=11),
        expand=True,
    )

    def append_log(message: str):
        """Thread-safe log append."""
        log_text.value = (log_text.value + "\n" + message).strip()
        log_text.update()
        page.update()

    # Initialize views
    dashboard_view = DashboardView(config_manager, append_log)
    accounts_view = AccountsView(config_manager, append_log)
    wizard_view = WizardView(config_manager, append_log)
    templates_view = TemplatesView(config_manager, append_log)

    # Set page references for dialogs
    dashboard_view.set_page(page)
    accounts_view.set_page(page)
    wizard_view.set_page(page)
    templates_view.set_page(page)

    # Flet 1.1.4 tab structure: Tabs contains TabBar and TabBarView
    tabs = ft.Tabs(
        length=4,
        selected_index=0,
        expand=True,
        content=ft.Column(
            expand=True,
            controls=[
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="Dashboard"),
                        ft.Tab(label="Accounts"),
                        ft.Tab(label="Wizard"),
                        ft.Tab(label="Templates"),
                    ]
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[
                        dashboard_view.build(),
                        accounts_view.build(),
                        wizard_view.build(),
                        templates_view.build(),
                    ]
                ),
            ],
        ),
    )

    # Live log section
    log_container = ft.Container(
        content=ft.Column(
            [
                ft.Container(
                    content=ft.Text("Live Log", weight=ft.FontWeight.BOLD, size=12, color="#F1F5F9"),
                    bgcolor="#1E293B",
                    border=border_all(1, "#334155"),
                    border_radius=4,
                    padding=6,
                ),
                log_text,
            ],
            spacing=6,
        ),
        expand=False,
    )

    # Main layout
    page.add(
        ft.Column(
            [
                tabs,
                log_container,
            ],
            spacing=10,
            expand=True,
        )
    )

    # Global cleanup on close
    def on_window_event(e: ft.ControlEvent):
        if e.data == "close":
            # Stop bot if running
            if hasattr(dashboard_view, 'bot_engine') and dashboard_view.bot_engine and dashboard_view.bot_engine.is_alive():
                dashboard_view.bot_engine.stop_event.set()
                dashboard_view.bot_engine.join(timeout=2)

            # Unhook keyboard
            try:
                import keyboard
                keyboard.unhook_all()
            except Exception:
                pass

            page.window_destroy()

    page.window_prevent_close = True
    page.on_window_event = on_window_event


if __name__ == "__main__":
    enable_dpi_awareness()
    ft.run(main)
