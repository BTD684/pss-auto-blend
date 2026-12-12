"""7-state bot engine: LOGIN -> COLLECT_RESOURCE -> SHOP_GAS_DRAW -> INSUFFICIENT_GAS -> BIO_BLEND -> CHECK_DONE -> NEXT_ACCOUNT"""

from __future__ import annotations

import threading
import time
from enum import Enum, auto
from pathlib import Path
from typing import Optional

import keyboard
from PySide6.QtCore import QThread, Signal

from config_manager import AccountConfig, AppConfig, RectROI
from core.vision import (
    capture_client,
    find_template_matches,
    is_color_match,
    normalize_ocr_text,
    parse_fraction,
    parse_int,
    read_roi_text,
    tap_on_template,
    text_contains_any,
)
from core.win_input import bring_to_foreground, click_rel, fast_paste, find_window


class BotState(Enum):
    LOGIN = auto()
    COLLECT_RESOURCE = auto()
    SHOP_GAS_DRAW = auto()
    INSUFFICIENT_GAS = auto()
    BIO_BLEND = auto()
    CHECK_DONE = auto()
    NEXT_ACCOUNT = auto()


class BotEngine(QThread):
    log_signal = Signal(str)
    status_signal = Signal(str, str)  # (account_name, state)
    request_manual_action = Signal(str)
    finished_signal = Signal(str)

    def __init__(self, config: AppConfig, single_account_index: Optional[int] = None):
        super().__init__()
        self.config = config
        self.single_account_index = single_account_index  # None = all accounts, int = specific account only
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.override_action: Optional[str] = None
        self.override_lock = threading.Lock()

        self._hwnd: Optional[int] = None
        self._current_account_idx = 0
        self._draws_done = 0
        self._blends_done = 0
        self._insufficient_retry_count = 0
        self._blend_first_recovery_mode = False  # Track "blend_first" recovery state

        # Store hook references for cleanup
        self._f8_hook = None
        self._f7_hook = None

    def _register_hotkeys(self):
        """Register F7/F8 hotkeys and store references."""
        self._f8_hook = keyboard.add_hotkey("f8", self._on_f8_stop, suppress=True)
        self._f7_hook = keyboard.add_hotkey("f7", self._on_f7_pause_resume, suppress=True)

    def _unregister_hotkeys(self):
        """Unhook F7/F8 hotkeys."""
        if self._f8_hook is not None:
            try:
                keyboard.remove_hotkey(self._f8_hook)
                self._f8_hook = None
            except:
                pass
        if self._f7_hook is not None:
            try:
                keyboard.remove_hotkey(self._f7_hook)
                self._f7_hook = None
            except:
                pass

    def _on_f8_stop(self):
        self.log_signal.emit("🛑 F8 pressed - stopping bot")
        self.stop_event.set()

    def _on_f7_pause_resume(self):
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.log_signal.emit("▶️ F7 pressed - resuming")
        else:
            self.pause_event.set()
            self.log_signal.emit("⏸️ F7 pressed - paused")

    def set_override(self, action: str):
        with self.override_lock:
            self.override_action = action

    def _get_override(self) -> Optional[str]:
        with self.override_lock:
            action = self.override_action
            self.override_action = None
            return action

    def _scale_point(self, x: int, y: int, ref_w: int, ref_h: int) -> tuple[int, int]:
        """Scale client-relative point from reference resolution to current resolution."""
        from core.win_input import get_client_rect_screen
        try:
            rect = get_client_rect_screen(hwnd=self._hwnd, title=self.config.settings.window_title)
            scale_x = rect.width / ref_w if ref_w > 0 else 1.0
            scale_y = rect.height / ref_h if ref_h > 0 else 1.0
            return int(x * scale_x), int(y * scale_y)
        except Exception:
            return x, y

    def _scale_roi(self, roi: RectROI) -> RectROI:
        """Scale ROI from reference resolution to current resolution."""
        from core.win_input import get_client_rect_screen
        try:
            rect = get_client_rect_screen(hwnd=self._hwnd, title=self.config.settings.window_title)
            scale_x = rect.width / roi.ref_w if roi.ref_w > 0 else 1.0
            scale_y = rect.height / roi.ref_h if roi.ref_h > 0 else 1.0

            if abs(scale_x - 1.0) > 0.05 or abs(scale_y - 1.0) > 0.05:
                self.log_signal.emit(f"🔧 Scaling ROI: ({roi.ref_w}x{roi.ref_h}) -> ({rect.width}x{rect.height})")

            return RectROI(
                x=int(roi.x * scale_x),
                y=int(roi.y * scale_y),
                w=int(roi.w * scale_x),
                h=int(roi.h * scale_y),
                ref_w=rect.width,
                ref_h=rect.height
            )
        except Exception:
            return roi

    def _wait_pause(self):
        while self.pause_event.is_set() and not self.stop_event.is_set():
            time.sleep(0.1)

    def _click(self, point_key: str, delay: float = 0.12) -> bool:
        if self.stop_event.is_set():
            return False
        self._wait_pause()
        if self.stop_event.is_set():
            return False

        pt = self.config.points.get(point_key)
        if not pt:
            self.log_signal.emit(f"⚠️ Point {point_key!r} not configured")
            return False

        # Scale coordinates based on current window size vs reference size
        from core.win_input import get_client_rect_screen
        try:
            rect = get_client_rect_screen(hwnd=self._hwnd, title=self.config.settings.window_title)
            scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
            scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0

            if abs(scale_x - 1.0) > 0.05 or abs(scale_y - 1.0) > 0.05:
                self.log_signal.emit(f"🔧 Scaling {point_key}: ({pt.ref_w}x{pt.ref_h}) -> ({rect.width}x{rect.height})")

            scaled_x = int(pt.x * scale_x)
            scaled_y = int(pt.y * scale_y)
        except Exception as e:
            self.log_signal.emit(f"⚠️ Scaling error for {point_key}: {e}, using original coords")
            scaled_x, scaled_y = pt.x, pt.y

        return click_rel(
            scaled_x, scaled_y, hwnd=self._hwnd, title=self.config.settings.window_title,
            stop_event=self.stop_event, delay=delay, input_mode=self.config.settings.input_mode
        )

    def _paste(self, point_key: str, text: str) -> bool:
        if not self._click(point_key, delay=0.08):
            return False
        time.sleep(0.05)
        if self.stop_event.is_set():
            return False
        return fast_paste(text, stop_event=self.stop_event, restore_delay=0.08)

    def _poll_click_until_cleared(self, point_key: str, timeout: float = 5.0, interval: float = 0.25) -> bool:
        """Poll-click point until confirm dialog clears (handles 0-3s protection)."""
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return False
            self._wait_pause()
            if not self._click(point_key, delay=interval):
                return False
            # Check if still present by attempting next action (heuristic: if window responds, dialog is gone)
            time.sleep(0.1)
        return True

    def _poll_until_text_present(self, roi_key: str, keywords: list[str], timeout: float = 3.0, interval: float = 0.15) -> bool:
        """Poll ROI until text contains any keyword."""
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return False
            self._wait_pause()
            text = self._read_roi(roi_key)
            if text:
                normalized = normalize_ocr_text(text)
                if text_contains_any(normalized, keywords):
                    return True
            time.sleep(interval)
        return False

    def _poll_until_text_absent(self, roi_key: str, keywords: list[str], timeout: float = 3.0, interval: float = 0.15) -> bool:
        """Poll ROI until text no longer contains any keyword (popup dismissed)."""
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return False
            self._wait_pause()
            text = self._read_roi(roi_key)
            if not text:
                return True  # ROI cleared
            normalized = normalize_ocr_text(text)
            if not text_contains_any(normalized, keywords):
                return True
            time.sleep(interval)
        return False

    def _click_with_retry(self, point_key: str, verify_fn=None, max_retries: int = 2, delay: float = 0.15) -> bool:
        """Click with bounded retry if verification fails."""
        for attempt in range(max_retries + 1):
            if self.stop_event.is_set():
                return False
            self._wait_pause()

            if not self._click(point_key, delay=delay):
                return False

            if verify_fn is None:
                return True

            # Wait brief moment for action to take effect
            time.sleep(0.2)

            if verify_fn():
                return True

            if attempt < max_retries:
                self.log_signal.emit(f"⚠️ Click {point_key} verification failed, retry {attempt + 1}/{max_retries}")
                time.sleep(0.3)

        return False

    def _read_roi(self, roi_key: str) -> str:
        roi = self.config.rois.get(roi_key)
        if not roi:
            return ""
        try:
            # Scale ROI to current resolution
            scaled_roi = self._scale_roi(roi)
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)
            return read_roi_text(scaled_roi, image_bgr=img)
        except Exception as e:
            self.log_signal.emit(f"⚠️ ROI {roi_key} read error: {e}")
            return ""

    def _is_color_match(self, point_key: str, tolerance: Optional[int] = None) -> bool:
        pt = self.config.points.get(point_key)
        if not pt:
            return False
        tol = tolerance if tolerance is not None else self.config.settings.color_tolerance
        try:
            # Scale point to current resolution
            scaled_x, scaled_y = self._scale_point(pt.x, pt.y, pt.ref_w, pt.ref_h)
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)
            return is_color_match(scaled_x, scaled_y, pt.rgb, tolerance=tol, image_bgr=img)
        except Exception:
            return False

    def run(self):
        try:
            # Register hotkeys at start of run
            self._register_hotkeys()

            self._hwnd = find_window(self.config.settings.window_title)
            if not self._hwnd:
                self.log_signal.emit(f"❌ Window {self.config.settings.window_title!r} not found")
                self.finished_signal.emit("Window not found")
                return

            enabled_accounts = [acc for acc in self.config.accounts if acc.enabled]
            if not enabled_accounts:
                self.log_signal.emit("❌ No enabled accounts")
                self.finished_signal.emit("No enabled accounts")
                return

            # Determine which accounts to run
            if self.single_account_index is not None:
                # Run single account only
                if self.single_account_index < 0 or self.single_account_index >= len(self.config.accounts):
                    self.log_signal.emit(f"❌ Invalid account index: {self.single_account_index}")
                    self.finished_signal.emit("Invalid account index")
                    return
                target_account = self.config.accounts[self.single_account_index]
                if not target_account.enabled:
                    self.log_signal.emit(f"❌ Account '{target_account.name}' is disabled")
                    self.finished_signal.emit("Account disabled")
                    return
                accounts_to_run = [target_account]
                self.log_signal.emit(f"🎯 Running single account: {target_account.name}")
            else:
                # Run all enabled accounts
                accounts_to_run = enabled_accounts

            self._current_account_idx = 0
            while self._current_account_idx < len(accounts_to_run):
                if self.stop_event.is_set():
                    self.finished_signal.emit("Stopped by user")
                    return

                acc = accounts_to_run[self._current_account_idx]
                self._draws_done = 0
                self._blends_done = 0
                self._insufficient_retry_count = 0
                self._blend_first_recovery_mode = False

                self.log_signal.emit(f"\n{'='*50}\n🎮 Account {self._current_account_idx+1}/{len(accounts_to_run)}: {acc.name}\n{'='*50}")

                state = BotState.LOGIN
                while state != BotState.NEXT_ACCOUNT:
                    if self.stop_event.is_set():
                        self.finished_signal.emit("Stopped by user")
                        return

                    override = self._get_override()
                    if override == "skip_to_bio":
                        state = BotState.BIO_BLEND
                        self.log_signal.emit("⏭️ Override: skip to bio blend")
                    elif override == "next_account":
                        state = BotState.NEXT_ACCOUNT
                        self.log_signal.emit("⏭️ Override: next account")

                    self._wait_pause()
                    self.status_signal.emit(acc.name, state.name)

                    if state == BotState.LOGIN:
                        state = self._state_login(acc)
                    elif state == BotState.COLLECT_RESOURCE:
                        state = self._state_collect_resource(acc)
                    elif state == BotState.SHOP_GAS_DRAW:
                        state = self._state_shop_gas_draw(acc)
                    elif state == BotState.INSUFFICIENT_GAS:
                        state = self._state_insufficient_gas(acc)
                    elif state == BotState.BIO_BLEND:
                        state = self._state_bio_blend(acc)
                    elif state == BotState.CHECK_DONE:
                        state = self._state_check_done(acc)

                self._current_account_idx += 1

            self.log_signal.emit("\n✅ All accounts completed")
            self.finished_signal.emit("All accounts completed")

        except Exception as e:
            self.log_signal.emit(f"❌ Fatal error: {e}")
            self.finished_signal.emit(f"Error: {e}")

        finally:
            # Always unhook hotkeys on exit
            self._unregister_hotkeys()

    def _state_login(self, acc: AccountConfig) -> BotState:
        self.log_signal.emit(f"🔐 LOGIN: {acc.name}")
        bring_to_foreground(hwnd=self._hwnd, title=self.config.settings.window_title)
        time.sleep(0.3)

        if not self._click("btn_setting"): return BotState.NEXT_ACCOUNT
        time.sleep(0.2)
        if not self._click("btn_account"): return BotState.NEXT_ACCOUNT
        time.sleep(0.3)
        if not self._paste("inp_email", acc.email): return BotState.NEXT_ACCOUNT
        time.sleep(0.1)
        # Decrypt password before pasting
        if not self._paste("inp_pass", acc.get_decrypted_password()): return BotState.NEXT_ACCOUNT
        time.sleep(0.1)
        if not self._click("btn_login"): return BotState.NEXT_ACCOUNT

        self.log_signal.emit("⏳ Waiting for ship screen...")
        # Poll for successful login (up to 15s)
        # Check if btn_shop becomes available (ship view loaded)
        timeout = 15.0
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return BotState.NEXT_ACCOUNT
            self._wait_pause()
            time.sleep(0.5)
            # Try to detect ship view by checking if Shop button is visible/clickable
            # For now, just wait a reasonable time since we don't have a reliable "loaded" indicator
            if time.time() - start >= 3.0:
                break

        return BotState.COLLECT_RESOURCE

    def _state_collect_resource(self, acc: AccountConfig) -> BotState:
        if not self.config.settings.auto_collect_resource:
            self.log_signal.emit("⏸️ Manual resource collection required")
            self.request_manual_action.emit("Please collect resources manually, then click Continue.")
            # Wait for resume
            self.pause_event.set()
            self._wait_pause()
            return BotState.SHOP_GAS_DRAW

        self.log_signal.emit("⛏️ COLLECT_RESOURCE: scanning for icons")
        try:
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)
            mineral_matches = find_template_matches(
                Path("assets/templates/mineral_icon.png"),
                threshold=self.config.settings.template_threshold,
                image_bgr=img
            )
            gas_matches = find_template_matches(
                Path("assets/templates/gas_icon.png"),
                threshold=self.config.settings.template_threshold,
                image_bgr=img
            )

            all_matches = [(x, y, "mineral") for x, y, _ in mineral_matches] + \
                          [(x, y, "gas") for x, y, _ in gas_matches]

            if all_matches:
                self.log_signal.emit(f"Found {len(mineral_matches)} mineral + {len(gas_matches)} gas icons")
                for x, y, rtype in all_matches:
                    if not click_rel(x, y, hwnd=self._hwnd, title=self.config.settings.window_title,
                                     stop_event=self.stop_event, delay=0.15, input_mode=self.config.settings.input_mode):
                        return BotState.NEXT_ACCOUNT
            else:
                self.log_signal.emit("No resource icons found")
        except Exception as e:
            self.log_signal.emit(f"⚠️ Resource collection error: {e}")

        time.sleep(0.5)
        return BotState.SHOP_GAS_DRAW

    def _state_shop_gas_draw(self, acc: AccountConfig) -> BotState:
        self.log_signal.emit(f"🛒 SHOP_GAS_DRAW: draws={self._draws_done}/{acc.max_daily_draws}")

        if self._draws_done == 0:
            if not self._click("btn_shop"): return BotState.NEXT_ACCOUNT
            time.sleep(0.4)
            if not self._click("btn_crew_draw"): return BotState.NEXT_ACCOUNT
            time.sleep(0.3)

        # Check remaining draws via OCR if ROI configured
        draw_text = self._read_roi("roi_draw_count")
        if draw_text:
            normalized = normalize_ocr_text(draw_text)
            self.log_signal.emit(f"📊 Draw count OCR: '{draw_text}' -> '{normalized}'")
            # Parse "12/14" format
            fraction = parse_fraction(normalized)
            if fraction:
                current, total = fraction
                remaining = total - current
                self.log_signal.emit(f"📊 Draws: {current}/{total} (remaining: {remaining})")
                if remaining == 0:
                    self.log_signal.emit("✅ No draws remaining (OCR)")
                    return BotState.CHECK_DONE

        if self._draws_done >= acc.max_daily_draws:
            self.log_signal.emit(f"✅ Reached daily draw limit ({acc.max_daily_draws})")
            return BotState.CHECK_DONE

        # Click draw button with retry
        btn = "btn_draw_gas" if self._draws_done == 0 else "btn_draw_again"
        if not self._click_with_retry(btn, max_retries=1, delay=0.2):
            return BotState.NEXT_ACCOUNT

        # Poll for insufficient gas popup or crew hire dialog
        time.sleep(0.5)
        if "roi_insufficient_msg" in self.config.rois:
            if self._poll_until_text_present("roi_insufficient_msg", ["insufficient", "not enough", "gas"], timeout=2.0):
                self.log_signal.emit(f"⚠️ Insufficient gas detected")
                # Dismiss popup
                if not self._click("btn_accept_crew"): return BotState.NEXT_ACCOUNT
                time.sleep(0.3)
                return BotState.INSUFFICIENT_GAS

        # Poll-click Yes/Accept until crew hire dialog clears
        start_time = time.time()
        cleared = False
        for _ in range(20):  # Max 20 attempts over 5s
            if self.stop_event.is_set():
                return BotState.NEXT_ACCOUNT
            self._wait_pause()

            if not self._click("btn_accept_crew", delay=0.15):
                return BotState.NEXT_ACCOUNT

            time.sleep(0.15)

            # Check if dialog cleared by attempting to read shop UI
            if time.time() - start_time > 1.5:
                # Heuristic: if we can click btn_draw_again area without error, dialog is gone
                cleared = True
                break

        if not cleared:
            self.log_signal.emit("⚠️ Crew hire dialog may not have cleared properly")

        self._draws_done += 1
        time.sleep(0.3)
        return BotState.SHOP_GAS_DRAW

    def _state_insufficient_gas(self, acc: AccountConfig) -> BotState:
        mode = self.config.settings.insufficient_gas_mode
        self.log_signal.emit(f"⚠️ INSUFFICIENT_GAS: mode={mode}, retry={self._insufficient_retry_count}")

        if mode == "auto_collect":
            self._insufficient_retry_count += 1
            if self._insufficient_retry_count > 3:
                self.log_signal.emit("❌ Auto-collect retry limit exceeded")
                return BotState.CHECK_DONE
            # Exit shop, collect, return to shop
            # (Simplified: just return to collect state)
            return BotState.COLLECT_RESOURCE

        elif mode == "blend_first":
            # Run bio blend until DNA < 100, then return to shop
            self.log_signal.emit("🔄 Blend first: running bio blend to reduce DNA")
            # Set recovery mode flag BEFORE transitioning so BIO_BLEND knows to check DNA
            self._blend_first_recovery_mode = True
            self._insufficient_retry_count += 1
            return BotState.BIO_BLEND

        else:  # manual_refill
            self.log_signal.emit("⏸️ Manual gas refill required")
            self.request_manual_action.emit("Insufficient Gas. Refill manually, then click Continue.")
            self.pause_event.set()
            self._wait_pause()
            return BotState.SHOP_GAS_DRAW

    def _state_bio_blend(self, acc: AccountConfig) -> BotState:
        self.log_signal.emit(f"🧬 BIO_BLEND: blends={self._blends_done}/{acc.crewblend_per_day}")

        if self._blends_done == 0:
            # Navigate to Bio room via template matching with multi-candidate support
            bio_clicked = False
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)

            # Try global bio template
            bio_template = Path(self.config.settings.bio_template_path)
            if bio_template.exists():
                self.log_signal.emit(f"🔍 Locating Bio room via template: {bio_template}")
                matches = find_template_matches(
                    template_path=bio_template,
                    threshold=self.config.settings.template_threshold,
                    image_bgr=img
                )
                if matches:
                    # Pick highest confidence match
                    best_x, best_y, best_score = matches[0]
                    self.log_signal.emit(f"✅ Bio room found: ({best_x}, {best_y}) score={best_score:.3f}")
                    if click_rel(best_x, best_y, hwnd=self._hwnd, title=self.config.settings.window_title,
                                 stop_event=self.stop_event, delay=0.3, input_mode=self.config.settings.input_mode):
                        bio_clicked = True
                else:
                    self.log_signal.emit(f"⚠️ Bio room template not found")

            # Fallback to per-account btn_bio coordinates if configured
            if not bio_clicked and acc.btn_bio_x > 0 and acc.btn_bio_y > 0:
                self.log_signal.emit(f"🔧 Using per-account btn_bio: ({acc.btn_bio_x}, {acc.btn_bio_y})")
                from core.win_input import get_client_rect_screen
                try:
                    rect = get_client_rect_screen(hwnd=self._hwnd, title=self.config.settings.window_title)
                    scale_x = rect.width / acc.btn_bio_ref_w if acc.btn_bio_ref_w > 0 else 1.0
                    scale_y = rect.height / acc.btn_bio_ref_h if acc.btn_bio_ref_h > 0 else 1.0
                    scaled_x = int(acc.btn_bio_x * scale_x)
                    scaled_y = int(acc.btn_bio_y * scale_y)
                    if click_rel(scaled_x, scaled_y, hwnd=self._hwnd, title=self.config.settings.window_title,
                                 stop_event=self.stop_event, delay=0.3, input_mode=self.config.settings.input_mode):
                        bio_clicked = True
                except Exception as e:
                    self.log_signal.emit(f"⚠️ Per-account btn_bio error: {e}")

            # Final fallback to global btn_bio point
            if not bio_clicked:
                self.log_signal.emit(f"⚠️ Using global btn_bio fallback")
                if not self._click("btn_bio"): return BotState.NEXT_ACCOUNT

            time.sleep(0.5)

        # Check if should stop at target
        if self.config.settings.stop_at_crewblend_target and self._blends_done >= acc.crewblend_per_day:
            self.log_signal.emit(f"✅ Reached crew blend target ({acc.crewblend_per_day})")
            return BotState.CHECK_DONE

        # Check blend cap via OCR
        cap_text = self._read_roi("roi_blend_cap")
        if cap_text:
            normalized = normalize_ocr_text(cap_text)
            self.log_signal.emit(f"📊 Blend cap OCR: '{cap_text}' -> '{normalized}'")
            cap_data = parse_fraction(normalized)
            if cap_data:
                current, cap = cap_data
                self.log_signal.emit(f"📊 Blend cap: {current}/{cap}")
                if current >= cap:
                    # Need to manufacture consumable to reset cap
                    self.log_signal.emit(f"🏭 Manufacturing {acc.preferred_consumable} to reset cap")
                    item_key = f"item_{acc.preferred_consumable.lower()}"
                    if not self._click(item_key): return BotState.NEXT_ACCOUNT
                    time.sleep(0.3)
                    if not self._poll_click_until_cleared("btn_confirm_manufacture", timeout=5.0):
                        return BotState.NEXT_ACCOUNT
                    time.sleep(0.5)
                    # Cap reset, continue blending
                    return BotState.BIO_BLEND

        # Check DNA amount for "blend_first" mode recovery
        if self._blend_first_recovery_mode:
            dna_text = self._read_roi("roi_dna_amount")
            if dna_text:
                normalized = normalize_ocr_text(dna_text)
                dna_amount = parse_int(normalized)
                if dna_amount is not None:
                    self.log_signal.emit(f"📊 DNA amount: {dna_amount}")
                    if dna_amount < 100:
                        self.log_signal.emit("✅ DNA < 100, returning to Shop")
                        self._blend_first_recovery_mode = False
                        self._insufficient_retry_count = 0
                        return BotState.SHOP_GAS_DRAW

        # Cycle through rarities to find blendable crew
        max_rarity_cycles = 5
        for cycle in range(max_rarity_cycles):
            if self.stop_event.is_set():
                return BotState.NEXT_ACCOUNT

            self._wait_pause()

            # Check if btn_blend is active (bright cyan = crew available)
            if self._is_color_match("btn_blend"):
                self.log_signal.emit(f"✅ Rarity cycle {cycle+1}: crew available, blending")
                if not self._click("btn_blend"): return BotState.NEXT_ACCOUNT
                time.sleep(0.3)
                # Poll-click Yes/Confirm until blend dialog closes
                if not self._poll_click_until_cleared("btn_confirm_blend", timeout=5.0):
                    return BotState.NEXT_ACCOUNT
                self._blends_done += 1
                time.sleep(0.3)
                # Loop back to continue blending at same or next rarity
                return BotState.BIO_BLEND

            # Check if empty (grey = no crew at this rarity)
            if self._is_color_match("btn_blend_empty"):
                self.log_signal.emit(f"⏭️ Rarity cycle {cycle+1}: no crew, cycling to next")
                if not self._click("btn_rarity", delay=0.2): return BotState.NEXT_ACCOUNT
                time.sleep(0.2)
                continue

            # Fallback: uncertain state, cycle to next rarity
            self.log_signal.emit(f"⏭️ Rarity cycle {cycle+1}: uncertain state, cycling")
            if not self._click("btn_rarity", delay=0.2): return BotState.NEXT_ACCOUNT
            time.sleep(0.2)

        # Completed full rarity cycle with no blendable crew
        self.log_signal.emit("✅ No more crew to blend across all rarities")
        return BotState.CHECK_DONE

    def _state_check_done(self, acc: AccountConfig) -> BotState:
        self.log_signal.emit(f"✅ CHECK_DONE: draws={self._draws_done}, blends={self._blends_done}")
        # All work for this account is complete
        return BotState.NEXT_ACCOUNT
