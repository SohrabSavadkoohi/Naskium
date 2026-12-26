"""All Results Tab for Naskium.

- Displays all search occurrences in a unified, scrollable page.
- Direct 'Open in Reader' action for each hit.
- Direct selection for Curated items.
- Monolingual headers, actions, count labels, and notifications.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QHeaderView, QLabel,
                             QMessageBox, QPushButton, QTableWidget,
                             QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from ..core import db
from ..i18n import get_lang, t
from .search_tab import extract_smart_snippet


class AllResultsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = []
        self.current_query: str = ""
        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)

        top = QHBoxLayout()
        self.lbl_count = QLabel(t("all_results_empty"))
        self.lbl_count.setStyleSheet("font-weight: bold; color: #60a5fa;")
        self.lbl_count.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top.addWidget(self.lbl_count, stretch=1)

        self.btn_fav_selected = QPushButton(t("btn_add_to_fav"))
        self.btn_fav_selected.clicked.connect(self._add_selected_to_favorites)
        top.addWidget(self.btn_fav_selected)

        v.addLayout(top)

        # Full scrollable table of all results
        self.tbl = QTableWidget()
        self.tbl.setColumnCount(6)
        self.tbl.setHorizontalHeaderLabels(["", t("col_book"), t("col_page"), t("col_layer"), t("col_snippet"), t("col_action")])
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl.setColumnWidth(0, 35)
        self.tbl.setColumnWidth(2, 60)
        self.tbl.setColumnWidth(3, 95)
        self.tbl.setColumnWidth(5, 130)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.cellDoubleClicked.connect(self._on_row_double_clicked)
        v.addWidget(self.tbl)

    def retranslate_ui(self):
        self.btn_fav_selected.setText(t("btn_add_to_fav"))
        self.tbl.setHorizontalHeaderLabels(["", t("col_book"), t("col_page"), t("col_layer"), t("col_snippet"), t("col_action")])

        if self.results:
            self.lbl_count.setText(t("all_results_count") % len(self.results))
            for r_idx in range(self.tbl.rowCount()):
                self.tbl.setItem(r_idx, 3, QTableWidgetItem(t("layer_main_text")))
                btn = self.tbl.cellWidget(r_idx, 5)
                if isinstance(btn, QPushButton):
                    btn.setText(t("btn_read_short"))
        else:
            self.lbl_count.setText(t("all_results_empty"))

    def set_search_results(self, results: list, query: str = ""):
        self.results = results
        self.current_query = query
        self.lbl_count.setText(t("all_results_count") % len(results))
        self.tbl.setRowCount(len(results))

        for row_idx, r in enumerate(results):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Unchecked)
            self.tbl.setItem(row_idx, 0, chk)

            b_title = r.get("book_title", "")
            t_item = QTableWidgetItem(b_title)
            t_item.setData(Qt.ItemDataRole.UserRole, r)
            self.tbl.setItem(row_idx, 1, t_item)

            self.tbl.setItem(row_idx, 2, QTableWidgetItem(str(r.get("page_num", ""))))
            self.tbl.setItem(row_idx, 3, QTableWidgetItem(t("layer_main_text")))

            snip = r.get("fts_snippet") or extract_smart_snippet(r.get("body") or r.get("foot") or "", self.current_query)
            self.tbl.setItem(row_idx, 4, QTableWidgetItem(snip))

            btn_open = QPushButton(t("btn_read_short"))
            btn_open.clicked.connect(lambda _, item=r: self._open_book(item))
            self.tbl.setCellWidget(row_idx, 5, btn_open)

    def _open_book(self, r: dict):
        mw = self.window()
        if hasattr(mw, "open_in_reader"):
            from ..core.common_paths import resolve_book_file
            raw_path = r.get("path")
            target = resolve_book_file(raw_path)
            page = r.get("page_num", 1)
            mw.open_in_reader(str(target) if target else raw_path, page_num=page, highlight_text=self.current_query)

    def _on_row_double_clicked(self, row, col):
        item = self.tbl.item(row, 1)
        if item:
            r = item.data(Qt.ItemDataRole.UserRole)
            if r:
                self._open_book(r)

    def _add_selected_to_favorites(self):
        added = 0
        for r_idx in range(self.tbl.rowCount()):
            chk = self.tbl.item(r_idx, 0)
            if chk and chk.checkState() == Qt.CheckState.Checked:
                r = self.tbl.item(r_idx, 1).data(Qt.ItemDataRole.UserRole)
                if r:
                    db.add_curated_item(
                        category="favorite",
                        book_id=r.get("book_id", 0),
                        rel_path=r.get("path", ""),
                        book_title=r.get("book_title", ""),
                        volume=str(r.get("volume", "")),
                        page_num=str(r.get("page_num", "1")),
                        quote=(r.get("body") or "")[:200],
                    )
                    added += 1

        if added > 0:
            msg = f"{added} items added to favorites successfully." if get_lang() == "en" else (f"تمت إضافة {added} عناصر إلى المفضلة بنجاح." if get_lang() == "ar" else f"{added} مورد با موفقیت به برگزیده‌ها اضافه شد.")
            QMessageBox.information(self, t("tab_curated"), msg)
            mw = self.window()
            if hasattr(mw, "curated_tab"):
                mw.curated_tab.refresh_all()
        else:
            msg = "Please check items in the first column to select them." if get_lang() == "en" else ("يرجى تحديد العناصر من العمود الأول." if get_lang() == "ar" else "لطفاً با تیک زدن در ستون اول، ردیف‌های مورد نظر را انتخاب کنید.")
            QMessageBox.information(self, t("tab_curated"), msg)
