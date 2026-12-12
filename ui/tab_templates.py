"""Templates tab: live preview, template cropping, and ROI OCR testing."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, QRect, QPoint, Signal, Slot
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
    QDialog,
    QLineEdit,
)
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QPen

import cv2
import numpy as np

if TYPE_CHECKING:
    from config_manager import ConfigManager

from core.vision import capture_client, find_template_matches, read_roi_text
from core.win_input import find_window


class CropDialog(QDialog):
    """Dialog for interactive template cropping."""

    crop_confirmed = Signal(int, int, int, int)

    def __init__(self, snapshot: np.ndarray, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Crop Template")
        self.setModal(True)
        self.snapshot = snapshot

        # Apply dark theme
        self.setStyleSheet("""
            QDialog {
                background-color: #12161F;
            }
        """)

        layout = QVBoxLayout(self)

        # Instructions
        instructions = QLabel("Click and drag to select the template region, then click Save.")
        instructions.setWordWrap(True)
        instructions.setStyleSheet("""
            QLabel {
                color: #38BDF8;
                padding: 12px;
                background-color: #1A202C;
                border: 1px solid #38BDF8;
                border-radius: 6px;
                font-size: 12px;
            }
        """)
        layout.addWidget(instructions)

        # Crop widget
        self.crop_widget = CropWidget(snapshot)
        self.crop_widget.setMinimumSize(800, 600)
        layout.addWidget(self.crop_widget)

        # Buttons
        buttons_layout = QHBoxLayout()

        self.btn_save = QPushButton("💾 Save Crop")
        self.btn_save.setStyleSheet("""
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
        self.btn_save.clicked.connect(self._on_save)
        buttons_layout.addWidget(self.btn_save)

        self.btn_cancel = QPushButton("❌ Cancel")
        self.btn_cancel.setStyleSheet("""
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
        self.btn_cancel.clicked.connect(self.reject)
        buttons_layout.addWidget(self.btn_cancel)

        buttons_layout.addStretch()
        layout.addLayout(buttons_layout)

    @Slot()
    def _on_save(self):
        rect = self.crop_widget.get_crop_rect()
        if rect.width() > 5 and rect.height() > 5:
            self.crop_confirmed.emit(rect.x(), rect.y(), rect.width(), rect.height())
            self.accept()
        else:
            QMessageBox.warning(self, "Invalid Crop", "Crop region is too small. Click and drag to select an area.")


class CropWidget(QLabel):
    """Widget for interactive drag-to-crop on a snapshot."""

    def __init__(self, snapshot: np.ndarray, parent: QWidget | None = None):
        super().__init__(parent)
        self.snapshot = snapshot
        self.start_pos: QPoint | None = None
        self.current_pos: QPoint | None = None
        self.is_cropping = False
        self.scale_factor = 1.0
        self.pixmap_offset_x = 0
        self.pixmap_offset_y = 0

        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                background-color: #1A202C;
                border: 2px solid #2D3748;
                border-radius: 6px;
            }
        """)

        self._update_display()

    def _update_display(self):
        """Display snapshot with current crop overlay."""
        h, w = self.snapshot.shape[:2]
        img_rgb = cv2.cvtColor(self.snapshot, cv2.COLOR_BGR2RGB)

        # Draw crop rectangle if active
        if self.is_cropping and self.start_pos and self.current_pos:
            img_with_overlay = img_rgb.copy()
            # Map widget coords to image coords
            x1, y1 = self._widget_to_image(self.start_pos.x(), self.start_pos.y())
            x2, y2 = self._widget_to_image(self.current_pos.x(), self.current_pos.y())

            # Draw semi-transparent overlay
            overlay = img_with_overlay.copy()
            cv2.rectangle(overlay, (x1, y1), (x2, y2), (0, 191, 255), -1)
            img_with_overlay = cv2.addWeighted(img_with_overlay, 0.7, overlay, 0.3, 0)

            # Draw border
            cv2.rectangle(img_with_overlay, (x1, y1), (x2, y2), (0, 191, 255), 2)

            img_rgb = img_with_overlay

        qimg = QImage(img_rgb.data, w, h, 3 * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)

        # Scale to fit widget
        scaled = pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scale_factor = scaled.width() / float(w)

        # Calculate pixmap offset within the widget (AlignCenter)
        self.pixmap_offset_x = (self.width() - scaled.width()) // 2
        self.pixmap_offset_y = (self.height() - scaled.height()) // 2

        self.setPixmap(scaled)

    def _widget_to_image(self, widget_x: int, widget_y: int) -> tuple[int, int]:
        """Convert widget coordinates to image coordinates, accounting for scaling and centering."""
        # Remove offset from widget position to get pixmap-relative position
        pixmap_x = widget_x - self.pixmap_offset_x
        pixmap_y = widget_y - self.pixmap_offset_y

        # Scale to image coordinates
        img_x = int(pixmap_x / self.scale_factor)
        img_y = int(pixmap_y / self.scale_factor)

        # Clamp to image bounds
        img_h, img_w = self.snapshot.shape[:2]
        img_x = max(0, min(img_x, img_w - 1))
        img_y = max(0, min(img_y, img_h - 1))

        return img_x, img_y

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start_pos = event.pos()
            self.current_pos = event.pos()
            self.is_cropping = True
            self._update_display()

    def mouseMoveEvent(self, event):
        if self.is_cropping:
            self.current_pos = event.pos()
            self._update_display()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.is_cropping:
            self.is_cropping = False
            self.current_pos = event.pos()
            self._update_display()

    def get_crop_rect(self) -> QRect:
        """Get normalized crop rectangle in original image coordinates."""
        if not self.start_pos or not self.current_pos:
            return QRect()

        x1, y1 = self._widget_to_image(self.start_pos.x(), self.start_pos.y())
        x2, y2 = self._widget_to_image(self.current_pos.x(), self.current_pos.y())

        # Normalize to top-left and dimensions
        x = min(x1, x2)
        y = min(y1, y2)
        w = abs(x2 - x1)
        h = abs(y2 - y1)

        return QRect(x, y, w, h)


