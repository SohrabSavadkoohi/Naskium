"""Library Management Tab for Naskium.

Requirements:
- Monolingual Refresh button: 'بروزرسانی' / 'Refresh' / 'تحديث'.
- Edit button named strictly 'ویرایش' / 'Edit' / 'تعديل'.
- 'Filter by:' with filters for Title, Author, Subject Category, and File Format.
- 'All' in category filter: 'همه دسته‌ها' (FA) / 'All Categories' (EN) / 'جميع الفئات' (AR).
- Normal-sized book cover thumbnail preview with direct click-to-read.
- Fully dynamic monolingual translations for count, status, category, and hints.
- Selectable text on all labels.
"""
import html
import os
import pathlib
import re
from typing import Optional

import fitz  # PyMuPDF
from PyQt6.QtCore import QPoint, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPixmap
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout,
                             QFrame, QGroupBox, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QMenu, QMessageBox, QProgressBar,
                             QApplication, QPushButton, QScrollArea, QSplitter, QStackedWidget, QTableWidget,
                             QTableWidgetItem, QTextBrowser, QTextEdit, QVBoxLayout, QWidget)

from ..core import db
from ..core.common_paths import get_books_dir, get_now_str, resolve_book_file
from ..core.metadata_fetcher import ISO_LANGUAGES, fetch_metadata_sequential
from ..i18n import get_lang, t
from ..normalization import matches_title_author


from .library_dialogs import (ClickableCoverLabel, EditBookDialog,
                              LanguageSelectorDialog, MetadataConfirmDialog)


class LibraryScanWorker(QThread):
    """Asynchronous background worker to scan and load books for massive collections (Issue 29)."""
    scanCompleted = pyqtSignal(list, list, list)  # (books, distinct_langs, categories)
    statusUpdate = pyqtSignal(str)

    def __init__(self, books_dir: pathlib.Path, parent=None):
        super().__init__(parent)
        self.books_dir = books_dir
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        con = db.get_library_connection()
        try:
            present_files = []
            for root, _, files in os.walk(self.books_dir):
                if self._is_cancelled:
                    return
                for f in files:
                    p = pathlib.Path(root) / f
                    if not f.startswith(".") and p.suffix.lower() in (
                        ".pdf", ".epub", ".mobi", ".docx", ".doc", ".txt", ".md", ".bok", ".djvu", ".azw3"
                    ):
                        present_files.append(p)

            # Delete records that no longer exist on disk
            all_db_books = con.execute("SELECT id, path FROM books").fetchall()
            for row in all_db_books:
                if self._is_cancelled:
                    return
                resolved_p = resolve_book_file(row["path"])
                if not resolved_p or not resolved_p.exists():
                    con.execute("DELETE FROM books WHERE id = ?", (row["id"],))
                    con.execute("DELETE FROM pages WHERE book_id = ?", (row["id"],))
                    con.execute("DELETE FROM toc WHERE book_id = ?", (row["id"],))

            # Add newly discovered files
            for p in present_files:
                if self._is_cancelled:
                    return
                rel_p = str(p.relative_to(self.books_dir).as_posix())
                st = p.stat()
                existing = con.execute("SELECT id FROM books WHERE path = ? OR path = ?", (rel_p, str(p))).fetchone()
                if not existing:
                    con.execute(
                        """
                        INSERT INTO books (path, source, kind, size, mtime, title, author, fann, state, added, updated)
                        VALUES (?, ?, ?, ?, ?, ?, '', 'عمومی', 'pending', ?, ?)
                        """,
                        (rel_p, str(self.books_dir), p.suffix.lstrip("."), st.st_size, st.st_mtime, p.stem, get_now_str(), get_now_str()),
                    )
            con.commit()

            # Load active books
            rows = con.execute("SELECT id, path, title, author, fann, kind, size, state, volume, lang, publisher, year, isbn, notes, source FROM books ORDER BY id DESC").fetchall()
            books = [dict(r) for r in rows]
            distinct_langs = sorted({b.get("lang") for b in books if b.get("lang")})
            if not distinct_langs:
                distinct_langs = ["فارسی", "عربی", "English"]
            categories = sorted({b.get("fann") or "عمومی" for b in books if b.get("fann")})

            if not self._is_cancelled:
                self.scanCompleted.emit(books, distinct_langs, categories)
        finally:
            con.close()


