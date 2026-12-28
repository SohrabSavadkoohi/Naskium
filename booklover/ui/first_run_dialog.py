"""First-run guide dialog, shown once (settings flag first_run_guide_shown).

Explains where to put book files and the Refresh / Open Folder buttons.
Monolingual fa/en/ar like the rest of the UI; no emoji, no version number.
"""
import os

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout)

from ..core.common_paths import get_books_dir
from ..i18n import get_lang

_FORMATS = "PDF, EPUB, MOBI, DOCX, DOC, TXT, MD, BOK, DJVU, AZW3"

_TEXTS = {
    "fa": {
        "title": "راهنمای شروع نسکیوم",
        "welcome": "به نسکیوم خوش آمدید. برای شروع، کتاب‌هایتان را به کتابخانه اضافه کنید:",
        "step1": "۱. فایل‌های کتاب را در پوشهٔ resources\\books کنار فایل برنامه (Naskium.exe) بگذارید:",
        "formats": f"فرمت‌های پشتیبانی‌شده: {_FORMATS}. زیرپوشه‌ها هم اسکن می‌شوند، پس می‌توانید کتاب‌ها را در پوشه‌های جدا دسته‌بندی کنید.",
        "step2": "۲. سپس در تب کتابخانه دکمهٔ «بروزرسانی» را بزنید تا پوشه اسکن شود و کتاب‌ها در فهرست بیایند.",
        "step3": "با کادر جستجو کتاب را با نام یا نویسنده پیدا کنید؛ با دکمهٔ نمایش جدولی / سه‌بعدی بین جدول و کاروسل جابه‌جا شوید؛ با یک کلیک کتاب انتخاب و با دو کلیک باز می‌شود. دکمهٔ «ویرایش» مشخصات کتاب و دکمهٔ «دریافت فراداده» جلد و مشخصات را از اینترنت می‌گیرد.",
        "open_folder": "باز کردن پوشهٔ کتاب‌ها",
        "refresh": "بروزرسانی همین حالا",
        "refreshed": "بروزرسانی انجام شد.",
        "close": "متوجه شدم",
    },
    "ar": {
        "title": "دليل بدء استخدام نسكيوم",
        "welcome": "مرحباً بك في نسكيوم. للبدء، أضف كتبك إلى المكتبة:",
        "step1": "١. ضع ملفات الكتب في مجلد resources\\books بجانب ملف البرنامج (Naskium.exe):",
        "formats": f"الصيغ المدعومة: {_FORMATS}. تُفحص المجلدات الفرعية أيضاً، فيمكنك تصنيف الكتب في مجلدات منفصلة.",
        "step2": "٢. ثم اضغط زر «تحديث» في تبويب المكتبة لفحص المجلد وظهور الكتب في القائمة.",
        "step3": "ابحث عن الكتاب باسمه أو مؤلفه في مربع البحث؛ وبدّل بين الجدول والعرض ثلاثي الأبعاد بزر العرض؛ نقرة واحدة تختار الكتاب ونقرتان تفتحانه. زر «تعديل» لبيانات الكتاب وزر «جلب البيانات» يجلب الغلاف والبيانات من الإنترنت.",
        "open_folder": "فتح مجلد الكتب",
        "refresh": "التحديث الآن",
        "refreshed": "تم التحديث.",
        "close": "فهمت",
    },
    "en": {
        "title": "Getting Started with Naskium",
        "welcome": "Welcome to Naskium. To begin, add your books to the library:",
        "step1": "1. Put your book files in the resources\\books folder next to the program file (Naskium.exe):",
        "formats": f"Supported formats: {_FORMATS}. Subfolders are scanned too, so you can organize books into separate folders.",
        "step2": "2. Then press the Refresh button in the Library tab to scan the folder and list your books.",
        "step3": "Find a book by title or author in the search box; switch between the table and the 3D carousel with the view button; one click selects a book, double-click opens it. Edit changes a book's details, and Fetch Metadata gets its cover and details from the internet.",
        "open_folder": "Open Books Folder",
        "refresh": "Refresh Now",
        "refreshed": "Refresh done.",
        "close": "Got it",
    },
}


_STEP1_UNIX = {
    "fa": "۱. فایل‌های کتاب را در پوشهٔ کتاب‌های نسکیوم در پوشهٔ کاربرتان بگذارید:",
    "ar": "١. ضع ملفات الكتب في مجلد كتب نسكيوم داخل مجلد المستخدم:",
    "en": "1. Put your book files in the Naskium books folder inside your user folder:",
}


class FirstRunDialog(QDialog):
    def __init__(self, parent=None, refresh_cb=None):
        super().__init__(parent)
        lang = get_lang()
        texts = _TEXTS.get(lang, _TEXTS["en"])
        self._texts = texts
        self._refresh_cb = refresh_cb
        self.setWindowTitle(texts["title"])
        self.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if lang in ("fa", "ar")
            else Qt.LayoutDirection.LeftToRight)
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        def add_label(text, bold=False):
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse)
            if bold:
                lbl.setStyleSheet("font-weight: bold; font-size: 14px;")
            layout.addWidget(lbl)
            return lbl

        add_label(texts["welcome"], bold=True)
        import sys as _sys
        if _sys.platform == "win32":
            add_label(texts["step1"])
            books_label = r"resources\books"
        else:
            # Linux/macOS: books live in the per-user data folder.
            add_label(_STEP1_UNIX.get(lang, _STEP1_UNIX["en"]))
            if getattr(_sys, "frozen", False) and _sys.platform == "darwin":
                books_label = "~/Library/Application Support/Naskium/resources/books"
            elif getattr(_sys, "frozen", False):
                books_label = "~/.local/share/Naskium/resources/books"
            else:
                books_label = "resources/books"

        self.lbl_books_dir = QLabel(books_label)
        self.lbl_books_dir.setWordWrap(True)
        self.lbl_books_dir.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.lbl_books_dir.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.lbl_books_dir.setStyleSheet(
            "border: 1px solid #334155; border-radius: 6px; padding: 8px;")
        layout.addWidget(self.lbl_books_dir)

        add_label(texts["formats"])
        add_label(texts["step2"])
        add_label(texts["step3"])

        self.lbl_status = QLabel("")
        layout.addWidget(self.lbl_status)

        row = QHBoxLayout()
        self.btn_open_folder = QPushButton(texts["open_folder"])
        self.btn_open_folder.clicked.connect(self._open_books_folder)
        row.addWidget(self.btn_open_folder)

        self.btn_refresh = QPushButton(texts["refresh"])
        self.btn_refresh.clicked.connect(self._refresh_now)
        row.addWidget(self.btn_refresh)

        row.addStretch(1)
        self.btn_close = QPushButton(texts["close"])
        self.btn_close.setDefault(True)
        self.btn_close.clicked.connect(self.accept)
        row.addWidget(self.btn_close)
        layout.addLayout(row)

    def _open_books_folder(self):
        try:
            folder = get_books_dir()
            folder.mkdir(parents=True, exist_ok=True)
            from ..core.common_paths import open_path
            open_path(folder)
        except Exception:
            pass

    def _refresh_now(self):
        if self._refresh_cb is not None:
            try:
                self._refresh_cb()
            except Exception:
                pass
        self.lbl_status.setText(self._texts["refreshed"])
