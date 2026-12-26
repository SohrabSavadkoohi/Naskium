"""Research Studio (میز پژوهش) for Naskium (Phase 3).
Consolidates 3 Research Concerns in a unified 3-way view switcher:
1. Fiches & Favorites (فیش‌ها و برگزیده‌ها): Cards list with 20 citation styles, jump to reader, [[Wikilinks]] detection.
2. 2D Knowledge Graph (شبکه و گراف دانش): Interactive 2D node-link map connecting books, fiches, tags, and wikilinks.
3. Synthesis & Writing Studio (استودیوی نگارش و ترکیب): Evidence dock, Dual-MCP live queries (Shamela & Al-Jam3), Claim comparison, and Word (.docx) live footnote export.
"""
import html
import json
import math
import os
import pathlib
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QDesktopServices, QFont, QIcon, QPainter, QPen
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog,
                             QFileDialog, QFormLayout, QFrame, QGroupBox,
                             QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMenu, QMessageBox,
                             QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter,
                             QStackedWidget, QTabWidget, QTextBrowser,
                             QTextEdit, QToolTip, QVBoxLayout, QWidget)

from ..citations.academic_exchange import export_to_bibtex, export_to_ris
from ..citations.citation_formatter import (AVAILABLE_CITATION_STYLES,
                                            format_citation)
from ..citations.docx_exporter import export_synthesis_to_docx
from ..core import db
from ..core.ablibrary_client import search_ablibrary
from ..core.common_paths import get_books_dir
from ..i18n import get_lang, is_rtl, t


