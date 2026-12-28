"""Main Window for Naskium.

Features:
- Official Naskium branding centered at top banner.
- Dedicated tabs:
  1. Library (کتابخانه)
  2. Reader (کتاب‌خوان)
  3. Features (امکانات - 3 monolingual subtabs + 20 citation styles)
  4. Search (جستجو - clean 'Search terms:')
  5. All Results (همه نتایج)
  6. AI Translator (ترجمه هوشمند - Kaman Translator integration)
  7. Help & Guide (راهنما)
  8. Settings (تنظیمات - 9 themes & multi-provider failover)
- Global Right-Click and selectable text across all tabs.
- Full RTL/LTR layout management.
"""
import pathlib
import sys
from PyQt6.QtCore import QPoint, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QIcon
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout,
                             QLabel, QMainWindow, QMenu, QMessageBox, QPushButton,
                             QScrollArea, QSizePolicy, QStyle, QStyleOptionTab, QStylePainter, QTabBar,
                             QTableWidget, QTabWidget, QVBoxLayout, QWidget)

from ..core import common_paths, db
from ..i18n import get_lang, is_rtl, set_lang, t
from . import scroll_helper, theme
from .all_results_tab import AllResultsTab
from .curated_tab import CuratedTab
from .help_tab import HelpTab
from .library_tab import LibraryTab
from .reader_tab import ReaderTab
from .search_tab import SearchTab
from .settings_tab import SettingsTab
from .translator_tab import TranslatorTab


def get_icon():
    base = pathlib.Path(__file__).resolve().parent
    cands = [
        base / "icon.png",
        base / "icon.ico",
        common_paths.get_app_root() / "icon.ico",
        common_paths.get_app_root() / "booklover" / "ui" / "icon.ico",
    ]
    for p in cands:
        if p and p.is_file():
            return QIcon(str(p))
    return QIcon()


def make_all_widgets_selectable(root_widget: QWidget):
    """Enable text selection on all labels and copy context menu on tables (Requirement 13)."""
    for lbl in root_widget.findChildren(QLabel):
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)

    for tbl in root_widget.findChildren(QTableWidget):
        _enable_table_context_menu(tbl)


def _enable_table_context_menu(tbl: QTableWidget):
    tbl.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def _show_menu(pos: QPoint):
        item = tbl.itemAt(pos)
        if not item or not item.text():
            return
        menu = QMenu(tbl)
        lang = get_lang()
        copy_text = "کپی متن سلول" if lang == "fa" else ("نسخ نص الخلية" if lang == "ar" else "Copy Cell Text")
        act_copy = menu.addAction(f" {copy_text}")
        act_copy.triggered.connect(lambda: QApplication.clipboard().setText(item.text()))
        menu.exec(tbl.mapToGlobal(pos))

    try:
        tbl.customContextMenuRequested.disconnect()
    except Exception:
        pass
    tbl.customContextMenuRequested.connect(_show_menu)


