"""AI sidebar + Research Pack wiring for ReaderTab."""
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



class ReaderAiMixin:
    """Mixin for ReaderTab; methods moved verbatim, no behavior change."""

    def _create_ai_sidebar(self) -> QWidget:
        container = QFrame(self)
        container.setStyleSheet("background-color: #171c26; border: 1px solid #2d3748; border-radius: 6px;")
        v = QVBoxLayout(container)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # ── Compact 2-Row AI Header: Joined Connected Button Bar (Requirement 4 & Image 84) ──
        h_row1 = QHBoxLayout()
        h_row1.setContentsMargins(0, 0, 0, 4)
        h_row1.setSpacing(0)  # Seamlessly joined with 0 gap!

        self.btn_clear_chat = QPushButton(t("lib_btn_refresh"))
        self.btn_clear_chat.setFixedHeight(32)
        self.btn_clear_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_chat.setStyleSheet("""
            QPushButton {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                border-top-left-radius: 6px;
                border-bottom-left-radius: 6px;
                border-top-right-radius: 0px;
                border-bottom-right-radius: 0px;
                border-right: none;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #334155;
                color: #ffffff;
            }
        """)
        self.btn_clear_chat.clicked.connect(self._clear_ai_chat)

        self.lbl_ai_header = QLabel(t("btn_ai_single"))
        self.lbl_ai_header.setFixedHeight(32)
        self.lbl_ai_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_ai_header.setStyleSheet("""
            QLabel {
                background-color: #1e293b;
                color: #38bdf8;
                border: 1px solid #334155;
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
                border-top-left-radius: 0px;
                border-bottom-left-radius: 0px;
                padding: 4px 10px;
                font-weight: bold;
                font-size: 12px;
            }
        """)
        self.lbl_ai_header.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        # In RTL layout: AI header (هوش مصنوعی) on right, refresh (بروزرسانی) on left; spanning 100% width
        h_row1.addWidget(self.btn_clear_chat, stretch=1)
        h_row1.addWidget(self.lbl_ai_header, stretch=2)
        v.addLayout(h_row1)

        # Row 2: Seamless contiguous segmented button bar (Point 3)
        h_row2 = QHBoxLayout()
        h_row2.setContentsMargins(0, 0, 0, 0)
        h_row2.setSpacing(2)

        scope_btn_style = """
            QPushButton {
                background-color: #1e293b;
                color: #94a3b8;
                border: 1px solid #334155;
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
                padding: 4px 6px;
                height: 24px;
            }
            QPushButton:checked {
                background-color: #2563eb;
                color: #ffffff;
                border: 1px solid #38bdf8;
            }
            QPushButton:hover {
                background-color: #334155;
                color: #ffffff;
            }
        """

        self.scope_group = QButtonGroup(self)
        self.scope_group.setExclusive(True)

        self.radio_this_book = QPushButton(t("radio_this_book"))
        self.radio_this_book.setCheckable(True)
        self.radio_this_book.setStyleSheet(scope_btn_style)
        self.radio_this_book.setChecked(True)
        self.scope_group.addButton(self.radio_this_book)

        self.radio_multi_books = QPushButton(t("radio_multi_books"))
        self.radio_multi_books.setCheckable(True)
        self.radio_multi_books.setStyleSheet(scope_btn_style)
        self.scope_group.addButton(self.radio_multi_books)

        self.radio_all_books = QPushButton(t("radio_global"))
        self.radio_all_books.setCheckable(True)
        self.radio_all_books.setStyleSheet(scope_btn_style)
        self.scope_group.addButton(self.radio_all_books)

        self.btn_ai_pick_multi = QPushButton("…")
        self.btn_ai_pick_multi.setFixedHeight(24)
        self.btn_ai_pick_multi.setStyleSheet("font-size: 11px; font-weight: bold; padding: 1px 6px; background-color: #334155; color: #38bdf8; border: 1px solid #475569; border-radius: 4px;")
        self.btn_ai_pick_multi.setVisible(False)
        self.btn_ai_pick_multi.clicked.connect(self._open_ai_multi_select)
        self.selected_ai_book_ids = set()

        h_row2.addWidget(self.radio_this_book)
        h_row2.addWidget(self.radio_multi_books)
        h_row2.addWidget(self.btn_ai_pick_multi)
        h_row2.addWidget(self.radio_all_books)
        v.addLayout(h_row2)

        self.radio_multi_books.toggled.connect(lambda chk: self.btn_ai_pick_multi.setVisible(chk))

        self.ai_browser = QTextBrowser(self)
        self.ai_browser.setOpenExternalLinks(False)
        self.ai_browser.setOpenLinks(False)
        self.ai_browser.anchorClicked.connect(self._on_ai_anchor_clicked)
        self.ai_browser.setReadOnly(True)
        v.addWidget(self.ai_browser, stretch=1)

        # Research Pack export (enabled after the first page-cited answer)
        self.btn_research_pack = QPushButton(t("btn_research_pack"))
        self.btn_research_pack.setToolTip(t("tip_research_pack"))
        self.btn_research_pack.setEnabled(False)
        self.btn_research_pack.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_research_pack.setStyleSheet("""
            QPushButton {
                background-color: #1e293b; color: #38bdf8;
                border: 1px solid #334155; border-radius: 4px;
                font-size: 11px; font-weight: bold; padding: 5px 6px;
            }
            QPushButton:hover { background-color: #334155; color: #ffffff; }
            QPushButton:disabled { color: #64748b; }
        """)
        self.btn_research_pack.clicked.connect(self._export_research_pack)
        v.addWidget(self.btn_research_pack)

        # Requirement 2 & 3: Multi-line question input & Send button
        in_row = QVBoxLayout()
        self.ai_input = QTextEdit()
        self.ai_input.setFixedHeight(80)
        self.ai_input.setPlaceholderText(t("ai_input_placeholder"))
        in_row.addWidget(self.ai_input)

        b_row = QHBoxLayout()
        b_row.addStretch(1)
        self.btn_send_ai = QPushButton(t("btn_send"))
        self.btn_send_ai.setObjectName("primary")
        self.btn_send_ai.clicked.connect(self._send_ai_query)
        b_row.addWidget(self.btn_send_ai)
        in_row.addLayout(b_row)
        v.addLayout(in_row)

        self.lbl_ai_status = QLabel("")
        self.lbl_ai_status.setVisible(False)

        container.setMinimumWidth(220)
        container.setMaximumWidth(460)
        return container


    def _open_ai_multi_select(self):
        """Open multi-book selector for AI context (Requirement 6)."""
        con = db.get_library_connection(readonly=True)
        bks = con.execute("SELECT id, title, path, fann, volume FROM books ORDER BY title").fetchall()
        con.close()
        from .search_tab import MultiBookSelectDialog
        dlg = MultiBookSelectDialog([dict(b) for b in bks], self.selected_ai_book_ids, self)
        if dlg.exec():
            self.selected_ai_book_ids = dlg.get_selected_ids()
            cnt = len(self.selected_ai_book_ids)
            lbl = f"({cnt} کتاب انتخاب شد)" if get_lang()=="fa" else f"({cnt} books selected)"
            self.btn_ai_pick_multi.setText(f" {lbl}")

    def _handle_ask_ai(self, text: str):
        """Place selected text as exact quotation with a blank line without auto-sending (Requirement 2)."""
        text = fix_reversed_arabic_text(text)
        self.ai_sidebar_container.setVisible(True)
        self.btn_toggle_sidebar.setChecked(True)
        quoted_text = f'"{text.strip()}"\n\n'
        self.ai_input.setPlainText(quoted_text)
        cursor = self.ai_input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.ai_input.setTextCursor(cursor)
        self.ai_input.setFocus()

    # ── Page-cited AI answers + Research Pack (Oxna-style grounding) ──

    def _ai_scope(self):
        """Return (scope_key, scope_label, book_ids or None for all books)."""
        if self.radio_this_book.isChecked():
            ids = {self.current_book_id} if self.current_book_id else set()
            return "this_book", f"{t('radio_this_book')}: {self.current_book_title}", ids
        if self.radio_multi_books.isChecked():
            return "multi_books", t("radio_multi_books"), set(self.selected_ai_book_ids)
        return "all_books", t("radio_global"), None

    def _ai_fts_candidates(self, terms, book_ids):
        """Candidate pages from the library FTS index, scope-filtered."""
        expr = rp.fts_or_expression(terms)
        if not expr:
            return []
        where, params = "", [expr]
        if book_ids is not None:
            if not book_ids:
                return []
            marks = ",".join("?" for _ in book_ids)
            where = f" AND b.id IN ({marks})"
            params += sorted(book_ids)
        sql = f"""
            SELECT p.book_id, p.n AS page, p.printed, p.vol, p.body, p.foot,
                   b.title AS book_title, b.author, b.volume, b.path
            FROM fts f
            JOIN pages p ON (p.id = (f.rowid >> 1))
            JOIN books b ON (b.id = p.book_id)
            WHERE f.fts MATCH ?{where}
            LIMIT 200
        """
        try:
            con = db.get_library_connection(readonly=True)
            try:
                rows = con.execute(sql, params).fetchall()
            finally:
                con.close()
        except Exception:
            return []
        cands = []
        for r in rows:
            text = "\n".join(x for x in (r["body"], r["foot"]) if x)
            if not text.strip():
                continue
            cands.append({
                "book_id": r["book_id"], "book_title": r["book_title"] or "",
                "author": r["author"] or "",
                "volume": r["vol"] if r["vol"] is not None else r["volume"],
                "page": r["page"], "printed_page": r["printed"],
                "path": r["path"] or "", "text": text,
            })
        return cands

    def _ai_open_doc_candidates(self):
        """Fallback for an unindexed open book: scan its own pages/sections."""
        cands = []
        base = {"book_id": self.current_book_id or 0,
                "book_title": self.current_book_title,
                "author": self.current_author,
                "volume": self.current_volume,
                "printed_page": None, "path": self.file_path}
        try:
            if not self.is_flow and self.fixed_viewer.doc:
                for pno in range(1, self.fixed_viewer.doc.page_count + 1):
                    text = self.fixed_viewer.doc.extract_text(pno)
                    if text and text.strip():
                        cands.append({**base, "page": pno, "text": text})
            elif self.is_flow and self.flow_viewer.doc:
                for sec in self.flow_viewer.doc.sections:
                    text = rp.strip_html(sec.get("content", ""))
                    if text:
                        cands.append({**base, "page": sec.get("seq", 1),
                                      "text": text})
        except Exception:
            pass
        return cands

    def _ai_current_page_candidate(self):
        """The page on screen, always offered as context for This Book."""
        text = ""
        try:
            if not self.is_flow and self.fixed_viewer.doc:
                text = self.fixed_viewer.doc.extract_text(self.current_page)
            elif self.is_flow and self.flow_viewer.doc:
                idx = self.flow_viewer.current_section_idx
                secs = self.flow_viewer.doc.sections
                if 0 <= idx < len(secs):
                    text = rp.strip_html(secs[idx].get("content", ""))
        except Exception:
            text = ""
        if not text or not text.strip():
            return None
        return {"book_id": self.current_book_id or 0,
                "book_title": self.current_book_title,
                "author": self.current_author, "volume": self.current_volume,
                "page": self.current_page, "printed_page": None,
                "path": self.file_path, "text": text}

    def _send_ai_query(self):
        q = self.ai_input.toPlainText().strip()
        if not q:
            return
        lang = get_lang()
        self.ai_input.clear()
        self.btn_send_ai.setEnabled(False)
        self.lbl_ai_status.setText(t("status_testing"))
        q_html = _html.escape(q).replace("\n", "<br>")
        self.ai_browser.append(
            f"<div style='margin-bottom:8px; color:#38bdf8;'>"
            f"<b>{_html.escape(t('ai_you'))}:</b><br>{q_html}</div>")

        try:
            scope_key, scope_label, book_ids = self._ai_scope()
            terms = rp.tokenize_query(q)
            candidates = self._ai_fts_candidates(terms, book_ids)
            if scope_key == "this_book":
                if not candidates:
                    candidates = self._ai_open_doc_candidates()
                current = self._ai_current_page_candidate()
                if current:
                    candidates.append(current)
            sources = rp.rank_candidates(terms, candidates)
            if not sources and scope_key == "this_book":
                # No term hit anywhere: still ground on the open page alone
                # rather than sending an ungrounded question.
                current = self._ai_current_page_candidate()
                if current:
                    current["excerpt"] = rp.make_excerpt(current["text"], terms)
                    current["score"] = 0.0
                    current["id"] = "S1"
                    sources = [current]
            if not sources:
                self.ai_browser.append(
                    f"<div style='margin-bottom:12px; color:#f59e0b;'>"
                    f"{_html.escape(t('ai_no_sources'))}</div>")
                self.lbl_ai_status.setText(t("status_ready"))
                return

            system_prompt, user_prompt = rp.build_grounded_prompt(
                q, sources, lang=lang, scope_label=scope_label)
            answer, prov_name, model_name = chat_with_failover(
                system=system_prompt, user=user_prompt)

            record = rp.qa_record(q, answer, sources, scope_label,
                                  provider=prov_name, model=model_name,
                                  lang=lang)
            record["pack_selected"] = False
            self.ai_session_qas.append(record)
            qa_idx = len(self.ai_session_qas) - 1
            for s in sources:
                self._ai_sources_by_id[s["id"]] = s

            answer_html = _html.escape(answer).replace("\n", "<br>")
            answer_html = rp._CITATION_RE.sub(
                lambda m: (f"<a href='naskium://source/S{m.group(1)}' "
                           f"style='color:#38bdf8; font-weight:bold;'>"
                           f"[S{m.group(1)}]</a>"),
                answer_html)
            unknown = record["citation_check"]["unknown"]
            warn_html = ""
            if unknown:
                warn_html = (
                    f"<div style='color:#ef4444; font-size:11px; margin-top:4px;'>"
                    f"⚠ {_html.escape(t('ai_invalid_citations'))}: "
                    f"{_html.escape(', '.join('[' + u + ']' for u in unknown))}</div>")
            src_lines = "".join(
                f"<div style='font-size:11px; color:#94a3b8;'>"
                f"<a href='naskium://source/{s['id']}' "
                f"style='color:#38bdf8; font-weight:bold;'>[{s['id']}]</a> "
                f"{_html.escape(rp.source_label(s, lang))}</div>"
                for s in sources)
            footer = (
                f"<div style='font-size:10px; color:#94a3b8; margin-top:4px;'>"
                f"[{_html.escape(t('ai_answered_by'))}: "
                f"{_html.escape(prov_name)} ({_html.escape(model_name)})]</div>")
            pack_link = (
                f"<div style='margin-top:6px; font-size:11px;'>"
                f"<a href='naskium://pack/{qa_idx}' "
                f"style='color:#f59e0b; font-weight:bold;'>"
                f"{_html.escape(t('pack_add'))}</a></div>")
            self.ai_browser.append(
                f"<div style='margin-bottom:12px; line-height:1.7;'>"
                f"<b>AI:</b><br>{answer_html}{warn_html}"
                f"<div style='margin-top:6px;'><b>"
                f"{_html.escape(t('ai_sources_title'))}:</b>{src_lines}</div>"
                f"{pack_link}{footer}</div>")
            self.lbl_ai_status.setText(f"{t('status_ready')} ({prov_name}).")
        except Exception as e:
            self.ai_browser.append(
                f"<div style='color:#ef4444;'>{_html.escape(t('msg_error'))}: "
                f"{_html.escape(str(e))}</div>")
            self.lbl_ai_status.setText(t("msg_error"))
        finally:
            self.btn_send_ai.setEnabled(True)

    def _refresh_pack_button(self):
        n = sum(1 for r in self.ai_session_qas if r.get("pack_selected"))
        self.btn_research_pack.setEnabled(n > 0)
        self.btn_research_pack.setText(
            f"{t('btn_research_pack')} ({n})" if n else t("btn_research_pack"))

    def _on_ai_anchor_clicked(self, url):
        """Citation link jump + per-answer Research Pack selection toggle."""
        pm = re.match(r"naskium://pack/(\d+)$", url.toString())
        if pm:
            idx = int(pm.group(1))
            if 0 <= idx < len(self.ai_session_qas):
                rec = self.ai_session_qas[idx]
                rec["pack_selected"] = not rec.get("pack_selected")
                self._refresh_pack_button()
                self.lbl_ai_status.setText(
                    t("pack_added") if rec["pack_selected"] else t("pack_removed"))
            return
        m = re.match(r"naskium://source/(S\d+)$", url.toString())
        if not m:
            return
        src = self._ai_sources_by_id.get(m.group(1))
        if not src:
            return
        page = int(src.get("page") or 1)
        same_book = (
            (src.get("book_id") and src["book_id"] == self.current_book_id)
            or (src.get("path") and self.file_path
                and pathlib.Path(src["path"]).name
                == pathlib.Path(self.file_path).name))
        if same_book:
            self._goto_page(page)
        elif src.get("path"):
            self.open_book_file(src["path"], page_num=page)

    def _export_research_pack(self):
        selected = [r for r in self.ai_session_qas if r.get("pack_selected")]
        if not selected:
            self.lbl_ai_status.setText(t("pack_none"))
            return
        default = str(get_outputs_dir() / "research-pack.zip")
        path, _ = QFileDialog.getSaveFileName(
            self, t("btn_research_pack"), default, "ZIP (*.zip)")
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        try:
            rp.write_pack_zip(path, selected, lang=get_lang())
            self.lbl_ai_status.setText(t("research_pack_saved"))
        except Exception as e:
            QMessageBox.warning(self, t("msg_error"), str(e))

    def _clear_ai_chat(self):
        self.ai_browser.clear()
        self.ai_session_qas = []
        self._ai_sources_by_id = {}
        if hasattr(self, "btn_research_pack"):
            self._refresh_pack_button()
        self.lbl_ai_status.setText(t("status_ready"))

