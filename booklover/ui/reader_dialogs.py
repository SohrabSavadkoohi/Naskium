"""Dialogs, popups, and custom tab widgets for the Reader tab.
"""
from typing import Optional

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout,
                             QLabel, QPushButton, QTabBar, QTextBrowser,
                             QTextEdit, QVBoxLayout, QWidget)

from ..i18n import get_lang, is_rtl, t

PASTEL_COLORS = [
    ("#fef08a", "زرد روشن"),
    ("#bbf7d0", "سبز نعنایی"),
    ("#fbcfe8", "صورتی ملایم"),
    ("#bae6fd", "آبی آسمانی"),
    ("#e9d5ff", "بنفش روشن"),
    ("#fed7aa", "نارنجی هلویی"),
]


class OverlayContainer(QWidget):
    """Container for book viewer that hosts the floating bottom pill toolbar as a true canvas overlay."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.overlay_widget = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reposition_overlay()

    def reposition_overlay(self):
        if self.overlay_widget and self.overlay_widget.isVisible():
            w = self.width()
            h = self.height()
            hint = self.overlay_widget.sizeHint()
            ow = max(hint.width(), 380)
            oh = max(hint.height(), 34)
            ox = max(10, (w - ow) // 2)
            oy = max(10, h - oh - 16)
            self.overlay_widget.setGeometry(ox, oy, ow, oh)
            self.overlay_widget.raise_()


class ItemDetailsDialog(QDialog):
    """Well-proportioned fixed-size medium dialog for Viewing Note/Comment/Annotation."""

    def __init__(self, title: str, quote: str, note_content: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        self.setFixedSize(540, 360)
        self.setStyleSheet(
            "QDialog { background-color: #0f172a; border: 1px solid #334155; border-radius: 8px; } "
            "QLabel { color: #e2e8f0; font-size: 13px; font-weight: bold; } "
            "QTextBrowser { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 6px; padding: 8px; font-size: 13px; line-height: 1.7; } "
            "QPushButton { min-height: 28px; padding: 6px 20px; font-weight: bold; border-radius: 6px; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)

        v.addWidget(QLabel(" " + t("grp_source_text") + ":"))
        self.quote_view = QTextBrowser()
        self.quote_view.setFixedHeight(100)
        self.quote_view.setPlainText(quote)
        v.addWidget(self.quote_view)

        v.addWidget(QLabel(" " + title + ":"))
        self.note_view = QTextBrowser()
        self.note_view.setStyleSheet("background-color: #1e293b; color: #38bdf8; border: 1px solid #334155; border-radius: 6px; padding: 8px; font-size: 13px;")
        self.note_view.setPlainText(note_content or "(بدون متن یادداشت)")
        v.addWidget(self.note_view)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_txt = "بستن" if get_lang() == "fa" else ("إغلاق" if get_lang() == "ar" else "Close")
        btn_close = QPushButton(close_txt)
        btn_close.setObjectName("primary")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        v.addLayout(btn_row)


class PeekingPortalDialog(QDialog):
    """Floating transient peeking portal to preview referenced pages without losing reading position."""

    def __init__(self, title: str, content: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 360)
        self.setStyleSheet(
            "QDialog { background-color: #0f172a; border: 1px solid #334155; border-radius: 8px; } "
            "QTextBrowser { background-color: #1e293b; color: #f8fafc; border: 1px solid #334155; border-radius: 6px; padding: 10px; font-size: 13px; line-height: 1.8; } "
            "QPushButton { min-height: 28px; padding: 6px 16px; font-weight: bold; border-radius: 6px; }"
        )
        lay = QVBoxLayout(self)
        tb = QTextBrowser(self)
        tb.setHtml(f"<div style='font-family: Vazirmatn; line-height: 1.8; color: #f8fafc;'>{content}</div>")
        lay.addWidget(tb)
        btn_close = QPushButton(t("btn_close"))
        btn_close.setObjectName("primary")
        btn_close.clicked.connect(self.accept)
        lay.addWidget(btn_close)


class InTextSelectionDialog(QDialog):
    """Floating action popup with colors, underline, annotate, comments, notes, undo, smart copy, and AI."""

    highlightColorSelected = pyqtSignal(str)
    underlineClicked = pyqtSignal()
    annotateClicked = pyqtSignal()
    addCommentClicked = pyqtSignal()
    addNoteClicked = pyqtSignal()
    addToFavoritesClicked = pyqtSignal()
    addResearchFicheClicked = pyqtSignal(str)
    smartCopyClicked = pyqtSignal()
    askAiClicked = pyqtSignal()
    undoClicked = pyqtSignal()
    peekingClicked = pyqtSignal()
    readAloudClicked = pyqtSignal()

    def __init__(self, selected_text: str, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.selected_text = selected_text
        self.setStyleSheet(
            "QDialog { background-color: #1e2430; border: 1px solid #3b82f6; border-radius: 8px; } "
            "QPushButton { background-color: #2b3342; color: #f3f4f6; border: none; border-radius: 4px; padding: 6px 12px; font-weight: bold; font-size: 11px; } "
            "QPushButton:hover { background-color: #3b82f6; color: white; }"
        )
        self._init_ui()

    def _init_ui(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)

        # 1. Pastel Palette
        pal_box = QHBoxLayout()
        pal_box.setSpacing(6)
        pal_box.addWidget(QLabel(" " + t("ctx_highlight") + ": "))
        for hex_code, name in PASTEL_COLORS:
            btn_c = QPushButton("●")
            btn_c.setToolTip(name)
            btn_c.setStyleSheet(
                f"QPushButton {{ background-color: {hex_code}; color: #1e2430; border-radius: 10px; min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px; font-weight:bold; }} "
                f"QPushButton:hover {{ border: 2px solid white; }}"
            )
            btn_c.clicked.connect(lambda _, c=hex_code: self._pick_color(c))
            pal_box.addWidget(btn_c)
        v.addLayout(pal_box)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #374151;")
        v.addWidget(line)

        # 2. Primary Actions Row 1
        row1 = QHBoxLayout()
        btn_under = QPushButton("̲ " + t("ctx_underline"))
        btn_under.clicked.connect(self._on_underline)
        btn_annot = QPushButton(" " + t("ctx_annotate"))
        btn_annot.clicked.connect(self._on_annotate)
        btn_comm = QPushButton(" " + t("ctx_add_comment"))
        btn_comm.clicked.connect(self._on_comment)
        btn_note = QPushButton(" " + t("ctx_add_note"))
        btn_note.clicked.connect(self._on_note)
        btn_undo = QPushButton(t("ctx_undo"))
        btn_undo.setStyleSheet("color: #f59e0b;")
        btn_undo.clicked.connect(self._on_undo)

        row1.addWidget(btn_under)
        row1.addWidget(btn_annot)
        row1.addWidget(btn_comm)
        row1.addWidget(btn_note)
        row1.addWidget(btn_undo)
        v.addLayout(row1)

        # 3. Primary Actions Row 2
        row2 = QHBoxLayout()
        btn_fav = QPushButton(t("ctx_favorite"))
        btn_fav.clicked.connect(self._on_fav)

        btn_fiche = QPushButton(t("ctx_fiche"))
        btn_fiche.setObjectName("primary")
        btn_fiche.clicked.connect(self._on_fiche)

        btn_copy = QPushButton(t("ctx_smart_copy"))
        btn_copy.clicked.connect(self._on_copy)

        btn_ai = QPushButton(t("btn_ai_single"))
        btn_ai.clicked.connect(self._on_ai)

        btn_peek = QPushButton(" " + ("پیش‌نمایش پرتال" if get_lang()=="fa" else ("Portal Peeking" if get_lang()=="en" else "معاينة الصفحة")))
        btn_peek.clicked.connect(self._on_peek)

        btn_read = QPushButton("خواندن متن" if get_lang()=="fa" else "Read aloud")
        btn_read.clicked.connect(self._on_read_aloud)

        row2.addWidget(btn_read)
        row2.addWidget(btn_fav)
        row2.addWidget(btn_fiche)
        row2.addWidget(btn_copy)
        row2.addWidget(btn_ai)
        row2.addWidget(btn_peek)
        v.addLayout(row2)

    def _on_read_aloud(self):
        self.readAloudClicked.emit()
        self.accept()

    def _on_peek(self):
        self.peekingClicked.emit()
        self.accept()

    def _pick_color(self, hex_color: str):
        self.highlightColorSelected.emit(hex_color)
        self.accept()

    def _on_underline(self):
        self.underlineClicked.emit()
        self.accept()

    def _on_annotate(self):
        self.annotateClicked.emit()
        self.accept()

    def _on_comment(self):
        self.addCommentClicked.emit()
        self.accept()

    def _on_note(self):
        self.addNoteClicked.emit()
        self.accept()

    def _on_undo(self):
        self.undoClicked.emit()
        self.accept()

    def _on_fav(self):
        self.addToFavoritesClicked.emit()
        self.accept()

    def _on_fiche(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ctx_fiche"))
        dlg.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        dlg.resize(480, 240)
        flay = QFormLayout(dlg)

        q_lbl = QLabel(f"«{self.selected_text[:140]}…»" if len(self.selected_text) > 140 else f"«{self.selected_text}»")
        q_lbl.setWordWrap(True)
        flay.addRow(t("grp_source_text") + ":", q_lbl)

        txt_note = QTextEdit()
        txt_note.setPlaceholderText("")
        flay.addRow(t("meta_user_note"), txt_note)

        btn_save = QPushButton(t("btn_save"))
        btn_save.setObjectName("primary")
        btn_save.clicked.connect(dlg.accept)
        flay.addRow(btn_save)

        if dlg.exec():
            self.addResearchFicheClicked.emit(txt_note.toPlainText().strip())
        self.accept()

    def _on_copy(self):
        self.smartCopyClicked.emit()
        self.accept()

    def _on_ai(self):
        self.askAiClicked.emit()
        self.accept()


class BookTabBar(QTabBar):
    """Custom TabBar that places minimal sleek close buttons precisely at the visual TOP-RIGHT of each tab."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_close_buttons()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        self._reposition_close_buttons()

    def _reposition_close_buttons(self):
        for i in range(self.count()):
            btn = self.tabButton(i, QTabBar.ButtonPosition.LeftSide) or self.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if btn:
                r = self.tabRect(i)
                btn.move(r.right() - 17, r.top() + 2)
