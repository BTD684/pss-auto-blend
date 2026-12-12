"""Dashboard view: bot controls, options, account progress table with per-row Run buttons."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Callable, Optional

import flet as ft
from ui_flet.flet_compat import ElevatedButton, border_all

if TYPE_CHECKING:
    from config_manager import ConfigManager

from core.bot_engine_flet import BotEngineFlet


class DashboardView:
    def __init__(self, config_manager: ConfigManager, log_callback: Callable[[str], None]):
        self.config_manager = config_manager
        self.log = log_callback
        self.bot_engine: Optional[BotEngineFlet] = None
        self.page: Optional[ft.Page] = None

        # UI refs
        self.btn_start: Optional[ft.FilledButton] = None
        self.btn_pause_resume: Optional[ft.FilledButton] = None
        self.btn_stop: Optional[ft.FilledButton] = None
        self.btn_skip_bio: Optional[ft.FilledButton] = None
        self.btn_next_account: Optional[ft.FilledButton] = None
        self.chk_auto_collect: Optional[ft.Checkbox] = None
        self.combo_gas_mode: Optional[ft.Dropdown] = None
        self.chk_stop_at_target: Optional[ft.Checkbox] = None
        self.table_progress: Optional[ft.DataTable] = None

    def build(self) -> ft.Container:
        """Build dashboard UI."""
        # Controls
        self.btn_start = ft.FilledButton(
            "▶️ Start All",
            on_click=self._on_start_all,
            bgcolor="#4ADE80",
            color="#12161F",
            height=44,
            expand=True,
        )

        self.btn_pause_resume = ft.FilledButton(
            "⏸️ Pause (F7)",
            on_click=self._on_pause_resume,
            bgcolor="#FBBF24",
            color="#12161F",
            height=44,
            disabled=True,
            expand=True,
        )

        self.btn_stop = ft.FilledButton(
            "⏹️ Stop (F8)",
            on_click=self._on_stop,
            bgcolor="#F87171",
            color="#12161F",
            height=44,
            disabled=True,
            expand=True,
        )

        self.btn_skip_bio = ft.FilledButton(
            "⏭️ Skip to Bio",
            on_click=self._on_skip_bio,
            bgcolor="#94A3B8",
            color="#12161F",
            height=44,
            disabled=True,
            expand=True,
        )

        self.btn_next_account = ft.FilledButton(
            "⏩ Next Account",
            on_click=self._on_next_account,
            bgcolor="#94A3B8",
            color="#12161F",
            height=44,
            disabled=True,
            expand=True,
        )

        controls_row = ft.Row(
            [self.btn_start, self.btn_pause_resume, self.btn_stop, self.btn_skip_bio, self.btn_next_account],
            spacing=10,
        )

        controls_group = ft.Container(
            content=ft.Column([
                ft.Text("Bot Controls", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                controls_row,
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
        )

        # Options
        self.chk_auto_collect = ft.Checkbox(
            label="Automatically Collect Resource",
            value=self.config_manager.config.settings.auto_collect_resource,
        )
        self.chk_auto_collect.on_change = self._on_auto_collect_changed

        self.combo_gas_mode = ft.Dropdown(
            label="Insufficient Gas Mode",
            options=[
                ft.dropdown.Option("auto_collect"),
                ft.dropdown.Option("blend_first"),
                ft.dropdown.Option("manual_refill"),
            ],
            value=self.config_manager.config.settings.insufficient_gas_mode,
            width=250,
        )
        self.combo_gas_mode.on_change = self._on_gas_mode_changed

        self.chk_stop_at_target = ft.Checkbox(
            label="Stop at crewblend/day target",
            value=self.config_manager.config.settings.stop_at_crewblend_target,
        )
        self.chk_stop_at_target.on_change = self._on_stop_at_target_changed

        options_group = ft.Container(
            content=ft.Column([
                ft.Text("Options", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                self.chk_auto_collect,
                self.combo_gas_mode,
                self.chk_stop_at_target,
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
        )

        # Account progress table
        self.table_progress = self._build_progress_table()

        progress_group = ft.Container(
            content=ft.Column([
                ft.Text("Account Progress", size=14, weight=ft.FontWeight.BOLD, color="#F1F5F9"),
                ft.Container(
                    content=ft.Column([self.table_progress], scroll=ft.ScrollMode.AUTO),
                    height=300,
                ),
            ], spacing=10),
            bgcolor="#1E293B",
            border=border_all(1, "#334155"),
            border_radius=8,
            padding=15,
            expand=True,
        )

        return ft.Container(
            content=ft.Column(
                [controls_group, options_group, progress_group],
                spacing=10,
                expand=True,
                scroll=ft.ScrollMode.AUTO,
            ),
            expand=True,
        )

    def _build_progress_table(self) -> ft.DataTable:
        """Build account progress table with per-row Run buttons."""
        rows = []
        for idx, acc in enumerate(self.config_manager.config.accounts):
            run_btn = ft.IconButton(
                icon="play_arrow",
                tooltip=f"Run only {acc.name}",
                bgcolor="#4ADE80",
                icon_color="#0F1419",
            )
            run_btn.on_click = lambda e, i=idx: self._on_run_single(i)

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(idx + 1))),
                        ft.DataCell(ft.Text(acc.name)),
                        ft.DataCell(ft.Text("✅" if acc.enabled else "❌")),
                        ft.DataCell(ft.Text(f"0 / {acc.crewblend_per_day}")),
                        ft.DataCell(ft.Text("0")),
                        ft.DataCell(ft.Text("Pending")),
                        ft.DataCell(run_btn),
                    ]
                )
            )

        return ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("#", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Name", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Enabled", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Blends", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Draws", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Status", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Actions", weight=ft.FontWeight.BOLD)),
            ],
            rows=rows,
            border=border_all(1, "#475569"),
            border_radius=6,
            bgcolor="#1E293B",
            heading_row_color="#2D3748",
        )

    def _on_start_all(self, e):
        """Start all enabled accounts."""
        self._start_bot(single_account_index=None)

    def _on_run_single(self, account_idx: int):
        """Run single account."""
        account = self.config_manager.config.accounts[account_idx]
        if not account.enabled:
            self._show_dialog("Account Disabled", f"Account '{account.name}' is disabled. Enable it first.")
            return
        self._start_bot(single_account_index=account_idx)

    def _start_bot(self, single_account_index: Optional[int]):
        """Start bot engine."""
        if self.bot_engine and self.bot_engine.is_alive():
            self._show_dialog("Already Running", "Bot is already running.")
            return

        if single_account_index is None:
            enabled = [acc for acc in self.config_manager.config.accounts if acc.enabled]
            if not enabled:
                self._show_dialog("No Accounts", "No enabled accounts. Configure accounts first.")
                return

        # Refresh table
        self.table_progress.rows = self._build_progress_table().rows
        self.table_progress.update()

        # Create bot engine with callbacks
        self.bot_engine = BotEngineFlet(
            self.config_manager.config,
            single_account_index=single_account_index,
            on_log=self.log,
            on_status=self._update_account_status,
            on_manual_action=self._on_manual_action,
            on_finished=self._on_finished,
        )

        self.bot_engine.stop_event.clear()
        self.bot_engine.pause_event.clear()
        self.bot_engine.start()

        # Update buttons
        self.btn_start.disabled = True
        self.btn_pause_resume.disabled = False
        self.btn_stop.disabled = False
        self.btn_skip_bio.disabled = False
        self.btn_next_account.disabled = False
        self._update_buttons()

    def _on_pause_resume(self, e):
        if not self.bot_engine:
            return
        if self.bot_engine.pause_event.is_set():
            self.bot_engine.pause_event.clear()
            self.btn_pause_resume.text = "⏸️ Pause (F7)"
        else:
            self.bot_engine.pause_event.set()
            self.btn_pause_resume.text = "▶️ Resume (F7)"
        self._update_buttons()

    def _on_stop(self, e):
        if self.bot_engine:
            self.bot_engine.stop_event.set()
            self.btn_stop.disabled = True
            self._update_buttons()

    def _on_skip_bio(self, e):
        if self.bot_engine:
            self.bot_engine.set_override("skip_to_bio")

    def _on_next_account(self, e):
        if self.bot_engine:
            self.bot_engine.set_override("next_account")

    def _on_auto_collect_changed(self, e):
        self.config_manager.config.settings.auto_collect_resource = e.control.value
        self.config_manager.save()

    def _on_gas_mode_changed(self, e):
        self.config_manager.config.settings.insufficient_gas_mode = e.control.value
        self.config_manager.save()

    def _on_stop_at_target_changed(self, e):
        self.config_manager.config.settings.stop_at_crewblend_target = e.control.value
        self.config_manager.save()

    def _update_account_status(self, account_name: str, state: str):
        """Update status in table (thread-safe)."""
        if not self.table_progress:
            return
        for row in self.table_progress.rows:
            if row.cells[1].content.value == account_name:
                row.cells[5].content.value = state
                if self.page:
                    self.table_progress.update()
                break

    def _on_manual_action(self, message: str):
        """Show manual action dialog."""
        def close_dialog(e):
            dlg.open = False
            if self.page:
                self.page.update()
            if self.bot_engine:
                self.bot_engine.pause_event.clear()

        dlg = ft.AlertDialog(
            title=ft.Text("Manual Action Required"),
            content=ft.Text(message),
            actions=[ft.TextButton("Continue", on_click=close_dialog)],
        )
        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def _on_finished(self, reason: str):
        """Bot finished callback."""
        self.log(f"\n🏁 Bot finished: {reason}")
        self.btn_start.disabled = False
        self.btn_pause_resume.disabled = True
        self.btn_pause_resume.text = "⏸️ Pause (F7)"
        self.btn_stop.disabled = True
        self.btn_skip_bio.disabled = True
        self.btn_next_account.disabled = True
        self._update_buttons()
        self._show_dialog("Bot Completed", f"Bot execution finished:\n{reason}")

    def _update_buttons(self):
        """Refresh button states."""
        if self.btn_start:
            self.btn_start.update()
        if self.btn_pause_resume:
            self.btn_pause_resume.update()
        if self.btn_stop:
            self.btn_stop.update()
        if self.btn_skip_bio:
            self.btn_skip_bio.update()
        if self.btn_next_account:
            self.btn_next_account.update()

    def _show_dialog(self, title: str, message: str):
        """Show info dialog."""
        def close_dlg(e):
            dlg.open = False
            if self.page:
                self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Text(message),
            actions=[ft.TextButton("OK", on_click=close_dlg)],
        )
        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def set_page(self, page: ft.Page):
        """Set page reference for dialogs."""
        self.page = page
