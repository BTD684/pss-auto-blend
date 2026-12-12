"""Templates view: live preview, snapshot capture, interactive template cropping, testing."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

import flet as ft
import cv2
import numpy as np
from ui_flet.flet_compat import ElevatedButton, border_all, ImageFit

if TYPE_CHECKING:
    from config_manager import ConfigManager

from core.vision import capture_client, find_template_matches, read_roi_text
from core.win_input import find_window


class TemplatesView:
    def __init__(self, config_manager: ConfigManager, log_callback: Callable[[str], None]):
        self.config_manager = config_manager
        self.log = log_callback
        self.page: Optional[ft.Page] = None
        self.preview_running = False
        self.last_snapshot: Optional[np.ndarray] = None
        self.preview_image: Optional[ft.Image] = None
        self.btn_start_preview: Optional[ft.FilledButton] = None
        self.btn_stop_preview: Optional[ft.FilledButton] = None

    def build(self) -> ft.Container:
        """Build templates UI."""
        # Preview controls
        self.btn_start_preview = ft.FilledButton(
            "▶️ Start Preview",
            on_click=self._on_start_preview,
            bgcolor="#4ADE80",
            color="#12161F",
        )

        self.btn_stop_preview = ft.FilledButton(
            "⏹️ Stop Preview",
            on_click=self._on_stop_preview,
            bgcolor="#F87171",
            color="#12161F",
            disabled=True,
        )

        btn_snapshot = ft.FilledButton(
            "📷 Capture Snapshot",
            on_click=self._on_capture_snapshot,
            bgcolor="#38BDF8",
            color="#12161F",
        )

        preview_controls = ft.Row([self.btn_start_preview, self.btn_stop_preview, btn_snapshot], spacing=10)

        # Preview image
        self.preview_image = ft.Image(
            src="",
            width=800,
            height=450,
            fit="contain",
            border_radius=6,
        )

        preview_container = ft.Container(
            content=self.preview_image,
            bgcolor="#1A202C",
            border=border_all(2, "#2D3748"),
            border_radius=6,
            padding=10,
            alignment=ft.alignment.Alignment(0, 0),
        )

        preview_group = ft.Container(
            content=ft.Column([
                ft.Text("Live Preview", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                preview_controls,
                preview_container,
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
        )

        # Template cropping
        template_dropdown = ft.Dropdown(
            label="Template",
            options=[
                ft.dropdown.Option("mineral_icon.png"),
                ft.dropdown.Option("gas_icon.png"),
                ft.dropdown.Option("bio_room.png"),
            ],
            value="mineral_icon.png",
            width=200,
        )

        btn_crop_save = ft.FilledButton(
            "✂️ Crop & Save Template",
            on_click=lambda e: self._on_crop_save(template_dropdown.value),
            bgcolor="#4ADE80",
            color="#12161F",
        )

        crop_group = ft.Container(
            content=ft.Column([
                ft.Text("Template Cropping", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                ft.Row([template_dropdown, btn_crop_save], spacing=10),
                ft.Text(
                    "Capture a snapshot first, then click Crop & Save.\n"
                    "Note: Interactive drag-to-crop requires full window management (simplified in this Flet version).",
                    size=11, color="#94A3B8", italic=True,
                ),
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
        )

        # Testing
        btn_test_match = ft.FilledButton(
            "🔍 Test Template Matching",
            on_click=self._on_test_match,
            bgcolor="#38BDF8",
            color="#12161F",
        )

        btn_test_ocr = ft.FilledButton(
            "📖 Test ROI OCR",
            on_click=self._on_test_ocr,
            bgcolor="#38BDF8",
            color="#12161F",
        )

        test_group = ft.Container(
            content=ft.Column([
                ft.Text("Testing", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                ft.Row([btn_test_match, btn_test_ocr], spacing=10),
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
        )

        return ft.Container(
            content=ft.Column([
                preview_group,
                crop_group,
                test_group,
            ], spacing=10, expand=True, scroll=ft.ScrollMode.AUTO),
            expand=True,
        )

    def _on_start_preview(self, e):
        """Start live preview."""
        hwnd = find_window(self.config_manager.config.settings.window_title)
        if not hwnd:
            self.log("❌ Game window not found")
            return

        self.preview_running = True
        self.btn_start_preview.disabled = True
        self.btn_stop_preview.disabled = False
        self._update_buttons()

        # Run preview loop in background
        threading.Thread(target=self._preview_loop, daemon=True).start()

    def _on_stop_preview(self, e):
        """Stop live preview."""
        self.preview_running = False
        self.btn_start_preview.disabled = False
        self.btn_stop_preview.disabled = True
        self._update_buttons()

    def _preview_loop(self):
        """Background preview loop."""
        while self.preview_running:
            try:
                hwnd = find_window(self.config_manager.config.settings.window_title)
                if not hwnd:
                    self.log("❌ Game window lost")
                    break

                img_bgr = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                self._display_image(img_bgr)
                time.sleep(0.5)  # 2 FPS

            except Exception as e:
                self.log(f"❌ Preview error: {e}")
                break

        self._on_stop_preview(None)

    def _on_capture_snapshot(self, e):
        """Capture snapshot."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.log("❌ Game window not found")
                return

            self.last_snapshot = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            self._display_image(self.last_snapshot)
            self.log("✅ Snapshot captured")

        except Exception as e:
            self.log(f"❌ Capture failed: {e}")

    def _display_image(self, img_bgr: np.ndarray):
        """Convert BGR numpy array to base64 and display."""
        try:
            import base64
            from io import BytesIO

            # Convert BGR to RGB
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

            # Encode as PNG
            success, buffer = cv2.imencode('.png', img_rgb)
            if not success:
                return

            # Convert to base64
            img_base64 = base64.b64encode(buffer).decode('utf-8')
            self.preview_image.src_base64 = img_base64

            if self.page:
                self.preview_image.update()

        except Exception as e:
            self.log(f"❌ Display error: {e}")

    def _on_crop_save(self, template_name: str):
        """Save template (simplified: saves center crop)."""
        if self.last_snapshot is None:
            self.log("❌ Capture a snapshot first")
            return

        try:
            # Simplified: crop center 64x64 region as template
            h, w = self.last_snapshot.shape[:2]
            cx, cy = w // 2, h // 2
            crop_size = 64
            x1 = max(0, cx - crop_size // 2)
            y1 = max(0, cy - crop_size // 2)
            x2 = min(w, x1 + crop_size)
            y2 = min(h, y1 + crop_size)

            cropped = self.last_snapshot[y1:y2, x1:x2]

            # Save
            output_path = Path("assets/templates") / template_name
            output_path.parent.mkdir(parents=True, exist_ok=True)
            success = cv2.imwrite(str(output_path), cropped)

            if success:
                self.log(f"✅ Template saved: {output_path} ({cropped.shape[1]}x{cropped.shape[0]})")
                self.log(f"⚠️ Note: Saved center 64x64 crop. For precise selection, use interactive crop dialog in full app.")
            else:
                self.log(f"❌ Failed to save template")

        except Exception as e:
            self.log(f"❌ Crop error: {e}")

    def _on_test_match(self, e):
        """Test template matching."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            self.log("\n🔍 Testing template matching...")

            mineral_path = Path("assets/templates/mineral_icon.png")
            gas_path = Path("assets/templates/gas_icon.png")
            bio_path = Path("assets/templates/bio_room.png")

            if mineral_path.exists():
                matches = find_template_matches(
                    mineral_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self.log(f"  Mineral: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self.log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self.log("  ⚠️ mineral_icon.png not found")

            if gas_path.exists():
                matches = find_template_matches(
                    gas_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self.log(f"  Gas: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self.log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self.log("  ⚠️ gas_icon.png not found")

            if bio_path.exists():
                matches = find_template_matches(
                    bio_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self.log(f"  Bio Room: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self.log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self.log("  ⚠️ bio_room.png not found")

        except Exception as e:
            self.log(f"❌ Template match error: {e}")

    def _on_test_ocr(self, e):
        """Test ROI OCR."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            self.log("\n📖 Testing ROI OCR...")

            for roi_key, roi_obj in self.config_manager.config.rois.items():
                try:
                    text = read_roi_text(roi_obj, image_bgr=img)
                    self.log(f"  {roi_key}: '{text}'")
                except Exception as e:
                    self.log(f"  {roi_key}: ❌ {e}")

        except Exception as e:
            self.log(f"❌ OCR test error: {e}")

    def _update_buttons(self):
        """Refresh button states."""
        if self.btn_start_preview:
            self.btn_start_preview.update()
        if self.btn_stop_preview:
            self.btn_stop_preview.update()

    def set_page(self, page: ft.Page):
        """Set page reference."""
        self.page = page
