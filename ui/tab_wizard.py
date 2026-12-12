"""Wizard tab: Table-based calibration with per-row actions and single-item editing."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Qt, QRect, QPoint, QPropertyAnimation, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLabel,
    QDialog,
    QMessageBox,
    QFormLayout,
    QSpinBox,
    QDialogButtonBox,
)
from PySide6.QtGui import QPainter, QColor, QPen

import keyboard

if TYPE_CHECKING:
    from config_manager import ConfigManager, PointColor, RectROI

from config_manager import CALIBRATION_POINTS, CALIBRATION_ROIS, PointColor, RectROI
from core.vision import get_pixel_rgb_rel
from core.win_input import find_window


class CalibrationOverlay(QWidget):
    """Transparent overlay for ROI click-drag capture."""

    roi_captured = Signal(int, int, int, int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)

        self.start_pos: QPoint | None = None
        self.current_pos: QPoint | None = None
        self.is_capturing = False

    def keyPressEvent(self, event):
        """Allow Esc to cancel capture."""
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start_pos = event.pos()
            self.current_pos = event.pos()
            self.is_capturing = True
            self.update()
        elif event.button() == Qt.RightButton:
            # Right-click to cancel
            self.close()

    def mouseMoveEvent(self, event):
        if self.is_capturing:
            self.current_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.is_capturing:
            self.is_capturing = False
            if self.start_pos and self.current_pos:
                x1, y1 = self.start_pos.x(), self.start_pos.y()
                x2, y2 = self.current_pos.x(), self.current_pos.y()
                x = min(x1, x2)
                y = min(y1, y2)
                w = abs(x2 - x1)
                h = abs(y2 - y1)
                if w > 5 and h > 5:
                    self.roi_captured.emit(x, y, w, h)
                    self.close()
                else:
                    # Too small, show feedback and don't close
                    self.start_pos = None
                    self.current_pos = None
                    self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Always paint subtle dark backdrop to prevent click-through on Windows
        painter.fillRect(self.rect(), QColor(0, 0, 0, 20))

        if self.is_capturing and self.start_pos and self.current_pos:
            x1, y1 = self.start_pos.x(), self.start_pos.y()
            x2, y2 = self.current_pos.x(), self.current_pos.y()

            rect = QRect(QPoint(x1, y1), QPoint(x2, y2)).normalized()

            # Semi-transparent fill
            painter.fillRect(rect, QColor(96, 165, 250, 80))

            # Border
            pen = QPen(QColor(96, 165, 250), 2)
            painter.setPen(pen)
            painter.drawRect(rect)


class EditDialog(QDialog):
    """Dialog for direct numeric editing of coordinates and RGB values."""

    def __init__(self, key: str, item_type: str, current_data: PointColor | RectROI | None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Edit {key}")
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = QFormLayout(self)

        self.key = key
        self.item_type = item_type

        if item_type == "point":
            self.spin_x = QSpinBox()
            self.spin_x.setRange(0, 9999)
            self.spin_x.setValue(current_data.x if current_data else 0)
            layout.addRow("X:", self.spin_x)

            self.spin_y = QSpinBox()
            self.spin_y.setRange(0, 9999)
            self.spin_y.setValue(current_data.y if current_data else 0)
            layout.addRow("Y:", self.spin_y)

            self.spin_r = QSpinBox()
            self.spin_r.setRange(0, 255)
            self.spin_r.setValue(current_data.rgb[0] if current_data and current_data.rgb else 0)
            layout.addRow("R:", self.spin_r)

            self.spin_g = QSpinBox()
            self.spin_g.setRange(0, 255)
            self.spin_g.setValue(current_data.rgb[1] if current_data and current_data.rgb else 0)
            layout.addRow("G:", self.spin_g)

            self.spin_b = QSpinBox()
            self.spin_b.setRange(0, 255)
            self.spin_b.setValue(current_data.rgb[2] if current_data and current_data.rgb else 0)
            layout.addRow("B:", self.spin_b)

        else:  # ROI
            self.spin_x = QSpinBox()
            self.spin_x.setRange(0, 9999)
            self.spin_x.setValue(current_data.x if current_data else 0)
            layout.addRow("X:", self.spin_x)

            self.spin_y = QSpinBox()
            self.spin_y.setRange(0, 9999)
            self.spin_y.setValue(current_data.y if current_data else 0)
            layout.addRow("Y:", self.spin_y)

            self.spin_w = QSpinBox()
            self.spin_w.setRange(1, 9999)
            self.spin_w.setValue(current_data.w if current_data else 100)
            layout.addRow("Width:", self.spin_w)

            self.spin_h = QSpinBox()
            self.spin_h.setRange(1, 9999)
            self.spin_h.setValue(current_data.h if current_data else 100)
            layout.addRow("Height:", self.spin_h)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)

    def get_data(self) -> dict:
        """Return edited data."""
        if self.item_type == "point":
            return {
                "x": self.spin_x.value(),
                "y": self.spin_y.value(),
                "rgb": [self.spin_r.value(), self.spin_g.value(), self.spin_b.value()],
            }
        else:
            return {
                "x": self.spin_x.value(),
                "y": self.spin_y.value(),
                "w": self.spin_w.value(),
                "h": self.spin_h.value(),
            }


class SingleItemCaptureOverlay(QDialog):
    """Non-intrusive always-on-top overlay for single-item F9/ROI capture."""

    item_captured = Signal()
    f9_triggered = Signal()  # Signal to marshal F9 from keyboard thread to Qt main thread

    def __init__(self, config_manager: ConfigManager, key: str, item_type: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.config_manager = config_manager
        self.key = key
        self.item_type = item_type
        self._captured = False  # Track if item was successfully captured
        self._f9_hook = None  # Store F9 hook reference
        self._is_closing = False  # Guard against emissions after close

        self.setWindowTitle(f"Capturing: {key}")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(False)

        # Compact overlay
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        # Instruction label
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

        if item_type == "point":
            self.label.setText(f"📍 <b>{key}</b><br>Hover and press <b>F9</b> to capture")
        else:
            self.label.setText(f"🔲 <b>{key}</b><br>Click button below to capture ROI")

        layout.addWidget(self.label)

        # ROI capture button (only for ROI items)
        if item_type == "roi":
            self.btn_capture = QPushButton("🎯 Capture ROI")
            self.btn_capture.setStyleSheet("""
                QPushButton {
                    background-color: #60A5FA;
                    color: #0F1419;
                    border: none;
                    border-radius: 6px;
                    padding: 10px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3B82F6;
                }
            """)
            self.btn_capture.clicked.connect(self._on_capture_roi)
            layout.addWidget(self.btn_capture)

        # Cancel button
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

        # Register F9 for point capture
        if item_type == "point":
            # Connect signal to main-thread handler
            self.f9_triggered.connect(self._handle_f9_on_main_thread)
            # Register keyboard hook (runs on background thread)
            self._f9_hook = keyboard.on_press_key("f9", self._on_f9_pressed_hook)

        # Position in top-right corner
        self.resize(300, 150)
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
                self.label.setText(f"❌ <b>{self.key}</b><br>Game window not found!")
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
            rgb_tuple = get_pixel_rgb_rel(x_raw, y_raw, hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            # CRITICAL: Cast to int (screen_to_client may return float)
            x = int(round(x_raw))
            y = int(round(y_raw))
            rgb = [int(rgb_tuple[0]), int(rgb_tuple[1]), int(rgb_tuple[2])]
            ref_w = int(rect.width)
            ref_h = int(rect.height)

            # Validate data before save
            if x < 0 or y < 0:
                raise ValueError(f"Cursor outside client area: ({x}, {y})")
            if ref_w <= 0 or ref_h <= 0:
                raise ValueError(f"Invalid window size: {ref_w}x{ref_h}")
            if x >= ref_w or y >= ref_h:
                raise ValueError(f"Cursor outside client bounds: ({x}, {y}) >= ({ref_w}, {ref_h})")

            # Save immediately
            point = PointColor(x=x, y=y, rgb=rgb, ref_w=ref_w, ref_h=ref_h)
            self.config_manager.config.points[self.key] = point
            self.config_manager.save()

            self.label.setText(f"✅ <b>{self.key}</b><br>Saved: ({x}, {y}) RGB={rgb}")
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

            # Emit signal immediately, then close after delay
            self.item_captured.emit()
            QTimer.singleShot(1000, self.accept)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.label.setText(f"❌ <b>{self.key}</b><br>Error: {e}")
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

    @Slot()
    def _on_capture_roi(self):
        """Launch ROI overlay for drag capture."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                QMessageBox.warning(self, "Window Not Found", "Game window not found. Launch the game first.")
                return

            from core.win_input import get_client_rect_screen
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            self._ref_width = rect.width
            self._ref_height = rect.height

            # Create ROI overlay
            self.overlay = CalibrationOverlay()

            # Get DPI scale factor for coordinate conversion
            from PySide6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            dpi_scale = screen.devicePixelRatio()
            self._dpi_scale = dpi_scale

            # Set geometry in logical coordinates (Qt expects DIP)
            self.overlay.setGeometry(
                int(rect.left / dpi_scale),
                int(rect.top / dpi_scale),
                int(rect.width / dpi_scale),
                int(rect.height / dpi_scale)
            )
            self.overlay.roi_captured.connect(self._on_roi_captured)
            self.overlay.show()

        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to start ROI capture: {e}")

    @Slot(int, int, int, int)
    def _on_roi_captured(self, x: int, y: int, w: int, h: int):
        """Save ROI immediately after capture (coordinates are in logical DIP from Qt)."""
        try:
            # Convert Qt logical coordinates to physical pixels
            dpi_scale = getattr(self, '_dpi_scale', 1.0)
            x_phys = int(round(x * dpi_scale))
            y_phys = int(round(y * dpi_scale))
            w_phys = int(round(w * dpi_scale))
            h_phys = int(round(h * dpi_scale))

            ref_w = int(self._ref_width)
            ref_h = int(self._ref_height)

            # Validate data before save
            if x_phys < 0 or y_phys < 0:
                raise ValueError(f"ROI position outside client area: ({x_phys}, {y_phys})")
            if w_phys <= 0 or h_phys <= 0:
                raise ValueError(f"ROI has zero/negative size: {w_phys}x{h_phys}")
            if ref_w <= 0 or ref_h <= 0:
                raise ValueError(f"Invalid window size: {ref_w}x{ref_h}")
            if x_phys >= ref_w or y_phys >= ref_h:
                raise ValueError(f"ROI position outside bounds: ({x_phys}, {y_phys}) >= ({ref_w}, {ref_h})")
            if x_phys + w_phys > ref_w or y_phys + h_phys > ref_h:
                self.label.setText(f"⚠️ <b>{self.key}</b><br>ROI clipped to window bounds")
                # Clip to bounds instead of rejecting
                w_phys = min(w_phys, ref_w - x_phys)
                h_phys = min(h_phys, ref_h - y_phys)

            # Save immediately
            roi = RectROI(x=x_phys, y=y_phys, w=w_phys, h=h_phys, ref_w=ref_w, ref_h=ref_h)
            self.config_manager.config.rois[self.key] = roi
            self.config_manager.save()

            self.label.setText(f"✅ <b>{self.key}</b><br>Saved: ({x_phys}, {y_phys}, {w_phys}, {h_phys})")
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

            # Emit signal immediately, then close after delay
            self.item_captured.emit()
            QTimer.singleShot(1000, self.accept)

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.label.setText(f"❌ <b>{self.key}</b><br>Save error: {e}")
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


