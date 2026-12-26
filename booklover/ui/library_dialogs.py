"""Library dialogs extracted from library_tab.py; behavior unchanged."""
import html
import re
import threading

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QApplication, QComboBox, QDialog, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QTextBrowser, QTextEdit, QVBoxLayout)

from ..core.metadata_fetcher import ISO_LANGUAGES, fetch_metadata_sequential
from ..i18n import get_lang, t


class LanguageSelectorDialog(QDialog):
    """ISO 639 Standard Global Language Selector Dialog (Requirement 2)."""

    def __init__(self, default_lang: str = "fa", parent=None):
        super().__init__(parent)
        lang = get_lang()
        title = "انتخاب زبان کتاب (ISO 639)" if lang == "fa" else ("اختر لغة الكتاب" if lang == "ar" else "Select Book Language (ISO 639)")
        self.setWindowTitle(title)
        self.resize(380, 160)
        self.setStyleSheet("background-color: #0f172a; color: #f8fafc;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        lbl = QLabel("زبان کتاب را برای ترتیب استعلام از پایگاه‌های مرجع انتخاب کنید:" if lang == "fa" else "Select language to query appropriate metadata providers in sequence:")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 12px; color: #cbd5e1;")
        lay.addWidget(lbl)

        self.combo = QComboBox(self)
        self.combo.setStyleSheet("QComboBox { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 6px; padding: 6px; font-size: 12px; }")

        default_idx = 0
        dl_clean = (default_lang or "fa").strip().lower()
        for i, (code, name) in enumerate(ISO_LANGUAGES):
            self.combo.addItem(name, code)
            if code == dl_clean or (dl_clean in ("persian", "farsi") and code == "fa") or (dl_clean in ("arabic",) and code == "ar"):
                default_idx = i

        self.combo.setCurrentIndex(default_idx)
        lay.addWidget(self.combo)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_ok = QPushButton("ادامه جستجو" if lang == "fa" else "Continue Search")
        btn_ok.setObjectName("primary")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton(t("print_btn_cancel"))
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        lay.addLayout(btn_row)

    def get_selected_code(self) -> str:
        return self.combo.currentData() or "fa"


