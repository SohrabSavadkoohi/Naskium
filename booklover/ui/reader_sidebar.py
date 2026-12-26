"""Vertical Oxna-Style Icon Sidebar, Pages Thumbnails, Additions Drawer, and Snapshot Panels.

Requirements 6, 7, 14, 15:
- Vertical sidebar: Contents, Pages, Additions (افزوده‌ها), Snapshot.
- 'Select' tool removed; 'Annotate' integrated into Additions drawer.
- Additions drawer displays existing highlights, underlines, comments, notes, and annotations with full search.
- Adding items is performed strictly via right-click context menu.
- Pages Panel with: Insert, Delete, Rotate, Duplicate, Replace, Thumbnail grid, and Bookmarks.
- Snapshot Menu: Draw an area, Whole page.
- Fully monolingual and dynamically translated.
"""
import os
import pathlib
from typing import Callable, Dict, List, Optional

import fitz  # PyMuPDF
from PyQt6.QtCore import QPoint, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog,
                             QFileDialog, QFrame, QGridLayout, QGroupBox,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMenu, QMessageBox,
                             QPushButton, QScrollArea, QSizePolicy, QTabWidget,
                             QTextEdit, QVBoxLayout, QWidget)

from ..core import db
from ..i18n import get_lang, t


class VerticalIconBar(QFrame):
    """Vertical bar with tool icons (Oxna style - Requirements 3, 7, 14, and Point 4)."""

    toolSelected = pyqtSignal(str)  # 'toc', 'additions', 'snapshot'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(92)
        self.setStyleSheet(
            "VerticalIconBar { border-right: 1px solid #334155; } "
            "QPushButton { background-color: transparent; color: #94a3b8; border: 1px solid transparent; border-radius: 4px; padding: 6px 4px; font-size: 11px; font-weight: bold; text-align: center; } "
            "QPushButton:hover { background-color: #334155; border: 1px solid #38bdf8; color: #60a5fa; } "
            "QPushButton:checked { background-color: #1e293b; color: #38bdf8; border-left: 3px solid #38bdf8; font-weight: bold; }"
        )
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 8, 4, 8)
        v.setSpacing(8)

        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(False)

        # 1. TOC (Contents / فهرست)
        self.btn_toc = QPushButton(t("sidebar_toc"))
        self.btn_toc.setCheckable(True)
        self.btn_toc.clicked.connect(lambda: self._on_btn_clicked("toc", self.btn_toc))
        self.btn_group.addButton(self.btn_toc)
        v.addWidget(self.btn_toc)

        # 2. Additions (افزوده‌ها)
        self.btn_additions = QPushButton(t("sidebar_additions"))
        self.btn_additions.setCheckable(True)
        self.btn_additions.clicked.connect(lambda: self._on_btn_clicked("additions", self.btn_additions))
        self.btn_group.addButton(self.btn_additions)
        v.addWidget(self.btn_additions)

        # 3. Snapshot (اسکرین‌شات)
        self.btn_snapshot = QPushButton(t("sidebar_snapshot"))
        self.btn_snapshot.setCheckable(True)
        self.btn_snapshot.clicked.connect(lambda: self._on_btn_clicked("snapshot", self.btn_snapshot))
        self.btn_group.addButton(self.btn_snapshot)
        v.addWidget(self.btn_snapshot)

        v.addStretch(1)

    def _on_btn_clicked(self, tool_name: str, clicked_btn: QPushButton):
        for btn in self.btn_group.buttons():
            if btn != clicked_btn:
                btn.setChecked(False)
        self.toolSelected.emit(tool_name if clicked_btn.isChecked() else "close")

    def retranslate_ui(self):
        self.btn_toc.setText(t("sidebar_toc"))
        self.btn_additions.setText(t("sidebar_additions"))
        self.btn_snapshot.setText(t("sidebar_snapshot"))