class WizardTab(QWidget):
    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.config_manager = config_manager
        self.main_window = None  # Set by MainWindow after init

        layout = QVBoxLayout(self)

        # Info label
        info_label = QLabel(
            "Calibration wizard: Use per-row actions to calibrate or edit individual items.\n"
            "Recalibrate: F9 hover-capture for points, drag-to-crop for ROIs. Edit: direct numeric adjustment.\n"
            "Mass Calibrate: Sequential auto-advancing calibration through all unconfigured items."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("""
            QLabel {
                background-color: #1E293B;
                color: #F1F5F9;
                padding: 15px;
                border: 2px solid #60A5FA;
                border-radius: 6px;
                font-size: 12px;
            }
        """)
        layout.addWidget(info_label)

        # Mass Calibrate controls
        mass_calibrate_layout = QHBoxLayout()

        self.btn_mass_calibrate = QPushButton("🎯 Mass Calibrate")
        self.btn_mass_calibrate.setStyleSheet("""
            QPushButton {
                background-color: #4ADE80;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5EEA94;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_mass_calibrate.clicked.connect(self._on_mass_calibrate)
        mass_calibrate_layout.addWidget(self.btn_mass_calibrate)

        self.btn_mass_calibrate_back = QPushButton("⬅️ Back")
        self.btn_mass_calibrate_back.setEnabled(False)
        self.btn_mass_calibrate_back.setStyleSheet("""
            QPushButton {
                background-color: #94A3B8;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #CBD5E1;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_mass_calibrate_back.clicked.connect(self._on_mass_calibrate_back)
        mass_calibrate_layout.addWidget(self.btn_mass_calibrate_back)

        self.btn_mass_calibrate_skip = QPushButton("⏭️ Skip")
        self.btn_mass_calibrate_skip.setEnabled(False)
        self.btn_mass_calibrate_skip.setStyleSheet("""
            QPushButton {
                background-color: #FBBF24;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #FCD34D;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_mass_calibrate_skip.clicked.connect(self._on_mass_calibrate_skip)
        mass_calibrate_layout.addWidget(self.btn_mass_calibrate_skip)

        self.btn_mass_calibrate_stop = QPushButton("⏹ Stop")
        self.btn_mass_calibrate_stop.setEnabled(False)
        self.btn_mass_calibrate_stop.setStyleSheet("""
            QPushButton {
                background-color: #F87171;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #FCA5A5;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_mass_calibrate_stop.clicked.connect(self._on_mass_calibrate_stop)
        mass_calibrate_layout.addWidget(self.btn_mass_calibrate_stop)

        self.label_mass_calibrate_status = QLabel("")
        self.label_mass_calibrate_status.setStyleSheet("QLabel { color: #94A3B8; font-style: italic; }")
        mass_calibrate_layout.addWidget(self.label_mass_calibrate_status)

        self.btn_delete_all = QPushButton("🗑️ Delete All Coordinates")
        self.btn_delete_all.setStyleSheet("""
            QPushButton {
                background-color: #DC2626;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #B91C1C;
            }
        """)
        self.btn_delete_all.clicked.connect(self._on_delete_all)
        mass_calibrate_layout.addWidget(self.btn_delete_all)

        mass_calibrate_layout.addStretch()
        layout.addLayout(mass_calibrate_layout)

        # Mass Test controls
        mass_test_layout = QHBoxLayout()

        self.btn_mass_test = QPushButton("🧪 Mass Test (Sequential)")
        self.btn_mass_test.setStyleSheet("""
            QPushButton {
                background-color: #38BDF8;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #60D0FF;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_mass_test.clicked.connect(self._on_mass_test)
        mass_test_layout.addWidget(self.btn_mass_test)

        self.btn_stop_mass_test = QPushButton("⏹ Stop Test")
        self.btn_stop_mass_test.setEnabled(False)
        self.btn_stop_mass_test.setStyleSheet("""
            QPushButton {
                background-color: #F87171;
                color: #0F1419;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #FCA5A5;
            }
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_stop_mass_test.clicked.connect(self._on_stop_mass_test)
        mass_test_layout.addWidget(self.btn_stop_mass_test)

        self.label_mass_test_status = QLabel("")
        self.label_mass_test_status.setStyleSheet("QLabel { color: #94A3B8; font-style: italic; }")
        mass_test_layout.addWidget(self.label_mass_test_status)
        mass_test_layout.addStretch()
        layout.addLayout(mass_test_layout)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Status", "Type", "Key", "Description", "Preview", "Actions"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)

        self._mass_test_running = False
        self._mass_test_timer = QTimer()
        self._mass_test_timer.timeout.connect(self._run_next_test)
        self._mass_test_queue = []

        self._mass_calibrate_running = False
        self._mass_calibrate_queue = []
        self._mass_calibrate_current_overlay = None

        self._populate_table()

    def _populate_table(self):
        """Populate table with all calibration items."""
        all_items = [(key, hint, "point") for key, hint in CALIBRATION_POINTS] + \
                    [(key, hint, "roi") for key, hint in CALIBRATION_ROIS]

        self.table.setRowCount(len(all_items))

        for row, (key, hint, item_type) in enumerate(all_items):
            # Status
            is_configured = (key in self.config_manager.config.points) if item_type == "point" else (key in self.config_manager.config.rois)
            status_item = QTableWidgetItem("✅" if is_configured else "❌")
            status_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 0, status_item)

            # Type
            type_item = QTableWidgetItem("Point" if item_type == "point" else "ROI")
            type_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 1, type_item)

            # Key
            key_item = QTableWidgetItem(key)
            self.table.setItem(row, 2, key_item)

            # Description
            desc_item = QTableWidgetItem(hint)
            self.table.setItem(row, 3, desc_item)

            # Preview
            preview_text = ""
            if is_configured:
                if item_type == "point":
                    pt = self.config_manager.config.points[key]
                    preview_text = f"({pt.x}, {pt.y}) RGB={pt.rgb}"
                else:
                    roi = self.config_manager.config.rois[key]
                    preview_text = f"({roi.x}, {roi.y}, {roi.w}, {roi.h})"
            preview_item = QTableWidgetItem(preview_text)
            self.table.setItem(row, 4, preview_item)

            # Actions
            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(4)

            btn_recalibrate = QPushButton("🎯")
            btn_recalibrate.setToolTip("Recalibrate (F9/ROI overlay)")
            btn_recalibrate.setStyleSheet("""
                QPushButton {
                    background-color: #60A5FA;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3B82F6;
                }
            """)
            btn_recalibrate.clicked.connect(lambda checked, k=key, t=item_type: self._on_recalibrate(k, t))
            actions_layout.addWidget(btn_recalibrate)

            btn_edit = QPushButton("✏️")
            btn_edit.setToolTip("Edit coordinates")
            btn_edit.setStyleSheet("""
                QPushButton {
                    background-color: #94A3B8;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #CBD5E1;
                }
            """)
            btn_edit.clicked.connect(lambda checked, k=key, t=item_type: self._on_edit(k, t))
            actions_layout.addWidget(btn_edit)

            btn_test = QPushButton("🧪")
            btn_test.setToolTip("Test this item")
            btn_test.setStyleSheet("""
                QPushButton {
                    background-color: #38BDF8;
                    color: #0F1419;
                    border: none;
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #60D0FF;
                }
            """)
            btn_test.clicked.connect(lambda checked, k=key, t=item_type, r=row: self._on_test_item(k, t, r))
            actions_layout.addWidget(btn_test)

            self.table.setCellWidget(row, 5, actions_widget)

    @Slot(str, str)
    def _on_recalibrate(self, key: str, item_type: str):
        """Launch single-item capture overlay."""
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

        overlay = SingleItemCaptureOverlay(self.config_manager, key, item_type, self)
        overlay.item_captured.connect(lambda: self._on_item_saved(key))
        overlay.exec()

    @Slot(str, str)
    def _on_edit(self, key: str, item_type: str):
        """Open numeric edit dialog for direct coordinate adjustment."""
        current_data = None
        if item_type == "point":
            current_data = self.config_manager.config.points.get(key)
        else:
            current_data = self.config_manager.config.rois.get(key)

        dialog = EditDialog(key, item_type, current_data, self)
        if dialog.exec() == QDialog.Accepted:
            data = dialog.get_data()

            # Get reference dimensions from game window
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if hwnd:
                from core.win_input import get_client_rect_screen
                rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                ref_w, ref_h = rect.width, rect.height
            else:
                # Use existing ref dimensions or defaults
                if current_data:
                    ref_w = current_data.ref_w if hasattr(current_data, 'ref_w') else 0
                    ref_h = current_data.ref_h if hasattr(current_data, 'ref_h') else 0
                else:
                    ref_w, ref_h = 0, 0

            # Save immediately
            if item_type == "point":
                self.config_manager.config.points[key] = PointColor(
                    x=data["x"], y=data["y"], rgb=data["rgb"], ref_w=ref_w, ref_h=ref_h
                )
            else:
                self.config_manager.config.rois[key] = RectROI(
                    x=data["x"], y=data["y"], w=data["w"], h=data["h"], ref_w=ref_w, ref_h=ref_h
                )

            self.config_manager.save()
            self._on_item_saved(key)

    @Slot(str)
    def _on_item_saved(self, key: str):
        """Update table row and animate highlight after save."""
        # Find row for this key
        for row in range(self.table.rowCount()):
            key_item = self.table.item(row, 2)
            if key_item and key_item.text() == key:
                # Update status
                status_item = self.table.item(row, 0)
                if status_item:
                    status_item.setText("✅")

                # Update preview
                type_item = self.table.item(row, 1)
                preview_item = self.table.item(row, 4)

                if type_item and preview_item:
                    item_type = type_item.text().lower()
                    preview_text = ""
                    if item_type == "point" and key in self.config_manager.config.points:
                        pt = self.config_manager.config.points[key]
                        preview_text = f"({pt.x}, {pt.y}) RGB={pt.rgb}"
                    elif item_type == "roi" and key in self.config_manager.config.rois:
                        roi = self.config_manager.config.rois[key]
                        preview_text = f"({roi.x}, {roi.y}, {roi.w}, {roi.h})"
                    preview_item.setText(preview_text)

                # Flash highlight animation
                self._flash_row(row)

                # Auto-scroll to next unconfigured item
                self._scroll_to_next_unconfigured(row)
                break

    def _flash_row(self, row: int):
        """Flash row with brief highlight animation."""
        # Safety check for valid row
        if row < 0 or row >= self.table.rowCount():
            return

        # Get original color from first item (use default transparent if None)
        first_item = self.table.item(row, 0)
        if not first_item:
            return

        # Always reset to default transparent background, not captured color (avoid capturing highlight)
        original_color = QColor(0, 0, 0, 0)
        highlight_color = QColor(74, 222, 128, 100)  # Green with transparency

        # Set highlight
        for col in range(5):  # Don't highlight actions column
            item = self.table.item(row, col)
            if item:
                item.setBackground(highlight_color)

        # Remove highlight after delay
        def reset_color():
            for col in range(5):
                item = self.table.item(row, col)
                if item:
                    item.setBackground(original_color)

        QTimer.singleShot(600, reset_color)

    def _scroll_to_next_unconfigured(self, current_row: int):
        """Auto-scroll to next unconfigured item after current row."""
        for row in range(current_row + 1, self.table.rowCount()):
            status_item = self.table.item(row, 0)
            if status_item and status_item.text() == "❌":
                self.table.scrollToItem(status_item)
                self.table.selectRow(row)
                return

        # If no unconfigured items after current, check from beginning
        for row in range(current_row):
            status_item = self.table.item(row, 0)
            if status_item and status_item.text() == "❌":
                self.table.scrollToItem(status_item)
                self.table.selectRow(row)
                return

    @Slot(str, str, int)
    def _on_test_item(self, key: str, item_type: str, row: int):
        """Test a single calibration item."""
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log_to_parent(f"❌ Test '{key}': Game window not found")
                return

            from core.win_input import get_client_rect_screen, client_to_screen
            rect = get_client_rect_screen(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            if item_type == "point":
                pt = self.config_manager.config.points.get(key)
                if not pt:
                    self._log_to_parent(f"❌ Test '{key}': Not configured")
                    return

                # Scale coordinates
                scale_x = rect.width / pt.ref_w if pt.ref_w > 0 else 1.0
                scale_y = rect.height / pt.ref_h if pt.ref_h > 0 else 1.0
                scaled_x = int(pt.x * scale_x)
                scaled_y = int(pt.y * scale_y)

                # Sample RGB
                from core.vision import get_pixel_rgb_rel
                rgb = get_pixel_rgb_rel(scaled_x, scaled_y, hwnd=hwnd, title=self.config_manager.config.settings.window_title)

                # Test click (non-blocking)
                sx, sy = client_to_screen(hwnd, scaled_x, scaled_y)
                self._log_to_parent(f"✅ Test '{key}': ({scaled_x}, {scaled_y}) RGB={rgb} @ screen ({sx}, {sy})")

                # Flash row
                self._flash_row(row)

            else:  # ROI
                roi = self.config_manager.config.rois.get(key)
                if not roi:
                    self._log_to_parent(f"❌ Test '{key}': Not configured")
                    return

                # Scale ROI
                scale_x = rect.width / roi.ref_w if roi.ref_w > 0 else 1.0
                scale_y = rect.height / roi.ref_h if roi.ref_h > 0 else 1.0
                scaled_roi = RectROI(
                    x=int(roi.x * scale_x),
                    y=int(roi.y * scale_y),
                    w=int(roi.w * scale_x),
                    h=int(roi.h * scale_y)
                )

                # Run OCR
                from core.vision import read_roi_text, normalize_ocr_text
                text = read_roi_text(scaled_roi, hwnd=hwnd, title=self.config_manager.config.settings.window_title)
                normalized = normalize_ocr_text(text)
                self._log_to_parent(f"✅ Test '{key}': '{text}' → '{normalized}'")

                # Flash row
                self._flash_row(row)

        except Exception as e:
            self._log_to_parent(f"❌ Test '{key}': {e}")

    @Slot()
    def _on_mass_test(self):
        """Start sequential mass test of all configured items."""
        self._mass_test_queue = []

        for row in range(self.table.rowCount()):
            status_item = self.table.item(row, 0)
            if status_item and status_item.text() == "✅":
                key_item = self.table.item(row, 2)
                type_item = self.table.item(row, 1)
                if key_item and type_item:
                    key = key_item.text()
                    item_type = type_item.text().lower()
                    self._mass_test_queue.append((key, item_type, row))

        if not self._mass_test_queue:
            QMessageBox.information(self, "No Items", "No configured items to test.")
            return

        self._log_to_parent(f"\n🧪 Mass Test: {len(self._mass_test_queue)} items")
        self._mass_test_running = True
        self.btn_mass_test.setEnabled(False)
        self.btn_stop_mass_test.setEnabled(True)
        self.label_mass_test_status.setText(f"Testing 0/{len(self._mass_test_queue)}...")
        self._mass_test_timer.start(800)  # 800ms delay between tests

    @Slot()
    def _on_stop_mass_test(self):
        """Stop mass test."""
        self._mass_test_running = False
        self._mass_test_timer.stop()
        self.btn_mass_test.setEnabled(True)
        self.btn_stop_mass_test.setEnabled(False)
        self.label_mass_test_status.setText("Test stopped")

    def _run_next_test(self):
        """Run next item in mass test queue."""
        if not self._mass_test_running or not self._mass_test_queue:
            self._on_stop_mass_test()
            self.label_mass_test_status.setText("Test complete")
            return

        key, item_type, row = self._mass_test_queue.pop(0)
        remaining = len(self._mass_test_queue)
        total = remaining + 1
        self.label_mass_test_status.setText(f"Testing {total - remaining}/{total}: {key}")
        self._on_test_item(key, item_type, row)

    def _log_to_parent(self, message: str):
        """Log message to main window's live log."""
        if self.main_window and hasattr(self.main_window, '_on_log'):
            self.main_window._on_log(message)

    @Slot()
    def _on_mass_calibrate(self):
        """Start Mass Calibrate: sequential auto-advancing calibration."""
        # Build queue of all unconfigured items
        self._mass_calibrate_queue = []
        for row in range(self.table.rowCount()):
            status_item = self.table.item(row, 0)
            if status_item and status_item.text() == "❌":
                key_item = self.table.item(row, 2)
                type_item = self.table.item(row, 1)
                if key_item and type_item:
                    key = key_item.text()
                    item_type = type_item.text().lower()
                    self._mass_calibrate_queue.append((key, item_type, row))

        if not self._mass_calibrate_queue:
            QMessageBox.information(self, "All Configured", "All items are already configured. Nothing to calibrate.")
            return

        # Confirm with user
        reply = QMessageBox.question(
            self,
            "Mass Calibrate",
            f"Start sequential calibration of {len(self._mass_calibrate_queue)} unconfigured items?\n\n"
            "You'll be prompted for each item with F9 (points) or drag-to-crop (ROIs).\n"
            "Each item auto-saves and advances to the next.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply != QMessageBox.Yes:
            return

        self._log_to_parent(f"\n🎯 Mass Calibrate: {len(self._mass_calibrate_queue)} items")
        self._mass_calibrate_running = True
        self.btn_mass_calibrate.setEnabled(False)
        self.btn_mass_calibrate_back.setEnabled(True)
        self.btn_mass_calibrate_skip.setEnabled(True)
        self.btn_mass_calibrate_stop.setEnabled(True)
        self.btn_mass_test.setEnabled(False)

        # Start with first item
        self._start_next_mass_calibrate()

    @Slot()
    def _on_mass_calibrate_back(self):
        """Go back to previous item in Mass Calibrate."""
        if self._mass_calibrate_current_overlay:
            self._mass_calibrate_current_overlay.reject()
            self._mass_calibrate_current_overlay = None

        # For now, just log - full back navigation would need a stack
        self._log_to_parent("⬅️ Back: returning to previous item (not yet implemented)")
        QMessageBox.information(self, "Back", "Back navigation coming soon. Use Stop and restart from that item.")

    @Slot()
    def _on_mass_calibrate_skip(self):
        """Skip current item in Mass Calibrate and move to next."""
        if self._mass_calibrate_current_overlay:
            # Disconnect signals to prevent double-handling
            try:
                self._mass_calibrate_current_overlay.item_captured.disconnect(self._on_mass_calibrate_item_captured)
                self._mass_calibrate_current_overlay.rejected.disconnect(self._on_mass_calibrate_item_cancelled)
            except:
                pass
            self._mass_calibrate_current_overlay.reject()
            self._mass_calibrate_current_overlay = None

        if self._mass_calibrate_queue:
            skipped_key, _, _ = self._mass_calibrate_queue.pop(0)
            self._log_to_parent(f"⏭️ Skipped: {skipped_key}")
            self._start_next_mass_calibrate()

    @Slot()
    def _on_mass_calibrate_stop(self):
        """Stop Mass Calibrate."""
        if self._mass_calibrate_current_overlay:
            # Disconnect signals to prevent double-handling
            try:
                self._mass_calibrate_current_overlay.item_captured.disconnect(self._on_mass_calibrate_item_captured)
                self._mass_calibrate_current_overlay.rejected.disconnect(self._on_mass_calibrate_item_cancelled)
            except:
                pass
            self._mass_calibrate_current_overlay.reject()
            self._mass_calibrate_current_overlay = None

        self._mass_calibrate_running = False
        self._mass_calibrate_queue.clear()
        self.btn_mass_calibrate.setEnabled(True)
        self.btn_mass_calibrate_back.setEnabled(False)
        self.btn_mass_calibrate_skip.setEnabled(False)
        self.btn_mass_calibrate_stop.setEnabled(False)
        self.btn_mass_test.setEnabled(True)
        self.label_mass_calibrate_status.setText("Calibration stopped")
        self._log_to_parent("⏹ Mass Calibrate stopped")

    def _start_next_mass_calibrate(self):
        """Start calibration for next item in queue."""
        if not self._mass_calibrate_running or not self._mass_calibrate_queue:
            # Queue finished
            self._on_mass_calibrate_stop()
            self.label_mass_calibrate_status.setText("✅ Mass Calibrate complete")
            self._log_to_parent("✅ Mass Calibrate complete")
            QMessageBox.information(self, "Complete", "Mass Calibrate finished!")
            return

        key, item_type, row = self._mass_calibrate_queue[0]  # Peek at next item
        remaining = len(self._mass_calibrate_queue)
        self.label_mass_calibrate_status.setText(f"Calibrating {key} ({remaining} remaining)...")

        # Scroll to and highlight row
        self.table.scrollToItem(self.table.item(row, 0))
        self.table.selectRow(row)

        # Launch calibration overlay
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
                self._on_mass_calibrate_stop()
                return

        self._mass_calibrate_current_overlay = SingleItemCaptureOverlay(
            self.config_manager, key, item_type, self
        )
        self._mass_calibrate_current_overlay.item_captured.connect(self._on_mass_calibrate_item_captured)
        self._mass_calibrate_current_overlay.rejected.connect(self._on_mass_calibrate_item_cancelled)
        self._mass_calibrate_current_overlay.exec()

    @Slot()
    def _on_mass_calibrate_item_captured(self):
        """Handle successful capture in Mass Calibrate - auto-advance to next."""
        if not self._mass_calibrate_running:
            return

        # Remove completed item from queue
        if self._mass_calibrate_queue:
            completed_key, _, _ = self._mass_calibrate_queue.pop(0)
            self._log_to_parent(f"✅ Calibrated: {completed_key}")

            # Update table status and preview immediately
            self._on_item_saved(completed_key)

        self._mass_calibrate_current_overlay = None

        # Wait for overlay to finish closing before advancing (avoid timing overlap)
        QTimer.singleShot(1200, self._start_next_mass_calibrate)

    @Slot()
    def _on_mass_calibrate_item_cancelled(self):
        """Handle cancelled/rejected overlay - treat as skip."""
        if not self._mass_calibrate_running:
            return

        # User cancelled the overlay - treat as skip
        if self._mass_calibrate_queue:
            skipped_key, _, _ = self._mass_calibrate_queue.pop(0)
            self._log_to_parent(f"❌ Cancelled: {skipped_key}")

        self._mass_calibrate_current_overlay = None

        # Use QTimer to avoid nested exec() - advance after event loop returns
        QTimer.singleShot(0, self._start_next_mass_calibrate)

    @Slot()
    def _on_delete_all(self):
        """Delete all calibrated points and ROIs."""
        # Count current calibrations
        num_points = len(self.config_manager.config.points)
        num_rois = len(self.config_manager.config.rois)
        total = num_points + num_rois

        if total == 0:
            QMessageBox.information(self, "Nothing to Delete", "No calibrated coordinates found.")
            return

        # Confirm with user
        reply = QMessageBox.question(
            self,
            "Confirm Delete All",
            f"Delete all {num_points} points and {num_rois} ROIs?\n\n"
            "This action cannot be undone.\n"
            "You will need to recalibrate everything.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply != QMessageBox.Yes:
            return

        # Clear all points and ROIs
        self.config_manager.config.points.clear()
        self.config_manager.config.rois.clear()
        self.config_manager.save()

        # Refresh table to show all items as unconfigured
        self._populate_table()

        # Log to main window
        self._log_to_parent(f"🗑️ Deleted all coordinates: {num_points} points + {num_rois} ROIs")

        QMessageBox.information(
            self,
            "Coordinates Deleted",
            f"Successfully deleted {total} calibrated items.\n\n"
            "All points and ROIs are now unconfigured."
        )