class TemplatesTab(QWidget):
    def __init__(self, config_manager: ConfigManager):
        super().__init__()
        self.config_manager = config_manager
        self.main_window = None  # Set by MainWindow after init

        layout = QVBoxLayout(self)

        # Live Preview Group
        preview_group = QGroupBox("Live Preview")
        preview_layout = QVBoxLayout()
        preview_group.setLayout(preview_layout)

        preview_controls = QHBoxLayout()
        self.btn_start_preview = QPushButton("▶️ Start Preview")
        self.btn_start_preview.setStyleSheet("""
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
        self.btn_start_preview.clicked.connect(self._on_start_preview)
        preview_controls.addWidget(self.btn_start_preview)

        self.btn_stop_preview = QPushButton("⏹️ Stop Preview")
        self.btn_stop_preview.setEnabled(False)
        self.btn_stop_preview.setStyleSheet("""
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
            QPushButton:disabled {
                background-color: #2D3748;
                color: #64748B;
            }
        """)
        self.btn_stop_preview.clicked.connect(self._on_stop_preview)
        preview_controls.addWidget(self.btn_stop_preview)

        self.btn_capture_snapshot = QPushButton("📷 Capture Snapshot")
        self.btn_capture_snapshot.setStyleSheet("""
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
        self.btn_capture_snapshot.clicked.connect(self._on_capture_snapshot)
        preview_controls.addWidget(self.btn_capture_snapshot)

        preview_controls.addStretch()
        preview_layout.addLayout(preview_controls)

        self.label_preview = QLabel("No preview")
        self.label_preview.setAlignment(Qt.AlignCenter)
        self.label_preview.setMinimumHeight(300)
        self.label_preview.setStyleSheet("""
            QLabel {
                background-color: #1A202C;
                border: 2px solid #2D3748;
                border-radius: 6px;
                color: #94A3B8;
                font-size: 13px;
            }
        """)
        preview_layout.addWidget(self.label_preview)

        layout.addWidget(preview_group)

        # Template Cropping Group
        crop_group = QGroupBox("Template Cropping")
        crop_layout = QVBoxLayout()
        crop_group.setLayout(crop_layout)

        crop_controls = QHBoxLayout()
        crop_controls.addWidget(QLabel("Template:"))
        self.combo_template = QComboBox()
        self.combo_template.addItems(["mineral_icon.png", "gas_icon.png", "bio_room.png"])
        crop_controls.addWidget(self.combo_template)

        self.btn_crop_save = QPushButton("✂️ Crop & Save Template")
        self.btn_crop_save.setStyleSheet("""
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
        self.btn_crop_save.clicked.connect(self._on_crop_save_template)
        crop_controls.addWidget(self.btn_crop_save)

        crop_controls.addStretch()
        crop_layout.addLayout(crop_controls)

        crop_info = QLabel("Capture a snapshot first, then click Crop & Save to interactively select the template region.")
        crop_info.setWordWrap(True)
        crop_info.setStyleSheet("""
            QLabel {
                color: #94A3B8;
                font-style: italic;
                font-size: 11px;
            }
        """)
        crop_layout.addWidget(crop_info)

        layout.addWidget(crop_group)

        # Test Group
        test_group = QGroupBox("Testing")
        test_layout = QVBoxLayout()
        test_group.setLayout(test_layout)

        test_controls = QHBoxLayout()
        self.btn_test_match = QPushButton("🔍 Test Template Matching")
        self.btn_test_match.setStyleSheet("""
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
        self.btn_test_match.clicked.connect(self._on_test_match)
        test_controls.addWidget(self.btn_test_match)

        self.btn_test_ocr = QPushButton("📖 Test ROI OCR")
        self.btn_test_ocr.setStyleSheet("""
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
        self.btn_test_ocr.clicked.connect(self._on_test_ocr)
        test_controls.addWidget(self.btn_test_ocr)

        test_controls.addStretch()
        test_layout.addLayout(test_controls)

        self.text_test_results = QTextEdit()
        self.text_test_results.setReadOnly(True)
        self.text_test_results.setMaximumHeight(150)
        self.text_test_results.setStyleSheet("""
            QTextEdit {
                background-color: #1A202C;
                color: #EDF2F7;
                font-family: Consolas, monospace;
                font-size: 11px;
                border: 1px solid #2D3748;
                border-radius: 6px;
                padding: 8px;
            }
        """)
        test_layout.addWidget(self.text_test_results)

        layout.addWidget(test_group)

        # Preview timer
        self.preview_timer = QTimer()
        self.preview_timer.timeout.connect(self._update_preview)
        self.last_snapshot: np.ndarray | None = None

    @Slot()
    def _on_start_preview(self):
        hwnd = find_window(self.config_manager.config.settings.window_title)
        if not hwnd:
            QMessageBox.warning(self, "Window Not Found", "Game window not found. Launch the game first.")
            return

        self.preview_timer.start(500)  # 2 FPS
        self.btn_start_preview.setEnabled(False)
        self.btn_stop_preview.setEnabled(True)

    @Slot()
    def _on_stop_preview(self):
        self.preview_timer.stop()
        self.btn_start_preview.setEnabled(True)
        self.btn_stop_preview.setEnabled(False)

    def _update_preview(self):
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._on_stop_preview()
                return

            img_bgr = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            self._display_image(img_bgr)

        except Exception as e:
            self.text_test_results.append(f"Preview error: {e}")

    @Slot()
    def _on_capture_snapshot(self):
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                QMessageBox.warning(self, "Window Not Found", "Game window not found.")
                return

            self.last_snapshot = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)
            self._display_image(self.last_snapshot)
            self.text_test_results.append("✅ Snapshot captured")

        except Exception as e:
            QMessageBox.warning(self, "Capture Failed", f"Failed to capture snapshot: {e}")

    def _display_image(self, img_bgr: np.ndarray):
        """Convert BGR numpy array to QPixmap and display in label."""
        h, w = img_bgr.shape[:2]
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

        qimg = QImage(img_rgb.data, w, h, 3 * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg)

        # Scale to fit label while maintaining aspect ratio
        scaled = pixmap.scaled(
            self.label_preview.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.label_preview.setPixmap(scaled)

    @Slot()
    def _on_crop_save_template(self):
        if self.last_snapshot is None:
            QMessageBox.warning(self, "No Snapshot", "Capture a snapshot first.")
            return

        template_name = self.combo_template.currentText()
        output_path = Path("assets/templates") / template_name

        # Open interactive crop dialog
        dialog = CropDialog(self.last_snapshot, parent=self)

        def on_crop_confirmed(x: int, y: int, w: int, h: int):
            # Crop the template from snapshot
            cropped = self.last_snapshot[y:y+h, x:x+w]

            # Save template
            output_path.parent.mkdir(parents=True, exist_ok=True)
            success = cv2.imwrite(str(output_path), cropped)

            if success:
                self.text_test_results.append(f"✅ Template saved: {output_path} ({w}x{h})")
            else:
                self.text_test_results.append(f"❌ Failed to save template: {output_path}")

        dialog.crop_confirmed.connect(on_crop_confirmed)
        dialog.exec()

    @Slot()
    def _on_test_match(self):
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            mineral_path = Path("assets/templates/mineral_icon.png")
            gas_path = Path("assets/templates/gas_icon.png")
            bio_path = Path("assets/templates/bio_room.png")

            self._log("\n🔍 Testing template matching...")

            if mineral_path.exists():
                matches = find_template_matches(
                    mineral_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self._log(f"  Mineral: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self._log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self._log("  ⚠️ mineral_icon.png not found")

            if gas_path.exists():
                matches = find_template_matches(
                    gas_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self._log(f"  Gas: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self._log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self._log("  ⚠️ gas_icon.png not found")

            if bio_path.exists():
                matches = find_template_matches(
                    bio_path,
                    threshold=self.config_manager.config.settings.template_threshold,
                    image_bgr=img,
                )
                self._log(f"  Bio Room: {len(matches)} matches")
                for i, (x, y, score) in enumerate(matches[:5]):
                    self._log(f"    #{i+1}: ({x}, {y}) score={score:.3f}")
            else:
                self._log("  ⚠️ bio_room.png not found")

        except Exception as e:
            self._log(f"❌ Template match error: {e}")

    @Slot()
    def _on_test_ocr(self):
        try:
            hwnd = find_window(self.config_manager.config.settings.window_title)
            if not hwnd:
                self._log("❌ Game window not found")
                return

            img = capture_client(hwnd=hwnd, title=self.config_manager.config.settings.window_title)

            self._log("\n📖 Testing ROI OCR...")

            for roi_key, roi_obj in self.config_manager.config.rois.items():
                try:
                    text = read_roi_text(roi_obj, image_bgr=img)
                    self._log(f"  {roi_key}: '{text}'")
                except Exception as e:
                    self._log(f"  {roi_key}: ❌ {e}")

        except Exception as e:
            self._log(f"❌ OCR test error: {e}")

    def _log(self, message: str):
        """Log to both local test results and main window."""
        self.text_test_results.append(message)
        if self.main_window and hasattr(self.main_window, '_on_log'):
            self.main_window._on_log(message)
