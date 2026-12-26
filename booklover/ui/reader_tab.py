"""Reader Agent Tab for Naskium with Oxna-Grade Vertical Sidebar,
Page Thumbnails & Editing Actions, Additions Drawer (افزوده‌ها), Snapshot Tools,
Right-Click Underline/Annotate/Comments with Undo, Save/Print, Dual-Book Simultaneous Reading,
and Dark/Light Reading Mode.
"""
import html as _html
import os
import pathlib
import re
import subprocess
import time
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
from ..core.reading_sessions import pages_delta, record_session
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


from .reader_ai import ReaderAiMixin
from .reader_snapshot import ReaderSnapshotMixin
from .reader_tts import OcrTaskWorker, ReaderTtsOcrMixin


class ReaderTab(ReaderAiMixin, ReaderSnapshotMixin, ReaderTtsOcrMixin, QWidget):
    """The Reader Agent Tab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_book_id: int = 0
        self.current_book_title: str = "No Book Loaded"
        self.current_author: str = ""
        self.current_volume: str = "1"
        self.current_page: int = 1
        self.total_pages: int = 1
        self.current_direction: str = "rtl"
        self.file_path: str = ""
        self.is_flow: bool = False
        self._popup: Optional[InTextSelectionDialog] = None
        self._ocr_worker: Optional[OcrTaskWorker] = None
        self.active_side_tool: Optional[str] = None
        self.is_split_active: bool = False
        self.open_books: List[Dict[str, Any]] = []
        self.focus_mode: bool = False
        self.annotation_undo_stack: List[int] = []
        # Page-cited AI session: Q&A records for Research Pack export,
        # and the latest sources by id for citation-link jumps.
        self.ai_session_qas: List[Dict[str, Any]] = []
        # Reading-session accounting for real time/speed stats.
        self._session_key = None
        self._session_started = None
        self._session_pages = 0
        self._session_last_page = None
        self._session_title = ""
        self._session_total = None
        self._ai_sources_by_id: Dict[str, Dict[str, Any]] = {}

        self._init_ui()
        self.retranslate_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(4)

        # ── 1. Top Browser-Style Book Tabs (Oxna-style, Requirement 18 & Point 9) ──
        self.tab_bar_box = QFrame(self)
        self.tab_bar_box.setFixedHeight(30)
        self.tab_bar_box.setStyleSheet("background: transparent; border: none; margin: 0px; padding: 0px;")
        tb_layout = QHBoxLayout(self.tab_bar_box)
        tb_layout.setContentsMargins(2, 0, 2, 0)
        tb_layout.setSpacing(4)

        self.book_tab_bar = BookTabBar(self)
        self.book_tab_bar.setTabsClosable(False)
        self.book_tab_bar.setMovable(True)
        self.book_tab_bar.setExpanding(True)
        self.book_tab_bar.setFixedHeight(28)
        self.book_tab_bar.setStyleSheet("""
        QTabBar {
            background: transparent;
            border: none;
            qproperty-drawBase: 0;
        }
        QTabBar::tab {
            background-color: #1e293b;
            color: #94a3b8;
            border: 1px solid #334155;
            border-bottom: none;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            padding-top: 0px;
            padding-bottom: 7px;
            padding-left: 10px;
            padding-right: 10px;
            height: 26px;
            font-size: 11px;
            font-weight: 600;
            min-width: 140px;
        }
        QTabBar::tab:selected {
            background-color: #0f172a;
            color: #38bdf8;
            border-top: 2px solid #38bdf8;
            border-left: 1px solid #475569;
            border-right: 1px solid #475569;
        }
        QTabBar::tab:hover:!selected {
            background-color: #334155;
            color: #f1f5f9;
        }
        """)
        self.book_tab_bar.tabCloseRequested.connect(self._on_book_tab_close_requested)
        self.book_tab_bar.currentChanged.connect(self._on_book_tab_switched)
        tb_layout.addWidget(self.book_tab_bar, stretch=1)

        self.btn_new_book_tab = QPushButton("+")
        self.btn_new_book_tab.setToolTip(t("tip_open_new_tab"))
        self.btn_new_book_tab.setFixedSize(22, 22)
        self.btn_new_book_tab.setStyleSheet("QPushButton { font-weight: bold; font-size: 13px; border-radius: 4px; background: #1e293b; color: #38bdf8; border: 1px solid #334155; padding: 0px; } QPushButton:hover { background: #2563eb; color: white; }")
        self.btn_new_book_tab.clicked.connect(self._on_browse_book)
        tb_layout.addWidget(self.btn_new_book_tab)

        main_layout.addWidget(self.tab_bar_box)

        # ── 2. Dedicated Reader Tool Panel (Mounted in Right Nav Column, below main tabs - Points 7 & 8) ──
        self.reader_toolbar_box = QFrame()
        self.reader_toolbar_box.setStyleSheet("""
            QFrame {
                background-color: #171c26;
                border: 1px solid #2d3748;
                border-radius: 6px;
                padding: 3px;
            }
            QPushButton {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #334155;
                border-radius: 4px;
                font-size: 11px;
                font-weight: 600;
                height: 28px;
                padding: 4px 6px;
                text-align: center;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38bdf8;
                color: #38bdf8;
            }
            QPushButton:checked {
                background-color: #0284c7;
                color: #ffffff;
                border-color: #38bdf8;
            }
            QPushButton::menu-indicator {
                image: none;
                width: 0px;
            }
        """)
        rt_lay = QVBoxLayout(self.reader_toolbar_box)
        rt_lay.setContentsMargins(3, 4, 3, 4)
        rt_lay.setSpacing(2)

        # 1. Open Book
        self.btn_open = QPushButton(t("btn_open_book"))
        self.btn_open.clicked.connect(self._on_browse_book)
        rt_lay.addWidget(self.btn_open)

        # 2. Dual Read
        dual_title = "مطالعه همزمان" if get_lang()=="fa" else ("Dual Read" if get_lang()=="en" else "قراءة متزامنة")
        self.btn_dual_read = QPushButton(dual_title)
        dual_menu = QMenu(self.btn_dual_read)
        side_txt = "کنار هم" if get_lang()=="fa" else ("جنباً إلى جنب" if get_lang()=="ar" else "Side by Side")
        above_txt = "بالا و پایین" if get_lang()=="fa" else ("واحداً فوق الآخر" if get_lang()=="ar" else "One Above the Other")
        single_txt = "نمای تکی" if get_lang()=="fa" else ("عرض مفرد" if get_lang()=="ar" else "Single View")

        self.act_dual_side = dual_menu.addAction(side_txt)
        self.act_dual_side.triggered.connect(lambda: self._add_second_book(orientation="horizontal"))
        self.act_dual_above = dual_menu.addAction(above_txt)
        self.act_dual_above.triggered.connect(lambda: self._add_second_book(orientation="vertical"))
        self.btn_dual_read.setMenu(dual_menu)
        rt_lay.addWidget(self.btn_dual_read)

        # 3. Save Book
        self.btn_save_book = QPushButton(t("btn_save_book"))
        self.btn_save_book.clicked.connect(self._save_book_changes)
        rt_lay.addWidget(self.btn_save_book)

        # 4. Print Book
        self.btn_print_book = QPushButton(t("btn_print_book"))
        self.btn_print_book.clicked.connect(self._open_print_dialog)
        rt_lay.addWidget(self.btn_print_book)

        # 5. Split View
        split_title = "نمای دوگانه" if get_lang()=="fa" else ("Split View" if get_lang()=="en" else "عرض مزدوج")
        self.btn_split_view = QPushButton(split_title)
        split_menu = QMenu(self.btn_split_view)
        self.act_split_h = split_menu.addAction(side_txt)
        self.act_split_h.triggered.connect(lambda: self._set_split_mode("side_by_side"))
        self.act_split_v = split_menu.addAction(above_txt)
        self.act_split_v.triggered.connect(lambda: self._set_split_mode("one_above_other"))
        self.act_split_single = split_menu.addAction(single_txt)
        self.act_split_single.triggered.connect(lambda: self._set_split_mode("single"))
        self.btn_split_view.setMenu(split_menu)
        rt_lay.addWidget(self.btn_split_view)

        # 6. Direction Buttons: RTL and LTR stacked separately
        dir_btn_style = """
            QPushButton {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #334155;
                color: #ffffff;
            }
            QPushButton:checked {
                background-color: #2563eb;
                color: #ffffff;
                border: 1px solid #38bdf8;
            }
        """
        self.btn_rtl = QPushButton(t("btn_rtl"))
        self.btn_rtl.setCheckable(True)
        self.btn_rtl.setStyleSheet(dir_btn_style)
        self.btn_rtl.clicked.connect(lambda: self.set_direction("rtl"))
        rt_lay.addWidget(self.btn_rtl)

        self.btn_ltr = QPushButton(t("btn_ltr"))
        self.btn_ltr.setCheckable(True)
        self.btn_ltr.setStyleSheet(dir_btn_style)
        self.btn_ltr.clicked.connect(lambda: self.set_direction("ltr"))
        rt_lay.addWidget(self.btn_ltr)

        self.dir_group = QButtonGroup(self)
        self.dir_group.setExclusive(True)
        self.dir_group.addButton(self.btn_rtl)
        self.dir_group.addButton(self.btn_ltr)
        self.btn_rtl.setChecked(True)

        # 7. Listen (TTS)
        self.btn_tts = QPushButton(t("btn_listen_single"))
        self.btn_tts.clicked.connect(self._read_aloud_native)
        rt_lay.addWidget(self.btn_tts)

        # 8. OCR
        self.btn_ocr = QPushButton(t("btn_ocr_single"))
        self.btn_ocr.clicked.connect(self._ocr_current_page_unified)
        rt_lay.addWidget(self.btn_ocr)

        # 9. Toggle AI Sidebar Button (Default Closed, Requirement 5)
        self.btn_toggle_sidebar = QPushButton(t("btn_ai_single"))
        self.btn_toggle_sidebar.setCheckable(True)
        self.btn_toggle_sidebar.setChecked(False)
        self.btn_toggle_sidebar.clicked.connect(self._toggle_ai_sidebar)
        rt_lay.addWidget(self.btn_toggle_sidebar)

        # ── 3. Central Reading Area with Vertical Icon Sidebar (Requirement 7 & 14) ──
        self.content_hbox = QHBoxLayout()
        self.content_hbox.setContentsMargins(0, 0, 0, 0)
        self.content_hbox.setSpacing(2)

        # Oxna-style Vertical Icon Bar with Collapsible Arrow (Requirement 10)
        self.icon_bar_container = QWidget(self)
        ib_h = QHBoxLayout(self.icon_bar_container)
        ib_h.setContentsMargins(0, 0, 0, 0)
        ib_h.setSpacing(0)

        self.btn_toggle_icon_bar = QPushButton("◀" if is_rtl() else "▶")
        self.btn_toggle_icon_bar.setFixedWidth(14)
        self.btn_toggle_icon_bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_icon_bar.setStyleSheet("QPushButton { background-color: #1e293b; color: #94a3b8; border: none; font-size: 9px; padding: 0px; } QPushButton:hover { background-color: #334155; color: #38bdf8; }")
        self.btn_toggle_icon_bar.clicked.connect(self._toggle_icon_bar)
        ib_h.addWidget(self.btn_toggle_icon_bar)

        self.icon_bar = VerticalIconBar(self.icon_bar_container)
        self.icon_bar.toolSelected.connect(self._on_side_tool_selected)
        ib_h.addWidget(self.icon_bar)

        # Side Panels Container (Drawer - Stable Fixed Width, Requirement 9 & Point 5)
        self.drawer_container = QFrame(self)
        self.drawer_container.setFixedWidth(250)
        d_layout = QVBoxLayout(self.drawer_container)
        d_layout.setContentsMargins(4, 4, 4, 4)

        # Pages Panel (Requirement 15)
        self.pages_panel = PagesPanel(self)
        self.pages_panel.pageSelected.connect(self._goto_page)
        self.pages_panel.pageActionRequested.connect(self._handle_page_action)
        d_layout.addWidget(self.pages_panel)

        # Additions Panel (افزوده‌ها - Requirement 14)
        self.additions_panel = AdditionsPanel(self)
        self.additions_panel.jumpRequested.connect(self._on_addition_jump)
        self.additions_panel.itemDeleted.connect(self._on_addition_item_deleted)
        d_layout.addWidget(self.additions_panel)
        self.additions_panel.setVisible(False)

        self.drawer_container.setVisible(False)

        # Primary Reading View Splitter (for Split-View, Requirement 20)
        self.reading_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.reading_splitter.setHandleWidth(6)
        self.reading_splitter.setMinimumWidth(450)
        self.reading_splitter.setCollapsible(0, False)

        # Primary View Container (with overlay floating pill - Requirement 5)
        self.primary_container = OverlayContainer(self)
        self.primary_container.setMinimumWidth(450)
        p_vbox = QVBoxLayout(self.primary_container)
        p_vbox.setContentsMargins(0, 0, 0, 0)
        p_vbox.setSpacing(0)

        # Fixed PyMuPDF viewer 1
        self.fixed_viewer = ScrollablePageViewer(self)
        self.fixed_viewer.pageScrolled.connect(self._on_page_scrolled)
        self.fixed_viewer.textSelected.connect(self._on_text_selected)
        self.fixed_viewer.contextMenuRequested.connect(self._on_text_selected)
        self.fixed_viewer.areaSnapshotCaptured.connect(self._on_snapshot_captured)
        self.fixed_viewer.canvas.pinClicked.connect(self._on_pin_clicked)

        # Flow HTML viewer
        self.flow_viewer = FlowReaderWidget(self)
        self.flow_viewer.textSelected.connect(self._on_text_selected)
        self.flow_viewer.selectionAction.connect(self._on_selection_action)
        self.flow_viewer.sectionChanged.connect(self._on_flow_section_changed)
        self.flow_viewer.pageChanged.connect(self._on_flow_page_changed)

        p_vbox.addWidget(self.fixed_viewer)
        p_vbox.addWidget(self.flow_viewer)
        self.flow_viewer.setVisible(False)

        # Oxna-style Floating Bottom Pill Toolbar as a True Canvas Overlay (Requirement 5)
        self.pill_frame = QFrame(self.primary_container)
        self.primary_container.overlay_widget = self.pill_frame
        self.pill_frame.setStyleSheet("""
        QFrame {
            background-color: rgba(15, 23, 42, 0.90);
            border: 1px solid rgba(71, 85, 105, 0.7);
            border-radius: 17px;
            padding: 2px 10px;
        }
        QPushButton {
            background: transparent;
            color: #f8fafc;
            border: none;
            font-weight: bold;
            font-size: 11px;
            padding: 2px 6px;
        }
        QPushButton:hover {
            background-color: rgba(51, 65, 85, 0.9);
            border-radius: 6px;
            color: #38bdf8;
        }
        QLabel {
            color: #cbd5e1;
            font-size: 11px;
            font-weight: bold;
        }
        """)
        pl = QHBoxLayout(self.pill_frame)
        pl.setContentsMargins(6, 2, 6, 2)
        pl.setSpacing(6)

        self.btn_pill_zoom_out = QPushButton("−")
        self.btn_pill_zoom_out.setToolTip(t("tip_zoom_out"))
        self.btn_pill_zoom_out.clicked.connect(self._on_zoom_out)
        self.lbl_pill_zoom = QLabel("100%")
        self.btn_pill_zoom_in = QPushButton("+")
        self.btn_pill_zoom_in.setToolTip(t("tip_zoom_in"))
        self.btn_pill_zoom_in.clicked.connect(self._on_zoom_in)
        pl.addWidget(self.btn_pill_zoom_out)
        pl.addWidget(self.lbl_pill_zoom)
        pl.addWidget(self.btn_pill_zoom_in)

        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.VLine)
        sep1.setStyleSheet("color: #475569;")
        pl.addWidget(sep1)

        self.btn_pill_fit_w = QPushButton(t("pill_fit_width"))
        self.btn_pill_fit_w.setToolTip(t("tip_fit_width"))
        self.btn_pill_fit_w.clicked.connect(self._on_fit_width)
        self.btn_pill_fit_h = QPushButton(t("pill_fit_height"))
        self.btn_pill_fit_h.setToolTip(t("tip_fit_height"))
        self.btn_pill_fit_h.clicked.connect(self._on_fit_height)
        pl.addWidget(self.btn_pill_fit_w)
        pl.addWidget(self.btn_pill_fit_h)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.VLine)
        sep2.setStyleSheet("color: #475569;")
        pl.addWidget(sep2)

        # Interactive Page Number Input & Jump Box (Point 9)
        self.in_pill_page = QLineEdit("1")
        self.in_pill_page.setFixedWidth(40)
        self.in_pill_page.setFixedHeight(22)
        self.in_pill_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.in_pill_page.setToolTip(t("tip_page_number"))
        self.in_pill_page.setStyleSheet("""
            QLineEdit {
                background: rgba(30, 41, 59, 0.95);
                color: #38bdf8;
                border: 1px solid #475569;
                border-radius: 4px;
                font-weight: bold;
                font-size: 11px;
                padding: 1px;
            }
            QLineEdit:focus {
                border: 1px solid #38bdf8;
                background-color: #0f172a;
            }
        """)
        self.in_pill_page.returnPressed.connect(self._on_pill_page_jump)

        self.lbl_pill_total = QLabel("/ 1")
        self.lbl_pill_total.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold;")
        self.lbl_pill_page = self.lbl_pill_total  # compatibility alias

        self.btn_pill_prev = QPushButton("▲")
        self.btn_pill_prev.setToolTip(t("tip_prev_page"))
        self.btn_pill_prev.clicked.connect(self._on_prev)
        self.btn_pill_next = QPushButton("▼")
        self.btn_pill_next.setToolTip(t("tip_next_page"))
        self.btn_pill_next.clicked.connect(self._on_next)
        pl.addWidget(self.in_pill_page)
        pl.addWidget(self.lbl_pill_total)
        pl.addWidget(self.btn_pill_prev)
        pl.addWidget(self.btn_pill_next)

        sep3 = QFrame()
        sep3.setFrameShape(QFrame.Shape.VLine)
        sep3.setStyleSheet("color: #475569;")
        pl.addWidget(sep3)

        self.btn_focus_mode = QPushButton(t("pill_focus"))
        self.btn_focus_mode.setToolTip(t("tip_focus_mode"))
        self.btn_focus_mode.setStyleSheet("color: #38bdf8; font-weight: bold;")
        self.btn_focus_mode.clicked.connect(self.toggle_focus_mode)
        pl.addWidget(self.btn_focus_mode)

        # Secondary Viewer Container with Close Button (Requirement 4 & 20)
        self.secondary_container = QWidget(self)
        sec_lay = QVBoxLayout(self.secondary_container)
        sec_lay.setContentsMargins(0, 0, 0, 0)
        sec_lay.setSpacing(2)

        sec_header = QFrame(self.secondary_container)
        sec_h_lay = QHBoxLayout(sec_header)
        sec_h_lay.setContentsMargins(8, 2, 8, 2)
        self.lbl_secondary_title = QLabel("-")
        self.lbl_secondary_title.setStyleSheet("font-weight: bold; color: #38bdf8; font-size: 12px;")
        sec_h_lay.addWidget(self.lbl_secondary_title, stretch=1)

        self.btn_close_sec = QPushButton("X")
        self.btn_close_sec.setToolTip(t("tip_close_second"))
        self.btn_close_sec.setFixedSize(26, 22)
        self.btn_close_sec.setStyleSheet("QPushButton { font-weight: bold; color: #ef4444; background: transparent; border: 1px solid #ef4444; border-radius: 4px; padding: 0px; } QPushButton:hover { background-color: #ef4444; color: white; }")
        self.btn_close_sec.clicked.connect(self.close_secondary_book)
        sec_h_lay.addWidget(self.btn_close_sec)
        sec_lay.addWidget(sec_header)

        self.secondary_viewer = ScrollablePageViewer(self)
        self.secondary_viewer.pageScrolled.connect(lambda p: None)
        sec_lay.addWidget(self.secondary_viewer)
        self.secondary_container.setVisible(False)

        # Splitter holds EXACTLY 2 children: primary and secondary (Requirement 1, 2, 9)
        self.reading_splitter.addWidget(self.primary_container)
        self.reading_splitter.addWidget(self.secondary_container)

        # Reader AI Sidebar (Resizable, Requirement 9, default closed as per Requirement 5)
        self.ai_sidebar_container = self._create_ai_sidebar()
        self.ai_sidebar_container.setMinimumWidth(260)
        self.ai_sidebar_container.setMaximumWidth(800)
        self.ai_sidebar_container.setVisible(False)

        # Main Layout Splitter
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.main_splitter.setHandleWidth(6)
        self._arrange_layout("rtl")

        main_layout.addWidget(self.main_splitter, stretch=1)

    def get_toolbar_widget(self) -> QWidget:
        """Returns the dedicated reader toolbar frame to mount below tabs in right nav bar."""
        return self.reader_toolbar_box

    def retranslate_ui(self):
        """Monolingual updates for Reader tab matching active language (Requirement 4)."""
        self.btn_open.setText(t("btn_open_book"))
        if hasattr(self, "btn_pill_fit_w"):
            self.btn_pill_fit_w.setText(t("pill_fit_width")); self.btn_pill_fit_w.setToolTip(t("tip_fit_width"))
            self.btn_pill_fit_h.setText(t("pill_fit_height")); self.btn_pill_fit_h.setToolTip(t("tip_fit_height"))
            self.btn_focus_mode.setText(t("pill_exit_focus") if getattr(self, "focus_mode", False) else t("pill_focus"))
            self.btn_focus_mode.setToolTip(t("tip_focus_mode"))
            self.btn_pill_zoom_out.setToolTip(t("tip_zoom_out")); self.btn_pill_zoom_in.setToolTip(t("tip_zoom_in"))
            self.btn_pill_prev.setToolTip(t("tip_prev_page")); self.btn_pill_next.setToolTip(t("tip_next_page"))
            self.in_pill_page.setToolTip(t("tip_page_number"))

        lang = get_lang()
        if lang == "fa":
            txt_side = "کنار هم"
            txt_above = "بالا و پایین"
            txt_single = "نمای تکی"
            dual_title = "مطالعه همزمان"
            split_title = "نمای دوگانه"
        elif lang == "ar":
            txt_side = "جنباً إلى جنب"
            txt_above = "واحداً فوق الآخر"
            txt_single = "عرض مفرد"
            dual_title = "قراءة متزامنة"
            split_title = "عرض مزدوج"
        else:
            txt_side = "Side by Side"
            txt_above = "One Above the Other"
            txt_single = "Single View"
            dual_title = "Dual Read"
            split_title = "Split View"

        self.btn_dual_read.setText(dual_title)
        self.act_dual_side.setText(txt_side)
        self.act_dual_above.setText(txt_above)

        self.btn_save_book.setText(t("btn_save"))
        self.btn_print_book.setText(t("btn_print_book"))

        self.btn_split_view.setText(split_title)
        self.act_split_h.setText(txt_side)
        self.act_split_v.setText(txt_above)
        self.act_split_single.setText(txt_single)

        if hasattr(self, "btn_rtl"):
            self.btn_rtl.setText(t("btn_rtl"))
        if hasattr(self, "btn_ltr"):
            self.btn_ltr.setText(t("btn_ltr"))
        self.btn_tts.setText(t("btn_listen_single"))
        self.btn_ocr.setText(t("btn_ocr_single"))
        self.btn_toggle_sidebar.setText(t("btn_ai_single"))

        self.radio_this_book.setText(t("radio_this_book"))
        self.radio_multi_books.setText(t("radio_multi_books"))
        self.radio_all_books.setText(t("radio_global"))
        if not self.selected_ai_book_ids:
            self.btn_ai_pick_multi.setText("انتخاب چند کتاب" if lang=="fa" else ("Select Books" if lang=="en" else "تحديد كتب"))
        else:
            cnt = len(self.selected_ai_book_ids)
            lbl = f"({cnt} کتاب انتخاب شد)" if lang=="fa" else (f"({cnt} books selected)" if lang=="en" else f"({cnt} كتب محددة)")
            self.btn_ai_pick_multi.setText(lbl)
        self.btn_send_ai.setText(t("btn_send"))
        if hasattr(self, "btn_research_pack"):
            self.btn_research_pack.setText(t("btn_research_pack"))
            self.btn_research_pack.setToolTip(t("tip_research_pack"))
        self.ai_input.setPlaceholderText(t("ai_input_placeholder"))
        self.lbl_ai_header.setText(t("btn_ai_single"))
        self.btn_clear_chat.setText(t("lib_btn_refresh"))
        if hasattr(self, "lbl_ai_status"):
            self.lbl_ai_status.setText(t("status_ready"))

        self.icon_bar.retranslate_ui()
        self.pages_panel.retranslate_ui()
        self.additions_panel.retranslate_ui()
        self._update_tab_buttons()

        self._update_header()
        self._refresh_additions_drawer()
        self._arrange_layout()

    def _apply_splitter_sizes(
        self,
        ai_w: Optional[int] = None,
        read_w: Optional[int] = None,
        dr_w: Optional[int] = None,
        ib_w: Optional[int] = None,
    ):
        """Safely and deterministically apply main_splitter pane sizes by matching widget instances."""
        if not hasattr(self, "main_splitter"):
            return

        splitter_w = self.main_splitter.width()
        if splitter_w > 400:
            tot_w = splitter_w
        else:
            mw = self.window()
            nav_w = mw.nav_column.width() if hasattr(mw, "nav_column") and mw.nav_column.isVisible() else 0
            tot_w = max(800, mw.width() - nav_w - 20)

        if ai_w is None:
            ai_w = 260 if getattr(self, "ai_sidebar_container", None) and self.ai_sidebar_container.isVisible() else 0
        if dr_w is None:
            dr_w = 250 if getattr(self, "drawer_container", None) and self.drawer_container.isVisible() else 0
        if ib_w is None:
            ib_w = 96 if getattr(self, "icon_bar", None) and self.icon_bar.isVisible() else 16
        if read_w is None:
            read_w = max(400, tot_w - ai_w - dr_w - ib_w)

        widgets = [self.main_splitter.widget(i) for i in range(self.main_splitter.count())]
        target_sizes = []
        for i, w in enumerate(widgets):
            if w == self.ai_sidebar_container:
                target_sizes.append(ai_w)
                self.main_splitter.setStretchFactor(i, 0)
            elif w == self.reading_splitter:
                target_sizes.append(read_w)
                self.main_splitter.setStretchFactor(i, 1)
            elif w == self.drawer_container:
                target_sizes.append(dr_w)
                self.main_splitter.setStretchFactor(i, 0)
            elif w == self.icon_bar_container:
                target_sizes.append(ib_w)
                self.main_splitter.setStretchFactor(i, 0)
            else:
                target_sizes.append(0)
                self.main_splitter.setStretchFactor(i, 0)

        if len(target_sizes) == self.main_splitter.count():
            self.main_splitter.setSizes(target_sizes)

        if hasattr(self, "reading_splitter"):
            self.reading_splitter.setStretchFactor(0, 1)
            self.reading_splitter.setStretchFactor(1, 0)
            if not getattr(self, "is_split_active", False) and not self.secondary_container.isVisible():
                self.reading_splitter.setSizes([read_w, 0])

        if hasattr(self, "primary_container") and hasattr(self.primary_container, "reposition_overlay"):
            self.primary_container.reposition_overlay()

    def restore_splitter_layout(self):
        """Restore proper reader proportions whenever window, settings, or nav bar resizes."""
        self._apply_splitter_sizes()

    def set_direction(self, direction: str):
        """Set book content text direction (RTL or LTR) without shifting fixed sidebars (Requirements 4 & 6)."""
        self.current_direction = direction
        if hasattr(self, "btn_rtl"):
            self.btn_rtl.blockSignals(True)
            self.btn_rtl.setChecked(direction == "rtl")
            self.btn_rtl.blockSignals(False)
        if hasattr(self, "btn_ltr"):
            self.btn_ltr.blockSignals(True)
            self.btn_ltr.setChecked(direction == "ltr")
            self.btn_ltr.blockSignals(False)

        if self.is_flow and hasattr(self, "flow_viewer"):
            self.flow_viewer.set_typography(direction=direction)
        elif hasattr(self, "fixed_viewer"):
            self.fixed_viewer.set_direction(direction)

        if hasattr(self, "secondary_viewer") and getattr(self, "is_split_active", False):
            self.secondary_viewer.set_direction(direction)

        if hasattr(self, "pages_panel"):
            self.pages_panel.setLayoutDirection(Qt.LayoutDirection.RightToLeft if direction == "rtl" else Qt.LayoutDirection.LeftToRight)
        self._arrange_layout()

    def _arrange_layout(self, direction: str = None):
        """Vertical menu side follows the BOOK language, in every format:
        RTL book (fa/ar) -> icon bar & drawer visual RIGHT, AI LEFT;
        LTR book (en/...) -> icon bar & drawer visual LEFT, AI RIGHT.
        The splitter is pinned LTR so insert order == visual order,
        whatever the window/book direction is."""
        if not hasattr(self, "main_splitter"):
            return
        rtl_ui = (direction or getattr(self, "current_direction", "rtl")) == "rtl"
        self.main_splitter.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        if rtl_ui:
            desired = [self.ai_sidebar_container, self.reading_splitter,
                       self.drawer_container, self.icon_bar_container]
        else:
            desired = [self.icon_bar_container, self.drawer_container,
                       self.reading_splitter, self.ai_sidebar_container]
        for i, w in enumerate(desired):
            self.main_splitter.insertWidget(i, w)
        for i, w in enumerate(desired):
            if w == self.reading_splitter:
                self.main_splitter.setCollapsible(i, False)
                self.main_splitter.setStretchFactor(i, 1)
            elif w == self.icon_bar_container:
                self.main_splitter.setCollapsible(i, False)
                self.main_splitter.setStretchFactor(i, 0)
            else:
                self.main_splitter.setCollapsible(i, True)
                self.main_splitter.setStretchFactor(i, 0)
        self._apply_splitter_sizes()

    def _toggle_direction(self):
        """Toggle text direction between RTL and LTR."""
        new_dir = "ltr" if self.current_direction == "rtl" else "rtl"
        self.set_direction(new_dir)

    def _toggle_icon_bar(self):
        """Toggle collapsible vertical icon bar without leaving dead space (Requirement 6)."""
        is_open = self.icon_bar.isVisible()
        is_rtl_lang = get_lang() in ("fa", "ar")
        if is_open:
            self.icon_bar.setVisible(False)
            self.drawer_container.setVisible(False)
            for btn in self.icon_bar.btn_group.buttons():
                btn.setChecked(False)
            self.icon_bar_container.setMaximumWidth(16)
            self.icon_bar_container.setFixedWidth(16)
            self.btn_toggle_icon_bar.setText("▶" if is_rtl_lang else "◀")
            self._apply_splitter_sizes(ib_w=16, dr_w=0)
        else:
            self.icon_bar_container.setMaximumWidth(96)
            self.icon_bar_container.setFixedWidth(96)
            self.icon_bar.setVisible(True)
            self.btn_toggle_icon_bar.setText("◀" if is_rtl_lang else "▶")
            dr_w = 250 if self.active_side_tool and self.drawer_container.isVisible() else 0
            self._apply_splitter_sizes(ib_w=96, dr_w=dr_w)

    def _update_tab_buttons(self):
        """Place minimal sleek close button at visual TOP RIGHT of each tab (Requirement 4)."""
        is_rtl_lang = get_lang() in ("fa", "ar")
        close_pos = QTabBar.ButtonPosition.RightSide

        for i in range(self.book_tab_bar.count()):
            for p in (QTabBar.ButtonPosition.LeftSide, QTabBar.ButtonPosition.RightSide):
                old = self.book_tab_bar.tabButton(i, p)
                if old:
                    self.book_tab_bar.setTabButton(i, p, None)
                    old.deleteLater()

            btn = QPushButton("\u00d7", self.book_tab_bar)
            btn.setFixedSize(16, 16)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(t("tip_close_tab"))
            btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(51, 65, 85, 0.45);
                    color: #cbd5e1;
                    border: none;
                    border-radius: 7px;
                    font-size: 12px;
                    font-weight: bold;
                    padding: 0px;
                    margin: 0px;
                }
                QPushButton:hover {
                    background-color: #ef4444;
                    color: #ffffff;
                }
            """)
            btn.clicked.connect(lambda _, idx=i: self._on_book_tab_close_requested(idx))
            self.book_tab_bar.setTabButton(i, close_pos, btn)
            r = self.book_tab_bar.tabRect(i)
            btn.move(r.right() - 17, r.top() + 2)

    def _on_side_tool_selected(self, tool_name: str):
        """Handle sidebar tool selection with fixed-width drawer and toggle-on-second-click (Point 5)."""
        if tool_name == "close":
            self.drawer_container.setVisible(False)
            self.active_side_tool = None
            self._apply_splitter_sizes(dr_w=0)
            return

        if self.active_side_tool == tool_name and self.drawer_container.isVisible():
            self.drawer_container.setVisible(False)
            self.active_side_tool = None
            for btn in self.icon_bar.btn_group.buttons():
                btn.setChecked(False)
            self._apply_splitter_sizes(dr_w=0)
            return

        if tool_name == "snapshot":
            self.drawer_container.setVisible(False)
            self.active_side_tool = None
            self._apply_splitter_sizes(dr_w=0)
            self._show_snapshot_menu()
            return

        self.active_side_tool = tool_name
        self.drawer_container.setVisible(True)
        self.drawer_container.setFixedWidth(250)

        if tool_name == "toc":
            self.pages_panel.setVisible(True)
            self.additions_panel.setVisible(False)
            self.pages_panel.tabs.setCurrentIndex(1)
        elif tool_name == "additions":
            self.pages_panel.setVisible(False)
            self.additions_panel.setVisible(True)
            self._refresh_additions_drawer()

        self._apply_splitter_sizes(dr_w=250)

    def _set_reader_mode(self, mode: str):
        """Switch Reader background between Dark and Light (Requirement 13)."""
        if mode == "dark":
            bg = "#0f172a"
            card_bg = "#1e293b"
            txt_color = "#e2e8f0"
        else:
            bg = "#f1f5f9"
            card_bg = "#ffffff"
            txt_color = "#0f172a"

        self.fixed_viewer.setStyleSheet(f"background-color: {bg}; border: none;")
        self.fixed_viewer.canvas.setStyleSheet(f"background-color: {card_bg}; border: 1px solid #334155; border-radius: 4px;")
        self.secondary_viewer.setStyleSheet(f"background-color: {bg}; border: none;")
        self.secondary_viewer.canvas.setStyleSheet(f"background-color: {card_bg}; border: 1px solid #334155; border-radius: 4px;")
        if hasattr(self.flow_viewer, "browser"):
            self.flow_viewer.browser.setStyleSheet(f"background-color: {card_bg}; color: {txt_color}; font-size: 14px; line-height: 1.8;")

    def _add_second_book(self, orientation: str = "horizontal"):
        """Simultaneous Dual Book Reading with Side-by-Side or Above-and-Below layout (Requirement 2 & 10)."""
        path, _ = QFileDialog.getOpenFileName(
            self, t("btn_dual_read"), str(get_books_dir()),
            "Books (*.pdf *.epub *.mobi *.docx *.txt *.md *.bok *.djvu);;All (*.*)"
        )
        if path:
            target = resolve_book_file(path)
            actual_p = str(target) if target else path
            self.reading_splitter.setOrientation(Qt.Orientation.Horizontal if orientation == "horizontal" else Qt.Orientation.Vertical)
            self.secondary_container.setVisible(True)
            self.lbl_secondary_title.setText(f" {pathlib.Path(actual_p).stem}")
            self.secondary_viewer.load_document(actual_p, initial_page=1)
            self.is_split_active = True

            if orientation == "vertical":
                h = max(400, self.reading_splitter.height())
                self.reading_splitter.setSizes([h // 2, h // 2])
            else:
                w = max(400, self.reading_splitter.width())
                self.reading_splitter.setSizes([w // 2, w // 2])
            self.reading_splitter.setStretchFactor(0, 1)
            self.reading_splitter.setStretchFactor(1, 1)

            from PyQt6.QtCore import QTimer
            QTimer.singleShot(150, self._on_fit_both)

    # ── Reading sessions (time / pages read for stats) ──
    def _begin_reading_session(self):
        self._end_reading_session()
        if not self.file_path:
            return
        self._session_key = (str(self.current_book_id)
                             if getattr(self, "current_book_id", 0)
                             else self.file_path)
        self._session_started = time.monotonic()
        self._session_pages = 0
        self._session_last_page = self.current_page
        # Captured now: by the time the session ends, the reader may
        # already show the next book (tab switch loads it first).
        self._session_title = getattr(self, "current_book_title", "")
        self._session_total = getattr(self, "total_pages", None)

    def _end_reading_session(self):
        if self._session_key and self._session_started is not None:
            try:
                record_session(self._session_key,
                               time.monotonic() - self._session_started,
                               pages_read=self._session_pages,
                               last_page=self._session_last_page or self.current_page,
                               total_pages=self._session_total,
                               title=self._session_title)
            except Exception:
                pass
        self._session_key = None
        self._session_started = None
        self._session_pages = 0
        self._session_last_page = None

    def _note_page_for_stats(self, page_num):
        if self._session_key and self._session_last_page is not None:
            self._session_pages += pages_delta(self._session_last_page, page_num)
            self._session_last_page = page_num

    def closeEvent(self, event):
        self._end_reading_session()
        super().closeEvent(event)

    def hideEvent(self, event):
        # Leaving the Reader tab pauses the clock; showEvent resumes.
        self._end_reading_session()
        super().hideEvent(event)

    def close_primary_book(self):
        self._end_reading_session()
        """Close current active book and clear view instantly (Requirement 10)."""
        if hasattr(self.pages_panel, "_thumb_worker") and self.pages_panel._thumb_worker and self.pages_panel._thumb_worker.isRunning():
            self.pages_panel._thumb_worker.cancel()
        self.file_path = ""
        self.current_book_id = 0
        self.current_book_title = "No Book Loaded"
        self.current_author = ""
        self.current_volume = "1"
        self.current_page = 1
        self.total_pages = 1
        if self.fixed_viewer.doc:
            self.fixed_viewer.doc.close()
            self.fixed_viewer.doc = None
        self.fixed_viewer.canvas.clear_selection()
        self.fixed_viewer.canvas.clear_pins()
        self.fixed_viewer.canvas.pixmap = None
        self.fixed_viewer.canvas.update()
        # Unload the flow book too: clearing only .doc left the whole
        # book rendered in the webview (tab closed, book still open).
        self.flow_viewer.clear_document()
        self.flow_viewer.setVisible(False)
        self.fixed_viewer.setVisible(True)
        self.is_flow = False
        self.pages_panel.thumb_list.clear()
        self.pages_panel.toc_list.clear()
        if hasattr(self, "btn_rtl") and hasattr(self, "btn_ltr"):
            self.btn_rtl.setEnabled(True)
            self.btn_ltr.setEnabled(True)
        self._update_header()

    def close_secondary_book(self):
        """Close second book and return primary to full-size view (Requirement 4)."""
        if self.secondary_viewer.doc:
            self.secondary_viewer.doc.close()
            self.secondary_viewer.doc = None
        self.secondary_viewer.canvas.clear_selection()
        self.secondary_viewer.canvas.clear_pins()
        self.secondary_viewer.canvas.pixmap = None
        self.secondary_viewer.canvas.update()
        self.secondary_container.setVisible(False)
        self.is_split_active = False
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(100, self._on_fit_both)

    def resizeEvent(self, event):
        """Auto-fit page width on window or layout resize (Requirement 8)."""
        super().resizeEvent(event)
        if hasattr(self, "fixed_viewer") and not self.is_flow:
            self.fixed_viewer.fit_width()
            if self.is_split_active and hasattr(self, "secondary_container") and self.secondary_container.isVisible():
                self.secondary_viewer.fit_width()

    def _handle_page_action(self, action: str):
        """Page manipulation handler (Requirement 15)."""
        if self.is_flow or not self.fixed_viewer.doc:
            return

        doc = self.fixed_viewer.doc
        cur = self.current_page

        if action == "rotate":
            doc.rotate_page(cur, 90)
            self.fixed_viewer._render()
            self.pages_panel.load_thumbnails(self.file_path)
        elif action == "delete":
            reply = QMessageBox.question(
                self, t("btn_delete_page"),
                f"Delete page {cur} of document?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                doc.delete_page(cur)
                self.total_pages = doc.page_count
                self.current_page = max(1, min(cur, self.total_pages))
                self.fixed_viewer._render()
                self._update_header()
                self.pages_panel.load_thumbnails(self.file_path)
        elif action == "duplicate":
            doc.duplicate_page(cur)
            self.total_pages = doc.page_count
            self.fixed_viewer._render()
            self._update_header()
            self.pages_panel.load_thumbnails(self.file_path)
        elif action == "insert":
            doc.insert_blank_page(cur)
            self.total_pages = doc.page_count
            self.fixed_viewer._render()
            self._update_header()
            self.pages_panel.load_thumbnails(self.file_path)
        elif action == "replace":
            path, _ = QFileDialog.getOpenFileName(self, t("btn_replace_page"), str(get_books_dir()), "PDF (*.pdf)")
            if path:
                doc.replace_page(cur, path)
                self.fixed_viewer._render()
                self.pages_panel.load_thumbnails(self.file_path)

    def _save_book_changes(self):
        """Save Book with annotations/underlines baked in (Requirement 19)."""
        if not self.is_flow and self.fixed_viewer.doc:
            ok = self.fixed_viewer.doc.save()
            if ok:
                QMessageBox.information(self, t("btn_save_book"), t("msg_saved"))
            else:
                out_p, _ = QFileDialog.getSaveFileName(self, t("btn_save_book"), self.file_path, "PDF (*.pdf)")
                if out_p:
                    self.fixed_viewer.doc.save(out_p)
                    QMessageBox.information(self, t("btn_save_book"), t("msg_saved"))
        else:
            QMessageBox.information(self, t("btn_save_book"), t("msg_saved"))

    def _open_print_dialog(self):
        """Open advanced Oxna-style Print Dialog (Requirement 9 & 19)."""
        if not self.file_path or not pathlib.Path(self.file_path).is_file():
            QMessageBox.information(self, t("btn_print_book"), t("lib_no_book_selected"))
            return

        dlg = PrintDialog(self.file_path, current_page=self.current_page, parent=self)
        dlg.exec()

    def _set_split_mode(self, mode: str):
        """Split view handler (Requirement 3, 9, 20)."""
        from PyQt6.QtCore import QTimer
        if mode == "single":
            self.secondary_container.setVisible(False)
            self.is_split_active = False
            QTimer.singleShot(100, self._on_fit_both)
        elif mode == "side_by_side":
            self.reading_splitter.setOrientation(Qt.Orientation.Horizontal)
            self.secondary_container.setVisible(True)
            self.lbl_secondary_title.setText(f" {self.current_book_title}")
            if self.file_path and not self.is_flow:
                self.secondary_viewer.load_document(self.file_path, initial_page=min(self.current_page + 1, self.total_pages))
            self.is_split_active = True
            w = max(400, self.reading_splitter.width())
            self.reading_splitter.setSizes([w // 2, w // 2])
            self.reading_splitter.setStretchFactor(0, 1)
            self.reading_splitter.setStretchFactor(1, 1)
            QTimer.singleShot(150, self._on_fit_both)
        elif mode == "one_above_other":
            # Exactly split 50/50 horizontally in half (Requirement 9)
            self.reading_splitter.setOrientation(Qt.Orientation.Vertical)
            self.secondary_container.setVisible(True)
            self.lbl_secondary_title.setText(f" {self.current_book_title}")
            if self.file_path and not self.is_flow:
                self.secondary_viewer.load_document(self.file_path, initial_page=min(self.current_page + 1, self.total_pages))
            self.is_split_active = True
            h = max(400, self.reading_splitter.height())
            self.reading_splitter.setSizes([h // 2, h // 2])
            self.reading_splitter.setStretchFactor(0, 1)
            self.reading_splitter.setStretchFactor(1, 1)
            QTimer.singleShot(150, self._on_fit_both)

    def _goto_page(self, page_num: int, highlight: Optional[str] = None):
        if not self.is_flow:
            self.fixed_viewer.goto_page(page_num, highlight_text=highlight)
        else:
            self.flow_viewer.goto_section(page_num, highlight_text=highlight)

    def open_book_file(self, file_path: str, page_num: int = 1, highlight_text: Optional[str] = None):
        """Open book file in browser-style tabs (Requirement 18)."""
        target = resolve_book_file(file_path)
        if not target or not target.is_file():
            QMessageBox.warning(self, t("msg_error"), f"{t('lib_no_book_selected')}\n{file_path}")
            return

        p = target
        actual_path = str(p.resolve())

        # Check if already open
        existing_idx = next((i for i, b in enumerate(self.open_books) if b["path"] == actual_path), None)
        if existing_idx is not None:
            self.book_tab_bar.blockSignals(True)
            self.book_tab_bar.setCurrentIndex(existing_idx)
            self.book_tab_bar.blockSignals(False)
            self._load_book_target(actual_path, page_num, highlight_text)
            return

        # Add new tab
        tab_title = p.stem[:22] + ("…" if len(p.stem) > 22 else "")
        self.book_tab_bar.blockSignals(True)
        tab_idx = self.book_tab_bar.addTab(tab_title)
        self.open_books.append({"path": actual_path, "page": page_num, "title": p.stem})
        self.book_tab_bar.setCurrentIndex(tab_idx)
        self.book_tab_bar.blockSignals(False)
        self._update_tab_buttons()

        self._load_book_target(actual_path, page_num, highlight_text)

    def _on_book_tab_close_requested(self, index: int):
        if not (0 <= index < len(self.open_books)):
            return
        was_current = (index == self.book_tab_bar.currentIndex())
        closed_path = self.open_books[index]["path"]
        self.open_books.pop(index)
        # Block currentChanged while removing: Qt would otherwise
        # auto-select a neighbour and reload a book mid-close.
        self.book_tab_bar.blockSignals(True)
        self.book_tab_bar.removeTab(index)
        self.book_tab_bar.blockSignals(False)
        self._update_tab_buttons()
        if not self.open_books:
            # Last tab closed: the book itself must close/unload.
            self.close_primary_book()
        elif was_current or closed_path == self.file_path:
            new_idx = max(0, min(index, len(self.open_books) - 1))
            self.book_tab_bar.blockSignals(True)
            self.book_tab_bar.setCurrentIndex(new_idx)
            self.book_tab_bar.blockSignals(False)
            b = self.open_books[new_idx]
            self._load_book_target(b["path"], b.get("page", 1))
        # Closing a background tab leaves the displayed book untouched.

    def _on_book_tab_switched(self, index: int):
        if 0 <= index < len(self.open_books):
            b = self.open_books[index]
            self._load_book_target(b["path"], b.get("page", 1))

    def _load_book_target(self, file_path: str, page_num: int = 1, highlight_text: Optional[str] = None):
        p = pathlib.Path(file_path)
        self.file_path = str(p.resolve())
        self.current_page = page_num

        con = db.get_library_connection(readonly=True)
        row = con.execute("SELECT id, title, author, volume FROM books WHERE path = ? OR path LIKE ? LIMIT 1",
                          (str(p), f"%{p.name}%")).fetchone()
        con.close()
        if row:
            self.current_book_id = row["id"]
            self.current_book_title = row["title"] or p.stem
            self.current_author = row["author"] or ""
            self.current_volume = str(row["volume"] or "1")
        else:
            self.current_book_title = p.stem
            self.current_volume = "1"

        ext = p.suffix.lower()
        self.is_flow = (ext != ".pdf")

        if not self.is_flow:
            self.flow_viewer.setVisible(False)
            self.fixed_viewer.setVisible(True)
            self.fixed_viewer.load_document(self.file_path, initial_page=page_num, highlight_text=highlight_text)
            self.total_pages = self.fixed_viewer.doc.page_count if self.fixed_viewer.doc else 1
            self.current_direction = self.fixed_viewer.doc.direction if self.fixed_viewer.doc else "rtl"

            if self.fixed_viewer.doc:
                self.pages_panel.load_toc(self.fixed_viewer.doc.get_toc())
                self.pages_panel.load_thumbnails(self.file_path)
        else:
            self.fixed_viewer.setVisible(False)
            self.flow_viewer.setVisible(True)
            self.flow_viewer.load_document(self.file_path, initial_seq=page_num, highlight_text=highlight_text)
            # Page numbers are viewport pages, measured by the flow
            # viewer after load (pageChanged); never chapter counts.
            self.current_page = self.flow_viewer.current_page
            self.total_pages = self.flow_viewer.total_pages
            self.current_direction = self.flow_viewer.direction

            if self.flow_viewer.doc:
                if hasattr(self.flow_viewer.doc, "toc") and self.flow_viewer.doc.toc:
                    self.pages_panel.load_toc(self.flow_viewer.doc.toc)
                else:
                    flow_toc = [(1, sec["title"], sec["seq"]) for sec in self.flow_viewer.doc.sections]
                    self.pages_panel.load_toc(flow_toc)

        if not self.is_flow and hasattr(self, "fixed_viewer"):
            self.fixed_viewer.set_direction(self.current_direction)
        elif self.is_flow and hasattr(self, "flow_viewer"):
            self.flow_viewer.set_typography(direction=self.current_direction)

        if hasattr(self, "pages_panel"):
            self.pages_panel.setLayoutDirection(Qt.LayoutDirection.RightToLeft if self.current_direction == "rtl" else Qt.LayoutDirection.LeftToRight)

        # AI Sidebar default closed when book opens (Requirement 5)
        if hasattr(self, "ai_sidebar_container"):
            self.ai_sidebar_container.setVisible(False)
        if hasattr(self, "btn_toggle_sidebar"):
            self.btn_toggle_sidebar.setChecked(False)

        # Fixed sidebar position based on book language: RTL -> right, LTR -> left (Requirement 4)
        self._arrange_layout(self.current_direction)
        self._last_arranged_dir = self.current_direction

        # Adaptive RTL / LTR button states: Enabled for Reflowable, Disabled with clear explanation for PDF (Issue 26)
        if hasattr(self, "btn_rtl") and hasattr(self, "btn_ltr"):
            self.btn_rtl.blockSignals(True)
            self.btn_ltr.blockSignals(True)
            self.btn_rtl.setChecked(self.current_direction == "rtl")
            self.btn_ltr.setChecked(self.current_direction == "ltr")

            if self.is_flow:
                self.btn_rtl.setEnabled(True)
                self.btn_ltr.setEnabled(True)
                self.btn_rtl.setToolTip("تغییر جهت و تراز متن به راست‌به‌چپ")
                self.btn_ltr.setToolTip("تغییر جهت و تراز متن به چپ‌به‌راست")
            else:
                self.btn_rtl.setEnabled(False)
                self.btn_ltr.setEnabled(False)
                pdf_tip = "در فایل‌های PDF موقعیت متن از پیش چاپ‌شده و ثابت است؛ تغییر جهت متن مختص کتاب‌های متنی روان (EPUB, BOK, DOCX) است."
                self.btn_rtl.setToolTip(pdf_tip)
                self.btn_ltr.setToolTip(pdf_tip)

            self.btn_rtl.blockSignals(False)
            self.btn_ltr.blockSignals(False)

        self._update_header()
        self._refresh_additions_drawer()
        self._arrange_layout()
        self._begin_reading_session()

    def showEvent(self, event):
        super().showEvent(event)
        if self.file_path and not self._session_key:
            self._begin_reading_session()
        QTimer.singleShot(0, self.restore_splitter_layout)
        if hasattr(self, "reading_splitter"):
            w = max(900, self.width())
            self.reading_splitter.setSizes([w, 0])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.restore_splitter_layout)

    def _on_pill_page_jump(self):
        """Jump directly to the page typed in the floating pill toolbar input (Point 9)."""
        txt = self.in_pill_page.text().strip()
        if txt.isdigit():
            pg = max(1, min(int(txt), max(1, getattr(self, "total_pages", 1))))
            if self.is_flow:
                self.flow_viewer.goto_page(pg)
            else:
                self._goto_page(pg)

    def _update_header(self):
        pg = self.current_page
        tot = self.total_pages
        if hasattr(self, "in_pill_page") and not self.in_pill_page.hasFocus():
            self.in_pill_page.setText(str(pg))
        if hasattr(self, "lbl_pill_total"):
            self.lbl_pill_total.setText(f"/ {tot}")
        if hasattr(self, "lbl_pill_zoom") and hasattr(self, "fixed_viewer"):
            zm = int(getattr(self.fixed_viewer, "zoom", 1.35) * 100)
            self.lbl_pill_zoom.setText(f"{zm}%")
        if hasattr(self, "primary_container") and hasattr(self.primary_container, "reposition_overlay"):
            self.primary_container.reposition_overlay()

    def _on_fit_width(self):
        if not self.is_flow and self.fixed_viewer:
            self.fixed_viewer.fit_width()
            self._update_header()

    def _on_fit_height(self):
        if not self.is_flow and self.fixed_viewer and self.fixed_viewer.canvas.pixmap:
            h = max(200, self.fixed_viewer.viewport().height())
            scale = h / max(1, self.fixed_viewer.canvas.pixmap.height() / 2)
            self.fixed_viewer.set_zoom(scale)
            self._update_header()

    def toggle_focus_mode(self):
        """Toggle Full Focus Mode (Requirement 19): hides sidebars, toolbars and panels for 100% distraction-free reading."""
        self.focus_mode = not getattr(self, "focus_mode", False)
        mw = self.window()
        if hasattr(mw, "nav_column"):
            mw.nav_column.setVisible(not self.focus_mode)
        self.ai_sidebar_container.setVisible(not self.focus_mode)
        self.drawer_container.setVisible(False)
        self.icon_bar.setVisible(not self.focus_mode)
        if hasattr(self, "tab_bar_box"):
            self.tab_bar_box.setVisible(not self.focus_mode)
        if hasattr(self, "btn_focus_mode"):
            lang = get_lang()
            self.btn_focus_mode.setText(t("pill_exit_focus") if self.focus_mode else t("pill_focus"))
            self.btn_focus_mode.setStyleSheet(
                "color: #10b981; font-weight: bold;" if self.focus_mode else "color: #38bdf8; font-weight: bold;"
            )
        self.restore_splitter_layout()

    def _on_page_scrolled(self, page_num: int):
        self.current_page = page_num
        self._note_page_for_stats(page_num)
        self._update_header()

    def _on_flow_section_changed(self, seq: int, total: int, title: str):
        # Chapter/section tracking only; page numbers come from
        # _on_flow_page_changed (viewport pages, not chapters).
        self.current_section = seq
        self.total_sections = total

    def _on_flow_page_changed(self, page: int, total: int):
        if self.is_flow:
            self.current_page = page
            self.total_pages = total
            self._note_page_for_stats(page)
            self._update_header()

    def _on_addition_jump(self, pg, q):
        if self.is_flow:
            try:
                self.flow_viewer.goto_page(int(pg))
            except (TypeError, ValueError):
                pass
            if q:
                self.flow_viewer._highlight_text = q
                self.flow_viewer._apply_highlight()
        else:
            self._goto_page(pg, highlight=q)

    def _on_prev(self):
        if not self.is_flow:
            self.fixed_viewer.prev_page()
        else:
            self.flow_viewer.prev_page()

    def _on_next(self):
        if not self.is_flow:
            self.fixed_viewer.next_page()
        else:
            self.flow_viewer.next_page()

    def _on_zoom_in(self):
        """Zoom in for both viewers if dual/split view active (Requirements 2 & 3)."""
        if not self.is_flow:
            self.fixed_viewer.zoom_in()
            if self.is_split_active and self.secondary_viewer.isVisible():
                self.secondary_viewer.zoom_in()
        else:
            self.flow_viewer.set_typography(font_size=self.flow_viewer.font_size + 2)

    def _on_zoom_out(self):
        """Zoom out for both viewers if dual/split view active (Requirements 2 & 3)."""
        if not self.is_flow:
            self.fixed_viewer.zoom_out()
            if self.is_split_active and self.secondary_viewer.isVisible():
                self.secondary_viewer.zoom_out()
        else:
            self.flow_viewer.set_typography(font_size=self.flow_viewer.font_size - 2)

    def _on_fit_both(self):
        """Fit both viewers to width (Requirements 2 & 3)."""
        if not self.is_flow:
            self.fixed_viewer.fit_width()
            if self.is_split_active and self.secondary_viewer.isVisible():
                self.secondary_viewer.fit_width()

    def _toggle_ai_sidebar(self, checked: bool):
        self.ai_sidebar_container.setVisible(checked)
        self._apply_splitter_sizes(ai_w=260 if checked else 0)

    def _on_browse_book(self):
        path, _ = QFileDialog.getOpenFileName(
            self, t("btn_open_book"), str(get_books_dir()),
            "Books (*.pdf *.epub *.mobi *.docx *.txt *.md *.bok *.djvu);;All (*.*)"
        )
        if path:
            self.open_book_file(path, 1)

    def _on_text_selected(self, text: str, pos: QPoint):
        """Show floating action popup with Underline, Comments, Annotations, Undo (Requirements 4, 5, 18)."""
        text = fix_reversed_arabic_text(text)
        if not text or len(text.strip()) < 2:
            return
        if self._popup:
            self._popup.close()

        self._sel_words_snapshot = list(getattr(getattr(self.fixed_viewer, "canvas", None), "selected_words", []) or [])
        self._popup = InTextSelectionDialog(text, self)
        self._popup.highlightColorSelected.connect(lambda c: self._handle_highlight(text, c))
        self._popup.underlineClicked.connect(lambda: self._handle_underline(text))
        self._popup.annotateClicked.connect(lambda: self._handle_annotate(text))
        self._popup.addCommentClicked.connect(lambda: self._handle_add_comment(text))
        self._popup.addNoteClicked.connect(lambda: self._handle_add_note(text))
        self._popup.undoClicked.connect(self._handle_undo)
        self._popup.addToFavoritesClicked.connect(lambda: self._handle_favorite(text))
        self._popup.addResearchFicheClicked.connect(lambda note: self._handle_fiche(text, note))
        self._popup.smartCopyClicked.connect(lambda: self._handle_smart_copy(text))
        self._popup.askAiClicked.connect(lambda: self._handle_ask_ai(text))
        self._popup.peekingClicked.connect(lambda: self._handle_peeking(text))
        self._popup.readAloudClicked.connect(lambda: self._handle_read_aloud(text))
        self._popup.move(pos.x(), pos.y() + 10)
        self._popup.show()

    def _on_selection_action(self, kind: str, text: str, pos: QPoint):
        text = fix_reversed_arabic_text(text)
        if kind == "highlight":
            self._handle_highlight(text, "#fde68a")
        elif kind == "underline":
            self._handle_underline(text)

    def _handle_read_aloud(self, text: str):
        self._tts_playing = True
        if hasattr(self, "btn_tts"):
            self.btn_tts.setText(t("btn_stop"))
            self.btn_tts.setStyleSheet("background-color: #ef4444; color: white; font-weight: bold;")
        # Decision 2: neural TTS with auto language detection + MCI playback.
        from ..tts_engine import speak
        speak(text)

    def _handle_peeking(self, text: str):
        """Floating transient peeking portal to preview referenced pages without losing reading position (Phase 2)."""
        import re
        pg_match = re.search(r'(?:ص|صفحة|page|p\.?)\s*[:\.]?\s*(\d+)', text, flags=re.IGNORECASE)
        target_pg = int(pg_match.group(1)) if pg_match else self.current_page
        preview_content = ""
        if not self.is_flow and self.fixed_viewer.doc:
            target_pg = max(1, min(target_pg, self.total_pages))
            raw_t = self.fixed_viewer.doc.extract_text(target_pg)
            preview_content = f"<h3 style='color:#38bdf8;'>صفحه {target_pg} از کتاب «{self.current_book_title}»</h3><p style='line-height:1.9;'>{html.escape(raw_t)}</p>"
        elif self.is_flow and self.flow_viewer.doc:
            sec_idx = max(0, min(target_pg - 1, len(self.flow_viewer.doc.sections) - 1))
            sec = self.flow_viewer.doc.sections[sec_idx]
            preview_content = f"<h3 style='color:#38bdf8;'>{html.escape(sec.get('title', ''))}</h3>{sec.get('content', '')}"
        dlg = PeekingPortalDialog(f" پیش‌نمایش پرتال (صفحه {target_pg})", preview_content, self)
        dlg.exec()

    def _show_toast(self, text: str):
        """Display non-blocking sleek HUD toast message at bottom center of reader."""
        if not hasattr(self, "_toast_label"):
            self._toast_label = QLabel(self)
            self._toast_label.setStyleSheet("""
                background-color: rgba(15, 23, 42, 0.94);
                color: #38bdf8;
                border: 1px solid #0284c7;
                border-radius: 8px;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: bold;
            """)
            self._toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._toast_timer = QTimer(self)
            self._toast_timer.setSingleShot(True)
            self._toast_timer.timeout.connect(self._toast_label.hide)

        self._toast_label.setText(text)
        self._toast_label.adjustSize()
        pw = self.width()
        ph = self.height()
        self._toast_label.move((pw - self._toast_label.width()) // 2, ph - 80)
        self._toast_label.show()
        self._toast_label.raise_()
        self._toast_timer.start(2200)


    def _record_undoable(self, item_id, kind: str, mark_id: str = ""):
        """Push one undoable addition (highlight/underline/annotation/
        comment/note/favorite/fiche) with everything undo needs to
        remove it again in whichever format it was created."""
        if item_id:
            self.annotation_undo_stack.append(
                {"item_id": item_id, "kind": kind, "is_flow": bool(self.is_flow),
                 "mark_id": mark_id})

    def _handle_highlight(self, text: str, hex_color: str):
        """Paint highlight immediately on canvas and save without blocking dialogs (Requirement 2 & 4)."""
        try:
            item_id = db.add_curated_item(
                category="highlight",
                book_id=self.current_book_id,
                rel_path=self.file_path,
                book_title=self.current_book_title,
                author=self.current_author,
                volume=self.current_volume,
                page_num=str(self.current_page),
                quote=text,
                color=hex_color,
            )
            mark_id = f"item-{item_id}" if item_id else ""
            self._record_undoable(item_id, "highlight", mark_id)

            # Place continuous line-level highlight on canvas (Requirement 3)
            if not self.is_flow and getattr(self.fixed_viewer, "canvas", None) is not None and (self.fixed_viewer.canvas.selected_words or getattr(self, "_sel_words_snapshot", [])):
                scale = self.fixed_viewer.canvas.display_scale
                from ..rendering.page_renderer import merge_words_into_line_rects
                rects = merge_words_into_line_rects(self.fixed_viewer.canvas.selected_words or self._sel_words_snapshot, scale)
                page_target = getattr(self.fixed_viewer, "selecting_page", None) or self.current_page
                self.fixed_viewer.canvas.add_pin({
                    "type": "highlight",
                    "rects": rects,
                    "color": hex_color,
                    "text": text,
                    "page_num": page_target,
                    "item_id": item_id,
                })
            elif self.is_flow and hasattr(self.flow_viewer, "webview"):
                self.flow_viewer.webview.page().runJavaScript(
                    wrap_selection_js("highlight", hex_color, mark_id))

            self._refresh_additions_drawer()
            self._show_toast(" هایلایت با موفقیت ذخیره شد")
        except Exception:
            import traceback; traceback.print_exc()

    def _handle_underline(self, text: str):
        """Underline selected text immediately and save without blocking dialogs (Requirement 2, 4, 18)."""
        try:
            item_id = db.add_curated_item(
                category="underline",
                book_id=self.current_book_id,
                rel_path=self.file_path,
                book_title=self.current_book_title,
                author=self.current_author,
                volume=self.current_volume,
                page_num=str(self.current_page),
                quote=text,
            )
            mark_id = f"item-{item_id}" if item_id else ""
            self._record_undoable(item_id, "underline", mark_id)

            if not self.is_flow and getattr(self.fixed_viewer, "canvas", None) is not None and (self.fixed_viewer.canvas.selected_words or getattr(self, "_sel_words_snapshot", [])):
                scale = self.fixed_viewer.canvas.display_scale
                from ..rendering.page_renderer import merge_words_into_line_rects
                rects = merge_words_into_line_rects(self.fixed_viewer.canvas.selected_words or self._sel_words_snapshot, scale)
                page_target = getattr(self.fixed_viewer, "selecting_page", None) or self.current_page
                self.fixed_viewer.canvas.add_pin({
                    "type": "underline",
                    "rects": rects,
                    "text": text,
                    "page_num": page_target,
                    "item_id": item_id,
                })
            elif self.is_flow and hasattr(self.flow_viewer, "webview"):
                self.flow_viewer.webview.page().runJavaScript(
                    wrap_selection_js("underline", mark_id=mark_id))

            self._refresh_additions_drawer()
            self._show_toast(" زیرخط با موفقیت ذخیره شد")
        except Exception:
            import traceback; traceback.print_exc()

    def _compute_unique_badge_rect(self, base_rect: QRect) -> QRect:
        """Ensure pin badges have different positions and do not stack on each other (Requirement 2)."""
        r = QRect(base_rect)
        if not self.is_flow and self.fixed_viewer.canvas:
            existing = [p.get("badge_rect") for p in self.fixed_viewer.canvas.pins if p.get("badge_rect")]
            while any(r.intersects(er) for er in existing):
                r.moveLeft(r.right() + 6)
                if r.right() > self.fixed_viewer.canvas.width() - 30:
                    r.moveLeft(base_rect.left())
                    r.moveTop(r.bottom() + 6)
        return r

    def _handle_annotate(self, text: str):
        """Add annotation badge pin and save (Requirement 2 & 4)."""
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ctx_annotate"))
        dlg.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        dlg.resize(440, 200)
        fl = QFormLayout(dlg)
        lbl_q = QLabel(f"«{text[:120]}…»" if len(text) > 120 else f"«{text}»")
        lbl_q.setWordWrap(True)
        fl.addRow(t("grp_source_text") + ":", lbl_q)
        txt = QTextEdit()
        txt.setPlaceholderText("")
        fl.addRow(t("ctx_annotate") + ":", txt)
        btn = QPushButton(t("btn_save"))
        btn.setObjectName("primary")
        btn.clicked.connect(dlg.accept)
        fl.addRow(btn)

        if dlg.exec():
            note_content = txt.toPlainText().strip()
            item_id = db.add_curated_item(
                category="annotation",
                book_id=self.current_book_id,
                rel_path=self.file_path,
                book_title=self.current_book_title,
                author=self.current_author,
                volume=self.current_volume,
                page_num=str(self.current_page),
                quote=text,
                user_note=note_content,
            )
            self._record_undoable(item_id, "annotation")

            if not self.is_flow and getattr(self.fixed_viewer, "canvas", None) is not None and self.fixed_viewer.canvas.selected_words:
                scale = self.fixed_viewer.canvas.display_scale
                last_w = self.fixed_viewer.canvas.selected_words[-1]
                initial_badge = QRect(int(last_w[2] * scale + 4), int(last_w[1] * scale), 20, 18)
                badge_rect = self._compute_unique_badge_rect(initial_badge)
                self.fixed_viewer.canvas.add_pin({
                    "type": "annotation",
                    "badge_rect": badge_rect,
                    "text": text,
                    "user_note": note_content,
                    "item_id": item_id,
                })

            self._refresh_additions_drawer()
            self._show_toast(" حاشیه‌نویسی با موفقیت ذخیره شد")

    def _handle_add_comment(self, text: str):
        """Add comment badge pin and save (Requirement 2 & 4)."""
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ctx_add_comment"))
        dlg.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        dlg.resize(440, 200)
        fl = QFormLayout(dlg)
        lbl_q = QLabel(f"«{text[:120]}…»" if len(text) > 120 else f"«{text}»")
        lbl_q.setWordWrap(True)
        fl.addRow(t("grp_source_text") + ":", lbl_q)
        txt = QTextEdit()
        txt.setPlaceholderText("")
        fl.addRow(t("subtab_comments") + ":", txt)
        btn = QPushButton(t("btn_save"))
        btn.setObjectName("primary")
        btn.clicked.connect(dlg.accept)
        fl.addRow(btn)

        if dlg.exec():
            note_content = txt.toPlainText().strip()
            item_id = db.add_curated_item(
                category="comment",
                book_id=self.current_book_id,
                rel_path=self.file_path,
                book_title=self.current_book_title,
                author=self.current_author,
                volume=self.current_volume,
                page_num=str(self.current_page),
                quote=text,
                user_note=note_content,
            )
            self._record_undoable(item_id, "comment")

            if not self.is_flow and getattr(self.fixed_viewer, "canvas", None) is not None and self.fixed_viewer.canvas.selected_words:
                scale = self.fixed_viewer.canvas.display_scale
                last_w = self.fixed_viewer.canvas.selected_words[-1]
                initial_badge = QRect(int(last_w[2] * scale + 4), int(last_w[1] * scale), 20, 18)
                badge_rect = self._compute_unique_badge_rect(initial_badge)
                self.fixed_viewer.canvas.add_pin({
                    "type": "comment",
                    "badge_rect": badge_rect,
                    "text": text,
                    "user_note": note_content,
                    "item_id": item_id,
                })

            self._refresh_additions_drawer()
            self._show_toast(" دیدگاه با موفقیت ثبت شد")

    def _handle_add_note(self, text: str):
        """Add note badge pin and save (Requirement 2 & 4)."""
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ctx_add_note"))
        dlg.setLayoutDirection(Qt.LayoutDirection.RightToLeft if is_rtl() else Qt.LayoutDirection.LeftToRight)
        dlg.resize(440, 200)
        fl = QFormLayout(dlg)
        lbl_q = QLabel(f"«{text[:120]}…»" if len(text) > 120 else f"«{text}»")
        lbl_q.setWordWrap(True)
        fl.addRow(t("grp_source_text") + ":", lbl_q)
        txt = QTextEdit()
        txt.setPlaceholderText("")
        fl.addRow(t("subtab_notes") + ":", txt)
        btn = QPushButton(t("btn_save"))
        btn.setObjectName("primary")
        btn.clicked.connect(dlg.accept)
        fl.addRow(btn)

        if dlg.exec():
            note_content = txt.toPlainText().strip()
            item_id = db.add_curated_item(
                category="note",
                book_id=self.current_book_id,
                rel_path=self.file_path,
                book_title=self.current_book_title,
                author=self.current_author,
                volume=self.current_volume,
                page_num=str(self.current_page),
                quote=text,
                user_note=note_content,
            )
            self._record_undoable(item_id, "note")

            if not self.is_flow and getattr(self.fixed_viewer, "canvas", None) is not None and self.fixed_viewer.canvas.selected_words:
                scale = self.fixed_viewer.canvas.display_scale
                last_w = self.fixed_viewer.canvas.selected_words[-1]
                initial_badge = QRect(int(last_w[2] * scale + 4), int(last_w[1] * scale), 20, 18)
                badge_rect = self._compute_unique_badge_rect(initial_badge)
                self.fixed_viewer.canvas.add_pin({
                    "type": "note",
                    "badge_rect": badge_rect,
                    "text": text,
                    "user_note": note_content,
                    "item_id": item_id,
                })

            self._refresh_additions_drawer()
            self._show_toast(" یادداشت با موفقیت ثبت شد")

    def _handle_undo(self):
        """Undo the last addition (بازگشت) in every format: delete its
        database record AND remove its visible mark — the pin on the
        PDF canvas, or the highlight/underline spans in flow books."""
        lang = get_lang()
        done_msg = "↩ مورد حذف شد" if lang == "fa" else ("↩ تم حذف العنصر" if lang == "ar" else "↩ Item removed")
        none_msg = "موردی برای حذف وجود ندارد" if lang == "fa" else ("لا يوجد عنصر لحذفه" if lang == "ar" else "Nothing to undo")
        entry = None
        if getattr(self, "annotation_undo_stack", None):
            entry = self.annotation_undo_stack.pop()
        if entry is None:
            # Nothing recorded this session: still try removing a
            # visible mark (last PDF pin / last flow span group).
            if not self.is_flow and hasattr(self.fixed_viewer, "canvas"):
                popped = self.fixed_viewer.canvas.pop_last_pin()
                if popped:
                    if popped.get("item_id"):
                        db.delete_curated_item(popped["item_id"])
                    self._refresh_additions_drawer()
                    self._show_toast(done_msg)
                    return
            elif self.is_flow and hasattr(self.flow_viewer, "webview"):
                self.flow_viewer.webview.page().runJavaScript(unwrap_mark_js(""))
                self._show_toast(done_msg)
                return
            self._show_toast(none_msg)
            return
        if isinstance(entry, dict):
            item_id = entry.get("item_id")
            mark_id = entry.get("mark_id") or (f"item-{item_id}" if item_id else "")
            was_flow = entry.get("is_flow", self.is_flow)
        else:  # legacy plain item id
            item_id, mark_id, was_flow = entry, f"item-{entry}", self.is_flow
        if item_id:
            db.delete_curated_item(item_id)
        if was_flow:
            if hasattr(self.flow_viewer, "webview"):
                self.flow_viewer.webview.page().runJavaScript(unwrap_mark_js(mark_id))
        elif hasattr(self.fixed_viewer, "canvas"):
            pins = self.fixed_viewer.canvas.pins
            kept = [pn for pn in pins if pn.get("item_id") != item_id]
            if len(kept) == len(pins) and pins:
                kept = pins[:-1]
            self.fixed_viewer.canvas.pins = kept
            self.fixed_viewer.canvas.update()
        self._refresh_additions_drawer()
        mw = self.window()
        if hasattr(mw, "curated_tab"):
            mw.curated_tab.refresh_all()
        self._show_toast(done_msg)

    def _on_pin_clicked(self, pin_dict: Dict[str, Any]):
        """Open well-proportioned fixed-size medium dialog for note/comment (Requirement 1)."""
        ptype = pin_dict.get("type", "note")
        title = t("subtab_comments") if ptype == "comment" else (t("subtab_notes") if ptype == "note" else t("subtab_annotations"))
        text = pin_dict.get("text", "")
        note = pin_dict.get("user_note", "")

        dlg = ItemDetailsDialog(title, text, note, self)
        dlg.exec()

    def _refresh_additions_drawer(self):
        items = db.get_curated_items()
        book_items = [it for it in items if (it.get("rel_path") == self.file_path or it.get("book_title") == self.current_book_title)]
        self.additions_panel.set_items(book_items)

    def _on_addition_item_deleted(self, item_id: int):
        """Immediately remove matching canvas pin and refresh page (Requirement 2)."""
        if not self.is_flow and self.fixed_viewer.canvas:
            self.fixed_viewer.canvas.pins = [p for p in self.fixed_viewer.canvas.pins if p.get("item_id") != item_id]
            self.fixed_viewer.canvas.update()
        mw = self.window()
        if hasattr(mw, "curated_tab"):
            mw.curated_tab.refresh_all()

    def _handle_favorite(self, text: str):
        item_id = db.add_curated_item(
            category="favorite",
            book_id=self.current_book_id,
            rel_path=self.file_path,
            book_title=self.current_book_title,
            author=self.current_author,
            volume=self.current_volume,
            page_num=str(self.current_page),
            quote=text,
        )
        self._record_undoable(item_id, "favorite")
        self._show_toast("⭐ به برگزیده‌ها افزوده شد")
        mw = self.window()
        if hasattr(mw, "curated_tab"):
            mw.curated_tab.refresh_all()

    def _handle_fiche(self, text: str, note: str):
        text = fix_reversed_arabic_text(text)
        item_id = db.add_curated_item(
            category="research_fiche",
            book_id=self.current_book_id,
            rel_path=self.file_path,
            book_title=self.current_book_title,
            author=self.current_author,
            volume=self.current_volume,
            page_num=str(self.current_page),
            quote=text,
            user_note=note,
        )
        self._record_undoable(item_id, "research_fiche")
        self._show_toast(" فیش پژوهشی ذخیره شد")
        mw = self.window()
        if hasattr(mw, "curated_tab"):
            mw.curated_tab.refresh_all()

    def _handle_smart_copy(self, text: str):
        text = fix_reversed_arabic_text(text)
        title = self.current_book_title
        vol = self.current_volume or "1"
        page = str(self.current_page)
        ch = ""
        sec = ""

        meta_line = f"Book: {title} | Volume: {vol} | Chapter: {ch or '-'} | Section: {sec or '-'} | Page: {page}"
        dashed_line = "--------------------------------------------------------------------------------"

        clip_content = f"«{text}»\n\n\n{dashed_line}\n{meta_line}"
        QApplication.clipboard().setText(clip_content)
        self._show_toast(" با ارجاع در حافظه کپی شد")