class ThumbnailWorker(QThread):
    thumbReady = pyqtSignal(int, QImage)

    def __init__(self, doc_path: str, max_thumbs: int = 150, parent=None):
        super().__init__(parent)
        self.doc_path = doc_path
        self.max_thumbs = max_thumbs
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        if not self.doc_path or not pathlib.Path(self.doc_path).is_file():
            return
        try:
            doc = fitz.open(self.doc_path)
            total = min(len(doc), self.max_thumbs)
            for i in range(total):
                if self._is_cancelled:
                    break
                page = doc[i]
                pix = page.get_pixmap(dpi=36)
                samples = bytes(pix.samples)
                img = QImage(samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).scaled(
                    90, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                self.thumbReady.emit(i + 1, img)
            doc.close()
        except Exception:
            pass


class PagesPanel(QWidget):
    """Pages Panel with thumbnail strip, page editing actions, and Bookmarks."""

    pageSelected = pyqtSignal(int)
    pageActionRequested = pyqtSignal(str)  # 'insert', 'delete', 'rotate', 'duplicate', 'replace'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bookmarks: List[int] = []
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(6)

        # Tab Strip: Pages, Outline, Bookmarks
        self.tabs = QTabWidget(self)
        self.tab_thumb = QWidget()
        self.tab_outline = QWidget()
        self.tab_bookmarks = QWidget()

        self._init_thumb_tab()
        self._init_outline_tab()
        self._init_bookmarks_tab()

        self.tabs.addTab(self.tab_thumb, t("pages_subtab_thumbnails"))
        self.tabs.addTab(self.tab_outline, t("pages_subtab_outline"))
        self.tabs.addTab(self.tab_bookmarks, t("pages_subtab_bookmarks"))
        v.addWidget(self.tabs)

    def _init_thumb_tab(self):
        lay = QVBoxLayout(self.tab_thumb)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # Action Toolbar (Insert, Delete, Rotate, Duplicate, Replace - No Emojis, Clear Text, Compact Sizing)
        tb = QHBoxLayout()
        tb.setSpacing(2)

        btn_style = """
        QPushButton {
            background-color: #1e293b;
            color: #cbd5e1;
            border: 1px solid #334155;
            border-radius: 3px;
            padding: 1px 4px;
            font-size: 10px;
            font-weight: 600;
            height: 22px;
        }
        QPushButton:hover {
            background-color: #334155;
            color: #38bdf8;
            border-color: #38bdf8;
        }
        """

        self.btn_insert = QPushButton("درج" if get_lang()=="fa" else ("Insert" if get_lang()=="en" else "إدراج"))
        self.btn_insert.setFixedHeight(22)
        self.btn_insert.setStyleSheet(btn_style)
        self.btn_insert.setToolTip(t("btn_insert_page"))
        self.btn_insert.clicked.connect(lambda: self.pageActionRequested.emit("insert"))
        tb.addWidget(self.btn_insert)

        self.btn_replace = QPushButton("تعویض" if get_lang()=="fa" else ("Replace" if get_lang()=="en" else "استبدال"))
        self.btn_replace.setFixedHeight(22)
        self.btn_replace.setStyleSheet(btn_style)
        self.btn_replace.setToolTip(t("btn_replace_page"))
        self.btn_replace.clicked.connect(lambda: self.pageActionRequested.emit("replace"))
        tb.addWidget(self.btn_replace)

        self.btn_duplicate = QPushButton("تکرار" if get_lang()=="fa" else ("Copy" if get_lang()=="en" else "تكرار"))
        self.btn_duplicate.setFixedHeight(22)
        self.btn_duplicate.setStyleSheet(btn_style)
        self.btn_duplicate.setToolTip(t("btn_duplicate_page"))
        self.btn_duplicate.clicked.connect(lambda: self.pageActionRequested.emit("duplicate"))
        tb.addWidget(self.btn_duplicate)

        self.btn_rotate = QPushButton("چرخش" if get_lang()=="fa" else ("Rotate" if get_lang()=="en" else "تدوير"))
        self.btn_rotate.setFixedHeight(22)
        self.btn_rotate.setStyleSheet(btn_style)
        self.btn_rotate.setToolTip(t("btn_rotate_page"))
        self.btn_rotate.clicked.connect(lambda: self.pageActionRequested.emit("rotate"))
        tb.addWidget(self.btn_rotate)

        self.btn_delete = QPushButton("حذف" if get_lang()=="fa" else ("Delete" if get_lang()=="en" else "حذف"))
        self.btn_delete.setFixedHeight(22)
        self.btn_delete.setStyleSheet("QPushButton { background-color: #1e293b; color: #ef4444; border: 1px solid #ef4444; border-radius: 3px; padding: 1px 4px; font-size: 10px; font-weight: bold; height: 22px; } QPushButton:hover { background-color: #ef4444; color: white; }")
        self.btn_delete.setToolTip(t("btn_delete_page"))
        self.btn_delete.clicked.connect(lambda: self.pageActionRequested.emit("delete"))
        tb.addWidget(self.btn_delete)

        tb.addStretch(1)
        lay.addLayout(tb)

        # Thumbnails list
        self.thumb_list = QListWidget()
        self.thumb_list.setIconSize(QSize(90, 120))
        self.thumb_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.thumb_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.thumb_list.setMovement(QListWidget.Movement.Static)
        self.thumb_list.setSpacing(8)
        self.thumb_list.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self.thumb_list)

    def _init_outline_tab(self):
        lay = QVBoxLayout(self.tab_outline)
        lay.setContentsMargins(2, 2, 2, 2)
        self.toc_list = QListWidget()
        self.toc_list.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self.toc_list)

    def _init_bookmarks_tab(self):
        lay = QVBoxLayout(self.tab_bookmarks)
        lay.setContentsMargins(4, 4, 4, 4)
        self.bookmarks_list = QListWidget()
        self.bookmarks_list.itemClicked.connect(self._on_item_clicked)
        lay.addWidget(self.bookmarks_list)

    def _on_item_clicked(self, item: QListWidgetItem):
        pg = item.data(Qt.ItemDataRole.UserRole)
        if pg:
            self.pageSelected.emit(int(pg))

    def load_thumbnails(self, doc_path: str, max_thumbs: int = 150):
        if hasattr(self, "_thumb_worker") and self._thumb_worker and self._thumb_worker.isRunning():
            self._thumb_worker.cancel()
            self._thumb_worker.wait(100)
        self.thumb_list.clear()
        if not doc_path or not pathlib.Path(doc_path).is_file():
            return

        self._thumb_worker = ThumbnailWorker(doc_path, max_thumbs=max_thumbs, parent=self)
        self._thumb_worker.thumbReady.connect(self._on_single_thumb_ready)
        self._thumb_worker.start()

    def _on_single_thumb_ready(self, page_num: int, qimg: QImage):
        qpix = QPixmap.fromImage(qimg)
        item = QListWidgetItem(QIcon(qpix), f"{page_num}")
        item.setData(Qt.ItemDataRole.UserRole, page_num)
        self.thumb_list.addItem(item)

    def closeEvent(self, event):
        if hasattr(self, "_thumb_worker") and self._thumb_worker and self._thumb_worker.isRunning():
            self._thumb_worker.cancel()
            self._thumb_worker.wait(100)
        super().closeEvent(event)

    def load_toc(self, toc_items: List):
        self.toc_list.clear()
        for lvl, title, pg in toc_items:
            item = QListWidgetItem(f"{'  ' * (lvl - 1)}• {title}")
            item.setData(Qt.ItemDataRole.UserRole, pg)
            self.toc_list.addItem(item)

    def toggle_bookmark(self, page_num: int):
        if page_num in self.bookmarks:
            self.bookmarks.remove(page_num)
        else:
            self.bookmarks.append(page_num)
        self.refresh_bookmarks()

    def refresh_bookmarks(self):
        self.bookmarks_list.clear()
        for pg in sorted(self.bookmarks):
            item = QListWidgetItem(f"[{t('pages_subtab_bookmarks')}] {t('col_page')} {pg}")
            item.setData(Qt.ItemDataRole.UserRole, pg)
            self.bookmarks_list.addItem(item)

    def retranslate_ui(self):
        lang = get_lang()
        self.tabs.setTabText(0, t("pages_subtab_thumbnails"))
        self.tabs.setTabText(1, t("pages_subtab_outline"))
        self.tabs.setTabText(2, t("pages_subtab_bookmarks"))
        self.btn_insert.setText("درج" if lang=="fa" else ("Insert" if lang=="en" else "إدراج"))
        self.btn_insert.setToolTip(t("btn_insert_page"))
        self.btn_replace.setText("تعویض" if lang=="fa" else ("Replace" if lang=="en" else "استبدال"))
        self.btn_replace.setToolTip(t("btn_replace_page"))
        self.btn_duplicate.setText("تکرار" if lang=="fa" else ("Copy" if lang=="en" else "تكرار"))
        self.btn_duplicate.setToolTip(t("btn_duplicate_page"))
        self.btn_rotate.setText("چرخش" if lang=="fa" else ("Rotate" if lang=="en" else "تدوير"))
        self.btn_rotate.setToolTip(t("btn_rotate_page"))
        self.btn_delete.setText("حذف" if lang=="fa" else ("Delete" if lang=="en" else "حذف"))
        self.btn_delete.setToolTip(t("btn_delete_page"))
        self.refresh_bookmarks()


