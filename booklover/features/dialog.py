"""Split from features_extra.py; behavior unchanged."""
import threading
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout,
                             QLabel, QMessageBox, QPushButton,
                             QTextEdit, QVBoxLayout)
from ..core import db
from ..i18n import get_lang
from .api import API
from .backup import make_backup, restore_backup
from .batch_metadata import batch_metadata, undo_last_batch
from .common import LANGS
from .duplicates import find_duplicates
from .export_notes import export_notes_docx, export_notes_pdf
from .index_search import index_status
from ..core.reading_sessions import format_duration
from .stats import reading_stats


class ToolsDialog(QDialog):
    _msg = pyqtSignal(str)

    def __init__(self, parent=None, refresh_cb=None):
        super().__init__(parent)
        self.refresh_cb = refresh_cb
        self.setWindowTitle("ابزارها" if get_lang() == "fa" else "Tools")
        self.resize(640, 480)
        v = QVBoxLayout(self)
        row = QHBoxLayout()
        self.lang_combo = QComboBox()
        for code, label in LANGS:
            self.lang_combo.addItem(label, code)
        row.addWidget(QLabel("زبان فراداده دسته‌ای:" if get_lang() == "fa"
                             else "Batch metadata language:"))
        row.addWidget(self.lang_combo)
        v.addLayout(row)
        actions = [
            ("۱. فراداده دسته‌ای (فقط زبان انتخابی)", self._batch),
            ("۱. برگشت آخرین اجرای فراداده دسته‌ای", self._undo_batch),
            ("۲. گزارش تکراری‌ها (بدون حذف)", self._dups),
            ("۳. پشتیبان‌گیری", self._backup),
            ("۳. بازیابی پشتیبان", self._restore),
            ("۴. آمار مطالعه", self._stats),
            ("۷. خروجی یادداشت‌ها PDF", lambda: self._export("pdf")),
            ("۷. خروجی یادداشت‌ها Word", lambda: self._export("docx")),
            ("۹. وضعیت نمایه", self._index),
            ("۱۰. روشن/خاموش API محلی (127.0.0.1:8765)", self._api),
        ]
        for label, fn in actions:
            btn = QPushButton(label)
            btn.clicked.connect(fn)
            v.addWidget(btn)
        self.out = QTextEdit(readOnly=True)
        v.addWidget(self.out)
        self._msg.connect(self.out.append)

    def _batch(self):
        lang = self.lang_combo.currentData()
        self.out.append(f"… {lang}")

        def work():
            done, skipped, none = batch_metadata(
                lang, lambda t: self._msg.emit(t))
            self._msg.emit(f"done={done} skipped_other_language={skipped} "
                           f"no_result={none}")
            if self.refresh_cb:
                self.refresh_cb()
        threading.Thread(target=work, daemon=True).start()

    def _undo_batch(self):
        if QMessageBox.question(
                self, "Undo",
                "فیلدهایی که آخرین اجرای فراداده دسته‌ای پر کرده برگردانده شوند؟"
        ) != QMessageBox.StandardButton.Yes:
            return
        restored = undo_last_batch()
        self.out.append(f"undo: {restored} fields restored")
        if self.refresh_cb:
            self.refresh_cb()

    def _dups(self):
        lines = []
        for kind, items in find_duplicates():
            lines.append(f"[{kind}]")
            for b in items:
                lines.append(f"  {b.get('title')} | {b.get('author') or ''} | "
                             f"{b.get('publisher') or ''} | {b.get('year') or ''}")
        self.out.setPlainText("\n".join(lines) or "—")

    def _backup(self):
        dest, _ = QFileDialog.getSaveFileName(self, "Backup", "naskium-backup.zip",
                                              "Zip (*.zip)")
        if dest:
            make_backup(dest)
            self.out.append(f"OK {dest}")

    def _restore(self):
        src, _ = QFileDialog.getOpenFileName(self, "Restore", "", "Zip (*.zip)")
        if src and QMessageBox.question(
                self, "Restore", "بازیابی شود؟ بعد از آن برنامه را دوباره باز کنید."
        ) == QMessageBox.StandardButton.Yes:
            restore_backup(src)
            self.out.append("OK — restart Naskium")

    def _stats(self):
        total, done, unfinished, has_data = reading_stats()
        no_data = {"fa": "هنوز داده‌ای ثبت نشده",
                   "ar": "لا توجد بيانات مسجلة بعد"}.get(
                       get_lang(), "No data recorded yet")
        lines = [f"pages={total} read={done}"]
        if not has_data:
            lines.append(no_data)
        for u in unfinished:
            line = f"{u['title']}: {u['done']}/{u['pages']}"
            if u["seconds"]:
                line += f" | {format_duration(u['seconds'])}"
                if u["speed"] is not None:
                    line += f" | {u['speed']} pages/hour"
            else:
                line += f" | {no_data}"
            lines.append(line)
        self.out.setPlainText("\n".join(lines))

    def _export(self, kind):
        items = db.get_curated_items()
        dest, _ = QFileDialog.getSaveFileName(
            self, "Export", f"notes.{kind}", f"{kind.upper()} (*.{kind})")
        if dest:
            (export_notes_pdf if kind == "pdf" else export_notes_docx)(items, dest)
            self.out.append(f"OK {dest} ({len(items)})")

    def _index(self):
        books, indexed, fts = index_status()
        pct = round(100 * indexed / books) if books else 0
        self.out.append(f"books={books} indexed_books={indexed} ({pct}%) fts_rows={fts}")

    def _api(self):
        if API.server:
            API.stop()
            self.out.append("API off")
        else:
            API.start()
            self.out.append("API on http://127.0.0.1:8765/search?q= /books /book?id= /notes /stats /duplicates /index /semantic?q= /categories /authors /recent /health")
