"""7-state bot engine adapted for Flet: callbacks instead of Qt Signals."""

from __future__ import annotations

import threading
import time
from enum import Enum, auto
from pathlib import Path
from typing import Optional, Callable

import keyboard

from config_manager import AccountConfig, AppConfig, RectROI
from core.vision import (
    capture_client,
    find_template_matches,
    is_color_match,
    normalize_ocr_text,
    parse_fraction,
    parse_int,
    read_roi_text,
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


class BotEngineFlet(threading.Thread):
    """Bot engine with callback-based notifications for Flet UI."""

    def __init__(
        self,
        config: AppConfig,
        single_account_index: Optional[int] = None,
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str, str], None]] = None,
        on_manual_action: Optional[Callable[[str], None]] = None,
        on_finished: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(daemon=True)
        self.config = config
        self.single_account_index = single_account_index
        self.on_log = on_log
        self.on_status = on_status
        self.on_manual_action = on_manual_action
        self.on_finished = on_finished

        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.override_action: Optional[str] = None
        self.override_lock = threading.Lock()

        self._hwnd: Optional[int] = None
        self._current_account_idx = 0
        self._draws_done = 0
        self._blends_done = 0
        self._insufficient_retry_count = 0

        keyboard.add_hotkey("f8", self._on_f8_stop, suppress=True)
        keyboard.add_hotkey("f7", self._on_f7_pause_resume, suppress=True)

    def _emit_log(self, message: str):
        if self.on_log:
            self.on_log(message)

    def _emit_status(self, account_name: str, state: str):
        if self.on_status:
            self.on_status(account_name, state)

    def _emit_manual_action(self, message: str):
        if self.on_manual_action:
            self.on_manual_action(message)

    def _emit_finished(self, reason: str):
        if self.on_finished:
            self.on_finished(reason)

    def _on_f8_stop(self):
        self._emit_log("🛑 F8 pressed - stopping bot")
        self.stop_event.set()

    def _on_f7_pause_resume(self):
        if self.pause_event.is_set():
            self.pause_event.clear()
            self._emit_log("▶️ F7 pressed - resuming")
        else:
            self.pause_event.set()
            self._emit_log("⏸️ F7 pressed - paused")

    def set_override(self, action: str):
        with self.override_lock:
            self.override_action = action

    def _get_override(self) -> Optional[str]:
        with self.override_lock:
            action = self.override_action
            self.override_action = None
            return action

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
            self._emit_log(f"⚠️ Point {point_key!r} not configured")
            return False

        return click_rel(
            pt.x, pt.y, hwnd=self._hwnd, title=self.config.settings.window_title,
            stop_event=self.stop_event, delay=delay
        )

    def _paste(self, point_key: str, text: str) -> bool:
        if not self._click(point_key, delay=0.08):
            return False
        time.sleep(0.05)
        if self.stop_event.is_set():
            return False
        return fast_paste(text, stop_event=self.stop_event, restore_delay=0.08)

    def _poll_click_until_cleared(self, point_key: str, timeout: float = 5.0, interval: float = 0.25) -> bool:
        """Poll-click point until confirm dialog clears."""
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return False
            self._wait_pause()
            if not self._click(point_key, delay=interval):
                return False
            time.sleep(0.1)
        return True

    def _read_roi(self, roi_key: str) -> str:
        roi = self.config.rois.get(roi_key)
        if not roi:
            return ""
        try:
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)
            return read_roi_text(roi, image_bgr=img)
        except Exception as e:
            self._emit_log(f"⚠️ ROI {roi_key} read error: {e}")
            return ""

    def _is_color_match(self, point_key: str, tolerance: Optional[int] = None) -> bool:
        pt = self.config.points.get(point_key)
        if not pt:
            return False
        tol = tolerance if tolerance is not None else self.config.settings.color_tolerance
        try:
            img = capture_client(hwnd=self._hwnd, title=self.config.settings.window_title)
            return is_color_match(pt.x, pt.y, pt.rgb, tolerance=tol, image_bgr=img)
        except Exception:
            return False

    def run(self):
        try:
            self._hwnd = find_window(self.config.settings.window_title)
            if not self._hwnd:
                self._emit_log(f"❌ Window {self.config.settings.window_title!r} not found")
                self._emit_finished("Window not found")
                return

            enabled_accounts = [acc for acc in self.config.accounts if acc.enabled]
            if not enabled_accounts:
                self._emit_log("❌ No enabled accounts")
                self._emit_finished("No enabled accounts")
                return

            # Determine which accounts to run
            if self.single_account_index is not None:
                if self.single_account_index < 0 or self.single_account_index >= len(self.config.accounts):
                    self._emit_log(f"❌ Invalid account index: {self.single_account_index}")
                    self._emit_finished("Invalid account index")
                    return
                target_account = self.config.accounts[self.single_account_index]
                if not target_account.enabled:
                    self._emit_log(f"❌ Account '{target_account.name}' is disabled")
                    self._emit_finished("Account disabled")
                    return
                accounts_to_run = [target_account]
                self._emit_log(f"🎯 Running single account: {target_account.name}")
            else:
                accounts_to_run = enabled_accounts

            self._current_account_idx = 0
            while self._current_account_idx < len(accounts_to_run):
                if self.stop_event.is_set():
                    self._emit_finished("Stopped by user")
                    return

                acc = accounts_to_run[self._current_account_idx]
                self._draws_done = 0
                self._blends_done = 0
                self._insufficient_retry_count = 0

                self._emit_log(f"\n{'='*50}\n🎮 Account {self._current_account_idx+1}/{len(accounts_to_run)}: {acc.name}\n{'='*50}")

                state = BotState.LOGIN
                while state != BotState.NEXT_ACCOUNT:
                    if self.stop_event.is_set():
                        self._emit_finished("Stopped by user")
                        return

                    override = self._get_override()
                    if override == "skip_to_bio":
                        state = BotState.BIO_BLEND
                        self._emit_log("⏭️ Override: skip to bio blend")
                    elif override == "next_account":
                        state = BotState.NEXT_ACCOUNT
                        self._emit_log("⏭️ Override: next account")

                    self._wait_pause()
                    self._emit_status(acc.name, state.name)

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

            self._emit_log("\n✅ All accounts completed")
            self._emit_finished("All accounts completed")

        except Exception as e:
            self._emit_log(f"❌ Fatal error: {e}")
            self._emit_finished(f"Error: {e}")

    def _state_login(self, acc: AccountConfig) -> BotState:
        self._emit_log(f"🔐 LOGIN: {acc.name}")
        bring_to_foreground(hwnd=self._hwnd, title=self.config.settings.window_title)
        time.sleep(0.3)

        if not self._click("btn_setting"): return BotState.NEXT_ACCOUNT
        time.sleep(0.2)
        if not self._click("btn_account"): return BotState.NEXT_ACCOUNT
        time.sleep(0.3)
        if not self._paste("inp_email", acc.email): return BotState.NEXT_ACCOUNT
        time.sleep(0.1)
        if not self._paste("inp_pass", acc.password): return BotState.NEXT_ACCOUNT
        time.sleep(0.1)
        if not self._click("btn_login"): return BotState.NEXT_ACCOUNT

        self._emit_log("⏳ Waiting for ship screen...")
        timeout = 15.0
        start = time.time()
        while time.time() - start < timeout:
            if self.stop_event.is_set():
                return BotState.NEXT_ACCOUNT
            self._wait_pause()
            time.sleep(0.5)
            if time.time() - start >= 3.0:
                break

        return BotState.COLLECT_RESOURCE

    def _state_collect_resource(self, acc: AccountConfig) -> BotState:
        if not self.config.settings.auto_collect_resource:
            self._emit_log("⏸️ Manual resource collection required")
            self._emit_manual_action("Please collect resources manually, then click Continue.")
            self.pause_event.set()
            self._wait_pause()
            return BotState.SHOP_GAS_DRAW

        self._emit_log("⛏️ COLLECT_RESOURCE: scanning for icons")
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
                self._emit_log(f"Found {len(mineral_matches)} mineral + {len(gas_matches)} gas icons")
                for x, y, rtype in all_matches:
                    if not click_rel(x, y, hwnd=self._hwnd, title=self.config.settings.window_title,
                                     stop_event=self.stop_event, delay=0.15):
                        return BotState.NEXT_ACCOUNT
            else:
                self._emit_log("No resource icons found")
        except Exception as e:
            self._emit_log(f"⚠️ Resource collection error: {e}")

        time.sleep(0.5)
        return BotState.SHOP_GAS_DRAW

    def _state_shop_gas_draw(self, acc: AccountConfig) -> BotState:
        self._emit_log(f"🛒 SHOP_GAS_DRAW: draws={self._draws_done}/{acc.max_daily_draws}")

        if self._draws_done == 0:
            if not self._click("btn_shop"): return BotState.NEXT_ACCOUNT
            time.sleep(0.4)
            if not self._click("btn_crew_draw"): return BotState.NEXT_ACCOUNT
            time.sleep(0.3)

        draw_text = self._read_roi("roi_draw_count")
        if draw_text:
            normalized = normalize_ocr_text(draw_text)
            self._emit_log(f"📊 Draw count OCR: '{draw_text}' -> '{normalized}'")
            fraction = parse_fraction(normalized)
            if fraction:
                current, total = fraction
                remaining = total - current
                self._emit_log(f"📊 Draws: {current}/{total} (remaining: {remaining})")
                if remaining == 0:
                    self._emit_log("✅ No draws remaining (OCR)")
                    return BotState.CHECK_DONE

        if self._draws_done >= acc.max_daily_draws:
            self._emit_log(f"✅ Reached daily draw limit ({acc.max_daily_draws})")
            return BotState.CHECK_DONE

        btn = "btn_draw_gas" if self._draws_done == 0 else "btn_draw_again"
        if not self._click(btn): return BotState.NEXT_ACCOUNT
        time.sleep(0.8)

        insuf_text = self._read_roi("roi_insufficient_msg")
        if insuf_text:
            normalized = normalize_ocr_text(insuf_text)
            self._emit_log(f"📖 Popup text: '{insuf_text}' -> '{normalized}'")
            if text_contains_any(normalized, ["insufficient", "not enough", "gas", "resource"]):
                self._emit_log(f"⚠️ Insufficient gas detected")
                if not self._click("btn_accept_crew"): return BotState.NEXT_ACCOUNT
                time.sleep(0.3)
                return BotState.INSUFFICIENT_GAS

        time.sleep(0.5)
        if not self._poll_click_until_cleared("btn_accept_crew", timeout=5.0):
            return BotState.NEXT_ACCOUNT

        self._draws_done += 1
        time.sleep(0.3)
        return BotState.SHOP_GAS_DRAW

    def _state_insufficient_gas(self, acc: AccountConfig) -> BotState:
        mode = self.config.settings.insufficient_gas_mode
        self._emit_log(f"⚠️ INSUFFICIENT_GAS: mode={mode}, retry={self._insufficient_retry_count}")

        if mode == "auto_collect":
            self._insufficient_retry_count += 1
            if self._insufficient_retry_count > 3:
                self._emit_log("❌ Auto-collect retry limit exceeded")
                return BotState.CHECK_DONE
            return BotState.COLLECT_RESOURCE

        elif mode == "blend_first":
            self._emit_log("🔄 Blend first: running bio blend to reduce DNA")
            return BotState.BIO_BLEND

        else:  # manual_refill
            self._emit_log("⏸️ Manual gas refill required")
            self._emit_manual_action("Insufficient Gas. Refill manually, then click Continue.")
            self.pause_event.set()
            self._wait_pause()
            return BotState.SHOP_GAS_DRAW

    def _state_bio_blend(self, acc: AccountConfig) -> BotState:
        self._emit_log(f"🧬 BIO_BLEND: blends={self._blends_done}/{acc.crewblend_per_day}")

        if self._blends_done == 0:
            if not self._click("btn_bio"): return BotState.NEXT_ACCOUNT
            time.sleep(0.5)

        if self.config.settings.stop_at_crewblend_target and self._blends_done >= acc.crewblend_per_day:
            self._emit_log(f"✅ Reached crew blend target ({acc.crewblend_per_day})")
            return BotState.CHECK_DONE

        cap_text = self._read_roi("roi_blend_cap")
        if cap_text:
            normalized = normalize_ocr_text(cap_text)
            self._emit_log(f"📊 Blend cap OCR: '{cap_text}' -> '{normalized}'")
            cap_data = parse_fraction(normalized)
            if cap_data:
                current, cap = cap_data
                self._emit_log(f"📊 Blend cap: {current}/{cap}")
                if current >= cap:
                    self._emit_log(f"🏭 Manufacturing {acc.preferred_consumable} to reset cap")
                    item_key = f"item_{acc.preferred_consumable.lower()}"
                    if not self._click(item_key): return BotState.NEXT_ACCOUNT
                    time.sleep(0.3)
                    if not self._poll_click_until_cleared("btn_confirm_manufacture", timeout=5.0):
                        return BotState.NEXT_ACCOUNT
                    time.sleep(0.5)
                    return BotState.BIO_BLEND

        if self.config.settings.insufficient_gas_mode == "blend_first" and self._insufficient_retry_count > 0:
            dna_text = self._read_roi("roi_dna_amount")
            if dna_text:
                normalized = normalize_ocr_text(dna_text)
                dna_amount = parse_int(normalized)
                if dna_amount is not None:
                    self._emit_log(f"📊 DNA amount: {dna_amount}")
                    if dna_amount < 100:
                        self._emit_log("✅ DNA < 100, returning to Shop")
                        self._insufficient_retry_count = 0
                        return BotState.SHOP_GAS_DRAW

        max_rarity_cycles = 5
        for cycle in range(max_rarity_cycles):
            if self.stop_event.is_set():
                return BotState.NEXT_ACCOUNT

            self._wait_pause()

            if self._is_color_match("btn_blend"):
                self._emit_log(f"✅ Rarity cycle {cycle+1}: crew available, blending")
                if not self._click("btn_blend"): return BotState.NEXT_ACCOUNT
                time.sleep(0.3)
                if not self._poll_click_until_cleared("btn_confirm_blend", timeout=5.0):
                    return BotState.NEXT_ACCOUNT
                self._blends_done += 1
                time.sleep(0.3)
                return BotState.BIO_BLEND

            if self._is_color_match("btn_blend_empty"):
                self._emit_log(f"⏭️ Rarity cycle {cycle+1}: no crew, cycling to next")
                if not self._click("btn_rarity", delay=0.2): return BotState.NEXT_ACCOUNT
                time.sleep(0.2)
                continue

            self._emit_log(f"⏭️ Rarity cycle {cycle+1}: uncertain state, cycling")
            if not self._click("btn_rarity", delay=0.2): return BotState.NEXT_ACCOUNT
            time.sleep(0.2)

        self._emit_log("✅ No more crew to blend across all rarities")
        return BotState.CHECK_DONE

    def _state_check_done(self, acc: AccountConfig) -> BotState:
        self._emit_log(f"✅ CHECK_DONE: draws={self._draws_done}, blends={self._blends_done}")
        return BotState.NEXT_ACCOUNT
