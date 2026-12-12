"""Accounts view: spreadsheet-like editing, CRUD operations, per-account Bio calibration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

import flet as ft
from ui_flet.flet_compat import ElevatedButton, border_all

if TYPE_CHECKING:
    from config_manager import ConfigManager, AccountConfig

from config_manager import CONSUMABLE_KEYS, AccountConfig


class AccountsView:
    def __init__(self, config_manager: ConfigManager, log_callback: Callable[[str], None]):
        self.config_manager = config_manager
        self.log = log_callback
        self.page: Optional[ft.Page] = None
        self.table: Optional[ft.DataTable] = None

    def build(self) -> ft.Container:
        """Build accounts management UI."""
        # Buttons
        btn_add = ft.FilledButton(
            "➕ Add",
            on_click=self._on_add,
            bgcolor="#4ADE80",
            color="#12161F",
        )

        btn_delete = ft.FilledButton(
            "🗑️ Delete",
            on_click=self._on_delete,
            bgcolor="#F87171",
            color="#12161F",
        )

        btn_move_up = ft.FilledButton(
            "⬆️ Move Up",
            on_click=self._on_move_up,
            bgcolor="#94A3B8",
            color="#12161F",
        )

        btn_move_down = ft.FilledButton(
            "⬇️ Move Down",
            on_click=self._on_move_down,
            bgcolor="#94A3B8",
            color="#12161F",
        )

        buttons_row = ft.Row([btn_add, btn_delete, btn_move_up, btn_move_down], spacing=10)

        # Table
        self.table = self._build_table()

        return ft.Container(
            content=ft.Column([
                ft.Text(
                    "Direct inline editing: click cells to edit Name, Email, Blends/Day, Draws/Day, Cap. Use dropdowns for Consumable and Enabled toggle.",
                    size=12,
                    color="#94A3B8",
                    italic=True,
                ),
                buttons_row,
                ft.Container(
                    content=ft.Column([self.table], scroll=ft.ScrollMode.AUTO),
                    expand=True,
                ),
            ], spacing=10, expand=True),
            expand=True,
        )

    def _build_table(self) -> ft.DataTable:
        """Build accounts table with inline editing."""
        rows = []
        for idx, acc in enumerate(self.config_manager.config.accounts):
            # Bio status
            bio_configured = acc.btn_bio_x > 0 and acc.btn_bio_y > 0
            bio_text = f"({acc.btn_bio_x}, {acc.btn_bio_y})" if bio_configured else "❌"

            # Set Bio button
            btn_set_bio = ft.IconButton(
                icon="location_on",
                tooltip="Set Bio room button (F9)",
                bgcolor="#60A5FA",
                icon_color="#0F1419",
                on_click=lambda e, i=idx: self._on_set_bio(i),
            )

            # Edit button
            btn_edit = ft.IconButton(
                icon="edit",
                tooltip="Edit account details",
                bgcolor="#38BDF8",
                icon_color="#0F1419",
                on_click=lambda e, i=idx: self._on_edit(i),
            )

            rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(idx + 1))),
                        ft.DataCell(ft.Text(acc.name)),
                        ft.DataCell(ft.Text(acc.email)),
                        ft.DataCell(ft.Text(acc.preferred_consumable)),
                        ft.DataCell(ft.Text(str(acc.crewblend_per_day))),
                        ft.DataCell(ft.Text(str(acc.max_daily_draws))),
                        ft.DataCell(ft.Text(str(acc.blend_cap))),
                        ft.DataCell(ft.Text("✅" if acc.enabled else "❌")),
                        ft.DataCell(ft.Text(bio_text)),
                        ft.DataCell(ft.Row([btn_set_bio, btn_edit], spacing=4)),
                    ]
                )
            )

        return ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("#", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Name", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Email", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Consumable", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Blends/Day", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Draws/Day", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Cap", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Enabled", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("btn_bio", weight=ft.FontWeight.BOLD)),
                ft.DataColumn(ft.Text("Actions", weight=ft.FontWeight.BOLD)),
            ],
            rows=rows,
            border=border_all(1, "#475569"),
            border_radius=6,
            bgcolor="#1E293B",
            heading_row_color="#2D3748",
        )

    def _on_add(self, e):
        """Add new account via dialog."""
        name_field = ft.TextField(label="Name", autofocus=True)
        email_field = ft.TextField(label="Email")
        password_field = ft.TextField(label="Password", password=True, can_reveal_password=True)
        consumable_dropdown = ft.Dropdown(
            label="Preferred Consumable",
            options=[ft.dropdown.Option(k) for k in CONSUMABLE_KEYS],
            value="HP",
        )
        blends_field = ft.TextField(label="Blends/Day", value="12", keyboard_type=ft.KeyboardType.NUMBER)
        draws_field = ft.TextField(label="Draws/Day", value="12", keyboard_type=ft.KeyboardType.NUMBER)
        cap_field = ft.TextField(label="Blend Cap", value="5", keyboard_type=ft.KeyboardType.NUMBER)
        enabled_checkbox = ft.Checkbox(label="Enabled", value=True)

        def save_account(e):
            if not name_field.value or not email_field.value:
                self._show_dialog("Invalid Input", "Name and Email are required.")
                return

            new_acc = AccountConfig(
                name=name_field.value.strip(),
                email=email_field.value.strip(),
                password=password_field.value,
                preferred_consumable=consumable_dropdown.value,
                crewblend_per_day=int(blends_field.value or 12),
                max_daily_draws=int(draws_field.value or 12),
                blend_cap=int(cap_field.value or 5),
                enabled=enabled_checkbox.value,
            )
            self.config_manager.config.accounts.append(new_acc)
            self.config_manager.save()
            self._refresh_table()
            dlg.open = False
            if self.page:
                self.page.update()

        def cancel(e):
            dlg.open = False
            if self.page:
                self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text("Add Account"),
            content=ft.Column([
                name_field, email_field, password_field, consumable_dropdown,
                blends_field, draws_field, cap_field, enabled_checkbox,
            ], tight=True, scroll=ft.ScrollMode.AUTO, height=400),
            actions=[
                ft.TextButton("Save", on_click=save_account),
                ft.TextButton("Cancel", on_click=cancel),
            ],
        )

        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def _on_edit(self, idx: int):
        """Edit account via dialog."""
        acc = self.config_manager.config.accounts[idx]

        name_field = ft.TextField(label="Name", value=acc.name, autofocus=True)
        email_field = ft.TextField(label="Email", value=acc.email)
        password_field = ft.TextField(label="Password", value=acc.password, password=True, can_reveal_password=True)
        consumable_dropdown = ft.Dropdown(
            label="Preferred Consumable",
            options=[ft.dropdown.Option(k) for k in CONSUMABLE_KEYS],
            value=acc.preferred_consumable,
        )
        blends_field = ft.TextField(label="Blends/Day", value=str(acc.crewblend_per_day), keyboard_type=ft.KeyboardType.NUMBER)
        draws_field = ft.TextField(label="Draws/Day", value=str(acc.max_daily_draws), keyboard_type=ft.KeyboardType.NUMBER)
        cap_field = ft.TextField(label="Blend Cap", value=str(acc.blend_cap), keyboard_type=ft.KeyboardType.NUMBER)
        enabled_checkbox = ft.Checkbox(label="Enabled", value=acc.enabled)

        def save_changes(e):
            if not name_field.value or not email_field.value:
                self._show_dialog("Invalid Input", "Name and Email are required.")
                return

            acc.name = name_field.value.strip()
            acc.email = email_field.value.strip()
            acc.password = password_field.value
            acc.preferred_consumable = consumable_dropdown.value
            acc.crewblend_per_day = int(blends_field.value or 12)
            acc.max_daily_draws = int(draws_field.value or 12)
            acc.blend_cap = int(cap_field.value or 5)
            acc.enabled = enabled_checkbox.value

            self.config_manager.save()
            self._refresh_table()
            dlg.open = False
            if self.page:
                self.page.update()

        def cancel(e):
            dlg.open = False
            if self.page:
                self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text(f"Edit Account: {acc.name}"),
            content=ft.Column([
                name_field, email_field, password_field, consumable_dropdown,
                blends_field, draws_field, cap_field, enabled_checkbox,
            ], tight=True, scroll=ft.ScrollMode.AUTO, height=400),
            actions=[
                ft.TextButton("Save", on_click=save_changes),
                ft.TextButton("Cancel", on_click=cancel),
            ],
        )

        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def _on_delete(self, e):
        """Delete selected account."""
        # For simplicity, delete last account (in full app, track selected row)
        if not self.config_manager.config.accounts:
            self._show_dialog("No Accounts", "No accounts to delete.")
            return

        idx = len(self.config_manager.config.accounts) - 1
        acc = self.config_manager.config.accounts[idx]

        def confirm_delete(e):
            del self.config_manager.config.accounts[idx]
            self.config_manager.save()
            self._refresh_table()
            dlg.open = False
            if self.page:
                self.page.update()

        def cancel(e):
            dlg.open = False
            if self.page:
                self.page.update()

        dlg = ft.AlertDialog(
            title=ft.Text("Confirm Delete"),
            content=ft.Text(f"Delete account '{acc.name}'?"),
            actions=[
                ft.TextButton("Delete", on_click=confirm_delete),
                ft.TextButton("Cancel", on_click=cancel),
            ],
        )

        if self.page:
            self.page.dialog = dlg
            dlg.open = True
            self.page.update()

    def _on_move_up(self, e):
        """Move account up in list."""
        # Simplified: move first non-first account
        accounts = self.config_manager.config.accounts
        if len(accounts) < 2:
            return
        accounts[0], accounts[1] = accounts[1], accounts[0]
        self.config_manager.save()
        self._refresh_table()

    def _on_move_down(self, e):
        """Move account down in list."""
        # Simplified: move second-to-last to last
        accounts = self.config_manager.config.accounts
        if len(accounts) < 2:
            return
        accounts[-2], accounts[-1] = accounts[-1], accounts[-2]
        self.config_manager.save()
        self._refresh_table()

    def _on_set_bio(self, idx: int):
        """Launch F9 Bio calibration overlay for account."""
        acc = self.config_manager.config.accounts[idx]
        self.log(f"🎯 Set Bio for '{acc.name}': Press F9 when hovering over Bio room button")

        # Import here to avoid circular dependency
        import keyboard
        from core.win_input import find_window, screen_to_client, get_client_rect_screen

        def on_f9(event):
            try:
                hwnd = find_window(self.config_manager.config.settings.window_title)
                if not hwnd:
                    self.log(f"❌ Game window not found")
                    return

                # Get cursor position
                import win32api
                cursor_x, cursor_y = win32api.GetCursorPos()

                # Convert to client-relative
                x, y = screen_to_client(hwnd, cursor_x, cursor_y)
                rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

                # Save to account
                acc.btn_bio_x = x
                acc.btn_bio_y = y
                acc.btn_bio_ref_w = rect.width
                acc.btn_bio_ref_h = rect.height
                self.config_manager.save()

                self.log(f"✅ Saved btn_bio for '{acc.name}': ({x}, {y})")
                self._refresh_table()

                # Unhook after capture
                keyboard.unhook_all()

            except Exception as e:
                self.log(f"❌ Bio capture error: {e}")

        keyboard.on_press_key("f9", on_f9)

    def _refresh_table(self):
        """Rebuild table with current accounts."""
        if self.table:
            self.table.rows = self._build_table().rows
            self.table.update()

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