class MetadataConfirmDialog(QDialog):
    """User confirmation dialog for candidate book metadata from sequential query engine (Requirement 2)."""

    def __init__(self, meta: dict, candidate_idx: int = 1, total_candidates: int = 1, parent=None):
        super().__init__(parent)
        lang = get_lang()
        title = "تأیید مشخصات استخراج شده" if lang == "fa" else ("تأكيد البيانات المستخرجة" if lang == "ar" else "Confirm Book Metadata")
        src = meta.get("source", "")
        self.setWindowTitle(f"{title} — {src} ({candidate_idx}/{total_candidates})")
        self.resize(620, 560)
        self.setMinimumSize(520, 440)
        self.setStyleSheet("background-color: #0f172a; color: #f8fafc;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        header_str = f"آیا این مشخصات صحیح است؟ (نتیجهٔ {candidate_idx} از {total_candidates} از منبع {src})" if lang == "fa" else (f"هل هذه البيانات صحيحة؟ ({candidate_idx} من {total_candidates})" if lang == "ar" else f"Are these details correct? (Result {candidate_idx} of {total_candidates})")
        h_lbl = QLabel(header_str)
        h_lbl.setStyleSheet("font-size: 13px; font-weight: bold; color: #38bdf8;")
        lay.addWidget(h_lbl)

        cover_url = meta.get("cover_url") or ""
        if cover_url:
            try:
                import urllib.request
                req = urllib.request.Request(cover_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = resp.read()
                pix = QPixmap()
                if pix.loadFromData(data) and not pix.isNull():
                    cover_lbl = QLabel(self)
                    cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    cover_lbl.setPixmap(pix.scaled(180, 260, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
                    lay.addWidget(cover_lbl)
            except Exception:
                pass

        # Details box
        box = QFrame(self)
        box.setStyleSheet("background-color: #1e293b; border: 1px solid #334155; border-radius: 6px; padding: 10px;")
        b_lay = QVBoxLayout(box)
        b_lay.setContentsMargins(8, 8, 8, 8)
        b_lay.setSpacing(6)

        src = meta.get("source", "-")
        t_val = meta.get("title", "-")
        a_val = meta.get("author", "-")
        f_val = meta.get("fann", "-")
        v_val = meta.get("volume", "1")
        p_val = meta.get("publisher", "-")
        y_val = meta.get("year", "-")
        i_val = meta.get("isbn", "-")
        raw_desc = (meta.get("description") or "").strip()
        clean_desc = html.unescape(html.unescape(raw_desc)).replace("\xa0", " ").replace("&nbsp;", " ")
        clean_desc = re.sub(r'<[^>]+>', ' ', clean_desc)
        clean_desc = re.sub(r'[ \t]+', ' ', clean_desc).strip()
        d_val = html.escape(clean_desc)

        esc = lambda v: html.escape(str(v))
        direction = "rtl" if lang in ("fa", "ar") else "ltr"
        html_text = f"""
        <div dir='{direction}' style='font-size: 12px; line-height: 1.8; color: #e2e8f0;'>
            <b>{t("meta_source")}:</b> <span style='color:#34d399;'>{esc(src)}</span><br>
            <b>{t("meta_title")}:</b> {esc(t_val)}<br>
            <b>{t("meta_author")}:</b> {esc(a_val)}<br>
            <b>{t("meta_subject")}:</b> {esc(f_val)}<br>
            <b>{t("meta_volume")}:</b> {esc(v_val)}<br>
            <b>{t("meta_publisher")}:</b> {esc(p_val)}<br>
            <b>{t("meta_year_published")}:</b> {esc(y_val)}<br>
            <b>{t("meta_isbn")}:</b> {esc(i_val)}
        """
        if d_val:
            html_text += f"<br><b>{t('meta_description')}:</b> {d_val}"
        html_text += "</div>"

        lbl_info = QTextBrowser(self)
        lbl_info.setHtml(html_text)
        lbl_info.setOpenExternalLinks(False)
        lbl_info.setReadOnly(True)
        lbl_info.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        lbl_info.setMinimumHeight(220)
        b_lay.addWidget(lbl_info)
        lay.addWidget(box)

        # Action Buttons: Confirm & Save vs Reject & Next Provider
        btn_row = QHBoxLayout()
        btn_confirm = QPushButton("تأیید و ذخیره" if lang == "fa" else ("تأكيد وحفظ" if lang == "ar" else "Confirm & Save"))
        btn_confirm.setObjectName("primary")
        btn_confirm.setStyleSheet("background-color: #16a34a; color: white; font-weight: bold; padding: 6px 14px; border-radius: 6px;")
        btn_confirm.clicked.connect(self.accept)

        btn_reject = QPushButton("رد و جستجو در منبع بعدی" if lang == "fa" else ("تخطي والبحث في المصدر التالي" if lang == "ar" else "Reject & Try Next Source"))
        btn_reject.setStyleSheet("background-color: #334155; color: #cbd5e1; padding: 6px 12px; border-radius: 6px;")
        btn_reject.clicked.connect(self.reject)

        btn_row.addWidget(btn_confirm)
        btn_row.addWidget(btn_reject)
        lay.addLayout(btn_row)


class EditBookDialog(QDialog):
    """Dialog to edit Book Title, Author, Subject Category, and Volume."""

    def __init__(self, book_info: dict, existing_categories: list, parent=None):
        super().__init__(parent)
        self.book_info = book_info
        lang = get_lang()
        title_text = "ویرایش مشخصات کتاب" if lang == "fa" else ("تعديل بيانات الكتاب" if lang == "ar" else "Edit Book Details")
        self.setWindowTitle(f"{title_text} — {book_info.get('title', 'Book')}")
        self.resize(560, 640)
        self.setMinimumSize(480, 560)
        self._init_ui(existing_categories)

    def _init_ui(self, existing_categories: list):
        flay = QFormLayout(self)
        flay.setContentsMargins(12, 12, 12, 12)
        flay.setSpacing(10)

        lang = get_lang()
        l_title = t("col_title") + ":"
        l_author = t("col_author") + ":"
        l_cat = t("col_category") + ":"
        l_vol = t("lbl_preview_vol")
        btn_save_txt = t("btn_save")
        btn_cancel_txt = t("print_btn_cancel")

        self.title_in = QLineEdit(self.book_info.get("title") or "")
        flay.addRow(l_title, self.title_in)

        self.author_in = QLineEdit(self.book_info.get("author") or "")
        flay.addRow(l_author, self.author_in)

        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        default_cat = t("cat_general")
        self.cat_combo.addItem(default_cat)
        for c in existing_categories:
            if c and c != default_cat and self.cat_combo.findText(c) < 0:
                self.cat_combo.addItem(c)
        current_cat = self.book_info.get("fann") or default_cat
        self.cat_combo.setEditText(current_cat)
        flay.addRow(l_cat, self.cat_combo)

        self.vol_in = QLineEdit(str(self.book_info.get("volume") or "1"))
        flay.addRow(l_vol, self.vol_in)

        l_lang = t("col_lang") + ":"
        self.lang_in = QLineEdit(self.book_info.get("lang") or "fa")
        flay.addRow(l_lang, self.lang_in)

        l_pub = "ناشر:" if lang=="fa" else ("Publisher:" if lang=="en" else "الناشر:")
        self.publisher_in = QLineEdit(self.book_info.get("publisher") or "")
        flay.addRow(l_pub, self.publisher_in)

        l_yr = "سال انتشار:" if lang=="fa" else ("Year:" if lang=="en" else "سنة النشر:")
        self.year_in = QLineEdit(str(self.book_info.get("year") or ""))
        flay.addRow(l_yr, self.year_in)

        l_isbn = "شابک:" if lang=="fa" else ("ISBN:" if lang=="en" else "الردمك:")
        self.isbn_in = QLineEdit(str(self.book_info.get("isbn") or ""))
        flay.addRow(l_isbn, self.isbn_in)

        self.desc_in = QTextEdit(self.book_info.get("notes") or "")
        self.desc_in.setAcceptRichText(False)
        self.desc_in.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.desc_in.setMinimumHeight(110)
        flay.addRow(t("meta_description") + ":", self.desc_in)

        btn_fetch_meta = QPushButton("استخراج خودکار مشخصات از وب" if lang=="fa" else ("Fetch Web Metadata" if lang=="en" else "جلب البيانات تلقائياً من الويب"))
        btn_fetch_meta.clicked.connect(self._fetch_web_metadata)
        flay.addRow(btn_fetch_meta)

        btn_box = QHBoxLayout()
        btn_save = QPushButton(btn_save_txt)
        btn_save.setObjectName("primary")
        btn_save.clicked.connect(self.accept)
        btn_cancel = QPushButton(btn_cancel_txt)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_save)
        btn_box.addWidget(btn_cancel)
        flay.addRow(btn_box)

    def _fetch_web_metadata(self):
        query = self.title_in.text().strip() or self.book_info.get("title", "")
        if not query:
            return

        current_lang = self.lang_in.text().strip() or self.book_info.get("lang") or get_lang()
        lang_dlg = LanguageSelectorDialog(default_lang=current_lang, parent=self)
        if not lang_dlg.exec():
            return
        selected_lang = lang_dlg.get_selected_code()

        self._cover_stop = True
        import threading
        result_holder = {}
        def confirm_cb(cand: dict, c_idx: int = 1, total_c: int = 1) -> bool:
            # Called from worker thread; show dialog on UI thread.
            done = threading.Event()
            holder = {}
            def show():
                dlg = MetadataConfirmDialog(cand, candidate_idx=c_idx, total_candidates=total_c, parent=self)
                holder["ok"] = dlg.exec() == QDialog.DialogCode.Accepted
                done.set()
            QTimer.singleShot(0, show)
            done.wait()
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
            if res.get("title"): self.title_in.setText(res["title"])
            if res.get("author"): self.author_in.setText(res["author"])
            if res.get("fann") and hasattr(self, "cat_combo"): self.cat_combo.setEditText(res["fann"])
            if res.get("volume"): self.vol_in.setText(str(res["volume"]))
            if res.get("publisher"): self.publisher_in.setText(res["publisher"])
            if res.get("year"): self.year_in.setText(str(res["year"]))
            if res.get("isbn"): self.isbn_in.setText(str(res["isbn"]))
            self.lang_in.setText(selected_lang)
            self._confirmed_desc = res.get("description", "")
            self.desc_in.setPlainText(self._confirmed_desc)
            QMessageBox.information(self, "Metadata", f"مشخصات کامل از «{res.get('source')}» تأیید و در فرم جایگذاری شد.")
        else:
            QMessageBox.information(self, "Metadata", "پایان استعلام: نتیجه‌ای تأیید نشد یا در پایگاه‌ها یافت نشد.")

    def get_data(self) -> dict:
        return {
            "title": self.title_in.text().strip(),
            "author": self.author_in.text().strip(),
            "fann": self.cat_combo.currentText().strip() or "عمومی",
            "volume": self.vol_in.text().strip(),
            "lang": self.lang_in.text().strip() or "fa",
            "publisher": self.publisher_in.text().strip(),
            "year": self.year_in.text().strip(),
            "isbn": self.isbn_in.text().strip(),
            "description": self.desc_in.toPlainText().strip() if hasattr(self, "desc_in") else getattr(self, "_confirmed_desc", self.book_info.get("notes", "")),
        }


class ClickableCoverLabel(QLabel):
    clicked = pyqtSignal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