class EastHorizontalTabBar(QTabBar):
    """Custom East-positioned TabBar that renders horizontal, readable text across all languages."""
    def tabSizeHint(self, index: int) -> QSize:
        return QSize(145, 46)

    def paintEvent(self, event):
        painter = QStylePainter(self)
        for i in range(self.count()):
            opt = QStyleOptionTab()
            self.initStyleOption(opt, i)
            painter.drawControl(QStyle.ControlElement.CE_TabBarTabShape, opt)
            painter.save()
            painter.setFont(self.font())
            text_rect = opt.rect.adjusted(6, 0, -6, 0)
            if self.currentIndex() == i:
                painter.setPen(QColor("#ffffff"))
            else:
                painter.setPen(opt.palette.windowText().color())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, opt.text)
            painter.restore()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        self.setWindowTitle(t("app_title"))
        self.setWindowIcon(get_icon())
        self.resize(1380, 900)

        central = QWidget(self)
        v_layout = QVBoxLayout(central)
        v_layout.setContentsMargins(4, 4, 4, 4)
        v_layout.setSpacing(4)

        # ── Central Content & Right-Side Fixed Navigation Layout (Requirement 1 & 3) ──
        self.content_container = QWidget(self)
        self.content_container.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        content_h = QHBoxLayout(self.content_container)
        content_h.setContentsMargins(0, 0, 0, 0)
        content_h.setSpacing(4)

        # Left / Center: Stacked Tab Contents (TabBar hidden; navigated by right column)
        self.tabs = QTabWidget(self)
        self.tabs.tabBar().setVisible(False)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)

        # 1. Library Tab
        self.library_tab = LibraryTab(self)
        # 2. Reader Tab
        self.reader_tab = ReaderTab(self)
        # 3. Features Tab ('امکانات' / 'میز پژوهش' - includes Research Fiches, Knowledge Graph, Writing Studio, and Smart Translator)
        self.curated_tab = CuratedTab(self)
        self.curated_tab.jumpToReaderRequested.connect(self._on_jump_to_reader)
        # Convenient reference to merged Smart Translator sub-tab (Requirement 8)
        self.translator_tab = self.curated_tab.view_translator
        # 4. Search Tab
        self.search_tab = SearchTab(self)
        # 5. All Results Tab
        self.all_results_tab = AllResultsTab(self)
        # 6. Help & Guide Tab
        self.help_tab = HelpTab(self)
        # 7. Settings Tab
        self.settings_tab = SettingsTab(self)

        # Add tabs in order
        self.tabs.addTab(self.library_tab, t("tab_library"))
        self.tabs.addTab(self.reader_tab, t("tab_reader"))
        self.tabs.addTab(self.curated_tab, t("tab_curated"))
        self.tabs.addTab(self.search_tab, t("tab_search"))
        self.tabs.addTab(self.all_results_tab, t("tab_results"))
        self.tabs.addTab(self.help_tab, t("tab_help"))
        self.tabs.addTab(self.settings_tab, t("tab_settings"))

        # ── Right Navigation Column (Collapsible with Toggle Arrow, Requirement 14) ──
        self.nav_column = QWidget(self)
        self.nav_column.setFixedWidth(168)
        self.nav_column.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        n_col_h = QHBoxLayout(self.nav_column)
        n_col_h.setContentsMargins(0, 0, 0, 0)
        n_col_h.setSpacing(0)

        self.btn_toggle_nav = QPushButton("▶")
        self.btn_toggle_nav.setFixedWidth(16)
        self.btn_toggle_nav.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_nav.setStyleSheet("QPushButton { background-color: #1e293b; color: #94a3b8; border: none; font-size: 10px; padding: 0px; } QPushButton:hover { background-color: #334155; color: #38bdf8; }")
        self.btn_toggle_nav.clicked.connect(self._toggle_nav_column)
        n_col_h.addWidget(self.btn_toggle_nav)

        self.nav_body = QWidget()
        nav_lay = QVBoxLayout(self.nav_body)
        nav_lay.setContentsMargins(2, 0, 0, 0)
        nav_lay.setSpacing(3)

        self.nav_scroll = QScrollArea(self.nav_column)
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.nav_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; } QScrollBar:vertical { width: 3px; background: transparent; } QScrollBar::handle:vertical { background: #334155; border-radius: 1px; }")
        self.nav_scroll.setWidget(self.nav_body)
        n_col_h.addWidget(self.nav_scroll)

        self.tab_buttons_group = QButtonGroup(self)
        self.tab_buttons_group.setExclusive(True)
        self.tab_buttons = []

        tab_defs = [
            (0, t("tab_library")),
            (1, t("tab_reader")),
            (2, t("tab_curated")),
            (3, t("tab_search")),
            (4, t("tab_results")),
            (5, t("tab_help")),
            (6, t("tab_settings")),
        ]

        for idx, text in tab_defs:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setFixedHeight(38)
            btn.setStyleSheet(
                "QPushButton { text-align: center; font-weight: bold; font-size: 12px; border-radius: 6px; padding: 4px; } "
                "QPushButton:checked { background-color: #2563eb; color: #ffffff; border-right: 3px solid #38bdf8; }"
            )
            self.tab_buttons_group.addButton(btn, idx)
            nav_lay.addWidget(btn)
            self.tab_buttons.append(btn)

        self.tab_buttons_group.idClicked.connect(lambda i: self.tabs.setCurrentIndex(i))

        # Mount Reader Toolbar in the space below the 8 main tabs (Requirement 3)
        self.reader_toolbar_box = self.reader_tab.get_toolbar_widget()
        nav_lay.addWidget(self.reader_toolbar_box)
        self.reader_toolbar_box.setVisible(False)

        nav_lay.addStretch(1)

        self.content_container.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.content_h = content_h
        self.content_h.addWidget(self.tabs, stretch=1)
        self.content_h.addWidget(self.nav_column)
        self._arrange_nav_and_tabs()

        v_layout.addWidget(self.content_container)
        self.setCentralWidget(central)

        # Handle tab switching to toggle reader toolbar and sync active button
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tab_buttons[0].setChecked(True)

        self.statusBar().setVisible(False)

        # Global text selection and copy enablement (Requirement 13)
        make_all_widgets_selectable(central)

        # First-run guide, shown once ever (settings flag).
        self._first_run_guide_checked = False
        QTimer.singleShot(600, self._maybe_show_first_run_guide)

    def _maybe_show_first_run_guide(self):
        if self._first_run_guide_checked:
            return
        self._first_run_guide_checked = True
        try:
            from .. import settings
            cfg = settings.load()
            if cfg.get("first_run_guide_shown"):
                return
            from .first_run_dialog import FirstRunDialog
            FirstRunDialog(self, refresh_cb=self.library_tab.refresh_library).exec()
            cfg = settings.load()
            cfg["first_run_guide_shown"] = True
            settings.save(cfg)
        except Exception:
            pass

    def closeEvent(self, event):
        if hasattr(self, "reader_tab") and hasattr(self.reader_tab, "_end_reading_session"):
            self.reader_tab._end_reading_session()
        if hasattr(self, "reader_tab") and hasattr(self.reader_tab, "pages_panel"):
            if hasattr(self.reader_tab.pages_panel, "closeEvent"):
                self.reader_tab.pages_panel.closeEvent(event)
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "nav_column") and hasattr(self, "tabs"):
            avail_w = max(400, self.width() - self.nav_column.width() - 16)
            self.tabs.setMaximumWidth(avail_w)
        from PyQt6.QtCore import QTimer
        if hasattr(self, "reader_tab") and hasattr(self.reader_tab, "restore_splitter_layout"):
            QTimer.singleShot(0, self.reader_tab.restore_splitter_layout)

    def _toggle_nav_column(self):
        """Toggle collapsible right navigation panel (Requirement 14)."""
        is_open = self.nav_body.isVisible()
        self.nav_body.setVisible(not is_open)
        if is_open:
            self.btn_toggle_nav.setText("◀" if is_rtl() else "▶")
            self.nav_column.setFixedWidth(16)
        else:
            self.btn_toggle_nav.setText("▶" if is_rtl() else "◀")
            self.nav_column.setFixedWidth(168)
        if hasattr(self, "nav_column") and hasattr(self, "tabs"):
            avail_w = max(400, self.width() - self.nav_column.width() - 16)
            self.tabs.setMaximumWidth(avail_w)
        from PyQt6.QtCore import QTimer
        if hasattr(self, "reader_tab") and hasattr(self.reader_tab, "restore_splitter_layout"):
            QTimer.singleShot(0, self.reader_tab.restore_splitter_layout)

    def _arrange_nav_and_tabs(self):
        """Keep navigation column fixed on the RIGHT while tab contents follow language direction (Point 7)."""
        rtl = is_rtl()
        self.tabs.setLayoutDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight)
        if hasattr(self, "reader_tab") and hasattr(self.reader_tab, "set_direction"):
            self.reader_tab.set_direction("rtl" if rtl else "ltr")

    def _on_tab_changed(self, idx: int):
        if 0 <= idx < len(self.tab_buttons):
            self.tab_buttons[idx].setChecked(True)
        if hasattr(self, "reader_toolbar_box"):
            self.reader_toolbar_box.setVisible(idx == 1)
        if hasattr(self, "nav_scroll"):
            self.nav_scroll.updateGeometry()

        # Seamlessly restore ReaderTab splitter geometry when returning from Settings or other tabs
        if idx == 1 and hasattr(self, "reader_tab") and hasattr(self.reader_tab, "restore_splitter_layout"):
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self.reader_tab.restore_splitter_layout)

    def open_in_reader(self, file_path: str, page_num: int = 1, highlight_text: str = None):
        """Switch to Reader tab and display book at page."""
        self.reader_tab.open_book_file(file_path, page_num=page_num, highlight_text=highlight_text)
        self.tabs.setCurrentIndex(1)
        self._on_tab_changed(1)

    def _on_jump_to_reader(self, book_id: int, rel_path: str, page_or_sec: str, quote: str):
        """Reliably jump to book in reader."""
        books_dir = common_paths.get_books_dir()
        target = None

        if rel_path:
            p = pathlib.Path(rel_path)
            if p.is_file():
                target = p
            elif (books_dir / p.name).is_file():
                target = books_dir / p.name
            elif (books_dir / p).is_file():
                target = books_dir / p

        if not target and book_id > 0:
            con = db.get_library_connection(readonly=True)
            row = con.execute("SELECT path FROM books WHERE id = ?", (book_id,)).fetchone()
            con.close()
            if row and row["path"]:
                p2 = pathlib.Path(row["path"])
                target = p2 if p2.is_file() else (books_dir / p2.name)

        if target and target.is_file():
            try:
                pg = int(page_or_sec)
            except Exception:
                pg = 1
            self.open_in_reader(str(target), page_num=pg, highlight_text=quote[:60] if quote else None)
        else:
            QMessageBox.warning(self, t("msg_error"), t("lib_no_book_selected"))

    def retranslate_all(self):
        """Dynamically update all texts when language changes (Requirement 1, 2, 7, 8, 9, 10, 12)."""
        self.setWindowTitle("Naskium")
        if hasattr(self, "lbl_attribution"):
            self.lbl_attribution.setText("Naskium")
        self.statusBar().showMessage(t("status_ready"))

        tab_names = [
            t("tab_library"),
            t("tab_reader"),
            t("tab_curated"),
            t("tab_search"),
            t("tab_results"),
            t("tab_help"),
            t("tab_settings"),
        ]
        for i, name in enumerate(tab_names):
            if i < len(self.tab_buttons):
                self.tab_buttons[i].setText(name)
            self.tabs.setTabText(i, name)

        # Retranslate subtabs in CuratedTab
        self.curated_tab.retranslate_ui()

        # Update all tabs with retranslate_ui
        for w in (self.library_tab, self.reader_tab, self.search_tab,
                  self.all_results_tab, self.translator_tab, self.help_tab, self.settings_tab):
            if hasattr(w, "retranslate_ui"):
                try:
                    w.retranslate_ui()
                except Exception:
                    pass

        self._arrange_nav_and_tabs()

        # Refresh selectable flags on any new widgets
        make_all_widgets_selectable(self.centralWidget())

    def apply_theme(self, theme_name: str):
        """Globally apply theme across all tabs, panels, and canvases (Requirement 6)."""
        app = QApplication.instance()
        if app:
            app.setStyleSheet(theme.qss(theme_name))

        is_amoled = theme_name == "black_amoled"
        is_dark = theme_name in ("black_amoled", "navy", "persian_blue")
        is_sepia = theme_name == "sepia"

        bg = "#000000" if is_amoled else ("#0f172a" if is_dark else ("#fcf8f0" if is_sepia else "#f8fafc"))
        panel_bg = "#000000" if is_amoled else ("#1e293b" if is_dark else ("#f4ebd9" if is_sepia else "#ffffff"))
        card_bg = "#000000" if is_amoled else ("#172033" if is_dark else ("#fffdfa" if is_sepia else "#ffffff"))
        txt = "#f8fafc" if is_dark else ("#452a13" if is_sepia else "#0f172a")
        border = "#2a2a2a" if is_amoled else ("#334155" if is_dark else ("#d5c2a3" if is_sepia else "#cbd5e1"))

        if hasattr(self, "reader_tab"):
            if hasattr(self.reader_tab, "tab_bar_box"):
                self.reader_tab.tab_bar_box.setStyleSheet(f"background-color: {panel_bg}; border-radius: 6px; border: 1px solid {border}; padding: 2px;")
            if hasattr(self.reader_tab, "pill_frame"):
                self.reader_tab.pill_frame.setStyleSheet(f"background-color: {panel_bg}; border: 1px solid {border}; border-radius: 18px; padding: 2px 8px;")
            if hasattr(self.reader_tab, "reader_toolbar_box"):
                self.reader_tab.reader_toolbar_box.setStyleSheet(f"background-color: {panel_bg}; border: 1px solid {border}; border-radius: 6px; padding: 2px;")
            self.reader_tab.ai_sidebar_container.setStyleSheet(f"background-color: {panel_bg}; border: 1px solid {border}; border-radius: 6px;")
            self.reader_tab.ai_browser.setStyleSheet(f"background-color: {card_bg}; color: {txt}; border: 1px solid {border}; border-radius: 4px; padding: 6px;")
            self.reader_tab.drawer_container.setStyleSheet(f"background-color: {panel_bg}; border: 1px solid {border}; border-radius: 6px;")
            self.reader_tab.icon_bar.setStyleSheet(f"background-color: {panel_bg}; border-right: 1px solid {border};")
            self.reader_tab.fixed_viewer.setStyleSheet(f"background-color: {bg}; border: none;")
            self.reader_tab.fixed_viewer.canvas.setStyleSheet("background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 4px;")
            self.reader_tab.secondary_viewer.setStyleSheet(f"background-color: {bg}; border: none;")
            self.reader_tab.secondary_viewer.canvas.setStyleSheet("background-color: #ffffff; color: #111827; border: 1px solid #cbd5e1; border-radius: 4px;")

            if hasattr(self.reader_tab, "flow_viewer") and getattr(self.reader_tab, "is_flow", False) and self.reader_tab.flow_viewer.isVisible():
                self.reader_tab.flow_viewer.set_typography(theme=theme_name)

        if hasattr(self, "library_tab"):
            lt = self.library_tab
            if hasattr(lt, "preview_box"):
                lt.preview_box.setStyleSheet(f"background-color: {panel_bg}; border: 1px solid {border}; border-radius: 6px;")
            if hasattr(lt, "lbl_preview_info"):
                lt.lbl_preview_info.setStyleSheet(
                    f"QTextBrowser {{ background: transparent; border: none; color: {txt}; font-size: 13px; line-height: 1.8; padding: 4px 8px; }}")
            if hasattr(lt, "desc_browser"):
                lt.desc_browser.setStyleSheet(
                    f"QTextBrowser {{ background-color: {card_bg}; color: {txt}; border: 1px solid {border}; border-radius: 4px; padding: 8px; font-size: 12px; line-height: 1.8; }}")
            if hasattr(lt, "lbl_cover_img"):
                lt.lbl_cover_img.setStyleSheet(f"background-color: {card_bg}; border: 1px solid {border}; border-radius: 6px;")
            if hasattr(lt, "lbl_desc_title"):
                lt.lbl_desc_title.setStyleSheet(f"font-weight: bold; color: {'#38bdf8' if is_dark else '#2563eb'}; font-size: 12px;")

        for attr in ("curated_tab", "research_desk", "desk_tab"):
            desk = getattr(self, attr, None)
            graph = getattr(desk, "view_graph", None) if desk else None
            if graph is not None and hasattr(graph, "set_theme"):
                graph.set_theme(theme_name)
        if hasattr(self, "translator_tab"):
            self.translator_tab.src_edit.setStyleSheet(f"background-color: {card_bg}; color: {txt}; font-size: 13px; line-height: 1.8; border: 1px solid {border}; border-radius: 6px;")
            self.translator_tab.tgt_edit.setStyleSheet(f"background-color: {card_bg}; color: {'#34d399' if is_dark else '#059669'}; font-size: 13px; line-height: 1.8; border: 1px solid {border}; border-radius: 6px;")

        if hasattr(self, "help_tab") and self.help_tab.isVisible():
            self.help_tab.browser.setStyleSheet(f"background-color: {card_bg}; color: {txt}; border: 1px solid {border}; border-radius: 8px; padding: 14px; font-size: 13px; line-height: 1.9;")
            self.help_tab.render_guide(theme_name)


def run():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("sadati.naskium.app.3.6")
        except Exception:
            pass

    from .. import settings
    cfg = settings.load()
    saved_lang = cfg.get("lang", "fa")
    set_lang(saved_lang)

    app = QApplication(sys.argv)
    app.setApplicationName("Naskium")
    app.setWindowIcon(get_icon())

    # Load and register all bundled world fonts (Vazirmatn, Traditional Arabic, Palatino)
    from PyQt6.QtGui import QFontDatabase
    fonts_dir = pathlib.Path(__file__).parent.parent / "assets" / "fonts"
    if fonts_dir.is_dir():
        for font_file in fonts_dir.glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(font_file))
        for font_file in fonts_dir.glob("*.otf"):
            QFontDatabase.addApplicationFont(str(font_file))

    app.setFont(QFont("Vazirmatn", 11))

    current_theme = cfg.get("theme") or "black_amoled"
    app.setStyleSheet(theme.qss(current_theme))

    win = MainWindow()
    win.apply_theme(current_theme)
    win.show()
    sys.exit(app.exec())


main = run
__all__ = ["MainWindow", "run", "main"]
