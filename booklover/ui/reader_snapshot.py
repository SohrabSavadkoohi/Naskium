"""Snapshot tools for ReaderTab (area/whole-page capture)."""
import html as _html
import os
import pathlib
import re
import subprocess
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog,
                             QFormLayout, QFrame, QGroupBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QPushButton,
                             QRadioButton, QScrollArea, QSizePolicy, QSpinBox,
                             QSplitter, QTabBar, QTextBrowser, QTextEdit, QVBoxLayout,
                             QWidget)

from ..ai import research_pack as rp
from ..ai.ai_manager import chat_with_failover
from ..core import db
from ..core.common_paths import get_books_dir, get_outputs_dir, resolve_book_file
from ..i18n import get_lang, is_rtl, t
from ..normalization import fix_reversed_arabic_text
from ..ocr_helper import ocr_page
from ..rendering.flow_engine import (FlowReaderWidget, unwrap_mark_js,
                                      wrap_selection_js)
from ..rendering.page_renderer import (DocumentModel, InteractivePdfCanvas,
                                       ScrollablePageViewer)
from .print_dialog import PrintDialog
from .reader_sidebar import AdditionsPanel, PagesPanel, VerticalIconBar

from .reader_dialogs import (PASTEL_COLORS, BookTabBar, InTextSelectionDialog,
                            ItemDetailsDialog, OverlayContainer,
                            PeekingPortalDialog)



class ReaderSnapshotMixin:
    """Mixin for ReaderTab; methods moved verbatim, no behavior change."""

    def _show_snapshot_menu(self):
        """Snapshot Menu (Requirement 17)."""
        menu = QMenu(self)
        act_area = menu.addAction(t("snapshot_draw_area"))
        act_area.triggered.connect(self._activate_area_snapshot)
        act_whole = menu.addAction(t("snapshot_whole_page"))
        act_whole.triggered.connect(self._capture_whole_page_snapshot)
        menu.exec(self.mapToGlobal(QPoint(120, 90)))

    def _activate_area_snapshot(self):
        """Drag a rectangle over the reading area; only that region is
        captured (fixed and flow formats alike). Esc cancels."""
        from PyQt6.QtWidgets import QRubberBand
        target = self.flow_viewer if self.is_flow else self.fixed_viewer
        overlay = QWidget(target)
        overlay.setGeometry(target.rect())
        overlay.setCursor(Qt.CursorShape.CrossCursor)
        overlay.setStyleSheet("background: rgba(37, 99, 235, 40);")
        band = QRubberBand(QRubberBand.Shape.Rectangle, overlay)
        state = {"origin": None}

        def press(ev):
            state["origin"] = ev.pos()
            band.setGeometry(ev.pos().x(), ev.pos().y(), 0, 0)
            band.show()

        def move(ev):
            if state["origin"] is not None:
                band.setGeometry(
                    min(state["origin"].x(), ev.pos().x()),
                    min(state["origin"].y(), ev.pos().y()),
                    abs(ev.pos().x() - state["origin"].x()),
                    abs(ev.pos().y() - state["origin"].y()))

        def release(ev):
            rect = band.geometry()
            band.hide()
            overlay.hide()
            overlay.deleteLater()
            if rect.width() < 8 or rect.height() < 8:
                return
            pix = target.grab(rect)
            if not pix.isNull():
                self._on_snapshot_captured(pix)

        overlay.mousePressEvent = press
        overlay.mouseMoveEvent = move
        overlay.mouseReleaseEvent = release
        overlay.show()
        overlay.raise_()
        overlay.setFocus()

    def _capture_whole_page_snapshot(self):
        if not self.is_flow and self.fixed_viewer.canvas.pixmap:
            pix = self.fixed_viewer.canvas.pixmap
            self._on_snapshot_captured(pix)
        elif self.is_flow:
            pix = self.flow_viewer.grab()
            self._on_snapshot_captured(pix)

    def _on_snapshot_captured(self, pixmap: QPixmap):
        QApplication.clipboard().setPixmap(pixmap)
        reply = QMessageBox.question(
            self, t("sidebar_snapshot"),
            f"{t('snapshot_copied')}\n\nDo you want to save image to file?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            out_file, _ = QFileDialog.getSaveFileName(
                self, t("snapshot_draw_area"), str(get_outputs_dir() / f"snapshot_p{self.current_page}.png"),
                "PNG Images (*.png);;All Files (*.*)"
            )
            if out_file:
                pixmap.save(out_file, "PNG")

