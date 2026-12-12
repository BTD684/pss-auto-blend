"""Main window hosting 4-tab interface + live log panel."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QTabWidget,
    QTextEdit,
    QMessageBox,
    QDialog,
    QLabel,
    QPushButton,
    QDialogButtonBox,
)

if TYPE_CHECKING:
    from config_manager import ConfigManager
    from core.bot_engine import BotEngine

from ui.tab_dashboard import DashboardTab
from ui.tab_accounts import AccountsTab
from ui.tab_wizard import WizardTab
from ui.tab_templates import TemplatesTab
from ui.tab_feature_test import FeatureTestTab


class ManualActionDialog(QDialog):
    """Modal dialog for manual action requests."""

    def __init__(self, message: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Manual Action Required")
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        label = QLabel(message)
        label.setWordWrap(True)
        label.setStyleSheet("""
            QLabel {
                color: #F1F5F9;
                font-size: 13px;
                padding: 15px;
                background-color: #1E293B;
                border: 1px solid #475569;
                border-radius: 6px;
            }
        """)
        layout.addWidget(label)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok)
        button_box.accepted.connect(self.accept)
        layout.addWidget(button_box)


class MainWindow(QMainWindow):
    def __init__(self, config_manager: ConfigManager, bot_engine: BotEngine):
        super().__init__()
        self.config_manager = config_manager
        self.bot_engine = bot_engine

        self.setWindowTitle("PSS Auto Blend & Resource Manager")
        self.setMinimumSize(1000, 700)

        # Apply dark slate theme
        self._apply_theme()

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        # Tab widget
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, stretch=3)

        # Initialize tabs
        self.dashboard_tab = DashboardTab(config_manager, bot_engine)
        self.accounts_tab = AccountsTab(config_manager)
        self.wizard_tab = WizardTab(config_manager)
        self.templates_tab = TemplatesTab(config_manager)
        self.feature_test_tab = FeatureTestTab(config_manager)

        self.tabs.addTab(self.dashboard_tab, "Dashboard")
        self.tabs.addTab(self.accounts_tab, "Accounts")
        self.tabs.addTab(self.wizard_tab, "Wizard")
        self.tabs.addTab(self.templates_tab, "Templates")
        self.tabs.addTab(self.feature_test_tab, "Feature Test")

        # Live log panel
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
        main_layout.addWidget(log_label)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(200)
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
        main_layout.addWidget(self.log_text, stretch=1)

        # Connect signals
        self.bot_engine.log_signal.connect(self._on_log)
        self.bot_engine.status_signal.connect(self._on_status)
        self.bot_engine.request_manual_action.connect(self._on_manual_action)
        self.bot_engine.finished_signal.connect(self._on_finished)

        # Share main window reference with tabs for unified logging
        self.dashboard_tab.main_window = self
        self.templates_tab.main_window = self
        self.wizard_tab.main_window = self
        self.feature_test_tab.main_window = self

    def _apply_theme(self):
        """Apply comprehensive dark slate QSS theme with improved contrast."""
        self.setStyleSheet("""
            /* Base window and widget styling */
            QMainWindow, QWidget {
                background-color: #0F1419;
                color: #F1F5F9;
                font-family: "Segoe UI", Arial, sans-serif;
                font-size: 12px;
            }

            /* Tab widget styling */
            QTabWidget::pane {
                border: 1px solid #334155;
                background-color: #0F1419;
                border-radius: 6px;
                top: -1px;
            }

            QTabBar::tab {
                background-color: #1E293B;
                color: #94A3B8;
                padding: 10px 20px;
                margin-right: 2px;
                border: 1px solid #334155;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                min-width: 100px;
            }

            QTabBar::tab:selected {
                background-color: #0F1419;
                color: #F1F5F9;
                border-bottom: 3px solid #60A5FA;
                font-weight: bold;
            }

            QTabBar::tab:hover:!selected {
                background-color: #2D3748;
                color: #E2E8F0;
            }

            /* Group box styling */
            QGroupBox {
                background-color: #1E293B;
                border: 1px solid #334155;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 18px;
                font-weight: bold;
                color: #F1F5F9;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 4px 10px;
                color: #F1F5F9;
                font-size: 13px;
            }

            /* Label styling */
            QLabel {
                color: #F1F5F9;
                background-color: transparent;
            }

            /* Checkbox styling */
            QCheckBox {
                color: #F1F5F9;
                spacing: 8px;
            }

            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #475569;
                border-radius: 4px;
                background-color: #1E293B;
            }

            QCheckBox::indicator:checked {
                background-color: #60A5FA;
                border-color: #60A5FA;
            }

            QCheckBox::indicator:hover {
                border-color: #94A3B8;
            }

            /* ComboBox styling */
            QComboBox {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 10px;
                min-width: 150px;
            }

            QComboBox:hover {
                border-color: #94A3B8;
            }

            QComboBox::drop-down {
                border: none;
                width: 20px;
            }

            QComboBox QAbstractItemView {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                selection-background-color: #60A5FA;
                selection-color: #0F1419;
            }

            /* SpinBox styling */
            QSpinBox {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px;
            }

            QSpinBox:hover {
                border-color: #94A3B8;
            }

            /* LineEdit styling */
            QLineEdit {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 8px;
            }

            QLineEdit:focus {
                border-color: #60A5FA;
            }

            /* ListWidget styling */
            QListWidget {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 4px;
            }

            QListWidget::item {
                padding: 6px;
                border-radius: 4px;
                color: #F1F5F9;
            }

            QListWidget::item:selected {
                background-color: #60A5FA;
                color: #0F1419;
            }

            QListWidget::item:hover:!selected {
                background-color: #2D3748;
            }

            /* Table widget styling */
            QTableWidget {
                background-color: #1E293B;
                color: #F1F5F9;
                border: 1px solid #475569;
                border-radius: 6px;
                gridline-color: #334155;
                selection-background-color: #60A5FA;
                selection-color: #0F1419;
            }

            QTableWidget::item {
                padding: 6px;
                color: #F1F5F9;
            }

            QHeaderView::section {
                background-color: #2D3748;
                color: #E2E8F0;
                border: none;
                border-right: 1px solid #475569;
                border-bottom: 1px solid #475569;
                padding: 8px;
                font-weight: bold;
            }

            /* ScrollBar styling */
            QScrollBar:vertical {
                background-color: #1E293B;
                width: 12px;
                border-radius: 6px;
            }

            QScrollBar::handle:vertical {
                background-color: #475569;
                border-radius: 6px;
                min-height: 20px;
            }

            QScrollBar::handle:vertical:hover {
                background-color: #64748B;
            }

            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }

            QScrollBar:horizontal {
                background-color: #1E293B;
                height: 12px;
                border-radius: 6px;
            }

            QScrollBar::handle:horizontal {
                background-color: #475569;
                border-radius: 6px;
                min-width: 20px;
            }

            QScrollBar::handle:horizontal:hover {
                background-color: #64748B;
            }

            /* Dialog styling */
            QDialog {
                background-color: #0F1419;
            }

            QDialogButtonBox QPushButton {
                background-color: #60A5FA;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 8px 20px;
                font-weight: bold;
                min-width: 80px;
            }

            QDialogButtonBox QPushButton:hover {
                background-color: #3B82F6;
            }

            /* MessageBox styling */
            QMessageBox {
                background-color: #0F1419;
            }

            QMessageBox QLabel {
                color: #F1F5F9;
            }
        """)

    @Slot(str)
    def _on_log(self, message: str):
        self.log_text.append(message)
        # Auto-scroll to bottom
        cursor = self.log_text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log_text.setTextCursor(cursor)

    @Slot(str, str)
    def _on_status(self, account_name: str, state: str):
        # Update dashboard table status
        self.dashboard_tab.update_account_status(account_name, state)

    @Slot(str)
    def _on_manual_action(self, message: str):
        dialog = ManualActionDialog(message, self)
        dialog.exec()
        # Resume bot after user confirms
        self.bot_engine.pause_event.clear()

    @Slot(str)
    def _on_finished(self, reason: str):
        self._on_log(f"\n🏁 Bot finished: {reason}")
        self.dashboard_tab.on_bot_finished()
        QMessageBox.information(self, "Bot Completed", f"Bot execution finished:\n{reason}")

    def closeEvent(self, event):
        if self.bot_engine.isRunning():
            reply = QMessageBox.question(
                self,
                "Confirm Exit",
                "Bot is still running. Stop and exit?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self.bot_engine.stop_event.set()
                self.bot_engine.wait(2000)
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()
