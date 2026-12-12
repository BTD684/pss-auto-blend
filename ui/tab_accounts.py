"""Accounts tab: manage account list with CRUD operations and per-account btn_bio calibration."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QTimer, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QDialog,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QComboBox,
    QCheckBox,
    QDialogButtonBox,
    QMessageBox,
    QLabel,
    QStyledItemDelegate,
)
from PySide6.QtGui import QColor

import keyboard

if TYPE_CHECKING:
    from config_manager import ConfigManager, AccountConfig

from config_manager import CONSUMABLE_KEYS
from core.vision import get_pixel_rgb_rel
from core.win_input import find_window, bring_to_foreground, click_rel, fast_paste, get_client_rect_screen


class LoginWorker(QThread):
    """Background worker for single-account login with diagnostic logging."""

    log_signal = Signal(str)
    finished_signal = Signal(bool, str)  # (success, message)

    def __init__(self, account: "AccountConfig", config_manager: "ConfigManager"):
        super().__init__()
        self.account = account
        self.config_manager = config_manager
        self.stop_event = threading.Event()

    def run(self):
        try:
            self.log_signal.emit(f"🔐 Login Worker: {self.account.name}")

            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.finished_signal.emit(False, "Game window not found")
                return

            bring_to_foreground(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            time.sleep(0.3)

            if self.stop_event.is_set():
                self.finished_signal.emit(False, "Stopped by user")
                return

            # Click Settings
            if not self._click_point("btn_setting", hwnd):
                self.finished_signal.emit(False, "Failed to click Settings")
                return
            time.sleep(0.2)

            # Click Account
            if not self._click_point("btn_account", hwnd):
                self.finished_signal.emit(False, "Failed to click Account")
                return
            time.sleep(0.3)

            # Paste email
            if not self._paste_at_point("inp_email", self.account.email, hwnd):
                self.finished_signal.emit(False, "Failed to paste email")
                return
            time.sleep(0.1)

            # Paste password (decrypt first)
            if not self._paste_at_point("inp_pass", self.account.get_decrypted_password(), hwnd):
                self.finished_signal.emit(False, "Failed to paste password")
                return
            time.sleep(0.1)

            # Click Login
            if not self._click_point("btn_login", hwnd):
                self.finished_signal.emit(False, "Failed to click Login")
                return

            self.log_signal.emit(f"⏳ Waiting for ship screen...")
            time.sleep(3.0)

            self.finished_signal.emit(True, "Login complete")

        except Exception as e:
            self.finished_signal.emit(False, f"Error: {e}")

    def _click_point(self, point_key: str, hwnd: int) -> bool:
        """Click calibrated point with scaling."""
        if self.stop_event.is_set():
            return False

        pt = self.config_manager.config.points.get(point_key)
        if not pt:
            self.log_signal.emit(f"⚠️ Point {point_key!r} not configured")
            return False

        try:
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
            scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0
            scaled_x = int(pt.x * scale_x)
            scaled_y = int(pt.y * scale_y)

            return click_rel(
                scaled_x, scaled_y, hwnd=hwnd,
                title=self.config_manager.config.settings.window_title,
                stop_event=self.stop_event, delay=0.12,
                input_mode=self.config_manager.config.settings.input_mode
            )
        except Exception as e:
            self.log_signal.emit(f"⚠️ Click error for {point_key}: {e}")
            return False

    def _paste_at_point(self, point_key: str, text: str, hwnd: int) -> bool:
        """Click point and paste text."""
        if not self._click_point(point_key, hwnd):
            return False
        time.sleep(0.05)
        if self.stop_event.is_set():
            return False
        return fast_paste(text, stop_event=self.stop_event, restore_delay=0.08)


class ComboBoxDelegate(QStyledItemDelegate):
    """Delegate for inline ComboBox editing."""

    def __init__(self, items: list[str], parent=None):
        super().__init__(parent)
        self.items = items

    def createEditor(self, parent, option, index):
        combo = QComboBox(parent)
        combo.addItems(self.items)
        return combo

    def setEditorData(self, editor, index):
        value = index.data(Qt.DisplayRole)
        if value in self.items:
            editor.setCurrentText(value)

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class CheckBoxDelegate(QStyledItemDelegate):
    """Delegate for inline CheckBox editing."""

    def createEditor(self, parent, option, index):
        return None

    def editorEvent(self, event, model, option, index):
        if event.type() == event.MouseButtonRelease:
            current = index.data(Qt.DisplayRole)
            new_value = "❌" if current == "✅" else "✅"
            model.setData(index, new_value, Qt.EditRole)
            return True
        return False


class BioCaptureOverlay(QDialog):
    """Compact overlay for capturing per-account btn_bio coordinates via F9."""

    bio_captured = Signal(int, int, int, int)  # (x, y, ref_w, ref_h)
    f9_triggered = Signal()  # Signal to marshal F9 from keyboard thread to Qt main thread

    def __init__(self, account_name: str, config_manager: ConfigManager, parent: QWidget | None = None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.account_name = account_name
        self._captured = False  # Track if item was successfully captured
        self._f9_hook = None  # Store F9 hook reference
        self._is_closing = False  # Guard against emissions after close

        self.setWindowTitle(f"Capture btn_bio: {account_name}")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setStyleSheet("""
            QLabel {
                background-color: rgba(30, 41, 59, 240);
                color: #F1F5F9;
                padding: 12px;
                border: 2px solid #60A5FA;
                border-radius: 8px;
                font-size: 12px;
            }
        """)
        self.label.setText(f"📍 <b>{account_name}</b><br>Hover over Bio room button and press <b>F9</b>")
        layout.addWidget(self.label)

        self.btn_cancel = QPushButton("❌ Cancel")
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #F87171;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #EF4444;
            }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        layout.addWidget(self.btn_cancel)

        # Connect signal to main-thread handler
        self.f9_triggered.connect(self._handle_f9_on_main_thread)
        # Register keyboard hook (runs on background thread)
        self._f9_hook = keyboard.on_press_key("f9", self._on_f9_pressed_hook)

        # Position in top-right corner
        self.resize(300, 120)
        from PySide6.QtWidgets import QApplication
        screen = QApplication.primaryScreen().geometry()
        self.move(screen.width() - self.width() - 20, 20)

    def closeEvent(self, event):
        """Unhook F9 handler before closing."""
        self._is_closing = True
        if self._f9_hook is not None:
            try:
                keyboard.unhook(self._f9_hook)
                self._f9_hook = None
            except:
                pass
        event.accept()

    def _on_f9_pressed_hook(self, _):
        """Called from keyboard hook thread - marshal to Qt main thread."""
        if not self._is_closing and not self._captured:
            # Only emit signal, no Qt calls on this thread
            self.f9_triggered.emit()

    @Slot()
    def _handle_f9_on_main_thread(self):
        """Handle F9 capture on Qt main thread (safe for Qt calls)."""
        if self._is_closing or self._captured:
            return

        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self.label.setText(f"❌ <b>{self.account_name}</b><br>Game window not found!")
                self.label.setStyleSheet("""
                    QLabel {
                        background-color: rgba(239, 68, 68, 240);
                        color: #F1F5F9;
                        padding: 12px;
                        border: 2px solid #EF4444;
                        border-radius: 8px;
                        font-size: 12px;
                    }
                """)
                return

            # Use win32gui.GetCursorPos() for physical pixel coordinates (DPI-aware)
            import win32gui
            screen_x, screen_y = win32gui.GetCursorPos()

            from core.win_input import screen_to_client, get_client_rect_screen
            x_raw, y_raw = screen_to_client(hwnd, screen_x, screen_y)
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            # CRITICAL: Cast to int (screen_to_client may return float)
            x = int(round(x_raw))
            y = int(round(y_raw))
            ref_w = int(rect.width)
            ref_h = int(rect.height)

            # Validate data before emit
            if x < 0 or y < 0:
                raise ValueError(f"Cursor outside client area: ({x}, {y})")
            if ref_w <= 0 or ref_h <= 0:
                raise ValueError(f"Invalid window size: {ref_w}x{ref_h}")
            if x >= ref_w or y >= ref_h:
                raise ValueError(f"Cursor outside client bounds: ({x}, {y}) >= ({ref_w}, {ref_h})")

            self.label.setText(f"✅ <b>{self.account_name}</b><br>Saved btn_bio: ({x}, {y})")
            self.label.setStyleSheet("""
                QLabel {
                    background-color: rgba(74, 222, 128, 240);
                    color: #0F1419;
                    padding: 12px;
                    border: 2px solid #4ADE80;
                    border-radius: 8px;
                    font-size: 12px;
                    font-weight: bold;
                }
            """)

            self._captured = True

            # Unhook F9 immediately after capture
            if self._f9_hook is not None:
                try:
                    keyboard.unhook(self._f9_hook)
                    self._f9_hook = None
                except:
                    pass

            # Emit signal with all data immediately, then close after delay
            self.bio_captured.emit(x, y, ref_w, ref_h)
            QTimer.singleShot(1000, self.accept)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.label.setText(f"❌ <b>{self.account_name}</b><br>Error: {e}")
            self.label.setStyleSheet("""
                QLabel {
                    background-color: rgba(239, 68, 68, 240);
                    color: #F1F5F9;
                    padding: 12px;
                    border: 2px solid #EF4444;
                    border-radius: 8px;
                    font-size: 12px;
                }
            """)


class AccountDialog(QDialog):
    """Dialog for adding/editing account configuration."""

    def __init__(self, account: AccountConfig | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Edit Account" if account else "Add Account")
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = QFormLayout(self)

        self.edit_name = QLineEdit()
        layout.addRow("Name:", self.edit_name)

        self.edit_email = QLineEdit()
        layout.addRow("Email:", self.edit_email)

        # Password field with show/hide toggle
        password_layout = QHBoxLayout()
        self.edit_password = QLineEdit()
        self.edit_password.setEchoMode(QLineEdit.Password)
        password_layout.addWidget(self.edit_password)

        self.btn_show_password = QPushButton("👁")
        self.btn_show_password.setMaximumWidth(40)
        self.btn_show_password.setCheckable(True)
        self.btn_show_password.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #12161F;
                border: none;
                border-radius: 4px;
                font-size: 14px;
            }
            QPushButton:checked {
                background-color: #38BDF8;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
        """)
        self.btn_show_password.toggled.connect(self._toggle_password_visibility)
        password_layout.addWidget(self.btn_show_password)

        layout.addRow("Password:", password_layout)

        self.combo_consumable = QComboBox()
        self.combo_consumable.addItems(CONSUMABLE_KEYS)
        layout.addRow("Preferred Consumable:", self.combo_consumable)

        self.spin_crewblend = QSpinBox()
        self.spin_crewblend.setRange(0, 999)
        self.spin_crewblend.setValue(12)
        layout.addRow("Crew Blend per Day:", self.spin_crewblend)

        self.spin_draws = QSpinBox()
        self.spin_draws.setRange(0, 999)
        self.spin_draws.setValue(12)
        layout.addRow("Max Daily Draws:", self.spin_draws)

        self.spin_blend_cap = QSpinBox()
        self.spin_blend_cap.setRange(2, 10)
        self.spin_blend_cap.setValue(5)
        layout.addRow("Blend Cap:", self.spin_blend_cap)

        self.chk_enabled = QCheckBox()
        self.chk_enabled.setChecked(True)
        layout.addRow("Enabled:", self.chk_enabled)

        # Load existing account data
        if account:
            self.edit_name.setText(account.name)
            self.edit_email.setText(account.email)
            # Decrypt password for display
            self.edit_password.setText(account.get_decrypted_password())
            self.combo_consumable.setCurrentText(account.preferred_consumable)
            self.spin_crewblend.setValue(account.crewblend_per_day)
            self.spin_draws.setValue(account.max_daily_draws)
            self.spin_blend_cap.setValue(account.blend_cap)
            self.chk_enabled.setChecked(account.enabled)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)

    @Slot(bool)
    def _toggle_password_visibility(self, checked: bool):
        if checked:
            self.edit_password.setEchoMode(QLineEdit.Normal)
        else:
            self.edit_password.setEchoMode(QLineEdit.Password)

    def get_account_data(self) -> dict:
        """Return account data as dict."""
        return {
            "name": self.edit_name.text().strip(),
            "email": self.edit_email.text().strip(),
            "password": self.edit_password.text(),
            "preferred_consumable": self.combo_consumable.currentText(),
            "crewblend_per_day": self.spin_crewblend.value(),
            "max_daily_draws": self.spin_draws.value(),
            "blend_cap": self.spin_blend_cap.value(),
            "enabled": self.chk_enabled.isChecked(),
        }


