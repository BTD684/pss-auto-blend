"""Feature Test tab: Manual testing of individual bot functions for debugging."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QPushButton,
    QLabel,
    QComboBox,
    QTextEdit,
    QMessageBox,
    QSpinBox,
)

if TYPE_CHECKING:
    from config_manager import ConfigManager

from core.vision import (
    capture_client,
    find_template_matches,
    read_roi_text,
    normalize_ocr_text,
    parse_fraction,
    parse_int,
    tap_on_template,
)
from core.win_input import find_window, click_rel


class FeatureTestTab(QWidget):
    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.config_manager = config_manager
        self.main_window = None  # Set by MainWindow after init

        layout = QVBoxLayout(self)

        # Account & Login Group
        account_group = QGroupBox("Account & Login")
        account_layout = QVBoxLayout()
        account_group.setLayout(account_layout)

        account_controls = QHBoxLayout()
        account_controls.addWidget(QLabel("Account:"))
        self.combo_account = QComboBox()
        self._refresh_account_list()
        account_controls.addWidget(self.combo_account)

        self.btn_login_test = QPushButton("🔐 Login Account")
        self.btn_login_test.setStyleSheet(self._get_button_style("#4ADE80"))
        self.btn_login_test.clicked.connect(self._on_login_test)
        account_controls.addWidget(self.btn_login_test)

        self.btn_read_draw_count = QPushButton("📊 Read Draw Count")
        self.btn_read_draw_count.setStyleSheet(self._get_button_style("#38BDF8"))
        self.btn_read_draw_count.clicked.connect(self._on_read_draw_count)
        account_controls.addWidget(self.btn_read_draw_count)

        account_controls.addStretch()
        account_layout.addLayout(account_controls)

        layout.addWidget(account_group)

        # Vision & Template Group
        vision_group = QGroupBox("Vision & Template")
        vision_layout = QVBoxLayout()
        vision_group.setLayout(vision_layout)

        vision_controls = QHBoxLayout()

        self.btn_test_template = QPushButton("🔍 Test Template Match")
        self.btn_test_template.setStyleSheet(self._get_button_style("#38BDF8"))
        self.btn_test_template.clicked.connect(self._on_test_template)
        vision_controls.addWidget(self.btn_test_template)

        self.btn_tap_template = QPushButton("👆 Tap Template")
        self.btn_tap_template.setStyleSheet(self._get_button_style("#60A5FA"))
        self.btn_tap_template.clicked.connect(self._on_tap_template)
        vision_controls.addWidget(self.btn_tap_template)

        self.btn_test_roi_ocr = QPushButton("📖 Test ROI OCR")
        self.btn_test_roi_ocr.setStyleSheet(self._get_button_style("#38BDF8"))
        self.btn_test_roi_ocr.clicked.connect(self._on_test_roi_ocr)
        vision_controls.addWidget(self.btn_test_roi_ocr)

        vision_controls.addStretch()
        vision_layout.addLayout(vision_controls)

        layout.addWidget(vision_group)

        # Popup & Readiness Checks Group
        popup_group = QGroupBox("Popup & Readiness Checks")
        popup_layout = QVBoxLayout()
        popup_group.setLayout(popup_layout)

        popup_controls = QHBoxLayout()

        self.btn_check_crew_hire = QPushButton("🎯 Check Crew Hire Popup")
        self.btn_check_crew_hire.setStyleSheet(self._get_button_style("#FBBF24"))
        self.btn_check_crew_hire.clicked.connect(self._on_check_crew_hire)
        popup_controls.addWidget(self.btn_check_crew_hire)

        self.btn_check_insufficient = QPushButton("⚠️ Check Insufficient Gas")
        self.btn_check_insufficient.setStyleSheet(self._get_button_style("#F87171"))
        self.btn_check_insufficient.clicked.connect(self._on_check_insufficient)
        popup_controls.addWidget(self.btn_check_insufficient)

        self.btn_check_blend_ready = QPushButton("🧬 Check Blend Ready")
        self.btn_check_blend_ready.setStyleSheet(self._get_button_style("#4ADE80"))
        self.btn_check_blend_ready.clicked.connect(self._on_check_blend_ready)
        popup_controls.addWidget(self.btn_check_blend_ready)

        popup_controls.addStretch()
        popup_layout.addLayout(popup_controls)

        layout.addWidget(popup_group)

        # Isolated Bot Actions Group
        actions_group = QGroupBox("Isolated Bot Actions")
        actions_layout = QVBoxLayout()
        actions_group.setLayout(actions_layout)

        actions_row1 = QHBoxLayout()

        self.btn_collect_resource = QPushButton("⛏️ Collect Resource")
        self.btn_collect_resource.setStyleSheet(self._get_button_style("#4ADE80"))
        self.btn_collect_resource.clicked.connect(self._on_collect_resource)
        actions_row1.addWidget(self.btn_collect_resource)

        self.btn_single_draw = QPushButton("🎲 Single Gas Draw")
        self.btn_single_draw.setStyleSheet(self._get_button_style("#60A5FA"))
        self.btn_single_draw.clicked.connect(self._on_single_draw)
        actions_row1.addWidget(self.btn_single_draw)

        self.btn_open_bio = QPushButton("🧬 Open Bio Room")
        self.btn_open_bio.setStyleSheet(self._get_button_style("#38BDF8"))
        self.btn_open_bio.clicked.connect(self._on_open_bio)
        actions_row1.addWidget(self.btn_open_bio)

        actions_row1.addStretch()
        actions_layout.addLayout(actions_row1)

        actions_row2 = QHBoxLayout()

        self.btn_check_blend = QPushButton("✅ Check Blend Button")
        self.btn_check_blend.setStyleSheet(self._get_button_style("#FBBF24"))
        self.btn_check_blend.clicked.connect(self._on_check_blend_button)
        actions_row2.addWidget(self.btn_check_blend)

        self.btn_cycle_rarity = QPushButton("🔄 Cycle Rarity")
        self.btn_cycle_rarity.setStyleSheet(self._get_button_style("#94A3B8"))
        self.btn_cycle_rarity.clicked.connect(self._on_cycle_rarity)
        actions_row2.addWidget(self.btn_cycle_rarity)

        self.btn_manufacture_item = QPushButton("🏭 Manufacture Item")
        self.btn_manufacture_item.setStyleSheet(self._get_button_style("#60A5FA"))
        self.btn_manufacture_item.clicked.connect(self._on_manufacture_item)
        actions_row2.addWidget(self.btn_manufacture_item)

        actions_row2.addStretch()
        actions_layout.addLayout(actions_row2)

        layout.addWidget(actions_group)

        # Live Log
        log_label = QLabel("Live Log")
        log_label.setStyleSheet("""
            QLabel {
                color: #F1F5F9;
                font-weight: bold;
                font-size: 12px;
                padding: 6px;
                background-color: #1E293B;
                border: 1px solid #334155;
                border-radius: 4px;
            }
        """)
        layout.addWidget(log_label)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(250)
        self.log_text.setStyleSheet("""
            QTextEdit {
                background-color: #1E293B;
                color: #F1F5F9;
                font-family: Consolas, monospace;
                font-size: 11px;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 8px;
            }
        """)
        layout.addWidget(self.log_text)

    def _get_button_style(self, bg_color: str) -> str:
        """Generate button stylesheet with given background color."""
        # Calculate lighter hover color (simple hex brightening)
        hover_color = self._lighten_color(bg_color)
        return f"""
            QPushButton {{
                background-color: {bg_color};
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {hover_color};
            }}
            QPushButton:disabled {{
                background-color: #2D3748;
                color: #64748B;
            }}
        """

    def _lighten_color(self, hex_color: str) -> str:
        """Lighten hex color by ~10% for hover state."""
        # Remove # if present
        hex_color = hex_color.lstrip('#')

        # Parse RGB
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)

        # Lighten by adding 20 to each channel (capped at 255)
        r = min(255, r + 20)
        g = min(255, g + 20)
        b = min(255, b + 20)

        return f"#{r:02X}{g:02X}{b:02X}"

    def _refresh_account_list(self):
        """Refresh account combo box."""
        self.combo_account.clear()
        for acc in self.config_manager.config.accounts:
            status = "✅" if acc.enabled else "❌"
            self.combo_account.addItem(f"{status} {acc.name}")

    def _get_selected_account(self):
        """Get currently selected account."""
        idx = self.combo_account.currentIndex()
        if idx < 0 or idx >= len(self.config_manager.config.accounts):
            return None
        return self.config_manager.config.accounts[idx]

    def _log(self, message: str):
        """Log to local text edit and main window."""
        self.log_text.append(message)
        if self.main_window and hasattr(self.main_window, '_on_log'):
            self.main_window._on_log(message)

    @Slot()
    def _on_login_test(self):
        """Test login for selected account."""
        account = self._get_selected_account()
        if not account:
            QMessageBox.warning(self, "No Account", "Select an account first.")
            return

        self._log(f"\n🔐 Testing login: {account.name}")
        self._log(f"   Email: {account.email}")
        self._log(f"   Password: {'*' * len(account.get_decrypted_password())}")
        self._log("   Use Accounts tab per-row Login button for full login test.")

    @Slot()
    def _on_read_draw_count(self):
        """Read and parse draw count ROI."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            roi = self.config_manager.config.rois.get("roi_draw_count")
            if not roi:
                self._log("❌ roi_draw_count not configured")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            text = read_roi_text(roi, image_bgr=img)
            normalized = normalize_ocr_text(text)
            fraction = parse_fraction(normalized)

            self._log(f"\n📊 Draw Count Test:")
            self._log(f"   Raw OCR: '{text}'")
            self._log(f"   Normalized: '{normalized}'")
            if fraction:
                current, total = fraction
                remaining = total - current
                self._log(f"   ✅ Parsed: {current}/{total} (remaining: {remaining})")
            else:
                self._log(f"   ⚠️ Failed to parse fraction")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_test_template(self):
        """Test template matching for all templates."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            threshold = self.config_manager.config.settings.template_threshold

            self._log(f"\n🔍 Template Matching Test (threshold={threshold:.2f}):")

            templates = ["mineral_icon.png", "gas_icon.png", "bio_room.png"]
            for template_name in templates:
                template_path = Path("assets/templates") / template_name
                if not template_path.exists():
                    self._log(f"   ⚠️ {template_name}: Not found")
                    continue

                matches = find_template_matches(
                    template_path, threshold=threshold, image_bgr=img
                )
                self._log(f"   {template_name}: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:3]):
                    self._log(f"      #{i+1}: ({x}, {y}) score={score:.3f}")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_tap_template(self):
        """Tap on bio_room template."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            template_path = Path("assets/templates/bio_room.png")
            if not template_path.exists():
                self._log("❌ bio_room.png not found")
                return

            self._log(f"\n👆 Tap Template Test: bio_room.png")
            success, center = tap_on_template(
                template_path,
                threshold=self.config_manager.config.settings.template_threshold,
                hwnd=hwnd,
                title=self.config_manager.config.settings.window_title,
            )

            if success:
                self._log(f"   ✅ Clicked at {center}")
            else:
                self._log(f"   ❌ Template not found or click failed")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_test_roi_ocr(self):
        """Test OCR on all configured ROIs."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            self._log(f"\n📖 ROI OCR Test:")
            for roi_key, roi_obj in self.config_manager.config.rois.items():
                try:
                    text = read_roi_text(roi_obj, image_bgr=img)
                    normalized = normalize_ocr_text(text)
                    self._log(f"   {roi_key}: '{text}' → '{normalized}'")
                except Exception as e:
                    self._log(f"   {roi_key}: ❌ {e}")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_check_crew_hire(self):
        """Check for Crew Hire popup."""
        self._log("\n🎯 Crew Hire Popup Check: Not yet implemented")
        self._log("   Would check roi_insufficient_msg for crew hire text")

    @Slot()
    def _on_check_insufficient(self):
        """Check for Insufficient Gas popup."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            roi = self.config_manager.config.rois.get("roi_insufficient_msg")
            if not roi:
                self._log("❌ roi_insufficient_msg not configured")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            text = read_roi_text(roi, image_bgr=img)
            normalized = normalize_ocr_text(text)

            self._log(f"\n⚠️ Insufficient Gas Check:")
            self._log(f"   Raw: '{text}'")
            self._log(f"   Normalized: '{normalized}'")

            keywords = ["insufficient", "not enough", "gas"]
            if any(kw in normalized.lower() for kw in keywords):
                self._log(f"   ✅ Insufficient gas popup detected")
            else:
                self._log(f"   ❌ No insufficient gas popup")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_check_blend_ready(self):
        """Check blend button color (active/empty)."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            pt_active = self.config_manager.config.points.get("btn_blend")
            pt_empty = self.config_manager.config.points.get("btn_blend_empty")

            if not pt_active or not pt_empty:
                self._log("❌ btn_blend or btn_blend_empty not configured")
                return

            from core.vision import is_color_match
            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            tolerance = self.config_manager.config.settings.color_tolerance

            is_active = is_color_match(pt_active.x, pt_active.y, pt_active.rgb, tolerance=tolerance, image_bgr=img)
            is_empty = is_color_match(pt_empty.x, pt_empty.y, pt_empty.rgb, tolerance=tolerance, image_bgr=img)

            self._log(f"\n🧬 Blend Button Check:")
            self._log(f"   Active (bright cyan): {'✅ YES' if is_active else '❌ NO'}")
            self._log(f"   Empty (dim grey): {'✅ YES' if is_empty else '❌ NO'}")

            if is_active:
                self._log(f"   → Crew available for blending")
            elif is_empty:
                self._log(f"   → No crew at this rarity")
            else:
                self._log(f"   → Uncertain state")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_collect_resource(self):
        """Test resource collection."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            threshold = self.config_manager.config.settings.template_threshold

            mineral_matches = find_template_matches(
                Path("assets/templates/mineral_icon.png"), threshold=threshold, image_bgr=img
            )
            gas_matches = find_template_matches(
                Path("assets/templates/gas_icon.png"), threshold=threshold, image_bgr=img
            )

            self._log(f"\n⛏️ Collect Resource Test:")
            self._log(f"   Found {len(mineral_matches)} mineral + {len(gas_matches)} gas icons")

            for i, (x, y, score) in enumerate(mineral_matches[:3]):
                self._log(f"   Mineral #{i+1}: ({x}, {y}) score={score:.3f}")
            for i, (x, y, score) in enumerate(gas_matches[:3]):
                self._log(f"   Gas #{i+1}: ({x}, {y}) score={score:.3f}")

            self._log(f"   Use F8 to stop if needed")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_single_draw(self):
        """Test single Gas Draw flow."""
        self._log("\n🎲 Single Gas Draw Test:")
        self._log("   Would click btn_shop -> btn_crew_draw -> btn_draw_gas")
        self._log("   Then poll-click btn_accept_crew until dialog clears")
        self._log("   Use Dashboard's bot controls for full draw testing")

    @Slot()
    def _on_open_bio(self):
        """Test opening Bio Room."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            account = self._get_selected_account()
            if not account:
                self._log("⚠️ No account selected, using global Bio template")

            self._log(f"\n🧬 Open Bio Room Test:")

            # Try template first
            bio_template = Path(self.config_manager.config.settings.bio_template_path)
            if bio_template.exists():
                success, center = tap_on_template(
                    bio_template,
                    threshold=self.config_manager.config.settings.template_threshold,
                    hwnd=hwnd,
                    title=self.config_manager.config.settings.window_title,
                )
                if success:
                    self._log(f"   ✅ Clicked Bio via template at {center}")
                    return
                else:
                    self._log(f"   ⚠️ Template not found, trying fallback")

            # Try per-account coordinates
            if account and account.btn_bio_x > 0 and account.btn_bio_y > 0:
                self._log(f"   Using {account.name}'s btn_bio: ({account.btn_bio_x}, {account.btn_bio_y})")
                from core.win_input import get_client_rect_screen
                rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                scale_x = rect.width / account.btn_bio_ref_w if account.btn_bio_ref_w > 0 else 1.0
                scale_y = rect.height / account.btn_bio_ref_h if account.btn_bio_ref_h > 0 else 1.0
                scaled_x = int(account.btn_bio_x * scale_x)
                scaled_y = int(account.btn_bio_y * scale_y)
                click_rel(scaled_x, scaled_y, hwnd=hwnd, title=self.config_manager.config.settings.window_title, delay=0.3)
                self._log(f"   ✅ Clicked scaled Bio at ({scaled_x}, {scaled_y})")
            else:
                self._log(f"   ❌ No Bio coordinates configured")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_check_blend_button(self):
        """Check blend button state."""
        self._on_check_blend_ready()

    @Slot()
    def _on_cycle_rarity(self):
        """Test cycling rarity button."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            pt = self.config_manager.config.points.get("btn_rarity")
            if not pt:
                self._log("❌ btn_rarity not configured")
                return

            from core.win_input import get_client_rect_screen
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
            scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0
            scaled_x = int(pt.x * scale_x)
            scaled_y = int(pt.y * scale_y)

            self._log(f"\n🔄 Cycle Rarity Test:")
            self._log(f"   Clicking btn_rarity at ({scaled_x}, {scaled_y})")
            click_rel(scaled_x, scaled_y, hwnd=hwnd, title=self.config_manager.config.settings.window_title, delay=0.2)
            self._log(f"   ✅ Rarity cycled")

        except Exception as e:
            self._log(f"❌ Error: {e}")

    @Slot()
    def _on_manufacture_item(self):
        """Test manufacturing an item."""
        account = self._get_selected_account()
        if not account:
            QMessageBox.warning(self, "No Account", "Select an account first.")
            return

        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            item_key = f"item_{account.preferred_consumable.lower()}"
            pt = self.config_manager.config.points.get(item_key)
            if not pt:
                self._log(f"❌ {item_key} not configured")
                return

            from core.win_input import get_client_rect_screen
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
            scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0
            scaled_x = int(pt.x * scale_x)
            scaled_y = int(pt.y * scale_y)

            self._log(f"\n🏭 Manufacture Item Test:")
            self._log(f"   Item: {account.preferred_consumable} ({item_key})")
            self._log(f"   Clicking at ({scaled_x}, {scaled_y})")
            click_rel(scaled_x, scaled_y, hwnd=hwnd, title=self.config_manager.config.settings.window_title, delay=0.3)
            self._log(f"   ✅ Item clicked")
            self._log(f"   Would then poll-click btn_confirm_manufacture")

        except Exception as e:
            self._log(f"❌ Error: {e}")