class LibraryTab(QWidget):
    coversReady = pyqtSignal()
    _confirmRequested = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.books: list = []
        self.current_selected_book: Optional[dict] = None
        self._cover_uri_cache: dict = {}
        self._init_ui()
        self.coversReady.connect(self._refresh_carousel)
        self._confirmRequested.connect(self._show_metadata_confirm)
        self.refresh_library()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # ── Top Toolbar (2 organized rows to prevent any horizontal clipping when sidebar is open) ──
        toolbar_box = QVBoxLayout()
        toolbar_box.setSpacing(4)
        toolbar_box.setContentsMargins(0, 0, 0, 4)

        row_top = QHBoxLayout()
        row_top.setSpacing(6)
        self.lbl_stats = QLabel("…")
        self.lbl_stats.setStyleSheet("font-weight: bold; color: #60a5fa; font-size: 13px; padding: 2px 4px;")
        self.lbl_stats.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row_top.addWidget(self.lbl_stats, stretch=1)

        self.btn_refresh = QPushButton(t("lib_btn_refresh"))
        self.btn_refresh.setObjectName("primary")
        self.btn_refresh.clicked.connect(self.refresh_library)
        row_top.addWidget(self.btn_refresh)

        self.btn_open_folder = QPushButton(t("lib_btn_open_folder"))
        self.btn_open_folder.clicked.connect(self._open_books_dir)
        row_top.addWidget(self.btn_open_folder)

        self.btn_batch_ocr = QPushButton("OCR")
        self.btn_batch_ocr.setToolTip("اجرای OCR دسته‌ای برای تمام صفحات کتاب انتخابی")
        self.btn_batch_ocr.clicked.connect(self._start_batch_ocr)
        row_top.addWidget(self.btn_batch_ocr)

        self.btn_exchange = QPushButton("Zotero / RIS")
        ex_menu = QMenu(self.btn_exchange)
        self.act_exp_bib = ex_menu.addAction("Export BibTeX (.bib)")
        self.act_exp_bib.triggered.connect(self._export_bibtex)
        self.act_exp_ris = ex_menu.addAction("Export RIS (.ris)")
        self.act_exp_ris.triggered.connect(self._export_ris)
        self.act_imp_bib = ex_menu.addAction("Import BibTeX / RIS")
        self.act_imp_bib.triggered.connect(self._import_bib_ris)
        self.btn_exchange.setMenu(ex_menu)
        row_top.addWidget(self.btn_exchange)

        self.btn_edit = QPushButton(t("lib_btn_edit"))
        self.btn_edit.clicked.connect(self._edit_selected_book)
        row_top.addWidget(self.btn_edit)

        self.btn_fetch_meta = QPushButton("دریافت فراداده" if get_lang()=="fa" else ("Fetch Metadata" if get_lang()=="en" else "جلب البيانات"))
        self.btn_fetch_meta.setToolTip("استعلام متوالی فراداده و تأیید کاربر به تفکیک زبان (Requirement 2)")
        self.btn_fetch_meta.clicked.connect(self._fetch_metadata_for_selected)
        row_top.addWidget(self.btn_fetch_meta)

        self.btn_delete = QPushButton(t("lib_btn_delete"))
        self.btn_delete.setStyleSheet("color: #ef4444; font-weight: bold;")
        self.btn_delete.clicked.connect(self.delete_selected_books)
        row_top.addWidget(self.btn_delete)

        row_filters = QHBoxLayout()
        row_filters.setSpacing(6)
        self.lbl_filter = QLabel(t("lib_filter_by"))
        self.lbl_filter.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row_filters.addWidget(self.lbl_filter)

        # Title/author search: filters table AND 3D carousel as typed.
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(t("lib_search_placeholder"))
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMinimumWidth(200)
        # Debounced: carousel cover rendering must not run per keystroke.
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self._apply_filters)
        self.search_box.textChanged.connect(lambda _txt: self._search_timer.start())
        row_filters.addWidget(self.search_box, stretch=1)

        self.filter_cat_combo = QComboBox()
        self.filter_cat_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.filter_cat_combo.setMinimumContentsLength(8)
        self.filter_cat_combo.setMaximumWidth(150)
        self.filter_cat_combo.currentIndexChanged.connect(self._apply_filters)
        row_filters.addWidget(self.filter_cat_combo)

        self.filter_format_combo = QComboBox()
        self.filter_format_combo.setMaximumWidth(110)
        self.filter_format_combo.addItems([t("lib_all_formats"), "PDF", "EPUB", "Word (DOCX)", "MOBI", "TXT / MD"])
        self.filter_format_combo.currentIndexChanged.connect(self._apply_filters)
        row_filters.addWidget(self.filter_format_combo)

        # Language Filter (Requirement 7)
        self.filter_lang_combo = QComboBox()
        self.filter_lang_combo.setMaximumWidth(100)
        self.filter_lang_combo.currentIndexChanged.connect(self._apply_filters)
        row_filters.addWidget(self.filter_lang_combo)

        # Smart Virtual Collections Filter (Phase 1)
        self.filter_coll_combo = QComboBox()
        self.filter_coll_combo.setMaximumWidth(130)
        self.filter_coll_combo.currentIndexChanged.connect(self._apply_filters)
        row_filters.addWidget(self.filter_coll_combo)

        self.btn_carousel = QPushButton("نمایش جدولی" if get_lang() == "fa" else ("العرض الجدولي" if get_lang() == "ar" else "Table View"))
        self.btn_carousel.setCheckable(True)
        self.btn_carousel.clicked.connect(self._toggle_carousel)
        row_filters.addWidget(self.btn_carousel)

        self.btn_tools = QPushButton("ابزارها" if get_lang() == "fa" else ("الأدوات" if get_lang() == "ar" else "Tools"))
        self.btn_tools.clicked.connect(self._open_tools)
        row_filters.addWidget(self.btn_tools)

        # Carousel position within the full filtered list, e.g. "12 / 60000".
        self.lbl_carousel_pos = QLabel("0 / 0")
        self.lbl_carousel_pos.setStyleSheet("color: #94a3b8; font-size: 12px; padding: 2px 4px;")
        row_filters.addWidget(self.lbl_carousel_pos)

        toolbar_box.addLayout(row_top)
        toolbar_box.addLayout(row_filters)
        v.addLayout(toolbar_box)

        # ── Main Splitter: Table on Top, Cover Thumbnail below ──
        splitter = QSplitter(Qt.Orientation.Vertical, self)

        # Table of Books (Row # as Column 0, Language Column 4)
        self.tbl = QTableWidget()
        self.tbl.setColumnCount(8)
        self.tbl.setHorizontalHeaderLabels([
            t("col_row"), t("col_title"), t("col_author"), t("col_category"),
            t("col_lang"), t("col_format"), t("col_size"), t("col_status")
        ])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setColumnWidth(0, 50)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.tbl.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.itemSelectionChanged.connect(self._on_selection_changed)
        self.tbl.setStyleSheet(
            "QTableWidget::item:selected { background-color: #2563eb; color: white; }")
        self.tbl.cellClicked.connect(self._on_cell_clicked)
        self.tbl.cellDoubleClicked.connect(self._on_double_click_book)
        from .carousel_view import CarouselView
        self.carousel_view = CarouselView(self)
        self.carousel_view.bookSelected.connect(self._on_carousel_select)
        self.carousel_view.bookOpened.connect(self._on_carousel_open)
        self.carousel_view.cover_loader = self._cover_data_uri
        self.carousel_view.positionChanged.connect(
            lambda pos, total: self.lbl_carousel_pos.setText(f"{pos} / {total}"))
        self.view_stack = QStackedWidget(self)
        self.view_stack.addWidget(self.tbl)
        self.view_stack.addWidget(self.carousel_view)
        self.view_stack.setCurrentIndex(1)
        splitter.addWidget(self.view_stack)

        # Bottom Preview Panel split into 2 dedicated vertical sections (Requirement 4)
        self.preview_box = QFrame(self)
        self.preview_box.setStyleSheet("background-color: #171c26; border: 1px solid #334155; border-radius: 6px;")
        p_layout = QHBoxLayout(self.preview_box)
        p_layout.setContentsMargins(12, 10, 16, 10)
        p_layout.setSpacing(14)

        # Cover image
        self.lbl_cover_img = ClickableCoverLabel()
        self.lbl_cover_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cover_img.setFixedSize(160, 220)
        self.lbl_cover_img.setStyleSheet("background-color: #0f172a; border: 1px solid #3b82f6; border-radius: 6px;")
        self.lbl_cover_img.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_cover_img.clicked.connect(self._open_current_book_in_reader)
        p_layout.addWidget(self.lbl_cover_img)

        # Section 1: Book Metadata Details
        # Scrollable so every metadata field stays fully visible in
        # every language (a plain QLabel clipped long English fields).
        self.lbl_preview_info = QTextBrowser(self.preview_box)
        self.lbl_preview_info.setStyleSheet(
            "QTextBrowser { background: transparent; border: none; color: #e2e8f0; "
            "font-size: 13px; line-height: 1.8; padding: 4px 8px; }")
        self.lbl_preview_info.setOpenExternalLinks(False)
        self.lbl_preview_info.setReadOnly(True)
        self.lbl_preview_info.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        self.lbl_preview_info.setPlainText(t("lib_no_book_selected"))
        p_layout.addWidget(self.lbl_preview_info, stretch=1)

        # Section 2: Dedicated Scrollable Abstract & Description Panel (Requirement 4)
        self.preview_desc_frame = QFrame(self)
        self.preview_desc_frame.setStyleSheet("background: transparent; border: none;")
        desc_vbox = QVBoxLayout(self.preview_desc_frame)
        desc_vbox.setContentsMargins(0, 0, 0, 0)
        desc_vbox.setSpacing(4)

        self.lbl_desc_title = QLabel("توضیحات و چکیده:")
        self.lbl_desc_title.setStyleSheet("font-weight: bold; color: #38bdf8; font-size: 12px;")
        desc_vbox.addWidget(self.lbl_desc_title)

        self.desc_browser = QTextBrowser(self.preview_desc_frame)
        self.desc_browser.setStyleSheet(
            "QTextBrowser { background-color: #0f172a; color: #cbd5e1; border: 1px solid #334155; "
            "border-radius: 4px; padding: 8px; font-size: 12px; line-height: 1.8; } "
            "QScrollBar:vertical { width: 6px; background: transparent; } "
            "QScrollBar::handle:vertical { background: #334155; border-radius: 3px; }"
        )
        self.desc_browser.setOpenExternalLinks(False)
        self.desc_browser.setReadOnly(True)
        self.desc_browser.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        desc_vbox.addWidget(self.desc_browser, stretch=1)

        p_layout.addWidget(self.preview_desc_frame, stretch=1)

        splitter.addWidget(self.preview_box)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)

        v.addWidget(splitter)
        self.retranslate_ui()

    def retranslate_ui(self):
        """Monolingual updates matching active language."""
        self.lbl_filter.setText(t("lib_filter_by"))
        if hasattr(self, "search_box"):
            self.search_box.setPlaceholderText(t("lib_search_placeholder"))
        self.btn_refresh.setText(t("lib_btn_refresh"))
        self.btn_edit.setText(t("lib_btn_edit"))
        if hasattr(self, "btn_fetch_meta"):
            self.btn_fetch_meta.setText("دریافت فراداده" if get_lang()=="fa" else ("Fetch Metadata" if get_lang()=="en" else "جلب البيانات"))
        self.btn_delete.setText(t("lib_btn_delete"))
        self.btn_open_folder.setText(t("lib_btn_open_folder"))
        self.filter_format_combo.setItemText(0, t("lib_all_formats"))

        lang = get_lang()
        self.filter_lang_combo.blockSignals(True)
        self.filter_lang_combo.clear()
        if lang == "fa":
            self.filter_lang_combo.addItems(["همه زبان‌ها", "فارسی", "عربی", "انگلیسی"])
        elif lang == "ar":
            self.filter_lang_combo.addItems(["جميع اللغات", "الفارسية", "العربية", "الإنكليزية"])
        else:
            self.filter_lang_combo.addItems(["All Languages", "Persian", "Arabic", "English"])
        self.filter_lang_combo.blockSignals(False)

        self.filter_coll_combo.blockSignals(True)
        self.filter_coll_combo.clear()
        if lang == "fa":
            self.filter_coll_combo.addItems(["همه مجموعه‌ها", "کتاب‌های با یادداشت و فیش", "تازه‌افزوده شده"])
        elif lang == "ar":
            self.filter_coll_combo.addItems(["جميع المجموعات", "كتب بملاحظات وجذاذات", "المضافة حديثاً"])
        else:
            self.filter_coll_combo.addItems(["All Collections", "With Notes & Annotations", "Recently Added"])
        self.filter_coll_combo.blockSignals(False)

        self.tbl.setHorizontalHeaderLabels([
            t("col_row"), t("col_title"), t("col_author"), t("col_category"),
            t("col_lang"), t("col_format"), t("col_size"), t("col_status")
        ])

        self._update_category_combo_labels()
        self._update_stats_label()

        # Re-populate table to refresh status and category texts
        if self.books:
            self._apply_filters()
            if self.current_selected_book:
                self._render_book_cover(self.current_selected_book)
            else:
                self.lbl_preview_info.setPlainText(t("lib_no_book_selected"))
                if hasattr(self, "desc_browser"):
                    self.desc_browser.clear()
        else:
            self.lbl_preview_info.setPlainText(t("lib_no_book_selected"))
            if hasattr(self, "desc_browser"):
                self.desc_browser.clear()

        if hasattr(self, "lbl_desc_title"):
            self.lbl_desc_title.setText("توضیحات و چکیده:" if lang == "fa" else ("الوصف والملخص:" if lang == "ar" else "Description & Abstract:"))

    def _update_stats_label(self):
        self.lbl_stats.setText(t("lib_total_books") % len(self.books))

    def _update_category_combo_labels(self):
        all_label = t("lib_all_cats")
        if self.filter_cat_combo.count() > 0:
            self.filter_cat_combo.setItemText(0, all_label)

    def refresh_library(self):
        """Asynchronous physical rescan of resources/books for massive libraries (Issue 29)."""
        books_dir = get_books_dir()
        if not books_dir.exists():
            books_dir.mkdir(parents=True, exist_ok=True)

        if hasattr(self, "_scan_worker") and self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self._scan_worker.wait(200)

        self._scan_worker = LibraryScanWorker(books_dir, self)
        self._scan_worker.scanCompleted.connect(self._on_scan_completed)
        self._scan_worker.start()

    def _on_scan_completed(self, books: list, distinct_langs: list, categories: list):
        self.books = books
        # Dynamically populate language dropdown from unique languages in database
        cur_lang_filt = self.filter_lang_combo.currentText()
        self.filter_lang_combo.blockSignals(True)
        self.filter_lang_combo.clear()
        all_l_txt = "همه زبان‌ها" if get_lang()=="fa" else ("All Languages" if get_lang()=="en" else "جميع اللغات")
        self.filter_lang_combo.addItem(all_l_txt)
        for dl in distinct_langs:
            self.filter_lang_combo.addItem(dl)
        l_idx = self.filter_lang_combo.findText(cur_lang_filt)
        if l_idx >= 0:
            self.filter_lang_combo.setCurrentIndex(l_idx)
        self.filter_lang_combo.blockSignals(False)

        # Update category dropdown items
        current_filter = self.filter_cat_combo.currentText()
        self.filter_cat_combo.blockSignals(True)
        self.filter_cat_combo.clear()
        all_label = t("lib_all_cats")
        self.filter_cat_combo.addItem(all_label)
        for cat in categories:
            raw_cat = cat or "عمومی"
            cat_display = t("cat_general") if raw_cat in ("عمومی", "عام", "General") else raw_cat
            short_cat = (cat_display[:24] + "…") if len(cat_display) > 26 else cat_display
            self.filter_cat_combo.addItem(short_cat, raw_cat)
            self.filter_cat_combo.setItemData(self.filter_cat_combo.count() - 1, cat_display, Qt.ItemDataRole.ToolTipRole)
        idx = self.filter_cat_combo.findText(current_filter)
        if idx >= 0:
            self.filter_cat_combo.setCurrentIndex(idx)
        self.filter_cat_combo.blockSignals(False)

        # Respect the active search box and filters after a rescan.
        self._apply_filters()
        self._update_stats_label()

        # Background text indexing
        try:
            from ..core.indexer import index_unindexed_books
            import threading
            threading.Thread(target=index_unindexed_books, daemon=True).start()
        except Exception:
            pass

    def closeEvent(self, event):
        if hasattr(self, "_scan_worker") and self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()
            self._scan_worker.wait(200)
        super().closeEvent(event)

    def _populate_table(self, book_list: list):
        self.tbl.setUpdatesEnabled(False)
        self.tbl.blockSignals(True)
        try:
            self.tbl.setRowCount(len(book_list))
            avail_str = t("status_available")

            for i, b in enumerate(book_list):
                row_item = QTableWidgetItem(str(i + 1))
                row_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl.setItem(i, 0, row_item)

                t_item = QTableWidgetItem(b.get("title") or "")
                t_item.setData(Qt.ItemDataRole.UserRole, b)
                self.tbl.setItem(i, 1, t_item)

                author = b.get("author") or ("-" if get_lang() != "fa" else "نامشخص")
                self.tbl.setItem(i, 2, QTableWidgetItem(author))

                raw_cat = b.get("fann") or "عمومی"
                cat_display = t("cat_general") if raw_cat in ("عمومی", "عام", "General") else raw_cat
                self.tbl.setItem(i, 3, QTableWidgetItem(cat_display))

                lang_val = b.get("lang") or ("فارسی" if any(c in (b.get("title","") + b.get("author","")) for c in "گچپژی") else ("عربی" if any("؀" <= c <= "ۿ" for c in (b.get("title","") + b.get("author",""))) else "English"))
                self.tbl.setItem(i, 4, QTableWidgetItem(lang_val))

                self.tbl.setItem(i, 5, QTableWidgetItem(b.get("kind") or ""))
                sz_mb = round((b.get("size") or 0) / (1024 * 1024), 2)
                self.tbl.setItem(i, 6, QTableWidgetItem(str(sz_mb)))
                self.tbl.setItem(i, 7, QTableWidgetItem(avail_str))

            if book_list and not self.current_selected_book:
                self.tbl.selectRow(0)
        finally:
            self.tbl.blockSignals(False)
            self.tbl.setUpdatesEnabled(True)

    def _apply_filters(self):
        cat_filter_data = self.filter_cat_combo.currentData()
        cat_filter_text = self.filter_cat_combo.currentText()
        fmt_filter = self.filter_format_combo.currentText()
        all_cat_label = t("lib_all_cats")

        filtered = self.books
        if cat_filter_text and cat_filter_text != all_cat_label:
            target_cat = cat_filter_data if cat_filter_data else cat_filter_text
            filtered = [b for b in filtered if (b.get("fann") or "عمومی") == target_cat or (target_cat == "عمومی" and (b.get("fann") or "") in ("عمومی", "عام", "General"))]

        if fmt_filter and fmt_filter != t("lib_all_formats"):
            fmt_map = {"PDF": "pdf", "EPUB": "epub", "Word (DOCX)": "docx", "MOBI": "mobi", "TXT / MD": "txt"}
            k = fmt_map.get(fmt_filter, fmt_filter.lower())
            filtered = [b for b in filtered if (b.get("kind") or "").lower() == k]

        # Smart Collections Filter (Phase 1)
        if hasattr(self, "filter_coll_combo"):
            coll_idx = self.filter_coll_combo.currentIndex()
            if coll_idx == 1:
                cur_items = db.get_curated_items()
                annotated_ids = {it.get("book_id") for it in cur_items if it.get("book_id")}
                filtered = [b for b in filtered if b.get("id") in annotated_ids]
            elif coll_idx == 2:
                filtered = sorted(filtered, key=lambda b: b.get("id", 0), reverse=True)

        # Dynamic Language Filter (Requirement 1)
        if hasattr(self, "filter_lang_combo"):
            lang_filter = self.filter_lang_combo.currentText()
            all_l_txt = "همه زبان‌ها" if get_lang()=="fa" else ("All Languages" if get_lang()=="en" else "جميع اللغات")
            if lang_filter and lang_filter != all_l_txt:
                filtered = [b for b in filtered if (b.get("lang") or "").lower() == lang_filter.lower() or (b.get("lang") or "") == lang_filter]

        # Title/author search box (composes with the filters above).
        if hasattr(self, "search_box"):
            query = self.search_box.text()
            if query.strip():
                filtered = [b for b in filtered
                            if matches_title_author(b.get("title") or "",
                                                    b.get("author") or "", query)]

        self._populate_table(filtered)
        self._refresh_carousel(filtered)

        # Keep preview/front card in sync with what is actually shown.
        if filtered:
            cur_id = (self.current_selected_book or {}).get("id")
            if cur_id not in {b.get("id") for b in filtered}:
                self.current_selected_book = filtered[0]
                self.tbl.selectRow(0)
                self._render_book_cover(filtered[0])
        else:
            self.current_selected_book = None
            self.lbl_preview_info.setPlainText(t("lib_no_book_selected"))
            if hasattr(self, "desc_browser"):
                self.desc_browser.clear()

    def _start_batch_ocr(self):
        """Batch OCR for entire book pages (Phase 1)."""
        if not self.current_selected_book:
            QMessageBox.information(self, "OCR", t("lib_no_book_selected"))
            return
        b = self.current_selected_book
        p = resolve_book_file(b.get("path"))
        if not p or not p.is_file():
            QMessageBox.warning(self, "OCR", f"File not found: {b.get('path')}")
            return
        from PyQt6.QtWidgets import QProgressDialog
        from ..core.batch_ocr import BatchOcrWorker
        progress_dlg = QProgressDialog(f"در حال اجرای OCR دسته‌ای برای {b.get('title')}...", "لغو", 0, 100, self)
        progress_dlg.setWindowTitle("OCR")
        progress_dlg.setWindowModality(Qt.WindowModality.WindowModal)

        worker = BatchOcrWorker(b["id"], str(p), self)
        worker.progress.connect(lambda cur, tot: progress_dlg.setValue(int(cur * 100 / max(1, tot))))
        worker.finishedSuccess.connect(lambda count: (progress_dlg.close(), QMessageBox.information(self, "OCR", f" عملیات OCR برای {count} صفحه تکمیل و در نمایه ثبت شد.")))
        worker.error.connect(lambda err: (progress_dlg.close(), QMessageBox.warning(self, "OCR", f"خطا: {err}")))
        progress_dlg.canceled.connect(worker.cancel)
        worker.start()
        progress_dlg.exec()

    def _export_bibtex(self):
        """Export library to standard BibTeX format (Phase 1)."""
        if not self.books:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export BibTeX", "library.bib", "BibTeX (*.bib)")
        if path:
            from ..citations.academic_exchange import export_to_bibtex
            if export_to_bibtex(self.books, path):
                QMessageBox.information(self, "BibTeX", f" {len(self.books)} کتاب در فایل BibTeX صادر شد.")

    def _export_ris(self):
        """Export library to standard RIS format (Phase 1)."""
        if not self.books:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export RIS", "library.ris", "Research Information Systems (*.ris)")
        if path:
            from ..citations.academic_exchange import export_to_ris
            if export_to_ris(self.books, path):
                QMessageBox.information(self, "RIS", f" {len(self.books)} کتاب در فایل RIS صادر شد.")

    def _import_bib_ris(self):
        """Import bibliographic citations into library (Phase 1)."""
        path, _ = QFileDialog.getOpenFileName(self, "Import BibTeX / RIS", "", "Academic Citations (*.bib *.ris);;All (*.*)")
        if path:
            from ..citations.academic_exchange import import_from_bibtex, import_from_ris
            items = import_from_bibtex(path) if path.endswith(".bib") else import_from_ris(path)
            if items:
                QMessageBox.information(self, "Import", f" {len(items)} رکورد استنادی با موفقیت خوانده شد.")

    def _on_selection_changed(self):
        try:
            selected_rows = self.tbl.selectionModel().selectedRows()
            if not selected_rows:
                return
            item = self.tbl.item(selected_rows[0].row(), 1)
            if item:
                b_info = item.data(Qt.ItemDataRole.UserRole)
                if b_info:
                    self.current_selected_book = b_info
                    self._render_book_cover(b_info)
        except Exception:
            pass

    def _render_book_cover(self, b_info: dict):
        """Render first page / cover thumbnail of selected book with complete metadata (Requirement 3)."""
        try:
            target = resolve_book_file(b_info.get("path"))
            title = b_info.get("title", "")
            author = b_info.get("author") or ("-" if get_lang() != "fa" else "نامشخص")
            raw_cat = b_info.get("fann") or "عمومی"
            cat = t("cat_general") if raw_cat in ("عمومی", "عام", "General") else raw_cat
            vol = b_info.get("volume") or "1"
            sz_mb = round((b_info.get("size") or 0) / (1024 * 1024), 2)
            kind = (b_info.get("kind") or "").upper()
            avail_str = t("status_available")
            lang_str = b_info.get("lang") or ("فارسی" if any(c in (title + author) for c in "گچپژی") else ("عربی" if any("؀" <= c <= "ۿ" for c in (title + author)) else "English"))
            pub = b_info.get("publisher") or "-"
            year = b_info.get("year") or "-"
            isbn = b_info.get("isbn") or "-"
            desc = (b_info.get("notes") or "").strip()
            src = (b_info.get("source") or "").strip()
            lang_names = {
                "fa": {"fa": "فارسی", "ar": "الفارسية", "en": "Persian"},
                "ar": {"fa": "عربی", "ar": "العربية", "en": "Arabic"},
                "en": {"fa": "انگلیسی", "ar": "الإنكليزية", "en": "English"},
                "he": {"fa": "عبری", "ar": "العبرية", "en": "Hebrew"},
                "de": {"fa": "آلمانی", "ar": "الألمانية", "en": "German"},
                "fr": {"fa": "فرانسوی", "ar": "الفرنسية", "en": "French"},
            }
            ui_lang = get_lang()
            lang_disp = lang_names.get(str(lang_str).strip().lower(), {}).get(ui_lang, lang_str)
            esc = lambda v: html.escape(str(v))
            src_html = f"<b>{t('meta_source')}:</b> <span style='color:#38bdf8;'>{esc(src)}</span><br>" if src and not src.endswith("books") else ""
            direction = "rtl" if ui_lang in ("fa", "ar") else "ltr"
            self.lbl_preview_info.setLayoutDirection(
                Qt.LayoutDirection.RightToLeft if direction == "rtl" else Qt.LayoutDirection.LeftToRight)
            self.lbl_preview_info.setHtml(
                f"<div dir='{direction}' style='line-height: 1.8; font-size: 13px;'>"
                f"<b>{t('col_title')}:</b> {esc(title)}<br>"
                f"<b>{t('col_author')}:</b> {esc(author)}<br>"
                f"<b>{t('col_category')}:</b> {esc(cat)}<br>"
                f"<b>{t('lbl_preview_vol')}</b> {esc(vol)}<br>"
                f"<b>{t('col_lang')}:</b> {esc(lang_disp)}<br>"
                f"<b>{t('col_format')}:</b> {esc(kind)}<br>"
                f"<b>{t('col_size')}:</b> {sz_mb} MB<br>"
                f"<b>{t('meta_publisher')}:</b> {esc(pub)}<br>"
                f"<b>{t('meta_year')}:</b> {esc(year)}<br>"
                f"<b>{t('meta_isbn')}:</b> {esc(isbn)}<br>"
                f"{src_html}"
                f"<b>{t('col_status')}:</b> <span style='color:#34d399;'>{esc(avail_str)}</span>"
                f"</div>"
            )

            if hasattr(self, "desc_browser"):
                if desc:
                    # Unescape all HTML entities (twice for double-escaping like &amp;#39;)
                    clean_desc = html.unescape(html.unescape(desc))
                    clean_desc = clean_desc.replace("\xa0", " ").replace("&nbsp;", " ")
                    # Strip raw HTML tags if any exist
                    clean_desc = re.sub(r'<[^>]+>', ' ', clean_desc)
                    clean_desc = re.sub(r'[ \t]+', ' ', clean_desc).strip()
                    # Format into readable paragraphs
                    paragraphs = [p.strip() for p in clean_desc.split("\n") if p.strip()]
                    if not paragraphs:
                        paragraphs = [clean_desc]
                    formatted_html = "".join(f"<p style='margin-bottom: 8px; line-height: 1.8;'>{html.escape(p)}</p>" for p in paragraphs)
                    self.desc_browser.setHtml(
                        f"<div style='font-family: Vazirmatn, Tahoma, sans-serif; line-height: 1.8; font-size: 12px;'>"
                        f"{formatted_html}"
                        f"</div>"
                    )
                else:
                    self.desc_browser.setHtml(
                        "<div style='font-family: Vazirmatn, Tahoma; font-size: 12px; color: #64748b; font-style: italic;'>"
                        + t("meta_no_description") + "</div>"
                    )

            if target and target.is_file() and target.suffix.lower() == ".pdf":
                try:
                    doc = fitz.open(str(target))
                    if len(doc) > 0:
                        page = doc[0]
                        pix = page.get_pixmap(dpi=90)
                        samples = bytes(pix.samples)
                        img = QImage(samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
                        qpix = QPixmap.fromImage(img).scaled(180, 240, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                        self.lbl_cover_img.setPixmap(qpix)
                    doc.close()
                    return
                except Exception:
                    pass
            elif target and target.is_file() and target.suffix.lower() == ".epub":
                try:
                    import zipfile
                    with zipfile.ZipFile(str(target), "r") as z:
                        for name in z.namelist():
                            if any(k in name.lower() for k in ("cover", "thumb")) and name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                                img_data = z.read(name)
                                qpix = QPixmap()
                                if qpix.loadFromData(img_data):
                                    self.lbl_cover_img.setPixmap(qpix.scaled(180, 240, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                                    return
                except Exception:
                    pass
        except Exception:
            pass

        pix = QPixmap(180, 240)
        pix.fill(QColor("#1e293b"))
        self.lbl_cover_img.setPixmap(pix)

    def _open_current_book_in_reader(self):
        if self.current_selected_book:
            self._open_book(self.current_selected_book)

    def _show_metadata_confirm(self, cand, holder):
        dlg = MetadataConfirmDialog(cand, candidate_idx=holder.get("idx", 1),
                                    total_candidates=holder.get("total", 1), parent=self)
        holder["ok"] = dlg.exec() == QDialog.DialogCode.Accepted
        holder["done"].set()

    def _fetch_metadata_for_selected(self):
        try:
            self._fetch_metadata_inner()
        except Exception:
            import traceback
            traceback.print_exc()
            try:
                (get_books_dir().parent / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
            except Exception:
                pass
            QMessageBox.warning(self, "Metadata", traceback.format_exc()[-800:])

    def _fetch_metadata_inner(self):
        """Sequential multi-source metadata engine with ISO language selection and confirmation loop (Requirement 2)."""
        selected_rows = self.tbl.selectionModel().selectedRows()
        if selected_rows:
            item = self.tbl.item(selected_rows[0].row(), 1)
            b_info = item.data(Qt.ItemDataRole.UserRole) if item else None
        else:
            # Carousel view: use the card-selected book, same as table.
            b_info = getattr(self, "current_selected_book", None)
        if not b_info:
            QMessageBox.information(self, "Metadata", t("lib_no_book_selected"))
            return
        query = b_info.get("title", "")
        current_lang = b_info.get("lang") or get_lang()

        lang_dlg = LanguageSelectorDialog(default_lang=current_lang, parent=self)
        if not lang_dlg.exec():
            return
        selected_lang = lang_dlg.get_selected_code()

        self._cover_stop = True
        import threading
        result_holder = {}
        def confirm_cb(cand: dict, c_idx: int = 1, total_c: int = 1) -> bool:
            holder = {"done": threading.Event(), "idx": c_idx, "total": total_c}
            self._confirmRequested.emit(cand, holder)
            holder["done"].wait()
            return holder.get("ok", False)
        def run_fetch():
            try:
                result_holder["res"] = fetch_metadata_sequential(query, selected_lang, confirm_cb)
            except Exception as e:
                result_holder["err"] = e
        th = threading.Thread(target=run_fetch, daemon=True)
        th.start()
        while th.is_alive():
            QApplication.processEvents()
            th.join(0.05)
        if "err" in result_holder:
            raise result_holder["err"]
        res = result_holder.get("res")
        if res:
            book_id = b_info["id"]
            title = res.get("title") or b_info.get("title")
            author = res.get("author") or b_info.get("author", "")
            fann = res.get("fann") or b_info.get("fann", "عمومی")
            volume = res.get("volume") or b_info.get("volume", 1)
            pub = res.get("publisher") or b_info.get("publisher", "")
            year = res.get("year") or b_info.get("year", "")
            isbn = res.get("isbn") or b_info.get("isbn", "")
            desc = res.get("description") or b_info.get("notes", "")

            source_val = res.get("source") or "Web Metadata"
            con = db.get_library_connection()
            try:
                con.execute(
                    """
                    UPDATE books SET title = ?, author = ?, fann = ?, volume = ?, lang = ?, publisher = ?, year = ?, isbn = ?, notes = ?, source = ?, updated = ?
                    WHERE id = ?
                    """,
                    (title, author, fann, volume, selected_lang, pub, year, isbn, desc, source_val, get_now_str(), book_id),
                )
                con.commit()
            finally:
                con.close()

            cover_url = res.get("cover_url") or ""
            if cover_url:
                try:
                    import urllib.request
                    req = urllib.request.Request(cover_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = resp.read()
                    if len(data) > 2000:
                        (self._cover_cache_dir() / f"{book_id}.jpg").write_bytes(self._shrink_cover(data))
                except Exception:
                    pass
            self.refresh_library()
            self._refresh_carousel()
            QMessageBox.information(self, "Metadata", f"مشخصات کتاب با موفقیت از «{res.get('source')}» تأیید و در تمام بخش‌ها ذخیره شد.")
        else:
            QMessageBox.information(self, "Metadata", "جستجو در تمامی منابع مربوط به این زبان به پایان رسید و نتیجه‌ای تأیید نشد.")

    def _edit_selected_book(self):
        selected_rows = self.tbl.selectionModel().selectedRows()
        if selected_rows:
            item = self.tbl.item(selected_rows[0].row(), 1)
            b_info = item.data(Qt.ItemDataRole.UserRole) if item else None
        else:
            b_info = getattr(self, "current_selected_book", None)
        if not b_info:
            QMessageBox.information(self, t("lib_btn_edit"), t("lib_no_book_selected"))
            return
        existing_cats = [self.filter_cat_combo.itemText(i) for i in range(1, self.filter_cat_combo.count())]

        dlg = EditBookDialog(b_info, existing_cats, self)
        if dlg.exec():
            updated = dlg.get_data()
            con = db.get_library_connection()
            try:
                con.execute(
                    """
                    UPDATE books SET title = ?, author = ?, fann = ?, volume = ?, lang = ?, publisher = ?, year = ?, isbn = ?, notes = ?, updated = ?
                    WHERE id = ?
                    """,
                    (updated["title"], updated["author"], updated["fann"], updated["volume"], updated["lang"], updated["publisher"], updated["year"], updated["isbn"], updated.get("description", b_info.get("notes", "")), get_now_str(), b_info["id"]),
                )
                con.commit()
            finally:
                con.close()

            self.refresh_library()
            self._refresh_carousel()
            QMessageBox.information(self, t("lib_btn_edit"), t("msg_saved"))

    def delete_selected_books(self):
        selected_rows = self.tbl.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.information(self, t("lib_btn_delete"), t("lib_no_book_selected"))
            return

        items = [self.tbl.item(idx.row(), 1).data(Qt.ItemDataRole.UserRole) for idx in selected_rows if self.tbl.item(idx.row(), 1)]
        if not items:
            return

        msg = "Are you sure you want to delete selected books?" if get_lang() == "en" else ("هل أنت متأكد من حذف الكتب المحددة؟" if get_lang() == "ar" else f"آیا مطمئن هستید که {len} کتاب انتخابی از فهرست حذف شوند؟")
        reply = QMessageBox.question(
            self, t("lib_btn_delete"), msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            con = db.get_library_connection()
            try:
                for b in items:
                    con.execute("DELETE FROM books WHERE id = ?", (b["id"],))
                    con.execute("DELETE FROM pages WHERE book_id = ?", (b["id"],))
                    con.execute("DELETE FROM toc WHERE book_id = ?", (b["id"],))
                con.commit()
            finally:
                con.close()
            self.refresh_library()

    def _open_book(self, b_info: dict):
        self._cover_stop = True
        mw = self.window()
        if hasattr(mw, "open_in_reader") and b_info.get("path"):
            target = resolve_book_file(b_info["path"])
            mw.open_in_reader(str(target) if target else b_info["path"], page_num=1)

    def _open_tools(self):
        from ..features_extra import ToolsDialog
        ToolsDialog(self, refresh_cb=self.refresh_library).exec()

    def _toggle_carousel(self, checked: bool):
        # Carousel is the main view; the button switches to the table.
        lang = get_lang()
        if checked:
            self.view_stack.setCurrentIndex(0)
            self.btn_carousel.setText("نمایش سه‌بعدی" if lang == "fa" else ("العرض ثلاثي الأبعاد" if lang == "ar" else "3D View"))
        else:
            self._refresh_carousel()
            self.view_stack.setCurrentIndex(1)
            self.btn_carousel.setText("نمایش جدولی" if lang == "fa" else ("العرض الجدولي" if lang == "ar" else "Table View"))

    def _cover_cache_dir(self):
        d = get_books_dir().parent / "covers"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _refresh_carousel(self, book_list=None):
        """Full filtered list into the virtual-window carousel (no cap);
        covers are loaded per window book via _cover_data_uri.
        book_list defaults to the whole library; filters pass their result
        so the carousel shows exactly what the table shows."""
        # Drop cached cover URIs so a just-fetched metadata cover shows.
        self._cover_uri_cache.clear()
        books = self.books if book_list is None else book_list
        self.carousel_view.set_books(list(books))

    def _cover_data_uri(self, b):
        """Data URI for one book's cover: disk cache, else embedded.

        Cached/embedded only. No network, no background thread: those
        froze/crashed the app when opening books or fetching metadata.
        """
        bid = b.get("id")
        if bid in self._cover_uri_cache:
            return self._cover_uri_cache[bid]
        uri = ""
        cache = self._cover_cache_dir() / f"{bid}.jpg"
        if cache.is_file() and cache.stat().st_size > 0:
            import base64
            uri = "data:image/jpeg;base64," + base64.b64encode(cache.read_bytes()).decode()
        else:
            data = self._embedded_cover_bytes(b)
            if data:
                data = self._shrink_cover(data)
                try:
                    cache.write_bytes(data)
                except Exception:
                    pass
                import base64
                uri = "data:image/jpeg;base64," + base64.b64encode(data).decode()
        if len(self._cover_uri_cache) > 500:
            self._cover_uri_cache.clear()
        self._cover_uri_cache[bid] = uri
        return uri

    def _embedded_cover_bytes(self, b_info):
        try:
            target = resolve_book_file(b_info.get("path"))
            if target and target.is_file() and target.suffix.lower() == ".pdf":
                doc = fitz.open(str(target))
                if len(doc):
                    pix = doc[0].get_pixmap(dpi=90)
                    data = pix.tobytes("jpg")
                    doc.close()
                    return data
                doc.close()
            elif target and target.is_file() and target.suffix.lower() == ".epub":
                import zipfile
                with zipfile.ZipFile(str(target)) as z:
                    for name in z.namelist():
                        if any(k in name.lower() for k in ("cover", "thumb")) and name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                            return z.read(name)
        except Exception:
            pass
        return b""

    def _shrink_cover(self, data):
        try:
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(data)).convert("RGB")
            if im.width > 600:
                im = im.resize((600, int(im.height * 600 / im.width)))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            return buf.getvalue()
        except Exception:
            return data

    def _fetch_cover_bytes(self, b_info):
        """High-quality metadata cover bytes, else embedded cover."""
        try:
            import urllib.request
            url = (b_info.get("cover_url") or "").strip()
            if not url:
                from ..core.metadata_fetcher import query_google_books
                res = query_google_books(b_info.get("title") or "")
                cands = res if isinstance(res, list) else ([res] if res else [])
                for c in cands:
                    if c and c.get("cover_url"):
                        url = c["cover_url"]
                        break
            if url:
                # Ask Google Books for the large cover, not the thumbnail.
                url = url.replace("zoom=1", "zoom=0").replace("zoom=5", "zoom=0")
                if "books.google" in url and "zoom=" not in url:
                    url += "&zoom=0"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = resp.read()
                if data and len(data) > 2000:
                    return data
        except Exception:
            pass
        try:
            target = resolve_book_file(b_info.get("path"))
            if target and target.is_file() and target.suffix.lower() == ".pdf":
                doc = fitz.open(str(target))
                if len(doc):
                    pix = doc[0].get_pixmap(dpi=150)
                    data = pix.tobytes("jpg")
                    doc.close()
                    return data
                doc.close()
            elif target and target.is_file() and target.suffix.lower() == ".epub":
                import zipfile
                with zipfile.ZipFile(str(target)) as z:
                    for name in z.namelist():
                        if any(k in name.lower() for k in ("cover", "thumb")) and name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                            return z.read(name)
        except Exception:
            pass
        return b""

    def _on_carousel_select(self, bid: int):
        # Defer out of WebEngine navigation callback (native crash there).
        QTimer.singleShot(350, lambda: self._carousel_select_now(bid))

    def _book_by_id(self, bid):
        for b in self.books:
            if b.get("id") == bid:
                return b
        return None

    def _carousel_select_now(self, bid: int):
        b = self._book_by_id(bid)
        if b:
            self.current_selected_book = b
            self._render_book_cover(b)

    def _on_carousel_open(self, bid: int):
        b = self._book_by_id(bid)
        if b:
            self._open_book(b)

    def _on_cell_clicked(self, row: int, col: int):
        """Single click selects row and updates preview; double click opens the book (Requirement 2)."""
        try:
            self.tbl.setCurrentCell(row, col)
            self.tbl.selectRow(row)
            self.tbl.setFocus()
            item = self.tbl.item(row, 1)
            if item:
                b_info = item.data(Qt.ItemDataRole.UserRole)
                if b_info:
                    self.current_selected_book = b_info
                    self._render_book_cover(b_info)
        except Exception:
            pass

    def _on_double_click_book(self, row, col):
        try:
            item = self.tbl.item(row, 1)
            if item:
                b_info = item.data(Qt.ItemDataRole.UserRole)
                if b_info:
                    self._open_book(b_info)
        except Exception:
            pass

    def _open_books_dir(self):
        b_dir = get_books_dir()
        if b_dir.exists():
            from ..core.common_paths import open_path
            open_path(b_dir)
