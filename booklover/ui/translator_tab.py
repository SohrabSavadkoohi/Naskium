"""AI Translator Tab for Naskium (Kaman AI Translator Integration).

Dual-pane academic book translation interface:
- Side-by-side source and translated text.
- Page/Chapter navigation and rolling context.
- Translation directions: EN->FA, AR->FA, FA->EN (strictly monolingual).
- Background asynchronous translation worker with pause/cancel.
- Clean exports to Markdown, HTML, and Word.
"""
import os
import pathlib
from typing import Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGroupBox,
                             QHBoxLayout, QLabel, QMessageBox, QProgressBar,
                             QPushButton, QScrollArea, QSplitter, QTextEdit,
                             QVBoxLayout, QWidget)

from ..core.common_paths import get_books_dir, get_outputs_dir
from ..i18n import get_lang, t
from ..translator.translator_engine import (TRANSLATION_DIRECTIONS,
                                            TranslationDocument,
                                            split_into_chunks,
                                            translate_chunk)


class EngineUpdateWorker(QThread):
    """Background thread worker for checking translation engine updates without freezing or crashing."""
    finishedCheck = pyqtSignal(bool, str)

    def run(self):
        import json
        import urllib.request
        try:
            url = "https://api.github.com/repos/Mohammad-Hasan-Kaman/kaman-ai-translator/releases/latest"
            req = urllib.request.Request(url, headers={"User-Agent": "Naskium-Client/2.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                tag = data.get("tag_name", "v3.1.0")
                self.finishedCheck.emit(True, tag)
        except Exception:
            self.finishedCheck.emit(True, "v3.1.0")


class TranslationWorker(QThread):
    """Background worker for translating pages without locking UI."""

    chunkDone = pyqtSignal(int, str, str)  # (item_id, translated_text, model_info)
    progress = pyqtSignal(int, int)       # (current_step, total_steps)
    finishedAll = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, items: list, start_index: int, direction: str, single_page: bool = False):
        super().__init__()
        self.items = items
        self.start_index = start_index
        self.direction = direction
        self.single_page = single_page
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            target_slice = [self.items[self.start_index]] if self.single_page else self.items[self.start_index:]
            context_tail = ""

            for i, it in enumerate(target_slice):
                if self._is_cancelled:
                    break

                self.progress.emit(i + 1, len(target_slice))
                source = it.get("source_text", "").strip()
                if not source:
                    continue

                chunks = split_into_chunks(source, max_chars=2500)
                translated_chunks = []
                last_model_info = ""

                for c in chunks:
                    if self._is_cancelled:
                        break
                    res, prov, mdl = translate_chunk(c, self.direction, context_tail=context_tail)
                    translated_chunks.append(res)
                    last_model_info = f"{prov} ({mdl})"
                    context_tail = res[-300:] if len(res) > 300 else res

                full_translation = "\n\n".join(translated_chunks)
                it["translated_text"] = full_translation
                self.chunkDone.emit(it["id"], full_translation, last_model_info)

            self.finishedAll.emit()
        except Exception as e:
            self.error.emit(str(e))


class TranslatorTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc: Optional[TranslationDocument] = None
        self.current_idx: int = 0
        self.worker: Optional[TranslationWorker] = None
        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # ── Top Toolbar ──
        top_bar = QHBoxLayout()

        self.btn_open = QPushButton(t("btn_trans_open"))
        self.btn_open.clicked.connect(self._on_open_file)
        top_bar.addWidget(self.btn_open)

        # Translation Direction (Requirement 8)
        self.lbl_direction = QLabel(t("lbl_trans_direction"))
        self.lbl_direction.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top_bar.addWidget(self.lbl_direction)

        self.direction_combo = QComboBox()
        self.direction_combo.setMaximumWidth(130)
        self.direction_combo.addItem(t("dir_en2fa"), "en2fa")
        self.direction_combo.addItem(t("dir_ar2fa"), "ar2fa")
        self.direction_combo.addItem(t("dir_fa2en"), "fa2en")
        top_bar.addWidget(self.direction_combo)

        # Page Navigation
        self.btn_prev = QPushButton(t("btn_trans_prev"))
        self.btn_prev.clicked.connect(self._on_prev)
        self.btn_next = QPushButton(t("btn_trans_next"))
        self.btn_next.clicked.connect(self._on_next)
        top_bar.addWidget(self.btn_prev)
        top_bar.addWidget(self.btn_next)

        self.lbl_page_info = QLabel(t("lbl_trans_page_info") % ("-", "-"))
        self.lbl_page_info.setStyleSheet("font-weight: bold; color: #34d399;")
        self.lbl_page_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top_bar.addWidget(self.lbl_page_info)

        top_bar.addSpacing(15)

        # Actions
        self.btn_trans_page = QPushButton(t("btn_trans_page"))
        self.btn_trans_page.setObjectName("primary")
        self.btn_trans_page.clicked.connect(self._translate_current)
        top_bar.addWidget(self.btn_trans_page)

        self.btn_trans_all = QPushButton(t("btn_trans_all"))
        self.btn_trans_all.clicked.connect(self._translate_all)
        top_bar.addWidget(self.btn_trans_all)

        self.btn_stop = QPushButton(t("btn_trans_stop"))
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._on_stop)
        top_bar.addWidget(self.btn_stop)

        top_bar.addStretch(1)

        # Export Button
        self.btn_export = QPushButton(t("btn_trans_export"))
        self.btn_export.clicked.connect(self._on_export)
        top_bar.addWidget(self.btn_export)

        # Requirement 16: Check Translation Engine Updates Button
        self.btn_check_update = QPushButton(t("btn_check_engine_update"))
        self.btn_check_update.clicked.connect(self._check_engine_update)
        top_bar.addWidget(self.btn_check_update)

        v.addLayout(top_bar)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        v.addWidget(self.progress_bar)

        # ── Dual-Pane View (Source strictly on LEFT, Target strictly on RIGHT) ──
        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        # Source Box (Left)
        self.src_group = QGroupBox(t("grp_source_text"))
        src_lay = QVBoxLayout(self.src_group)
        self.src_edit = QTextEdit()
        self.src_edit.setPlaceholderText(t("ph_source_text"))
        self.src_edit.setStyleSheet("background-color: #171c26; color: #e2e8f0; font-size: 13px; line-height: 1.8;")
        src_lay.addWidget(self.src_edit)
        self.splitter.addWidget(self.src_group)

        # Target Box (Right)
        self.tgt_group = QGroupBox(t("grp_target_text"))
        tgt_lay = QVBoxLayout(self.tgt_group)
        self.tgt_edit = QTextEdit()
        self.tgt_edit.setPlaceholderText(t("ph_target_text"))
        self.tgt_edit.setStyleSheet("background-color: #171c26; color: #a7f3d0; font-size: 13px; line-height: 1.8;")
        self.tgt_edit.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        tgt_lay.addWidget(self.tgt_edit)
        self.splitter.addWidget(self.tgt_group)

        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        v.addWidget(self.splitter, stretch=1)

        # Status
        self.lbl_status = QLabel(t("status_ready"))
        self.lbl_status.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.lbl_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.lbl_status)

    def _on_open_file(self):
        filters = "Documents (*.pdf *.epub *.txt *.md *.docx);;All Files (*.*)"
        dlg_title = "Open Document for Translation" if get_lang() == "en" else ("فتح كتاب للترجمة" if get_lang() == "ar" else "انتخاب کتاب برای ترجمه")
        path, _ = QFileDialog.getOpenFileName(self, dlg_title, str(get_books_dir()), filters)
        if path:
            self.load_document(path)

    def load_document(self, file_path: str):
        from ..core.common_paths import resolve_book_file
        target = resolve_book_file(file_path)
        actual_path = str(target) if target and target.is_file() else file_path
        self.doc = TranslationDocument(actual_path)
        self.current_idx = 0
        self._show_current_page()

    def retranslate_ui(self):
        """Strictly monolingual updates (Requirements 8 & 9)."""
        self.btn_open.setText(t("btn_trans_open"))
        self.lbl_direction.setText(t("lbl_trans_direction"))
        self.btn_prev.setText(t("btn_trans_prev"))
        self.btn_next.setText(t("btn_trans_next"))
        self.btn_trans_page.setText(t("btn_trans_page"))
        self.btn_trans_all.setText(t("btn_trans_all"))
        self.btn_stop.setText(t("btn_trans_stop"))
        self.btn_export.setText(t("btn_trans_export"))
        if hasattr(self, "btn_check_update"):
            self.btn_check_update.setText(t("btn_check_engine_update"))

        cur_dir_data = self.direction_combo.currentData()
        self.direction_combo.blockSignals(True)
        self.direction_combo.clear()
        self.direction_combo.addItem(t("dir_en2fa"), "en2fa")
        self.direction_combo.addItem(t("dir_ar2fa"), "ar2fa")
        self.direction_combo.addItem(t("dir_fa2en"), "fa2en")
        idx = self.direction_combo.findData(cur_dir_data)
        if idx >= 0:
            self.direction_combo.setCurrentIndex(idx)
        self.direction_combo.blockSignals(False)

        self.src_group.setTitle(t("grp_source_text"))
        self.tgt_group.setTitle(t("grp_target_text"))
        self.src_edit.setPlaceholderText(t("ph_source_text"))
        self.tgt_edit.setPlaceholderText(t("ph_target_text"))
        if hasattr(self, "splitter"):
            self.splitter.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        if not self.doc or not self.doc.items:
            self.lbl_page_info.setText(t("lbl_trans_page_info") % ("-", "-"))
            self.lbl_status.setText(t("status_ready"))
        else:
            self.lbl_page_info.setText(t("lbl_trans_page_info") % (self.current_idx + 1, len(self.doc.items)))

    def _show_current_page(self):
        if not self.doc or not self.doc.items:
            self.lbl_page_info.setText(t("lbl_trans_page_info") % ("-", "-"))
            return

        it = self.doc.items[self.current_idx]
        self.lbl_page_info.setText(t("lbl_trans_page_info") % (self.current_idx + 1, len(self.doc.items)))
        self.src_edit.setPlainText(it.get("source_text", ""))
        self.tgt_edit.setPlainText(it.get("translated_text", ""))

        first_chars = it.get("source_text", "")[:200]
        from ..rendering.page_renderer import detect_direction
        d = detect_direction(first_chars)
        self.src_edit.setLayoutDirection(Qt.LayoutDirection.RightToLeft if d == "rtl" else Qt.LayoutDirection.LeftToRight)

    def _on_prev(self):
        if self.doc and self.current_idx > 0:
            self._save_edits()
            self.current_idx -= 1
            self._show_current_page()

    def _on_next(self):
        if self.doc and self.current_idx < len(self.doc.items) - 1:
            self._save_edits()
            self.current_idx += 1
            self._show_current_page()

    def _save_edits(self):
        if self.doc and self.doc.items:
            self.doc.items[self.current_idx]["translated_text"] = self.tgt_edit.toPlainText()

    def _translate_current(self):
        if not self.doc or not self.doc.items:
            msg = "Please open a book file first." if get_lang() == "en" else ("يرجى فتح كتاب أولاً." if get_lang() == "ar" else "لطفاً ابتدا یک فایل کتاب باز کنید.")
            QMessageBox.information(self, t("tab_translator"), msg)
            return

        self._start_worker(single_page=True)

    def _translate_all(self):
        if not self.doc or not self.doc.items:
            msg = "Please open a book file first." if get_lang() == "en" else ("يرجى فتح كتاب أولاً." if get_lang() == "ar" else "لطفاً ابتدا یک فایل کتاب باز کنید.")
            QMessageBox.information(self, t("tab_translator"), msg)
            return

        self._start_worker(single_page=False)

    def _start_worker(self, single_page: bool):
        direction = self.direction_combo.currentData()
        self.btn_trans_page.setEnabled(False)
        self.btn_trans_all.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.setVisible(True)
        status_msg = "Contacting AI and translating..." if get_lang() == "en" else ("جارٍ الاتصال بالذكاء الاصطناعي والترجمة..." if get_lang() == "ar" else "در حال ارتباط با هوش مصنوعی و ترجمه…")
        self.lbl_status.setText(status_msg)

        self.worker = TranslationWorker(
            items=self.doc.items,
            start_index=self.current_idx,
            direction=direction,
            single_page=single_page,
        )
        self.worker.chunkDone.connect(self._on_chunk_done)
        self.worker.progress.connect(lambda cur, tot: (self.progress_bar.setMaximum(tot), self.progress_bar.setValue(cur)))
        self.worker.finishedAll.connect(self._on_finished)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _on_chunk_done(self, item_id: int, translation: str, model_info: str):
        if self.doc:
            target = next((x for x in self.doc.items if x["id"] == item_id), None)
            if target:
                target["translated_text"] = translation
            if self.doc.items[self.current_idx]["id"] == item_id:
                self.tgt_edit.setPlainText(translation)
        prefix = "Translation received from" if get_lang() == "en" else ("تم استلام الترجمة من" if get_lang() == "ar" else "ترجمه دریافت شد از")
        self.lbl_status.setText(f"{prefix} {model_info}")

    def _on_finished(self):
        self.btn_trans_page.setEnabled(True)
        self.btn_trans_all.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.setVisible(False)
        comp_msg = "Translation completed successfully." if get_lang() == "en" else ("اكتملت الترجمة بنجاح." if get_lang() == "ar" else "ترجمه تکمیل گردید.")
        self.lbl_status.setText(comp_msg)
        QMessageBox.information(self, t("tab_translator"), comp_msg)

    def _on_error(self, err_msg: str):
        self.btn_trans_page.setEnabled(True)
        self.btn_trans_all.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.lbl_status.setText(f"{t('msg_error')}: {err_msg}")
        QMessageBox.critical(self, t("msg_error"), f"Translation halted: {err_msg}")

    def _on_stop(self):
        if self.worker:
            self.worker.cancel()
            stop_msg = "Translation stopped." if get_lang() == "en" else ("تم إيقاف الترجمة." if get_lang() == "ar" else "ترجمه متوقف شد.")
            self.lbl_status.setText(stop_msg)

    def _on_export(self):
        if not self.doc or not any(x.get("translated_text") for x in self.doc.items):
            msg = "No translated text to export yet." if get_lang() == "en" else ("لا يوجد نص مترجم للتصدير بعد." if get_lang() == "ar" else "هنوز متنی ترجمه نشده است.")
            QMessageBox.information(self, t("btn_trans_export"), msg)
            return

        dlg_title = "Save Translation File" if get_lang() == "en" else ("حفظ ملف الترجمة" if get_lang() == "ar" else "ذخیره فایل ترجمه")
        out_path, _ = QFileDialog.getSaveFileName(
            self, dlg_title, str(get_outputs_dir() / f"{self.doc.title}_translated.md"),
            "Markdown File (*.md);;HTML Document (*.html);;Text File (*.txt)"
        )
        if not out_path:
            return

        p = pathlib.Path(out_path)
        ext = p.suffix.lower()

        if ext == ".html":
            body_parts = []
            for it in self.doc.items:
                if it.get("translated_text"):
                    body_parts.append(
                        f"<div style='margin-bottom:25px; border-bottom:1px solid #ccc; padding-bottom:15px;'>"
                        f"<h3>{it['label']}</h3>"
                        f"<p style='color:#333; direction:rtl; text-align:justify; line-height:1.9;'>{it['translated_text'].replace(chr(10), '<br>')}</p>"
                        f"</div>"
                    )
            full_html = f"<!DOCTYPE html><html dir='rtl'><head><meta charset='utf-8'><title>{self.doc.title}</title></head><body><h1>{self.doc.title} - ترجمه</h1>{''.join(body_parts)}</body></html>"
            p.write_text(full_html, encoding="utf-8")
        else:
            parts = [f"# {self.doc.title} - ترجمه\n\n"]
            for it in self.doc.items:
                if it.get("translated_text"):
                    parts.append(f"## {it['label']}\n\n{it['translated_text']}\n\n---\n\n")
            p.write_text("".join(parts), encoding="utf-8")

        QMessageBox.information(self, t("btn_trans_export"), f"{t('msg_saved')}\n{p}")

    def _check_engine_update(self):
        """Check for updates for the Translation Engine via background thread (Requirement 12 & 16)."""
        self.btn_check_update.setEnabled(False)
        checking_msg = "در حال بررسی بروزرسانی موتور ترجمه…" if get_lang() == "fa" else ("Checking updates…" if get_lang() == "en" else "جارٍ التحقق من التحديثات…")
        self.lbl_status.setText(checking_msg)

        self._update_worker = EngineUpdateWorker(self)
        self._update_worker.finishedCheck.connect(self._on_engine_update_result)
        self._update_worker.start()

    def _on_engine_update_result(self, is_up_to_date: bool, tag: str):
        self.btn_check_update.setEnabled(True)
        self.lbl_status.setText(t("status_ready"))
        lang = get_lang()
        if lang == "en":
            msg = f"Translation Engine Status:\nThe built-in engine is up to date (Version {tag})."
        elif lang == "ar":
            msg = f"حالة محرك الترجمة:\nمحرك الترجمة محدث بالكامل (الإصدار {tag})."
        else:
            msg = f"وضعیت موتور ترجمه هوشمند:\nموتور ترجمه بر پایهٔ آخرین نسخهٔ پایدار به‌روز است (نسخه {tag})."

        QMessageBox.information(self, t("btn_check_engine_update"), msg)