class CuratedItemCard(QFrame):
    """An individual card representing a highlight, favorite, or research note with [[Wikilinks]]."""

    jumpRequested = pyqtSignal(int, str, str, str)  # (book_id, rel_path, page_or_sec, snippet)
    deleted = pyqtSignal(int)

    def __init__(self, item: Dict[str, Any], category: str, parent=None):
        super().__init__(parent)
        self.item = item
        self.category = category
        self._init_ui()

    def _init_ui(self):
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "CuratedItemCard { background-color: #171c26; border: 1px solid #2d3748; border-radius: 8px; margin-bottom: 8px; } "
            "QLabel { color: #e2e8f0; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        # 1. Top Metadata Header Bar
        header_bar = QWidget(self)
        h_layout = QHBoxLayout(header_bar)
        h_layout.setContentsMargins(0, 0, 0, 0)
        h_layout.setSpacing(10)

        title = self.item.get("book_title", "Unknown")
        vol = self.item.get("volume", "")
        ch = self.item.get("chapter", "")
        sec = self.item.get("section", "")
        page = self.item.get("page_num", "")

        meta_parts = [f"{title}"]
        if vol: meta_parts.append(f"{t('meta_vol')}{vol}")
        if ch: meta_parts.append(f"{t('meta_chapter')}{ch}")
        if sec: meta_parts.append(f"{t('meta_section')}{sec}")
        if page: meta_parts.append(f"{t('meta_page')}{page}")

        self.lbl_meta = QLabel("  |  ".join(meta_parts))
        self.lbl_meta.setStyleSheet("font-weight: bold; color: #93c5fd; font-size: 11px;")
        self.lbl_meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h_layout.addWidget(self.lbl_meta, stretch=1)
        layout.addWidget(header_bar)

        # 2. Quote Body
        quote = self.item.get("quote", "")
        color_hex = self.item.get("color", "#fef08a")

        quote_frame = QFrame(self)
        q_layout = QVBoxLayout(quote_frame)
        q_layout.setContentsMargins(8, 6, 8, 6)

        if self.category == "highlight":
            quote_frame.setStyleSheet(f"background-color: {color_hex}; border-radius: 4px; border: 1px solid #d97706;")
            lbl_quote = QLabel(f"«{quote}»")
            lbl_quote.setStyleSheet("color: #1c1917; font-size: 13px; line-height: 1.6;")
        else:
            quote_frame.setStyleSheet("background-color: #111827; border-radius: 4px; border-left: 3px solid #3b82f6;")
            lbl_quote = QLabel(f"«{quote}»")
            lbl_quote.setStyleSheet("color: #f3f4f6; font-size: 13px; line-height: 1.6;")

        lbl_quote.setWordWrap(True)
        lbl_quote.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        q_layout.addWidget(lbl_quote)
        layout.addWidget(quote_frame)

        # 3. User Reflection Note with [[Wikilinks]] detection
        user_note = self.item.get("user_note", "")
        if user_note:
            # Highlight [[Wikilinks]] in user note
            formatted_note = re.sub(r'\[\[(.*?)\]\]', r'<span style="color:#38bdf8; font-weight:bold; background:#1e3a8a; padding:1px 4px; border-radius:3px;">[[\1]]</span>', html.escape(user_note))
            lbl_note = QLabel(f"{t('meta_user_note')}{formatted_note}")
            lbl_note.setWordWrap(True)
            lbl_note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl_note.setStyleSheet("color: #a7f3d0; font-size: 12px; font-style: italic; padding: 2px 4px;")
            layout.addWidget(lbl_note)

        # 4. Action Buttons Bar
        actions_bar = QHBoxLayout()
        actions_bar.setSpacing(6)

        self.btn_jump = QPushButton(t("btn_jump_reader"))
        self.btn_jump.clicked.connect(self._jump)
        actions_bar.addWidget(self.btn_jump)

        self.btn_copy = QPushButton(t("btn_copy_structured"))
        self.btn_copy.clicked.connect(self._copy_structured)
        actions_bar.addWidget(self.btn_copy)

        self.btn_cite = QPushButton(t("btn_citations_20"))
        cite_menu = QMenu(self.btn_cite)
        for code, name in AVAILABLE_CITATION_STYLES:
            act = cite_menu.addAction(name)
            act.triggered.connect(lambda _, s=code: self._copy_citation(s))
        self.btn_cite.setMenu(cite_menu)
        actions_bar.addWidget(self.btn_cite)

        actions_bar.addStretch(1)

        self.btn_del = QPushButton(t("btn_delete_item"))
        self.btn_del.setStyleSheet("color: #ef4444; font-weight: bold;")
        self.btn_del.clicked.connect(self._delete_self)
        actions_bar.addWidget(self.btn_del)

        layout.addLayout(actions_bar)

    def _jump(self):
        b_id = self.item.get("book_id", 0)
        rel_p = self.item.get("rel_path", "")
        page_or_sec = str(self.item.get("page_num", 1))
        snippet = self.item.get("quote", "")
        self.jumpRequested.emit(b_id, rel_p, page_or_sec, snippet)

    def _copy_structured(self):
        title = self.item.get("book_title", "Unknown")
        author = self.item.get("author", "")
        vol = self.item.get("volume", "")
        ch = self.item.get("chapter", "")
        sec = self.item.get("section", "")
        page = self.item.get("page_num", "")
        quote = self.item.get("quote", "")
        note = self.item.get("user_note", "")

        meta_line = f"Book: {title} | Author: {author or '-'} | Vol: {vol or '-'} | Ch: {ch or '-'} | Sec: {sec or '-'} | Page: {page or '-'}"
        dashed = "--------------------------------------------------------------------------------"
        content = f"«{quote}»\n\n{dashed}\n{meta_line}"
        if note:
            content += f"\nNote: {note}"
        QApplication.clipboard().setText(content)
        QMessageBox.information(self, t("btn_copy_structured"), t("msg_copied"))

    def _copy_citation(self, style_code: str):
        metadata = {
            "title": self.item.get("book_title", "Unknown"),
            "author": self.item.get("author", "Unknown Author"),
            "volume": self.item.get("volume", "1"),
            "year": "2024",
            "publisher": "Scholarly Press",
            "page": str(self.item.get("page_num", "1")),
        }
        quote = self.item.get("quote", "")
        formatted = format_citation(style_code, metadata, quote)
        QApplication.clipboard().setText(formatted)
        QMessageBox.information(self, t("btn_citations_20"), f"{t('msg_copied')}\n\n{formatted}")

    def _delete_self(self):
        item_id = self.item.get("id")
        if not item_id:
            return
        reply = QMessageBox.question(
            self, t("btn_delete_item"),
            "آیا مطمئن هستید که این مورد حذف شود؟" if get_lang()=="fa" else "Are you sure you want to delete this item?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            db.delete_curated_item(item_id)
            self.deleted.emit(item_id)


from .knowledge_graph import KnowledgeGraphWidget
from .online_libraries import (OnlineLibrariesDialog, OnlineLibrariesWidget,
                               OnlineResultCard, OnlineSearchWorker,
                               highlight_search_terms, make_arabic_pattern)


class SynthesisStudioWidget(QWidget):
    """Synthesis & Writing Studio: Evidence dock, Claim Comparison, Dual-MCP, and Word Export (Phase 3)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.footnotes: List[str] = []
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # Top Control Bar
        top_bar = QHBoxLayout()
        self.title_in = QLineEdit()
        self.title_in.setPlaceholderText("عنوان مقاله یا پژوهش...")
        if is_rtl():
            self.title_in.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            self.title_in.setAlignment(Qt.AlignmentFlag.AlignRight)
        else:
            self.title_in.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.title_in.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.title_in.setStyleSheet(f"font-size: 13px; font-weight: bold; padding: 6px; text-align: {'right' if is_rtl() else 'left'};")
        top_bar.addWidget(self.title_in, stretch=2)

        # Single Unified Online Libraries Button (Requirement 9)
        lang = get_lang()

        self.btn_claim_compare = QPushButton("مقایسه تطبیقی ادعاها" if lang=="fa" else ("Claim Comparison" if lang=="en" else "مقارنة الدعاوى"))
        self.btn_claim_compare.clicked.connect(self._open_claim_comparison)
        top_bar.addWidget(self.btn_claim_compare)

        self.btn_export_docx = QPushButton("صادرات به Word (.docx)" if lang=="fa" else ("Export Word (.docx)" if lang=="en" else "تصدير إلى Word"))
        self.btn_export_docx.setObjectName("primary")
        self.btn_export_docx.clicked.connect(self._export_to_word)
        top_bar.addWidget(self.btn_export_docx)

        layout.addLayout(top_bar)

        # Main Splitter: Left Synthesis Editor, Right Evidence Dock
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # 1. Synthesis Editor
        ed_box = QGroupBox("متن نگارش و مقاله پژوهشی")
        ed_lay = QVBoxLayout(ed_box)
        self.editor = QTextEdit()
        self.editor.setPlaceholderText("متن پژوهش خود را در اینجا بنویسید. برای درج پانویس استنادی از فیش‌های سمت راست دکمه «درج در متن» را بزنید...")
        if is_rtl():
            self.editor.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            self.editor.setAlignment(Qt.AlignmentFlag.AlignRight)
        else:
            self.editor.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            self.editor.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.editor.setStyleSheet(f"font-size: 14px; line-height: 1.9; padding: 8px; text-align: {'right' if is_rtl() else 'left'};")
        ed_lay.addWidget(self.editor)
        splitter.addWidget(ed_box)

        # 2. Evidence Dock: Fiches & Citations with 6 Category Sub-tabs (Requirement 7)
        dock_box = QGroupBox("شواهد و فیش‌های انتخابی")
        dock_lay = QVBoxLayout(dock_box)
        dock_lay.setContentsMargins(6, 6, 6, 6)
        dock_lay.setSpacing(6)

        self.dock_tabs = QTabWidget(dock_box)
        self.dock_tabs.setStyleSheet("QTabBar::tab { font-size: 11px; padding: 4px 6px; }")
        self.list_highlights = QListWidget()
        self.list_favorites = QListWidget()
        self.list_comments = QListWidget()
        self.list_notes = QListWidget()
        self.list_annotations = QListWidget()
        self.list_fiches = QListWidget()

        self.dock_tabs.addTab(self.list_highlights, "هایلایت")
        self.dock_tabs.addTab(self.list_favorites, "برگزیده")
        self.dock_tabs.addTab(self.list_comments, "دیدگاه")
        self.dock_tabs.addTab(self.list_notes, "یادداشت")
        self.dock_tabs.addTab(self.list_annotations, "حاشیه")
        self.dock_tabs.addTab(self.list_fiches, "فیش‌ها")
        dock_lay.addWidget(self.dock_tabs)

        btn_dock_row = QHBoxLayout()
        self.btn_insert_fn = QPushButton("درج فیش انتخابی به عنوان پانویس")
        self.btn_insert_fn.clicked.connect(self._insert_selected_fiche_as_footnote)
        btn_dock_row.addWidget(self.btn_insert_fn)

        self.btn_load_fiches = QPushButton("بارگذاری مجدد شواهد")
        self.btn_load_fiches.clicked.connect(self.reload_fiches)
        btn_dock_row.addWidget(self.btn_load_fiches)
        dock_lay.addLayout(btn_dock_row)

        splitter.addWidget(dock_box)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, stretch=1)

        self.reload_fiches()

    def reload_fiches(self):
        """Populate items into their respective category sub-tabs (Requirement 7)."""
        for lw in (self.list_highlights, self.list_favorites, self.list_comments, self.list_notes, self.list_annotations, self.list_fiches):
            lw.clear()

        items = db.get_curated_items()
        for it in items:
            cat = it.get("category") or "highlight"
            title = it.get("book_title", "Book")
            pg = it.get("page_num", "1")
            quote = (it.get("quote") or it.get("user_note") or "")[:40]
            lbl = f"[{title}, ص {pg}]: {quote}..."
            list_item = QListWidgetItem(lbl)
            list_item.setData(Qt.ItemDataRole.UserRole, it)

            if cat == "highlight":
                self.list_highlights.addItem(list_item)
            elif cat == "favorite":
                self.list_favorites.addItem(list_item)
            elif cat == "comment":
                self.list_comments.addItem(list_item)
            elif cat == "note":
                self.list_notes.addItem(list_item)
            elif cat == "annotation":
                self.list_annotations.addItem(list_item)
            else:
                self.list_fiches.addItem(list_item)

    def _insert_selected_fiche_as_footnote(self):
        curr_list = self.dock_tabs.currentWidget()
        if not curr_list or not isinstance(curr_list, QListWidget):
            return
        curr = curr_list.currentItem()
        if not curr:
            return
        it = curr.data(Qt.ItemDataRole.UserRole)
        title = it.get("book_title", "Unknown")
        author = it.get("author", "Unknown Author")
        vol = it.get("volume", "1")
        pg = it.get("page_num", "1")
        quote = it.get("quote") or it.get("user_note") or ""

        fn_text = f"{author}، {title}، ج {vol}، ص {pg}. «{quote}»"
        self.footnotes.append(fn_text)
        fn_num = len(self.footnotes)

        # Insert reference marker into editor cursor
        cursor = self.editor.textCursor()
        cursor.insertText(f" [{fn_num}] ")

    def insert_citation(self, text: str, source: str):
        """Insert online result citation directly into editor and footnotes."""
        self.footnotes.append(f"{source}: {text[:120]}...")
        fn_num = len(self.footnotes)
        cursor = self.editor.textCursor()
        cursor.insertText(f"\n«{text}» [{fn_num}]\n")

    def _open_online_libraries(self):
        """Switch directly to Online Libraries primary sub-tab (Requirement 6)."""
        parent = self.parent()
        while parent and not hasattr(parent, "btn_view_online_libs"):
            parent = parent.parent()
        if parent and hasattr(parent, "btn_view_online_libs"):
            parent.btn_view_online_libs.click()
        else:
            dlg = OnlineLibrariesDialog(self)
            dlg.itemInserted.connect(self.insert_citation)
            dlg.exec()
        fn_num = len(self.footnotes)
        cursor = self.editor.textCursor()
        cursor.insertText(f"\n«{text}» [{fn_num}]\n")

    def _open_claim_comparison(self):
        """Cross-Source Claim Comparison Dialog (Phase 3)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("مقایسه تطبیقی ادعاها و اقوال (Cross-Source Claim Comparison)")
        dlg.resize(780, 480)
        lay = QVBoxLayout(dlg)

        claim_in = QLineEdit()
        claim_in.setPlaceholderText("ادعا یا مسئله مورد مقایسه (مثلاً: حدوث و قدم عالم، اختیار انسان)...")
        lay.addWidget(claim_in)

        split = QSplitter(Qt.Orientation.Horizontal)
        left_box = QGroupBox("دیدگاه منبع / نویسنده الف")
        llay = QVBoxLayout(left_box)
        t_left = QTextEdit()
        t_left.setPlaceholderText("دیدگاه، ادله، اقوال و استنادات منبع اول...")
        llay.addWidget(t_left)
        split.addWidget(left_box)

        right_box = QGroupBox("دیدگاه منبع / نویسنده ب")
        rlay = QVBoxLayout(right_box)
        t_right = QTextEdit()
        t_right.setPlaceholderText("دیدگاه، ادله، اقوال و استنادات منبع دوم...")
        rlay.addWidget(t_right)
        split.addWidget(right_box)
        lay.addWidget(split, stretch=1)

        btn_box = QHBoxLayout()
        btn_apply = QPushButton("درج نتیجه مقایسه در متن نگارش")
        btn_apply.setObjectName("primary")

        def _apply():
            c = claim_in.text().strip()
            l = t_left.toPlainText().strip()
            r = t_right.toPlainText().strip()
            synth = f"\n\n### بررسی تطبیقی: {c}\n\n* **دیدگاه نخست:** {l}\n\n* **دیدگاه دوم:** {r}\n"
            self.editor.append(synth)
            dlg.accept()

        btn_apply.clicked.connect(_apply)
        btn_box.addWidget(btn_apply)
        lay.addLayout(btn_box)
        dlg.exec()

    def _export_to_word(self):
        title = self.title_in.text().strip() or "مقاله پژوهشی"
        text = self.editor.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Export Word", "متنی برای صدور به Word وجود ندارد.")
            return

        out_path, _ = QFileDialog.getSaveFileName(self, "Export Word (.docx)", f"{title}.docx", "Word Documents (*.docx)")
        if out_path:
            ok = export_synthesis_to_docx(title, text, self.footnotes, out_path)
            if ok:
                QMessageBox.information(self, "Word Export", f"سند با موفقیت و همراه با {len(self.footnotes)} پانویس استنادی در فایل زیر ذخیره شد:\n{out_path}")
            else:
                QMessageBox.warning(self, "Word Export", "خطا در صدور سند Word.")


class AddManualFicheDialog(QDialog):
    """Dialog for creating a custom manual research note (Requirement 8)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lang = get_lang()
        title = "افزودن فیش پژوهشی دستی" if lang == "fa" else ("إضافة جذاذة بحثية يدوياً" if lang == "ar" else "Add Manual Research Fiche")
        self.setWindowTitle(title)
        self.resize(520, 420)
        self.setStyleSheet("background-color: #0f172a; color: #f8fafc;")

        flay = QFormLayout(self)
        flay.setContentsMargins(16, 16, 16, 16)
        flay.setSpacing(10)

        self.title_in = QLineEdit()
        self.title_in.setStyleSheet("QLineEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 6px; }")
        self.title_in.setPlaceholderText("عنوان کتاب یا منبع فیش..." if lang == "fa" else "Book or source title...")
        flay.addRow("عنوان منبع:" if lang == "fa" else "Source Title:", self.title_in)

        self.author_in = QLineEdit()
        self.author_in.setStyleSheet("QLineEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 6px; }")
        self.author_in.setPlaceholderText("نویسنده / پژوهشگر..." if lang == "fa" else "Author / Researcher...")
        flay.addRow("نویسنده:" if lang == "fa" else "Author:", self.author_in)

        loc_row = QHBoxLayout()
        self.vol_in = QLineEdit("1")
        self.vol_in.setStyleSheet("QLineEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 4px; }")
        self.vol_in.setFixedWidth(60)
        self.page_in = QLineEdit("1")
        self.page_in.setStyleSheet("QLineEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 4px; }")
        self.page_in.setFixedWidth(80)
        loc_row.addWidget(QLabel("جلد:" if lang == "fa" else "Vol:"))
        loc_row.addWidget(self.vol_in)
        loc_row.addWidget(QLabel("صفحه:" if lang == "fa" else "Page:"))
        loc_row.addWidget(self.page_in)
        loc_row.addStretch(1)
        flay.addRow("موقعیت:" if lang == "fa" else "Location:", loc_row)

        self.quote_in = QTextEdit()
        self.quote_in.setStyleSheet("QTextEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 6px; font-size: 12px; }")
        self.quote_in.setFixedHeight(90)
        self.quote_in.setPlaceholderText("متن نقل‌قول یا فیش برگرفته از منبع..." if lang == "fa" else "Fiche quote or text snippet...")
        flay.addRow("متن فیش (نقل‌قول):" if lang == "fa" else "Quote / Text:", self.quote_in)

        self.note_in = QTextEdit()
        self.note_in.setStyleSheet("QTextEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 6px; font-size: 12px; }")
        self.note_in.setFixedHeight(80)
        self.note_in.setPlaceholderText("تحلیل، نقد یا یادداشت شخصی شما..." if lang == "fa" else "Your analysis or personal note...")
        flay.addRow("تحلیل پژوهشگر:" if lang == "fa" else "Researcher Note:", self.note_in)

        self.tags_in = QLineEdit()
        self.tags_in.setStyleSheet("QLineEdit { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 4px; padding: 6px; }")
        self.tags_in.setPlaceholderText("برچسب‌ها (با کاما جدا شود)..." if lang == "fa" else "Tags (comma-separated)...")
        flay.addRow("برچسب‌ها:" if lang == "fa" else "Tags:", self.tags_in)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_save = QPushButton("ذخیره فیش" if lang == "fa" else "Save Fiche")
        btn_save.setObjectName("primary")
        btn_save.setStyleSheet("padding: 6px 14px; font-weight: bold;")
        btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton(t("print_btn_cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_save)
        btn_row.addWidget(btn_cancel)
        flay.addRow(btn_row)

    def _save(self):
        title = self.title_in.text().strip() or "فیش مستقل"
        quote = self.quote_in.toPlainText().strip()
        if not quote:
            QMessageBox.warning(self, "خطا", "لطفاً متن فیش را وارد کنید.")
            return

        author = self.author_in.text().strip()
        vol = self.vol_in.text().strip() or "1"
        page = self.page_in.text().strip() or "1"
        note = self.note_in.toPlainText().strip()
        tags = self.tags_in.text().strip()

        db.add_curated_item(
            category="research_fiche",
            book_id=0,
            rel_path="",
            book_title=title,
            quote=quote,
            author=author,
            volume=vol,
            page_num=page,
            color="#fef08a",
            user_note=note,
            tags=tags,
        )
        self.accept()


class CuratedTabContent(QWidget):
    """The traditional cards list view for Highlights, Favorites, and Fiches."""
    jumpToReaderRequested = pyqtSignal(int, str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(6)

        self.tab_widget = QTabWidget(self)
        self.pane_highlights = self._create_pane("highlight")
        self.pane_favorites = self._create_pane("favorite")
        self.pane_fiches = self._create_pane("research_fiche")

        self.tab_widget.addTab(self.pane_highlights, t("subtab_highlights"))
        self.tab_widget.addTab(self.pane_favorites, t("subtab_favorites"))
        self.tab_widget.addTab(self.pane_fiches, t("subtab_fiches"))
        v.addWidget(self.tab_widget)

    def _create_pane(self, category: str) -> QWidget:
        pane = QWidget()
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        filter_bar = QHBoxLayout()
        search_in = QLineEdit()
        search_in.setPlaceholderText(t("curated_search_ph"))
        pane._search_in = search_in
        filter_bar.addWidget(search_in, stretch=1)

        if category == "research_fiche":
            lang = get_lang()
            btn_add_fiche = QPushButton("افزودن فیش دستی" if lang=="fa" else ("Add Manual Fiche" if lang=="en" else "إضافة جذاذة يدوياً"))
            btn_add_fiche.setObjectName("primary")
            btn_add_fiche.setStyleSheet("font-weight: bold; padding: 4px 10px;")
            btn_add_fiche.clicked.connect(lambda: self._open_add_manual_fiche_dialog(pane))
            filter_bar.addWidget(btn_add_fiche)
            pane._btn_add = btn_add_fiche

        btn_refresh = QPushButton(t("curated_btn_refresh"))
        pane._btn_refresh = btn_refresh
        filter_bar.addWidget(btn_refresh)
        lay.addLayout(filter_bar)

        scroll = QScrollArea(pane)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        c_lay = QVBoxLayout(container)
        c_lay.setContentsMargins(4, 4, 4, 4)
        c_lay.setSpacing(8)
        c_lay.addStretch(1)

        scroll.setWidget(container)
        lay.addWidget(scroll)

        def _refresh():
            while c_lay.count() > 1:
                item = c_lay.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            query = search_in.text().strip().lower()
            all_items = db.get_curated_items()
            cat_items = [it for it in all_items if it.get("category") == category]

            for it in cat_items:
                quote = it.get("quote", "")
                note = it.get("user_note", "")
                title = it.get("book_title", "")
                if query and query not in f"{quote} {note} {title}".lower():
                    continue

                card = CuratedItemCard(it, category, container)
                card.jumpRequested.connect(self.jumpToReaderRequested.emit)
                card.deleted.connect(lambda _: _refresh())
                c_lay.insertWidget(c_lay.count() - 1, card)

        search_in.textChanged.connect(_refresh)
        btn_refresh.clicked.connect(_refresh)
        pane._refresh_fn = _refresh
        _refresh()
        return pane

    def _open_add_manual_fiche_dialog(self, pane=None):
        dlg = AddManualFicheDialog(self)
        if dlg.exec():
            if pane and hasattr(pane, "_refresh_fn"):
                pane._refresh_fn()
            self.refresh_all()

    def refresh_all(self):
        for p in (self.pane_highlights, self.pane_favorites, self.pane_fiches):
            if hasattr(p, "_refresh_fn"):
                p._refresh_fn()

    def retranslate_ui(self):
        self.tab_widget.setTabText(0, t("subtab_highlights"))
        self.tab_widget.setTabText(1, t("subtab_favorites"))
        self.tab_widget.setTabText(2, t("subtab_fiches"))
        for pane in (self.pane_highlights, self.pane_favorites, self.pane_fiches):
            if hasattr(pane, "_search_in"):
                pane._search_in.setPlaceholderText(t("curated_search_ph"))
            if hasattr(pane, "_btn_refresh"):
                pane._btn_refresh.setText(t("curated_btn_refresh"))
            if hasattr(pane, "_btn_add"):
                lang = get_lang()
                pane._btn_add.setText("افزودن فیش دستی" if lang=="fa" else ("Add Manual Fiche" if lang=="en" else "إضافة جذاذة يدوياً"))
        self.refresh_all()


class CuratedTab(QWidget):
    """The Master Research Studio (میز پژوهش) Tab (Phase 3)."""
    jumpToReaderRequested = pyqtSignal(int, str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()

    def _init_ui(self):
        main_lay = QVBoxLayout(self)
        main_lay.setContentsMargins(6, 6, 6, 6)
        main_lay.setSpacing(6)

        # Top 3-Way Mode Switcher Bar
        top_bar = QHBoxLayout()
        self.mode_group = QButtonGroup(self)

        self.btn_view_fiches = QPushButton(t("btn_notes_favorites"))
        self.btn_view_fiches.setCheckable(True)
        self.btn_view_fiches.setFixedHeight(32)
        self.mode_group.addButton(self.btn_view_fiches, 0)
        top_bar.addWidget(self.btn_view_fiches)

        self.btn_view_graph = QPushButton(t("btn_knowledge_graph"))
        self.btn_view_graph.setCheckable(True)
        self.btn_view_graph.setFixedHeight(32)
        self.mode_group.addButton(self.btn_view_graph, 1)
        top_bar.addWidget(self.btn_view_graph)

        self.btn_view_synthesis = QPushButton(t("btn_writing"))
        self.btn_view_synthesis.setCheckable(True)
        self.btn_view_synthesis.setFixedHeight(32)
        self.mode_group.addButton(self.btn_view_synthesis, 2)
        top_bar.addWidget(self.btn_view_synthesis)

        self.btn_view_online_libs = QPushButton(t("btn_online_libraries"))
        self.btn_view_online_libs.setCheckable(True)
        self.btn_view_online_libs.setFixedHeight(32)
        self.mode_group.addButton(self.btn_view_online_libs, 3)
        top_bar.addWidget(self.btn_view_online_libs)

        self.btn_view_translator = QPushButton(t("btn_smart_translator"))
        self.btn_view_translator.setCheckable(True)
        self.btn_view_translator.setFixedHeight(32)
        self.mode_group.addButton(self.btn_view_translator, 4)
        top_bar.addWidget(self.btn_view_translator)

        top_bar.addStretch(1)
        self.btn_obsidian = QPushButton("Obsidian")
        self.btn_obsidian.setFixedHeight(32)
        self.btn_obsidian.setToolTip(
            "همگام‌سازی واقعی با vault ابسیدین" if get_lang() == "fa" else
            ("Sync with an Obsidian vault" if get_lang() == "en" else "مزامنة مع Obsidian"))
        self.btn_obsidian.clicked.connect(self._sync_obsidian)
        top_bar.addWidget(self.btn_obsidian)
        main_lay.addLayout(top_bar)

        # Central Stacked Views (5 primary sub-tabs)
        self.stack = QStackedWidget(self)

        # View 1: Fiches & Cards
        self.view_fiches = CuratedTabContent(self)
        self.view_fiches.jumpToReaderRequested.connect(self.jumpToReaderRequested.emit)
        self.stack.addWidget(self.view_fiches)

        # View 2: 2D Knowledge Graph
        self.view_graph = KnowledgeGraphWidget(self)
        self.view_graph.nodeClicked.connect(self._on_graph_node_clicked)
        self.view_graph.nodeInfo.connect(self._on_graph_node_info)
        self.stack.addWidget(self.view_graph)

        # View 3: Synthesis Studio
        self.view_synthesis = SynthesisStudioWidget(self)
        self.stack.addWidget(self.view_synthesis)

        # View 4: Online Libraries Standalone Sub-tab (Requirement 6)
        self.view_online_libs = OnlineLibrariesWidget(self)
        self.view_online_libs.itemInserted.connect(self._on_online_item_inserted)
        self.stack.addWidget(self.view_online_libs)

        # View 5: Smart Translator Tab (Merged into Research Desk as sub-tab, Requirement 8)
        from .translator_tab import TranslatorTab
        self.view_translator = TranslatorTab(self)
        self.stack.addWidget(self.view_translator)

        main_lay.addWidget(self.stack, stretch=1)

        # Connect switcher
        self.mode_group.idClicked.connect(self._on_mode_switched)
        self.btn_view_fiches.setChecked(True)

    def _on_online_item_inserted(self, snippet: str, citation: str):
        """Insert online result citation into writing editor and switch to Synthesis view."""
        self.view_synthesis.insert_citation(snippet, citation)
        self.btn_view_synthesis.click()

    def _sync_obsidian(self):
        """Real Obsidian vault sync: pick vault once (remembered), then
        two-way sync books/fiches as Markdown with [[wikilinks]]."""
        from PyQt6.QtCore import QSettings
        from ..obsidian_sync import sync_vault
        settings = QSettings("Naskium", "Naskium")
        vault = settings.value("obsidian_vault", "")
        if not vault or not pathlib.Path(vault).is_dir():
            vault = QFileDialog.getExistingDirectory(
                self, "Obsidian Vault", str(pathlib.Path.home()))
            if not vault:
                return
            settings.setValue("obsidian_vault", vault)
        try:
            res = sync_vault(pathlib.Path(vault))
            lang = get_lang()
            msg = (f"همگام شد: {res['books']} کتاب، {res['fiches']} فیش، "
                   f"{res['updated']} ویرایش از ابسیدین برگشت.\n{vault}"
                   if lang == "fa" else
                   f"Synced: {res['books']} books, {res['fiches']} fiches, "
                   f"{res['updated']} edits imported.\n{vault}")
            QMessageBox.information(self, "Obsidian", msg)
            self.view_graph.build_graph()
        except Exception as e:
            QMessageBox.warning(self, "Obsidian", str(e))

    def _on_mode_switched(self, idx: int):
        self.stack.setCurrentIndex(idx)
        if idx == 1:
            self.view_graph.build_graph()
        elif idx == 2:
            self.view_synthesis.reload_fiches()

    def _on_graph_node_info(self, ntype: str, nid: str):
        """Single left-click: information box only, no navigation."""
        lang = get_lang()
        if ntype == "book":
            b_id = int(nid.replace("book_", ""))
            con = db.get_library_connection(readonly=True)
            row = con.execute("SELECT title, author, fann, volume, lang FROM books WHERE id = ?", (b_id,)).fetchone()
            con.close()
            if row:
                txt = (f"{row['title']}\n{row['author'] or ''}\n{row['fann'] or ''} · {row['volume'] or ''} · {row['lang'] or ''}")
                QMessageBox.information(self, "Naskium", txt)
            return
        items = db.get_curated_items()
        target = next((it for it in items if f"{it.get('category')}_{it.get('id')}" == nid), None)
        if target:
            txt = (f"{target.get('book_title') or ''} · {target.get('page_num') or ''}\n\n"
                   f"{(target.get('quote') or '')[:400]}\n\n{target.get('user_note') or ''}")
            QMessageBox.information(self, "Naskium", txt)
        elif ntype == "concept":
            QMessageBox.information(self, "Naskium", "[[" + nid.replace("concept_", "") + "]]")

    def _on_graph_node_clicked(self, ntype: str, nid: str):
        if ntype == "book":
            b_id = int(nid.replace("book_", ""))
            con = db.get_library_connection(readonly=True)
            row = con.execute("SELECT path FROM books WHERE id = ?", (b_id,)).fetchone()
            con.close()
            if row and row["path"]:
                self.jumpToReaderRequested.emit(b_id, row["path"], "1", "")
        elif ntype == "fiche":
            f_id = int(nid.replace("fiche_", ""))
            items = db.get_curated_items()
            target = next((it for it in items if it.get("id") == f_id), None)
            if target:
                self.jumpToReaderRequested.emit(
                    target.get("book_id", 0),
                    target.get("rel_path", ""),
                    str(target.get("page_num", 1)),
                    target.get("quote", "")
                )

    def refresh_all(self):
        self.view_fiches.refresh_all()
        if self.stack.currentIndex() == 1:
            self.view_graph.build_graph()
        elif self.stack.currentIndex() == 2:
            self.view_synthesis.reload_fiches()

    def retranslate_ui(self):
        self.btn_view_fiches.setText(t("btn_notes_favorites"))
        self.btn_view_graph.setText(t("btn_knowledge_graph"))
        self.btn_view_synthesis.setText(t("btn_writing"))
        self.btn_view_online_libs.setText(t("btn_online_libraries"))
        self.btn_view_translator.setText(t("btn_smart_translator"))
        if hasattr(self.view_synthesis, "btn_online_libs"):
            self.view_synthesis.btn_online_libs.setText(t("btn_online_libraries"))
        if hasattr(self.view_online_libs, "retranslate_ui"):
            self.view_online_libs.retranslate_ui()
        self.view_fiches.retranslate_ui()
