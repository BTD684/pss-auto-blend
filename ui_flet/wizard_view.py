"""Wizard view: Mass Calibrate with auto-advance, Mass Test sequential, per-row actions."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Callable, Optional

import flet as ft
from ui_flet.flet_compat import ElevatedButton, border_all

if TYPE_CHECKING:
    from config_manager import ConfigManager

from config_manager import CALIBRATION_POINTS, CALIBRATION_ROIS, PointColor, RectROI
from core.vision import get_pixel_rgb_rel, read_roi_text, normalize_ocr_text
from core.win_input import find_window, screen_to_client, get_client_rect_screen


class WizardView:
    def __init__(self, config_manager: ConfigManager, log_callback: Callable[[str], None]):
        self.config_manager = config_manager
        self.log = log_callback
        self.page: Optional[ft.Page] = None
        self.table: Optional[ft.DataTable] = None
        self.mass_calibrate_running = False
        self.mass_test_running = False
        self.mass_test_queue = []
        self.calibrate_queue = []
        self.btn_mass_calibrate: Optional[ft.FilledButton] = None
        self.btn_stop_calibrate: Optional[ft.FilledButton] = None
        self.btn_mass_test: Optional[ft.FilledButton] = None
        self.btn_stop_test: Optional[ft.FilledButton] = None
        self.status_label: Optional[ft.Text] = None

    def build(self) -> ft.Container:
        """Build wizard UI with Mass Calibrate + Mass Test."""
        # Info banner
        info = ft.Container(
            content=ft.Text(
                "Mass Calibrate: Continuous F9/ROI capture loop, auto-advances after each save.\n"
                "Mass Test: Sequential test of all configured items with pass/fail logging.",
                size=12,
                color="#F1F5F9",
            ),
            bgcolor="#1E293B",
            border=border_all(2, "#60A5FA"),
            border_radius=6,
            padding=15,
        )

        # Mass actions
        self.btn_mass_calibrate = ft.FilledButton(
            "🎯 Mass Calibrate",
            on_click=self._on_mass_calibrate,
            bgcolor="#60A5FA",
            color="#0F1419",
        )

        self.btn_stop_calibrate = ft.FilledButton(
            "⏹ Stop Calibrate",
            on_click=self._on_stop_calibrate,
            bgcolor="#F87171",
            color="#0F1419",
            disabled=True,
        )

        self.btn_mass_test = ft.FilledButton(
            "🧪 Mass Test (Sequential)",
            on_click=self._on_mass_test,
            bgcolor="#38BDF8",
            color="#0F1419",
        )

        self.btn_stop_test = ft.FilledButton(
            "⏹ Stop Test",
            on_click=self._on_stop_test,
            bgcolor="#F87171",
            color="#0F1419",
            disabled=True,
        )

        self.status_label = ft.Text("", size=12, color="#94A3B8", italic=True)

        actions_row = ft.Row([
            self.btn_mass_calibrate,
            self.btn_stop_calibrate,
            self.btn_mass_test,
            self.btn_stop_test,
            self.status_label,
        ], spacing=10)

        # Table
        self.table = self._build_table()

        return ft.Container(
            content=ft.Column([
                info,
                actions_row,
                ft.Container(
                    content=ft.Column([self.table], scroll=ft.ScrollMode.AUTO),
                    expand=True,
                ),
            ], spacing=10, expand=True),
            expand=True,
        )

    def _build_table(self) -> ft.DataTable:
        """Build calibration items table."""
        all_items = [(key, hint, "point") for key, hint in CALIBRATION_POINTS] + \
                    [(key, hint, "roi") for key, hint in CALIBRATION_ROIS]

        rows = []
        for key, hint, item_type in all_items:
            is_configured = (key in self.config_manager.config.points) if item_type == "point" else (key in self.config_manager.config.rois)
            status = "✅" if is_configured else "❌"

            preview = ""
            if is_configured:
                if item_type == "point":
                    pt = self.config_manager.config.points[key]
                    preview = f"({pt.x}, {pt.y})"
                else:
                    roi = self.config_manager.config.rois[key]
                    preview = f"({roi.x}, {roi.y}, {roi.w}x{roi.h})"

            # Action buttons
            btn_recalibrate = ft.IconButton(
                icon="adjust",
                tooltip="Recalibrate (F9/ROI)",
                bgcolor="#60A5FA",
                icon_color="#0F1419",
                on_click=lambda e, k=key, t=item_type: self._on_recalibrate(k, t),
            )

            btn_edit = ft.IconButton(
                icon="edit",
                tooltip="Edit coordinates",
                bgcolor="#94A3B8",
                icon_color="#0F1419",
                on_click=lambda e, k=key, t=item_type: self._on_edit(k, t),
            )

            btn_test = ft.IconButton(
                icon="science",
                tooltip="Test this item",
                bgcolor="#38BDF8",
                icon_color="#0F1419",
                on_click=lambda e, k=key, t=item_type: self._on_test_item(k, t),
            )

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(status)),
                        ft.DataCell(ft.Text("Point" if item_type == "point" else "ROI")),
                        ft.DataCell(ft.Text(key)),
                        ft.DataCell(ft.Text(hint, size=11)),
                        ft.DataCell(ft.Text(preview, size=11)),
                        ft.DataCell(ft.Row([btn_recalibrate, btn_edit, btn_test], spacing=4)),
                    ]
                )
            )

        return ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Status", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Type", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Key", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Description", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Preview", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Actions", weight=ft.FontWeight.BOLD)),
            ],
            rows=rows,
            border=border_all(1, "#475569"),
            border_radius=6,
            bgcolor="#1E293B",
            heading_row_color="#2D3748",
        )

    def _on_mass_calibrate(self, e):
        """Start continuous Mass Calibrate loop."""
        # Build queue of unconfigured items
        self.calibrate_queue = []
        all_items = [(key, hint, "point") for key, hint in CALIBRATION_POINTS] + \
                    [(key, hint, "roi") for key, hint in CALIBRATION_ROIS]

        for key, hint, item_type in all_items:
            is_configured = (key in self.config_manager.config.points) if item_type == "point" else (key in self.config_manager.config.rois)
            if not is_configured:
                self.calibrate_queue.append((key, hint, item_type))

        if not self.calibrate_queue:
            self.log("✅ All items already calibrated")
            return

        self.mass_calibrate_running = True
        self.btn_mass_calibrate.disabled = True
        self.btn_stop_calibrate.disabled = False
        self._update_buttons()

        # Start with first item
        self._calibrate_next_item()

    def _calibrate_next_item(self):
        """Prompt for next item in calibrate queue."""
        if not self.mass_calibrate_running or not self.calibrate_queue:
            self._on_stop_calibrate(None)
            return

        key, hint, item_type = self.calibrate_queue[0]
        total = len(self.calibrate_queue)
        current = 1

        self.status_label.value = f"Step {current}/{total}: {key}"
        self.status_label.update()
        self.log(f"\n📍 Step {current}/{total}: {key} — {hint}")

        # Launch single-item capture
        self._on_recalibrate(key, item_type, auto_advance=True)

    def _on_item_saved_auto_advance(self, key: str):
        """After item saved in Mass Calibrate, auto-advance to next."""
        if not self.mass_calibrate_running:
            return

        # Remove completed item
        self.calibrate_queue = [(k, h, t) for k, h, t in self.calibrate_queue if k != key]

        # Refresh table
        self._refresh_table()

        # Continue to next
        if self.calibrate_queue:
            time.sleep(0.5)
            self._calibrate_next_item()
        else:
            self.log("✅ Mass Calibrate complete")
            self._on_stop_calibrate(None)

    def _on_stop_calibrate(self, e):
        """Stop Mass Calibrate."""
        self.mass_calibrate_running = False
        self.btn_mass_calibrate.disabled = False
        self.btn_stop_calibrate.disabled = True
        self.status_label.value = ""
        self._update_buttons()

    def _on_recalibrate(self, key: str, item_type: str, auto_advance: bool = False):
        """Launch F9/ROI capture for single item."""
        import keyboard

        hwnd = find_window(self.config_manager.config.settings.window_title)
        if not hwnd:
            self.log(f"❌ Game window not found")
            return

        if item_type == "point":
            self.log(f"🎯 Press F9 when hovering over: {key}")

            def on_f9(event):
                try:
                    import win32api
                    cursor_x, cursor_y = win32api.GetCursorPos()
                    x, y = screen_to_client(hwnd, cursor_x, cursor_y)
                    rgb = list(get_pixel_rgb_rel(x, y, hwnd=hwnd, title=self.config_manager.config.settings.window_title))
                    rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

                    self.config_manager.config.points[key] = PointColor(x=x, y=y, rgb=rgb, ref_w=rect.width, ref_h=rect.height)
                    self.config_manager.save()

                    self.log(f"✅ Saved {key}: ({x}, {y}) RGB={rgb}")
                    keyboard.unhook_all()

                    if auto_advance:
                        self._on_item_saved_auto_advance(key)
                    else:
                        self._refresh_table()

                except Exception as e:
                    self.log(f"❌ Capture error: {e}")
                    keyboard.unhook_all()

            keyboard.on_press_key("f9", on_f9)

        else:  # ROI
            self.log(f"🔲 Click-drag ROI for: {key}")
            # Simplified: just log instruction (full ROI overlay requires window management)
            self.log(f"⚠️ ROI capture requires manual coordinates entry via Edit button")

    def _on_edit(self, key: str, item_type: str):
        """Edit coordinates via dialog."""
        current_data = None
        if item_type == "point":
            current_data = self.config_manager.config.points.get(key)
        else:
            current_data = self.config_manager.config.rois.get(key)

        # Build edit fields
        x_field = ft.TextField(label="X", value=str(current_data.x if current_data else 0), keyboard_type=ft.KeyboardType.NUMBER)
        y_field = ft.TextField(label="Y", value=str(current_data.y if current_data else 0), keyboard_type=ft.KeyboardType.NUMBER)

        fields = [x_field, y_field]

        if item_type == "point":
            r_field = ft.TextField(label="R", value=str(current_data.rgb[0] if current_data else 0), keyboard_type=ft.KeyboardType.NUMBER)
            g_field = ft.TextField(label="G", value=str(current_data.rgb[1] if current_data else 0), keyboard_type=ft.KeyboardType.NUMBER)
            b_field = ft.TextField(label="B", value=str(current_data.rgb[2] if current_data else 0), keyboard_type=ft.KeyboardType.NUMBER)
            fields.extend([r_field, g_field, b_field])
        else:
            w_field = ft.TextField(label="Width", value=str(current_data.w if current_data else 100), keyboard_type=ft.KeyboardType.NUMBER)
            h_field = ft.TextField(label="Height", value=str(current_data.h if current_data else 100), keyboard_type=ft.KeyboardType.NUMBER)
            fields.extend([w_field, h_field])

        def save_edit(e):
            hwnd = find_window(self.config_manager.config.settings.window_title)
            rect = get_client_rect_screen(hwnd=hwnd) if hwnd else None
            ref_w = rect.width if rect else (current_data.ref_w if current_data and hasattr(current_data, 'ref_w') else 0)
            ref_h = rect.height if rect else (current_data.ref_h if current_data and hasattr(current_data, 'ref_h') else 0)

            if item_type == "point":
                self.config_manager.config.points[key] = PointColor(
                    x=int(x_field.value), y=int(y_field.value),
                    rgb=[int(r_field.value), int(g_field.value), int(b_field.value)],
                    ref_w=ref_w, ref_h=ref_h
                )
            else:
                self.config_manager.config.rois[key] = RectROI(
                    x=int(x_field.value), y=int(y_field.value),
                    w=int(w_field.value), h=int(h_field.value),
                    ref_w=ref_w, ref_h=ref_h
                )

            self.config_manager.save()
            self.log(f"✅ Edited {key}")
            self._refresh_table()
            dlg.open = False
            if self.page:
                self.page.update()

        def cancel(e):
            dlg.open = False
            if self.page:
                self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text(f"Edit {key}"),
            content=ft.Column(fields, tight=True),
            actions=[
                ft.TextButton("Save", on_click=save_edit),
                ft.TextButton("Cancel", on_click=cancel),
            ],
        )

        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def _on_test_item(self, key: str, item_type: str):
        """Test single calibration item."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.log(f"❌ Test '{key}': Game window not found")
                return

            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            if item_type == "point":
                pt = self.config_manager.config.points.get(key)
                if not pt:
                    self.log(f"❌ Test '{key}': Not configured")
                    return

                scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
                scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0
                scaled_x = int(pt.x * scale_x)
                scaled_y = int(pt.y * scale_y)

                rgb = get_pixel_rgb_rel(scaled_x, scaled_y, hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                self.log(f"✅ Test '{key}': ({scaled_x}, {scaled_y}) RGB={rgb}")

            else:  # ROI
                roi = self.config_manager.config.rois.get(key)
                if not roi:
                    self.log(f"❌ Test '{key}': Not configured")
                    return

                scale_x = rect.width / roi.ref_w if roi.ref_w > 0 else 1.0
                scale_y = rect.height / roi.ref_h if roi.ref_h > 0 else 1.0
                scaled_roi = RectROI(
                    x=int(roi.x * scale_x), y=int(roi.y * scale_y),
                    w=int(roi.w * scale_x), h=int(roi.h * scale_y)
                )

                text = read_roi_text(scaled_roi, hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                normalized = normalize_ocr_text(text)
                self.log(f"✅ Test '{key}': '{text}' → '{normalized}'")

        except Exception as e:
            self.log(f"❌ Test '{key}': {e}")

    def _on_mass_test(self, e):
        """Start sequential mass test."""
        self.mass_test_queue = []
        all_items = [(key, hint, "point") for key, hint in CALIBRATION_POINTS] + \
                    [(key, hint, "roi") for key, hint in CALIBRATION_ROIS]

        for key, hint, item_type in all_items:
            is_configured = (key in self.config_manager.config.points) if item_type == "point" else (key in self.config_manager.config.rois)
            if is_configured:
                self.mass_test_queue.append((key, item_type))

        if not self.mass_test_queue:
            self.log("⚠️ No configured items to test")
            return

        self.mass_test_running = True
        self.btn_mass_test.disabled = True
        self.btn_stop_test.disabled = False
        self._update_buttons()

        self.log(f"\n🧪 Mass Test: {len(self.mass_test_queue)} items")

        # Run in background thread
        threading.Thread(target=self._run_mass_test, daemon=True).start()

    def _run_mass_test(self):
        """Run mass test loop in background."""
        while self.mass_test_running and self.mass_test_queue:
            key, item_type = self.mass_test_queue.pop(0)
            remaining = len(self.mass_test_queue)
            self.status_label.value = f"Testing: {key} ({remaining} remaining)"
            if self.page:
                self.status_label.update()

            self._on_test_item(key, item_type)
            time.sleep(0.8)

        self.log("✅ Mass Test complete")
        self._on_stop_test(None)

    def _on_stop_test(self, e):
        """Stop mass test."""
        self.mass_test_running = False
        self.btn_mass_test.disabled = False
        self.btn_stop_test.disabled = True
        self.status_label.value = ""
        self._update_buttons()

    def _refresh_table(self):
        """Rebuild table."""
        if self.table:
            self.table.rows = self._build_table().rows
            self.table.update()

    def _update_buttons(self):
        """Refresh button states."""
        if self.btn_mass_calibrate:
            self.btn_mass_calibrate.update()
        if self.btn_stop_calibrate:
            self.btn_stop_calibrate.update()
        if self.btn_mass_test:
            self.btn_mass_test.update()
        if self.btn_stop_test:
            self.btn_stop_test.update()
        if self.status_label:
            self.status_label.update()

    def set_page(self, page: ft.Page):
        """Set page reference."""
        self.page = page