class AdditionRowWidget(QWidget):
    """Row widget for each addition item with individual Delete button (Requirement 2)."""
    jumpRequested = pyqtSignal(int, str)
    deleteRequested = pyqtSignal(int)

    def __init__(self, item_dict: dict, parent=None):
        super().__init__(parent)
        self.item_dict = item_dict
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 2, 4, 2)
        h.setSpacing(4)

        cat = item_dict.get("category", "")
        pg = item_dict.get("page_num", "1")
        quote = item_dict.get("quote", "")
        note = item_dict.get("user_note", "")

        cat_lbl = "دیدگاه" if cat == "comment" else ("یادداشت" if cat == "note" else ("حاشیه" if cat == "annotation" else "هایلایت"))
        summary = note if note else quote[:40]
        self.btn_jump = QPushButton(f"[{cat_lbl}] ص {pg}: {summary}")
        self.btn_jump.setStyleSheet("QPushButton { text-align: left; background: transparent; border: none; font-size: 11px; padding: 2px; } QPushButton:hover { color: #38bdf8; }")
        self.btn_jump.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_jump.clicked.connect(lambda: self.jumpRequested.emit(int(pg) if str(pg).isdigit() else 1, quote))
        h.addWidget(self.btn_jump, stretch=1)

        self.btn_del = QPushButton("X")
        self.btn_del.setToolTip(t("tip_delete_item"))
        self.btn_del.setFixedSize(22, 20)
        self.btn_del.setStyleSheet("QPushButton { color: #ef4444; background: transparent; border: 1px solid #ef4444; border-radius: 3px; padding: 0px; font-size: 10px; font-weight: bold; } QPushButton:hover { background-color: #ef4444; color: white; }")
        self.btn_del.clicked.connect(self._confirm_delete)
        h.addWidget(self.btn_del)

    def _confirm_delete(self):
        item_id = self.item_dict.get("id")
        if item_id:
            reply = QMessageBox.question(
                self, t("lib_btn_delete"),
                "آیا مطمئن هستید این مورد حذف شود؟" if get_lang()=="fa" else ("Delete this item?" if get_lang()=="en" else "حذف هذا العنصر؟"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                db.delete_curated_item(item_id)
                self.deleteRequested.emit(item_id)


class AdditionsPanel(QWidget):
    """Additions Drawer with fixed filter buttons and search (Requirements 2, 6, 7, 8, 14)."""

    jumpRequested = pyqtSignal(int, str)  # (page_num, quote_snippet)
    itemDeleted = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: List[Dict] = []
        self.current_filter_cat: str = "all"
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.setSpacing(6)

        # Fixed Filter Buttons (Requirement 7 & 8: Compact, No Emojis)
        self.btn_grp_filter = QButtonGroup(self)
        self.btn_grp_filter.setExclusive(True)

        filter_grid = QGridLayout()
        filter_grid.setSpacing(3)

        btn_qss = """
        QPushButton { font-size: 9px; font-weight: 600; padding: 2px 4px; height: 22px; border-radius: 3px; background-color: #1e293b; color: #94a3b8; border: 1px solid #334155; }
        QPushButton:checked { background-color: #2563eb; color: #ffffff; border: 1px solid #38bdf8; font-weight: bold; }
        QPushButton:hover { background-color: #334155; color: #ffffff; }
        """

        self.btn_f_all = QPushButton(t("comments_filter_all"))
        self.btn_f_comm = QPushButton(t("subtab_comments"))
        self.btn_f_note = QPushButton(t("subtab_notes"))
        self.btn_f_annot = QPushButton(t("subtab_annotations"))
        self.btn_f_mark = QPushButton(t("subtab_marks"))

        for btn in (self.btn_f_all, self.btn_f_comm, self.btn_f_note, self.btn_f_annot, self.btn_f_mark):
            btn.setCheckable(True)
            btn.setStyleSheet(btn_qss)
            self.btn_grp_filter.addButton(btn)

        self.btn_f_all.setChecked(True)

        filter_grid.addWidget(self.btn_f_all, 0, 0)
        filter_grid.addWidget(self.btn_f_comm, 0, 1)
        filter_grid.addWidget(self.btn_f_note, 0, 2)
        filter_grid.addWidget(self.btn_f_annot, 1, 0)
        filter_grid.addWidget(self.btn_f_mark, 1, 1, 1, 2)
        v.addLayout(filter_grid)

        self.btn_f_all.clicked.connect(lambda: self._set_cat_filter("all"))
        self.btn_f_comm.clicked.connect(lambda: self._set_cat_filter("comment"))
        self.btn_f_note.clicked.connect(lambda: self._set_cat_filter("note"))
        self.btn_f_annot.clicked.connect(lambda: self._set_cat_filter("annotation"))
        self.btn_f_mark.clicked.connect(lambda: self._set_cat_filter("highlight"))

        # Search Bar
        self.search_in = QLineEdit()
        self.search_in.setPlaceholderText(t("comments_search_ph"))
        self.search_in.textChanged.connect(self.filter_items)
        v.addWidget(self.search_in)

        # List of Additions
        self.list_widget = QListWidget()
        v.addWidget(self.list_widget)

    def _set_cat_filter(self, cat: str):
        self.current_filter_cat = cat
        self.filter_items()

    def set_items(self, items: List[Dict]):
        self.items = items
        self.filter_items()

    def filter_items(self):
        q = self.search_in.text().strip().lower()
        cat_filter = self.current_filter_cat
        self.list_widget.clear()

        for it in self.items:
            cat = it.get("category", "")
            if cat_filter != "all":
                if cat_filter == "highlight" and cat not in ("highlight", "underline"):
                    continue
                elif cat_filter != "highlight" and cat != cat_filter:
                    continue

            quote = it.get("quote", "")
            note = it.get("user_note", "")

            combined = f"{quote} {note}".lower()
            if q and q not in combined:
                continue

            item = QListWidgetItem(self.list_widget)
            row_widget = AdditionRowWidget(it, self.list_widget)
            row_widget.jumpRequested.connect(self.jumpRequested)
            row_widget.deleteRequested.connect(self._on_item_deleted)
            item.setSizeHint(row_widget.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row_widget)

    def _on_item_deleted(self, item_id: int):
        """Handle individual item deletion (Requirement 2)."""
        self.items = [it for it in self.items if it.get("id") != item_id]
        self.filter_items()
        self.itemDeleted.emit(item_id)

    def retranslate_ui(self):
        self.btn_f_all.setText(t("comments_filter_all"))
        self.btn_f_comm.setText(t("subtab_comments"))
        self.btn_f_note.setText(t("subtab_notes"))
        self.btn_f_annot.setText(t("subtab_annotations"))
        self.btn_f_mark.setText(t("subtab_marks"))
        self.search_in.setPlaceholderText(t("comments_search_ph"))
        self.filter_items()


# Backward-compatible alias for existing imports
CommentsPanel = AdditionsPanel
