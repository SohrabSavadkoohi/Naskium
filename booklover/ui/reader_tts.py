"""Read-aloud + OCR for ReaderTab."""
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



class OcrTaskWorker(QThread):
    """Background thread worker for OCR."""

    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, png_bytes: bytes):
        super().__init__()
        self.png_bytes = png_bytes

    def run(self):
        try:
            txt = ocr_page(self.png_bytes)
            self.finished.emit(txt)
        except Exception as e:
            self.error.emit(str(e))



class ReaderTtsOcrMixin:
    """Mixin for ReaderTab; methods moved verbatim, no behavior change."""

    def _read_aloud_native(self):
        """Decision 2: neural TTS (fa/ar/he/en auto-detect) + native MCI playback. No PowerShell."""
        from ..tts_engine import speak, stop, is_active
        if getattr(self, "_tts_playing", False) or is_active():
            stop()
            self._tts_playing = False
            self.btn_tts.setText(t("btn_listen_single"))
            self.btn_tts.setStyleSheet("")
            return
        text = ""
        if not self.is_flow and self.fixed_viewer.doc:
            text = self.fixed_viewer.doc.extract_text(self.current_page)
        elif self.is_flow and self.flow_viewer.doc:
            sec = self.flow_viewer.doc.sections[self.flow_viewer.current_section_idx]
            text = re.sub(r'<[^>]+>', ' ', sec.get("content", ""))
        text = re.sub(r'\s+', ' ', fix_reversed_arabic_text(text or "")).strip()
        if not text:
            self._show_toast(t("msg_no_text_read"))
            return
        speak(text[:3000])
        self._tts_playing = True
        self.btn_tts.setText(t("btn_stop"))
        self.btn_tts.setStyleSheet("background-color: #ef4444; color: white; font-weight: bold;")

    def _ocr_current_page_unified(self):
        if self.is_flow:
            QMessageBox.information(self, "OCR", "This is a reflowable text document and does not require OCR.")
            return

        if not self.fixed_viewer.doc:
            QMessageBox.information(self, "OCR", t("lib_no_book_selected"))
            return

        try:
            page_obj = self.fixed_viewer.doc.doc[self.current_page - 1]
            png_bytes = page_obj.get_pixmap(dpi=180).tobytes("png")

            self.btn_ocr.setEnabled(False)
            self.btn_ocr.setText("⏳ OCR...")

            self._ocr_worker = OcrTaskWorker(png_bytes)
            self._ocr_worker.finished.connect(self._on_ocr_finished)
            self._ocr_worker.error.connect(self._on_ocr_error)
            self._ocr_worker.start()
        except Exception as e:
            self.btn_ocr.setEnabled(True)
            self.btn_ocr.setText(t("btn_ocr_single"))
            QMessageBox.warning(self, "OCR", f"{t('msg_error')}: {e}")

    def _on_ocr_finished(self, recognized_text: str):
        self.btn_ocr.setEnabled(True)
        self.btn_ocr.setText(t("btn_ocr_single"))
        if recognized_text and len(recognized_text.strip()) > 0:
            dlg = QDialog(self)
            dlg.setWindowTitle(f"OCR — Page {self.current_page}")
            dlg.resize(650, 450)
            lay = QVBoxLayout(dlg)
            edit = QTextEdit()
            edit.setPlainText(recognized_text)
            lay.addWidget(edit)
            dlg.exec()
        else:
            QMessageBox.information(self, "OCR", "No text recognized on this page.")

    def _on_ocr_error(self, err_msg: str):
        self.btn_ocr.setEnabled(True)
        self.btn_ocr.setText(t("btn_ocr_single"))
        QMessageBox.warning(self, "OCR Error", f"{t('msg_error')}: {err_msg}")
