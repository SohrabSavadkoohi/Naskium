"""Search Tab for Naskium with Multi-Book Scope, High-Contrast Theming, and FTS5."""
import re
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog,
                             QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
                             QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QRadioButton, QSpinBox,
                             QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from ..core import db
from ..core.common_paths import get_books_dir, resolve_book_file
from ..i18n import get_lang, is_rtl, t
from ..normalization import normalize


def extract_smart_snippet(text: str, query: str, window: int = 160) -> str:
    """Extract a contextual snippet around query keywords (Task 4)."""
    if not text:
        return ""
    clean_text = re.sub(r"<[^>]+>", " ", text)
    clean_text = re.sub(r"\s+", " ", clean_text).strip()
    if not query:
        return clean_text[:window] + ("…" if len(clean_text) > window else "")

    lower_text = clean_text.lower()
    terms = [query.lower()] + [t.lower() for t in query.split() if len(t) >= 2]
    match_pos = -1
    matched_term = ""
    for term in terms:
        pos = lower_text.find(term)
        if pos != -1:
            match_pos = pos
            matched_term = term
            break

    if match_pos == -1:
        return clean_text[:window] + ("…" if len(clean_text) > window else "")

    start = max(0, match_pos - (window // 2))
    end = min(len(clean_text), match_pos + len(matched_term) + (window // 2))
    snip = clean_text[start:end]
    prefix = "… " if start > 0 else ""
    suffix = " …" if end < len(clean_text) else ""
    return prefix + snip + suffix


class MultiBookSelectDialog(QDialog):
    """Dialog allowing user to pick multiple books for searching or AI context."""

    def __init__(self, books: list, selected_ids: set, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("radio_multi") if "radio_multi" in t("radio_multi") else "انتخاب چند کتاب")
        self.resize(520, 420)
        self.books = books
        self.selected_ids = set(selected_ids)
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)

        v.addWidget(QLabel("کتاب‌های مورد نظر را برای جستجو تیک بزنید:" if get_lang()=="fa" else ("Select books for search:" if get_lang()=="en" else "اختر الكتب للبحث:")))

        self.list_widget = QListWidget()
        for b in self.books:
            b_id = b.get("id")
            title = b.get("title") or "Untitled"
            fann = b.get("fann") or ""
            vol = b.get("volume") or "1"
            item = QListWidgetItem(f"{title} [جلد: {vol}] ({fann})")
            item.setData(Qt.ItemDataRole.UserRole, b_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if b_id in self.selected_ids else Qt.CheckState.Unchecked)
            self.list_widget.addItem(item)
        v.addWidget(self.list_widget)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("تیک زدن همه" if get_lang()=="fa" else "Select All")
        btn_all.clicked.connect(self._select_all)
        btn_none = QPushButton("لغو همه" if get_lang()=="fa" else "Clear All")
        btn_none.clicked.connect(self._clear_all)
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch(1)

        btn_ok = QPushButton(t("btn_save"))
        btn_ok.setObjectName("primary")
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok)
        v.addLayout(btn_row)

    def _select_all(self):
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setCheckState(Qt.CheckState.Checked)

    def _clear_all(self):
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setCheckState(Qt.CheckState.Unchecked)

    def get_selected_ids(self) -> set:
        res = set()
        for i in range(self.list_widget.count()):
            it = self.list_widget.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                res.add(it.data(Qt.ItemDataRole.UserRole))
        return res


class SearchTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = []
        self.all_books = []
        self.selected_multi_book_ids = set()
        self._init_ui()
        self.refresh_filter_options()
        self.retranslate_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # ── Search Form ──
        self.grp_search = QGroupBox(t("tab_search"))
        form = QFormLayout()

        self.lbl_terms = QLabel(t("lbl_search_terms"))
        self.lbl_terms.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.query_edit = QLineEdit()
        self.query_edit.setPlaceholderText("")
        self.query_edit.returnPressed.connect(self._on_search)
        form.addRow(self.lbl_terms, self.query_edit)

        # Search Scope (Requirement 6, 7 & 8: High contrast in all themes)
        self.grp_scope = QGroupBox(t("lbl_search_scope"))
        scope_layout = QHBoxLayout(self.grp_scope)
        scope_layout.setSpacing(16)

        self.radio_global = QRadioButton(t("radio_global"))
        self.radio_category = QRadioButton(t("radio_category"))
        multi_label = "چند کتاب" if get_lang()=="fa" else ("Multiple Books" if get_lang()=="en" else "كتب متعددة")
        self.radio_multi = QRadioButton(multi_label)
        self.radio_single = QRadioButton(t("radio_single"))
        self.radio_global.setChecked(True)

        self.scope_group = QButtonGroup(self)
        self.scope_group.addButton(self.radio_global)
        self.scope_group.addButton(self.radio_category)
        self.scope_group.addButton(self.radio_multi)
        self.scope_group.addButton(self.radio_single)

        scope_layout.addWidget(self.radio_global)
        scope_layout.addWidget(self.radio_category)
        scope_layout.addWidget(self.radio_multi)
        scope_layout.addWidget(self.radio_single)
        scope_layout.addStretch(1)
        form.addRow(self.grp_scope)

        # Dropdowns & Selection for Category, Multi-Books, and Single Book
        scope_selectors = QHBoxLayout()
        self.lbl_sel_cat = QLabel(t("lbl_select_cat"))
        self.lbl_sel_cat.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        scope_selectors.addWidget(self.lbl_sel_cat)

        self.combo_category = QComboBox()
        self.combo_category.setEnabled(True)
        self.combo_category.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_category.setMinimumContentsLength(8)
        self.combo_category.setMaximumWidth(160)
        self.combo_category.activated.connect(lambda: self.radio_category.setChecked(True))
        scope_selectors.addWidget(self.combo_category)

        # Button for selecting multiple books (Requirement 7)
        self.btn_select_multi = QPushButton("انتخاب چند کتاب…" if get_lang()=="fa" else ("Select Multiple…" if get_lang()=="en" else "تحديد كتب…"))
        self.btn_select_multi.clicked.connect(self._open_multi_select)
        scope_selectors.addWidget(self.btn_select_multi)

        self.lbl_sel_book = QLabel(t("lbl_select_book"))
        self.lbl_sel_book.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        scope_selectors.addWidget(self.lbl_sel_book)

        self.combo_single_book = QComboBox()
        self.combo_single_book.setEnabled(True)
        self.combo_single_book.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_single_book.setMinimumContentsLength(10)
        self.combo_single_book.setMaximumWidth(220)
        self.combo_single_book.activated.connect(lambda: self.radio_single.setChecked(True))
        scope_selectors.addWidget(self.combo_single_book)
        scope_selectors.addStretch(1)
        form.addRow(scope_selectors)

        self.radio_global.toggled.connect(self._on_scope_changed)
        self.radio_category.toggled.connect(self._on_scope_changed)
        self.radio_multi.toggled.connect(self._on_scope_changed)
        self.radio_single.toggled.connect(self._on_scope_changed)
        self._on_scope_changed()

        # Mode and Layer Options
        mode_row = QHBoxLayout()
        self.lbl_mode = QLabel(t("lbl_search_mode"))
        self.lbl_mode.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mode_row.addWidget(self.lbl_mode)
        self.mode_combo = QComboBox()
        mode_row.addWidget(self.mode_combo)

        self.lbl_layer = QLabel(t("lbl_search_layer"))
        self.lbl_layer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mode_row.addWidget(self.lbl_layer)
        self.layer_combo = QComboBox()
        mode_row.addWidget(self.layer_combo)

        self.exact_chk = QCheckBox(t("chk_exact"))
        self.rasm_chk = QCheckBox(t("chk_rasm"))
        mode_row.addWidget(self.exact_chk)
        mode_row.addWidget(self.rasm_chk)
        mode_row.addStretch(1)
        form.addRow(mode_row)

        btn_row = QHBoxLayout()
        self.btn_search = QPushButton(t("btn_search_submit"))
        self.btn_search.setObjectName("primary")
        self.btn_search.clicked.connect(self._on_search)
        btn_row.addWidget(self.btn_search)
        btn_row.addStretch(1)
        form.addRow(btn_row)

        self.grp_search.setLayout(form)
        v.addWidget(self.grp_search)

        # Status
        self.lbl_status = QLabel(t("status_ready"))
        self.lbl_status.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.lbl_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.lbl_status)

        # ── Quick Top 10 Results Preview ──
        self.grp_quick = QGroupBox(t("grp_top10"))
        qlay = QVBoxLayout()

        self.top10_table = QTableWidget()
        self.top10_table.setColumnCount(5)
        self.top10_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.top10_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.top10_table.setColumnWidth(1, 60)
        self.top10_table.setColumnWidth(2, 95)
        self.top10_table.setColumnWidth(4, 130)
        self.top10_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.top10_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.top10_table.cellDoubleClicked.connect(self._on_double_click_row)
        qlay.addWidget(self.top10_table)

        self.btn_all = QPushButton(t("btn_view_all_results"))
        self.btn_all.setObjectName("primary")
        self.btn_all.clicked.connect(self._jump_to_all_results)
        qlay.addWidget(self.btn_all)

        self.grp_quick.setLayout(qlay)
        v.addWidget(self.grp_quick)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_filter_options()

    def _on_scope_changed(self):
        # Show only the selector for the chosen scope (was: category combo
        # and single-book combo both visible at once).
        cat = self.radio_category.isChecked()
        single = self.radio_single.isChecked()
        multi = self.radio_multi.isChecked()
        self.lbl_sel_cat.setVisible(cat)
        self.combo_category.setVisible(cat)
        self.btn_select_multi.setVisible(multi)
        self.lbl_sel_book.setVisible(single)
        self.combo_single_book.setVisible(single)
        if multi and not self.selected_multi_book_ids:
            self._open_multi_select()

    def _open_multi_select(self):
        """Open modal dialog to pick multiple books (Requirement 7)."""
        self.radio_multi.setChecked(True)
        dlg = MultiBookSelectDialog(self.all_books, self.selected_multi_book_ids, self)
        if dlg.exec():
            self.selected_multi_book_ids = dlg.get_selected_ids()
            count = len(self.selected_multi_book_ids)
            label = f"({count} کتاب انتخاب شد)" if get_lang()=="fa" else f"({count} books selected)"
            self.btn_select_multi.setText(label)

    def retranslate_ui(self):
        """Monolingual updates for search tab matching active language."""
        self.lbl_terms.setText(t("lbl_search_terms"))
        self.grp_search.setTitle(t("tab_search"))
        self.grp_scope.setTitle(t("lbl_search_scope"))
        self.radio_global.setText(t("radio_global"))
        self.radio_category.setText(t("radio_category"))
        multi_label = "چند کتاب" if get_lang()=="fa" else ("Multiple Books" if get_lang()=="en" else "كتب متعددة")
        self.radio_multi.setText(multi_label)
        self.radio_single.setText(t("radio_single"))
        lang = get_lang()
        if not self.selected_multi_book_ids:
            multi_btn_txt = ("انتخاب چند کتاب…" if lang=="fa" else ("Select Books…" if lang=="en" else "تحديد كتب…"))
        else:
            cnt = len(self.selected_multi_book_ids)
            multi_btn_txt = f"({cnt} کتاب انتخاب شد)" if lang=="fa" else (f"({cnt} books selected)" if lang=="en" else f"({cnt} كتب محددة)")
        self.btn_select_multi.setText(multi_btn_txt)
        self.lbl_sel_cat.setText(t("lbl_select_cat"))
        self.lbl_sel_book.setText(t("lbl_select_book"))
        self.lbl_mode.setText(t("lbl_search_mode"))
        self.lbl_layer.setText(t("lbl_search_layer"))
        self.exact_chk.setText(t("chk_exact"))
        self.rasm_chk.setText(t("chk_rasm"))
        self.btn_search.setText(t("btn_search_submit"))
        self.grp_quick.setTitle(t("grp_top10"))
        self.btn_all.setText(t("btn_view_all_results"))

        m_idx = max(0, self.mode_combo.currentIndex())
        self.mode_combo.clear()
        self.mode_combo.addItems([t("search_mode_exact"), t("search_mode_all"), t("search_mode_any")])
        self.mode_combo.setCurrentIndex(m_idx)

        l_idx = max(0, self.layer_combo.currentIndex())
        self.layer_combo.clear()
        self.layer_combo.addItems([t("layer_both"), t("layer_body_only"), t("layer_foot_only")])
        self.layer_combo.setCurrentIndex(l_idx)

        self.top10_table.setHorizontalHeaderLabels([
            t("col_book"), t("col_page"), t("col_layer"), t("col_snippet"), t("col_action")
        ])

        if self.results:
            self.lbl_status.setText(t("search_status_found") % len(self.results))
            for i in range(self.top10_table.rowCount()):
                self.top10_table.setItem(i, 2, QTableWidgetItem(t("layer_main_text")))
                btn = self.top10_table.cellWidget(i, 4)
                if isinstance(btn, QPushButton):
                    btn.setText(t("btn_read_short"))
        else:
            self.lbl_status.setText(t("status_ready"))

    def refresh_filter_options(self):
        try:
            con = db.get_library_connection(readonly=True)
            cats = con.execute("SELECT DISTINCT fann FROM books WHERE fann IS NOT NULL AND fann != '' ORDER BY fann").fetchall()
            bks = con.execute("SELECT id, title, path, fann, volume FROM books ORDER BY title").fetchall()
            con.close()

            self.all_books = [dict(b) for b in bks]

            cur_cat = self.combo_category.currentText()
            self.combo_category.clear()
            self.combo_category.addItem(t("cat_general"), "عمومی")
            for c in cats:
                if c[0] and c[0] not in ("عمومی", "عام", "General"):
                    raw_c = c[0]
                    short_c = (raw_c[:24] + "…") if len(raw_c) > 26 else raw_c
                    self.combo_category.addItem(short_c, raw_c)
                    self.combo_category.setItemData(self.combo_category.count() - 1, raw_c, Qt.ItemDataRole.ToolTipRole)
            if cur_cat:
                idx = self.combo_category.findText(cur_cat)
                if idx >= 0:
                    self.combo_category.setCurrentIndex(idx)

            cur_bk_id = self.combo_single_book.currentData()
            self.combo_single_book.clear()
            for b in self.all_books:
                full_t = b.get("title") or "Untitled"
                short_t = (full_t[:32] + "…") if len(full_t) > 35 else full_t
                self.combo_single_book.addItem(short_t, b.get("id"))
                self.combo_single_book.setItemData(self.combo_single_book.count() - 1, full_t, Qt.ItemDataRole.ToolTipRole)
            if cur_bk_id:
                idx2 = self.combo_single_book.findData(cur_bk_id)
                if idx2 >= 0:
                    self.combo_single_book.setCurrentIndex(idx2)
        except Exception:
            pass

    def _on_search(self):
        raw_query = self.query_edit.text().strip()
        if not raw_query:
            QMessageBox.information(self, t("tab_search"), t("lbl_search_terms"))
            return

        self.lbl_status.setText(t("status_testing"))
        self.refresh_filter_options()

        # Automatic indexing check to guarantee pages are ready (Requirement 4)
        try:
            from ..core.indexer import index_unindexed_books
            index_unindexed_books()
        except Exception:
            pass

        norm_q = normalize(raw_query)
        con = db.get_library_connection(readonly=True)
        try:
            where_clauses = []
            params = []

            if self.radio_single.isChecked():
                b_id = self.combo_single_book.currentData()
                if b_id:
                    where_clauses.append("b.id = ?")
                    params.append(b_id)
            elif self.radio_category.isChecked():
                cat = self.combo_category.currentData() or self.combo_category.currentText()
                if cat:
                    where_clauses.append("b.fann = ?")
                    params.append(cat)
            elif self.radio_multi.isChecked():
                if self.selected_multi_book_ids:
                    id_placeholders = ",".join(str(i) for i in self.selected_multi_book_ids)
                    where_clauses.append(f"b.id IN ({id_placeholders})")

            layer_choice = self.layer_combo.currentIndex()
            if layer_choice == 1:
                where_clauses.append("p.body IS NOT NULL AND p.body != ''")
            elif layer_choice == 2:
                where_clauses.append("p.foot IS NOT NULL AND p.foot != ''")

            rows = []
            fts_worked = False
            mode_choice = self.mode_combo.currentIndex()
            # Clean tokens for FTS and escape special SQLite syntax (Task 3)
            clean_q = re.sub(r'["*^~:\(\)]', '', norm_q).strip()
            words = [w for w in clean_q.split() if w.strip()]
            if mode_choice == 1 and len(words) > 1:
                # All Words (AND)
                fts_expr = " AND ".join(f'"{w}"' for w in words)
            elif mode_choice == 2 and len(words) > 1:
                # Any Word (OR)
                fts_expr = " OR ".join(f'"{w}"' for w in words)
            else:
                # Exact Phrase (Default / Mode 0)
                fts_expr = f'"{clean_q}"' if clean_q else f'"{norm_q}"'

            try:
                fts_sql = f"""
                SELECT p.id, p.book_id, p.n as page_num, p.body, p.foot, b.title as book_title, b.volume, b.path
                FROM fts f
                JOIN pages p ON (p.id = (f.rowid >> 1))
                JOIN books b ON (b.id = p.book_id)
                WHERE f.fts MATCH ?
                {" AND " + " AND ".join(where_clauses) if where_clauses else ""}
                LIMIT 200
                """
                fts_params = [fts_expr] + params
                rows = con.execute(fts_sql, fts_params).fetchall()
                fts_worked = True
            except Exception:
                fts_worked = False

            if not fts_worked or not rows:
                clean_terms = raw_query.split()  # LIKE runs on raw body text, so keep original fa/ar letters
                like_conditions = []
                like_params = []
                for term in clean_terms[:5]:
                    like_conditions.append("(p.body LIKE ? OR p.foot LIKE ?)")
                    like_params.extend([f"%{term}%", f"%{term}%"])

                match_clause = " AND ".join(like_conditions) if like_conditions else "1=1"
                like_sql = f"""
                SELECT p.id, p.book_id, p.n as page_num, p.body, p.foot, b.title as book_title, b.volume, b.path
                FROM pages p
                JOIN books b ON (b.id = p.book_id)
                WHERE {match_clause}
                {" AND " + " AND ".join(where_clauses) if where_clauses else ""}
                LIMIT 200
                """
                rows = con.execute(like_sql, like_params + params).fetchall()

            self.results = [dict(r) for r in rows]
            self.lbl_status.setText(t("search_status_found") % len(self.results))

            top10 = self.results[:10]
            self.top10_table.setRowCount(len(top10))
            for i, r in enumerate(top10):
                self.top10_table.setItem(i, 0, QTableWidgetItem(r.get("book_title", "")))
                self.top10_table.setItem(i, 1, QTableWidgetItem(str(r.get("page_num", ""))))
                self.top10_table.setItem(i, 2, QTableWidgetItem(t("layer_main_text")))

                snip = r.get("fts_snippet") or extract_smart_snippet(r.get("body") or r.get("foot") or "", raw_query)
                self.top10_table.setItem(i, 3, QTableWidgetItem(snip))

                btn_read = QPushButton(t("btn_read_short"))
                btn_read.clicked.connect(lambda _, item=r: self._open_in_reader(item))
                self.top10_table.setCellWidget(i, 4, btn_read)

            mw = self.window()
            if hasattr(mw, "all_results_tab"):
                mw.all_results_tab.set_search_results(self.results, query=raw_query)

        except Exception as e:
            self.lbl_status.setText(f"{t('msg_error')}: {e}")
        finally:
            con.close()

    def _open_in_reader(self, r: dict):
        mw = self.window()
        if hasattr(mw, "open_in_reader"):
            raw_path = r.get("path")
            target = resolve_book_file(raw_path)
            page = r.get("page_num", 1)
            query_w = self.query_edit.text().strip()
            mw.open_in_reader(str(target) if target else raw_path, page_num=page, highlight_text=query_w)

    def _on_double_click_row(self, row, col):
        if row < len(self.results):
            self._open_in_reader(self.results[row])

    def _jump_to_all_results(self):
        mw = self.window()
        if hasattr(mw, "tabs"):
            for idx in range(mw.tabs.count()):
                if mw.tabs.widget(idx) == mw.all_results_tab:
                    mw.tabs.setCurrentIndex(idx)
                    break
