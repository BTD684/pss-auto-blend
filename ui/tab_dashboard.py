"""Dashboard tab: bot controls, options, and account progress table."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QPushButton,
    QCheckBox,
    QComboBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
)

if TYPE_CHECKING:
    from config_manager import ConfigManager
    from core.bot_engine import BotEngine


class DashboardTab(QWidget):
    def __init__(self, config_manager: ConfigManager, bot_engine: BotEngine):
        super().__init__()
        self.config_manager = config_manager
        self.bot_engine = bot_engine
        self.main_window = None  # Set by MainWindow after init

        layout = QVBoxLayout(self)

        # Controls group
        controls_group = QGroupBox("Bot Controls")
        controls_layout = QHBoxLayout()
        controls_group.setLayout(controls_layout)

        self.btn_start = QPushButton("▶️ Start")
        self.btn_start.setMinimumHeight(40)
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #4ADE80;
                color: #12161F;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #5EEA94;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_start.clicked.connect(self._on_start)
        controls_layout.addWidget(self.btn_start)

        self.btn_pause_resume = QPushButton("⏸️ Pause (F7)")
        self.btn_pause_resume.setMinimumHeight(40)
        self.btn_pause_resume.setEnabled(False)
        self.btn_pause_resume.setStyleSheet("""
            QPushButton {
                background-color: #FBBF24;
                color: #12161F;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #FCD34D;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_pause_resume.clicked.connect(self._on_pause_resume)
        controls_layout.addWidget(self.btn_pause_resume)

        self.btn_stop = QPushButton("⏹️ Stop (F8)")
        self.btn_stop.setMinimumHeight(40)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setStyleSheet("""
            QPushButton {
                background-color: #F87171;
                color: #12161F;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #FCA5A5;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_stop.clicked.connect(self._on_stop)
        controls_layout.addWidget(self.btn_stop)

        self.btn_skip_bio = QPushButton("⏭️ Skip to Bio")
        self.btn_skip_bio.setMinimumHeight(40)
        self.btn_skip_bio.setEnabled(False)
        self.btn_skip_bio.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #12161F;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_skip_bio.clicked.connect(self._on_skip_bio)
        controls_layout.addWidget(self.btn_skip_bio)

        self.btn_next_account = QPushButton("⏩ Next Account")
        self.btn_next_account.setMinimumHeight(40)
        self.btn_next_account.setEnabled(False)
        self.btn_next_account.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #12161F;
                border: none;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_next_account.clicked.connect(self._on_next_account)
        controls_layout.addWidget(self.btn_next_account)

        layout.addWidget(controls_group)

        # Options group
        options_group = QGroupBox("Options")
        options_layout = QVBoxLayout()
        options_group.setLayout(options_layout)

        self.chk_auto_collect = QCheckBox("Automatically Collect Resource")
        self.chk_auto_collect.setChecked(self.config_manager.config.settings.auto_collect_resource)
        self.chk_auto_collect.stateChanged.connect(self._on_auto_collect_changed)
        options_layout.addWidget(self.chk_auto_collect)

        gas_mode_layout = QHBoxLayout()
        gas_mode_layout.addWidget(QLabel("Insufficient Gas Mode:"))
        self.combo_gas_mode = QComboBox()
        self.combo_gas_mode.addItems(["auto_collect", "blend_first", "manual_refill"])
        self.combo_gas_mode.setCurrentText(self.config_manager.config.settings.insufficient_gas_mode)
        self.combo_gas_mode.currentTextChanged.connect(self._on_gas_mode_changed)
        gas_mode_layout.addWidget(self.combo_gas_mode)
        gas_mode_layout.addStretch()
        options_layout.addLayout(gas_mode_layout)

        self.chk_stop_at_target = QCheckBox("Stop at crewblend/day target")
        self.chk_stop_at_target.setChecked(self.config_manager.config.settings.stop_at_crewblend_target)
        self.chk_stop_at_target.stateChanged.connect(self._on_stop_at_target_changed)
        options_layout.addWidget(self.chk_stop_at_target)

        layout.addWidget(options_group)

        # Account progress table
        progress_group = QGroupBox("Account Progress")
        progress_layout = QVBoxLayout()
        progress_group.setLayout(progress_layout)

        self.table_progress = QTableWidget()
        self.table_progress.setColumnCount(7)
        self.table_progress.setHorizontalHeaderLabels(["#", "Name", "Enabled", "Blends", "Draws", "Status", "Actions"])
        self.table_progress.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_progress.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table_progress.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_progress.setSelectionBehavior(QTableWidget.SelectRows)
        progress_layout.addWidget(self.table_progress)

        layout.addWidget(progress_group, stretch=1)

        self._refresh_progress_table()

    def _refresh_progress_table(self):
        """Populate table with accounts from config."""
        accounts = self.config_manager.config.accounts
        self.table_progress.setRowCount(len(accounts))

        for idx, acc in enumerate(accounts):
            self.table_progress.setItem(idx, 0, QTableWidgetItem(str(idx + 1)))
            self.table_progress.setItem(idx, 1, QTableWidgetItem(acc.name))
            self.table_progress.setItem(idx, 2, QTableWidgetItem("✅" if acc.enabled else "❌"))
            blends_text = f"0 / {acc.crewblend_per_day}"
            self.table_progress.setItem(idx, 3, QTableWidgetItem(blends_text))
            self.table_progress.setItem(idx, 4, QTableWidgetItem("0"))
            self.table_progress.setItem(idx, 5, QTableWidgetItem("Pending"))

            # Per-row Run button
            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(4)

            btn_run = QPushButton("Run")
            btn_run.setToolTip(f"Run only {acc.name}")
            btn_run.setStyleSheet("""
                QPushButton {
                    background-color: #4ADE80;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 6px 12px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #5EEA94;
                }
                QPushButton:disabled {
                    background-color: #2D3748;
                    color: #64748B;
                }
            """)
            btn_run.clicked.connect(lambda checked, i=idx: self._on_run_single(i))
            actions_layout.addWidget(btn_run)

            self.table_progress.setCellWidget(idx, 6, actions_widget)

    @Slot()
    def _on_start(self):
        """Start all enabled accounts."""
        self._start_bot(single_account_index=None)

    @Slot(int)
    def _on_run_single(self, account_idx: int):
        """Run a single account by index."""
        account = self.config_manager.config.accounts[account_idx]
        if not account.enabled:
            QMessageBox.warning(self, "Account Disabled", f"Account '{account.name}' is disabled. Enable it first.")
            return
        self._start_bot(single_account_index=account_idx)

    def _start_bot(self, single_account_index: Optional[int] = None):
        """Common bot start logic for all accounts or single account."""
        if self.bot_engine.isRunning():
            QMessageBox.warning(self, "Already Running", "Bot is already running.")
            return

        if single_account_index is None:
            # Starting all enabled accounts
            enabled_accounts = [acc for acc in self.config_manager.config.accounts if acc.enabled]
            if not enabled_accounts:
                QMessageBox.warning(self, "No Accounts", "No enabled accounts found. Configure accounts first.")
                return

        # Reset progress table
        self._refresh_progress_table()

        # Create new bot engine with single_account_index
        from core.bot_engine import BotEngine
        self.bot_engine = BotEngine(self.config_manager.config, single_account_index=single_account_index)

        # Reconnect signals
        if self.main_window:
            self.bot_engine.log_signal.connect(self.main_window._on_log)
            self.bot_engine.status_signal.connect(self.update_account_status)
            self.bot_engine.request_manual_action.connect(self.main_window._on_manual_action)
            self.bot_engine.finished_signal.connect(self.main_window._on_finished)

        # Reset and start bot
        self.bot_engine.stop_event.clear()
        self.bot_engine.pause_event.clear()
        self.bot_engine.start()

        # Update button states
        self.btn_start.setEnabled(False)
        self.btn_pause_resume.setEnabled(True)
        self.btn_stop.setEnabled(True)
        self.btn_skip_bio.setEnabled(True)
        self.btn_next_account.setEnabled(True)

    @Slot()
    def _on_pause_resume(self):
        if self.bot_engine.pause_event.is_set():
            self.bot_engine.pause_event.clear()
            self.btn_pause_resume.setText("⏸️ Pause (F7)")
        else:
            self.bot_engine.pause_event.set()
            self.btn_pause_resume.setText("▶️ Resume (F7)")

    @Slot()
    def _on_stop(self):
        self.bot_engine.stop_event.set()
        self.btn_stop.setEnabled(False)

    @Slot()
    def _on_skip_bio(self):
        self.bot_engine.set_override("skip_to_bio")

    @Slot()
    def _on_next_account(self):
        self.bot_engine.set_override("next_account")

    @Slot(int)
    def _on_auto_collect_changed(self, state: int):
        self.config_manager.config.settings.auto_collect_resource = (state == Qt.Checked)
        self.config_manager.save()

    @Slot(str)
    def _on_gas_mode_changed(self, text: str):
        self.config_manager.config.settings.insufficient_gas_mode = text
        self.config_manager.save()

    @Slot(int)
    def _on_stop_at_target_changed(self, state: int):
        self.config_manager.config.settings.stop_at_crewblend_target = (state == Qt.Checked)
        self.config_manager.save()

    def update_account_status(self, account_name: str, state: str):
        """Update status column for account (called from main window via signal)."""
        for row in range(self.table_progress.rowCount()):
            name_item = self.table_progress.item(row, 1)
            if name_item and name_item.text() == account_name:
                self.table_progress.setItem(row, 5, QTableWidgetItem(state))
                break

    def on_bot_finished(self):
        """Reset button states when bot finishes."""
        self.btn_start.setEnabled(True)
        self.btn_pause_resume.setEnabled(False)
        self.btn_pause_resume.setText("⏸️ Pause (F7)")
        self.btn_stop.setEnabled(False)
        self.btn_skip_bio.setEnabled(False)
        self.btn_next_account.setEnabled(False)