class AccountsTab(QWidget):
    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.config_manager = config_manager

        layout = QVBoxLayout(self)

        # Table
        self.table_accounts = QTableWidget()
        self.table_accounts.setColumnCount(10)
        self.table_accounts.setHorizontalHeaderLabels([
            "#", "Name", "Email", "Consumable", "Blends/Day", "Draws/Day", "Cap", "Enabled", "btn_bio", "Actions"
        ])
        self.table_accounts.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_accounts.horizontalHeader().setSectionResizeMode(9, QHeaderView.ResizeToContents)
        self.table_accounts.setSelectionBehavior(QTableWidget.SelectRows)

        # Track active login workers
        self.active_login_workers = {}

        # Set delegates for inline editing
        self.table_accounts.setItemDelegateForColumn(3, ComboBoxDelegate(CONSUMABLE_KEYS, self))  # Consumable
        self.table_accounts.setItemDelegateForColumn(7, CheckBoxDelegate(self))  # Enabled

        # Connect cell changed signal for auto-save
        self.table_accounts.cellChanged.connect(self._on_cell_changed)

        layout.addWidget(self.table_accounts)

        # Buttons
        buttons_layout = QHBoxLayout()

        self.btn_add = QPushButton("➕ Add")
        self.btn_add.setStyleSheet("""
            QPushButton {
                background-color: #4ADE80;
                color: #12161F;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5EEA94;
            }
        """)
        self.btn_add.clicked.connect(self._on_add)
        buttons_layout.addWidget(self.btn_add)

        self.btn_edit = QPushButton("✏️ Edit")
        self.btn_edit.setStyleSheet("""
            QPushButton {
                background-color: #38BDF8;
                color: #12161F;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #60D0FF;
            }
        """)
        self.btn_edit.clicked.connect(self._on_edit)
        buttons_layout.addWidget(self.btn_edit)

        self.btn_delete = QPushButton("🗑️ Delete")
        self.btn_delete.setStyleSheet("""
            QPushButton {
                background-color: #F87171;
                color: #12161F;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #FCA5A5;
            }
        """)
        self.btn_delete.clicked.connect(self._on_delete)
        buttons_layout.addWidget(self.btn_delete)

        self.btn_move_up = QPushButton("⬆️ Move Up")
        self.btn_move_up.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #12161F;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
        """)
        self.btn_move_up.clicked.connect(self._on_move_up)
        buttons_layout.addWidget(self.btn_move_up)

        self.btn_move_down = QPushButton("⬇️ Move Down")
        self.btn_move_down.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #12161F;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
        """)
        self.btn_move_down.clicked.connect(self._on_move_down)
        buttons_layout.addWidget(self.btn_move_down)

        buttons_layout.addStretch()
        layout.addLayout(buttons_layout)

        self._refresh_table()

    @Slot(int, int)
    def _on_cell_changed(self, row: int, col: int):
        """Handle inline cell edit and auto-save."""
        if row < 0 or row >= len(self.config_manager.config.accounts):
            return

        account = self.config_manager.config.accounts[row]
        item = self.table_accounts.item(row, col)
        if not item:
            return

        try:
            # Column 1: Name
            if col == 1:
                account.name = item.text().strip()
            # Column 2: Email
            elif col == 2:
                account.email = item.text().strip()
            # Column 3: Consumable
            elif col == 3:
                if item.text() in CONSUMABLE_KEYS:
                    account.preferred_consumable = item.text()
            # Column 4: Blends/Day
            elif col == 4:
                val = int(item.text())
                if 0 <= val <= 999:
                    account.crewblend_per_day = val
            # Column 5: Draws/Day
            elif col == 5:
                val = int(item.text())
                if 0 <= val <= 999:
                    account.max_daily_draws = val
            # Column 6: Cap
            elif col == 6:
                val = int(item.text())
                if 2 <= val <= 10:
                    account.blend_cap = val
            # Column 7: Enabled
            elif col == 7:
                account.enabled = (item.text() == "✅")

            self.config_manager.save()

        except (ValueError, AttributeError):
            # Revert invalid input
            self._refresh_table()

    def _refresh_table(self):
        """Populate table from config."""
        # Block signals during refresh to prevent auto-save triggers
        self.table_accounts.blockSignals(True)

        accounts = self.config_manager.config.accounts
        self.table_accounts.setRowCount(len(accounts))

        for idx, acc in enumerate(accounts):
            # Read-only columns
            item_num = QTableWidgetItem(str(idx + 1))
            item_num.setFlags(item_num.flags() & ~Qt.ItemIsEditable)
            self.table_accounts.setItem(idx, 0, item_num)

            # Editable: Name
            item_name = QTableWidgetItem(acc.name)
            self.table_accounts.setItem(idx, 1, item_name)

            # Editable: Email
            item_email = QTableWidgetItem(acc.email)
            self.table_accounts.setItem(idx, 2, item_email)

            # Editable: Consumable (via delegate)
            item_consumable = QTableWidgetItem(acc.preferred_consumable)
            self.table_accounts.setItem(idx, 3, item_consumable)

            # Editable: Blends/Day
            item_blends = QTableWidgetItem(str(acc.crewblend_per_day))
            self.table_accounts.setItem(idx, 4, item_blends)

            # Editable: Draws/Day
            item_draws = QTableWidgetItem(str(acc.max_daily_draws))
            self.table_accounts.setItem(idx, 5, item_draws)

            # Editable: Cap
            item_cap = QTableWidgetItem(str(acc.blend_cap))
            self.table_accounts.setItem(idx, 6, item_cap)

            # Editable: Enabled (via delegate)
            item_enabled = QTableWidgetItem("✅" if acc.enabled else "❌")
            item_enabled.setTextAlignment(Qt.AlignCenter)
            self.table_accounts.setItem(idx, 7, item_enabled)

            # Read-only: btn_bio status
            bio_configured = acc.btn_bio_x > 0 and acc.btn_bio_y > 0
            bio_text = f"({acc.btn_bio_x}, {acc.btn_bio_y})" if bio_configured else "❌"
            item_bio = QTableWidgetItem(bio_text)
            item_bio.setFlags(item_bio.flags() & ~Qt.ItemIsEditable)
            self.table_accounts.setItem(idx, 8, item_bio)

            # Actions: Login + Calibrate btn_bio buttons
            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(4)

            btn_login = QPushButton("Login")
            btn_login.setToolTip(f"Login to {acc.name} for debugging")
            btn_login.setStyleSheet("""
                QPushButton {
                    background-color: #4ADE80;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 6px 10px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #5EEA94;
                }
            """)
            btn_login.clicked.connect(lambda checked, i=idx: self._on_login(i))
            actions_layout.addWidget(btn_login)

            btn_calibrate_bio = QPushButton("Set Bio")
            btn_calibrate_bio.setToolTip("Calibrate Bio room button for this account")
            btn_calibrate_bio.setStyleSheet("""
                QPushButton {
                    background-color: #60A5FA;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 6px 10px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #3B82F6;
                }
            """)
            btn_calibrate_bio.clicked.connect(lambda checked, i=idx: self._on_calibrate_bio(i))
            actions_layout.addWidget(btn_calibrate_bio)

            self.table_accounts.setCellWidget(idx, 9, actions_widget)

        self.table_accounts.blockSignals(False)

    @Slot()
    def _on_add(self):
        dialog = AccountDialog(parent=self)
        if dialog.exec() == QDialog.Accepted:
            data = dialog.get_account_data()
            if not data["name"] or not data["email"]:
                QMessageBox.warning(self, "Invalid Input", "Name and Email are required.")
                return

            from config_manager import AccountConfig
            new_account = AccountConfig(**data)
            # Encrypt password
            new_account.set_password(data["password"])
            self.config_manager.config.accounts.append(new_account)
            self.config_manager.save()
            self._refresh_table()

    @Slot()
    def _on_edit(self):
        current_row = self.table_accounts.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "No Selection", "Select an account to edit.")
            return

        account = self.config_manager.config.accounts[current_row]
        dialog = AccountDialog(account=account, parent=self)
        if dialog.exec() == QDialog.Accepted:
            data = dialog.get_account_data()
            if not data["name"] or not data["email"]:
                QMessageBox.warning(self, "Invalid Input", "Name and Email are required.")
                return

            # Update in-place
            account.name = data["name"]
            account.email = data["email"]
            account.set_password(data["password"])  # Encrypt password
            account.preferred_consumable = data["preferred_consumable"]
            account.crewblend_per_day = data["crewblend_per_day"]
            account.max_daily_draws = data["max_daily_draws"]
            account.blend_cap = data["blend_cap"]
            account.enabled = data["enabled"]

            self.config_manager.save()
            self._refresh_table()

    @Slot()
    def _on_delete(self):
        current_row = self.table_accounts.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "No Selection", "Select an account to delete.")
            return

        account = self.config_manager.config.accounts[current_row]
        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete account '{account.name}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply == QMessageBox.Yes:
            del self.config_manager.config.accounts[current_row]
            self.config_manager.save()
            self._refresh_table()

    @Slot()
    def _on_move_up(self):
        current_row = self.table_accounts.currentRow()
        if current_row <= 0:
            return

        accounts = self.config_manager.config.accounts
        accounts[current_row], accounts[current_row - 1] = accounts[current_row - 1], accounts[current_row]
        self.config_manager.save()
        self._refresh_table()
        self.table_accounts.selectRow(current_row - 1)

    @Slot()
    def _on_move_down(self):
        current_row = self.table_accounts.currentRow()
        accounts = self.config_manager.config.accounts
        if current_row < 0 or current_row >= len(accounts) - 1:
            return

        accounts[current_row], accounts[current_row + 1] = accounts[current_row + 1], accounts[current_row]
        self.config_manager.save()
        self._refresh_table()
        self.table_accounts.selectRow(current_row + 1)

    @Slot(int)
    def _on_login(self, account_idx: int):
        """Launch login worker for specific account."""
        if account_idx in self.active_login_workers:
            QMessageBox.warning(self, "Login In Progress", f"Login already in progress for this account.")
            return

        account = self.config_manager.config.accounts[account_idx]

        if not account.enabled:
            QMessageBox.warning(self, "Account Disabled", f"Account '{account.name}' is disabled.")
            return

        hwnd = find_window(self.config_manager.config.settings.window_title)
        if not hwnd:
            QMessageBox.warning(self, "Game Not Running", "Game window not found. Launch the game first.")
            return

        # Create and start login worker
        worker = LoginWorker(account, self.config_manager)
        worker.log_signal.connect(self._log_to_main)
        worker.finished_signal.connect(lambda success, msg: self._on_login_finished(account_idx, success, msg))

        self.active_login_workers[account_idx] = worker
        worker.start()

        self._log_to_main(f"🚀 Starting login for {account.name}...")

    @Slot(int, bool, str)
    def _on_login_finished(self, account_idx: int, success: bool, message: str):
        """Handle login worker completion."""
        account = self.config_manager.config.accounts[account_idx]

        if success:
            self._log_to_main(f"✅ Login complete: {account.name}")
            QMessageBox.information(self, "Login Complete", f"Login successful for {account.name}.\n{message}")
        else:
            self._log_to_main(f"❌ Login failed: {account.name} - {message}")
            QMessageBox.warning(self, "Login Failed", f"Login failed for {account.name}.\n{message}")

        # Clean up worker
        if account_idx in self.active_login_workers:
            worker = self.active_login_workers[account_idx]
            worker.wait(1000)
            del self.active_login_workers[account_idx]

    def _log_to_main(self, message: str):
        """Log to main window's Live Log if available."""
        # Try to access parent main window
        parent = self.parent()
        while parent:
            if hasattr(parent, '_on_log'):
                parent._on_log(message)
                return
            parent = parent.parent()

    @Slot(int)
    def _on_calibrate_bio(self, account_idx: int):
        """Launch btn_bio calibration overlay for specific account."""
        account = self.config_manager.config.accounts[account_idx]

        hwnd = find_window(self.config_manager.config.settings.window_title)
        if not hwnd:
            reply = QMessageBox.question(
                self,
                "Game Not Running",
                "Game window not found. Launch the game and continue?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        overlay = BioCaptureOverlay(account.name, self.config_manager, self)

        def on_bio_captured(x: int, y: int, ref_w: int, ref_h: int):
            account.btn_bio_x = x
            account.btn_bio_y = y
            account.btn_bio_ref_w = ref_w
            account.btn_bio_ref_h = ref_h
            self.config_manager.save()

            # Update table row with flash animation
            self.table_accounts.item(account_idx, 8).setText(f"({x}, {y})")
            self._flash_row(account_idx)

        overlay.bio_captured.connect(on_bio_captured)
        overlay.exec()

    def _flash_row(self, row: int):
        """Flash row with brief highlight animation."""
        original_color = self.table_accounts.item(row, 0).background()
        highlight_color = QColor(74, 222, 128, 100)

        for col in range(9):  # Don't highlight actions column
            item = self.table_accounts.item(row, col)
            if item:
                item.setBackground(highlight_color)

        def reset_color():
            for col in range(9):
                item = self.table_accounts.item(row, col)
                if item:
                    item.setBackground(original_color)

        QTimer.singleShot(600, reset_color)
