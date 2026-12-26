"""Harmonious Themes for Naskium with Vazirmatn Typography,
Full High-Contrast Visibility in Light & Dark Modes, and Vertical Right Tabs.
Strictly 4 Approved Themes: Black AMOLED, Light, Persian Blue, and Sepia.
"""

COMMON_BUTTON_STYLE = """
QPushButton {
    min-height: 26px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: bold;
    text-align: center;
    border-radius: 6px;
}
QPushButton::menu-indicator {
    image: none;
    width: 0px;
}
QTabBar::tab {
    min-width: 140px;
    min-height: 44px;
    padding: 8px 10px;
    font-weight: bold;
    font-size: 12px;
    text-align: center;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    border-top-left-radius: 0px;
    border-bottom-left-radius: 0px;
    margin-bottom: 4px;
}
QRadioButton {
    font-weight: bold;
    font-size: 12px;
    spacing: 8px;
}
QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 9px;
    border: 2px solid #3b82f6;
    background-color: transparent;
}
QRadioButton::indicator:checked {
    background-color: #38bdf8;
    border: 3px solid #ffffff;
}
QCheckBox {
    font-size: 12px;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 2px solid #3b82f6;
    background-color: transparent;
}
QCheckBox::indicator:checked {
    background-color: #2563eb;
    border: 2px solid #38bdf8;
}
QSplitter::handle {
    background-color: #334155;
    border-radius: 2px;
}
QSplitter::handle:hover {
    background-color: #38bdf8;
}
"""

THEMES = {
    # ── 1. Modern Productivity Dark (Default) ──
    "black_amoled": f"""
    QWidget {{ background-color: #000000; color: #f1f5f9; font-size: 13px; font-family: 'Vazirmatn', 'Vazirmatn', sans-serif; }}
    QMainWindow, QTabWidget::pane {{ background-color: #000000; border: 1px solid #2a2a2a; }}
    {COMMON_BUTTON_STYLE}
    QLabel, QRadioButton, QCheckBox {{ color: #f1f5f9; }}
    QTabBar::tab {{ background-color: #000000; color: #94a3b8; border: 1px solid #2a2a2a; border-left: none; }}
    QTabBar::tab:selected {{ background-color: #2563eb; color: #ffffff; border-right: 3px solid #38bdf8; }}
    QPushButton {{ background-color: #000000; color: #f8fafc; border: 1px solid #2a2a2a; }}
    QPushButton:hover {{ background-color: #3b82f6; color: #ffffff; }}
    QPushButton#primary {{ background-color: #2563eb; color: #ffffff; border: none; }}
    QPushButton#primary:hover {{ background-color: #1d4ed8; }}
    QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background-color: #000000; color: #f8fafc; border: 1px solid #2a2a2a; border-radius: 6px; padding: 5px 8px;
    }}
    QGroupBox {{ border: 1px solid #2a2a2a; border-radius: 8px; margin-top: 10px; padding: 8px; background-color: #000000; color: #38bdf8; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: #38bdf8; font-weight: bold; }}
    QTableWidget {{ background-color: #000000; gridline-color: #2a2a2a; color: #f8fafc; }}
    QHeaderView::section {{ background-color: #000000; color: #93c5fd; border: 1px solid #2a2a2a; padding: 6px; font-weight: bold; }}
    QTableWidget::item:selected {{ background-color: #2563eb; color: white; }}
    """,

    # ── 2. Modern Productivity Light (High Contrast) ──
    "light": f"""
    QWidget {{ background-color: #f8fafc; color: #0f172a; font-size: 13px; font-family: 'Vazirmatn', 'Vazirmatn', sans-serif; }}
    QMainWindow, QTabWidget::pane {{ background-color: #f8fafc; border: 1px solid #cbd5e1; }}
    {COMMON_BUTTON_STYLE}
    QLabel, QRadioButton, QCheckBox {{ color: #0f172a; }}
    QTabBar::tab {{ background-color: #e2e8f0; color: #334155; border: 1px solid #cbd5e1; border-left: none; }}
    QTabBar::tab:selected {{ background-color: #2563eb; color: #ffffff; border-right: 3px solid #1d4ed8; }}
    QPushButton {{ background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; }}
    QPushButton:hover {{ background-color: #f1f5f9; color: #2563eb; }}
    QPushButton#primary {{ background-color: #2563eb; color: #ffffff; border: none; }}
    QPushButton#primary:hover {{ background-color: #1d4ed8; }}
    QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background-color: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 8px;
    }}
    QGroupBox {{ border: 1px solid #cbd5e1; border-radius: 8px; margin-top: 10px; padding: 8px; background-color: #ffffff; color: #2563eb; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: #2563eb; font-weight: bold; }}
    QTableWidget {{ background-color: #ffffff; gridline-color: #e2e8f0; color: #0f172a; }}
    QHeaderView::section {{ background-color: #f1f5f9; color: #0f172a; border: 1px solid #cbd5e1; padding: 6px; font-weight: bold; }}
    QTableWidget::item:selected {{ background-color: #3b82f6; color: white; }}
    """,

    # ── 3. Persian Blue (آبی ایرانی - Requirement 2) ──
    "persian_blue": f"""
    QWidget {{ background-color: #07152e; color: #f8fafc; font-size: 13px; font-family: 'Vazirmatn', 'Vazirmatn', sans-serif; }}
    QMainWindow, QTabWidget::pane {{ background-color: #07152e; border: 1px solid #1c39bb; }}
    {COMMON_BUTTON_STYLE}
    QLabel, QRadioButton, QCheckBox {{ color: #f8fafc; }}
    QTabBar::tab {{ background-color: #0f2347; color: #93c5fd; border: 1px solid #1c39bb; border-left: none; }}
    QTabBar::tab:selected {{ background-color: #1c39bb; color: #ffffff; border-right: 3px solid #60a5fa; }}
    QPushButton {{ background-color: #0f2347; color: #eff6ff; border: 1px solid #1c39bb; }}
    QPushButton:hover {{ background-color: #1c39bb; color: #ffffff; }}
    QPushButton#primary {{ background-color: #1c39bb; color: #ffffff; border: none; }}
    QPushButton#primary:hover {{ background-color: #2548cc; }}
    QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background-color: #050e1f; color: #f8fafc; border: 1px solid #1c39bb; border-radius: 6px; padding: 5px 8px;
    }}
    QGroupBox {{ border: 1px solid #1c39bb; border-radius: 8px; margin-top: 10px; padding: 8px; background-color: #07152e; color: #60a5fa; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: #60a5fa; font-weight: bold; }}
    QTableWidget {{ background-color: #050e1f; gridline-color: #1c39bb; color: #f8fafc; }}
    QHeaderView::section {{ background-color: #0f2347; color: #93c5fd; border: 1px solid #1c39bb; padding: 6px; font-weight: bold; }}
    QTableWidget::item:selected {{ background-color: #1c39bb; color: white; }}
    """,
    "navy": f"""
    QWidget {{ background-color: #07152e; color: #f8fafc; font-size: 13px; font-family: 'Vazirmatn', 'Vazirmatn', sans-serif; }}
    QMainWindow, QTabWidget::pane {{ background-color: #07152e; border: 1px solid #1c39bb; }}
    {COMMON_BUTTON_STYLE}
    QLabel, QRadioButton, QCheckBox {{ color: #f8fafc; }}
    QTabBar::tab {{ background-color: #0f2347; color: #93c5fd; border: 1px solid #1c39bb; border-left: none; }}
    QTabBar::tab:selected {{ background-color: #1c39bb; color: #ffffff; border-right: 3px solid #60a5fa; }}
    QPushButton {{ background-color: #0f2347; color: #eff6ff; border: 1px solid #1c39bb; }}
    QPushButton:hover {{ background-color: #1c39bb; color: #ffffff; }}
    QPushButton#primary {{ background-color: #1c39bb; color: #ffffff; border: none; }}
    QPushButton#primary:hover {{ background-color: #2548cc; }}
    QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background-color: #050e1f; color: #f8fafc; border: 1px solid #1c39bb; border-radius: 6px; padding: 5px 8px;
    }}
    QGroupBox {{ border: 1px solid #1c39bb; border-radius: 8px; margin-top: 10px; padding: 8px; background-color: #07152e; color: #60a5fa; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: #60a5fa; font-weight: bold; }}
    QTableWidget {{ background-color: #050e1f; gridline-color: #1c39bb; color: #f8fafc; }}
    QHeaderView::section {{ background-color: #0f2347; color: #93c5fd; border: 1px solid #1c39bb; padding: 6px; font-weight: bold; }}
    QTableWidget::item:selected {{ background-color: #1c39bb; color: white; }}
    """,

    # ── 4. Warm Sepia (سپیا) ──
    "sepia": f"""
    QWidget {{ background-color: #fcf8f0; color: #3e2723; font-size: 13px; font-family: 'Vazirmatn', 'Vazirmatn', sans-serif; }}
    QMainWindow, QTabWidget::pane {{ background-color: #fcf8f0; border: 1px solid #e7d8be; }}
    {COMMON_BUTTON_STYLE}
    QLabel, QRadioButton, QCheckBox {{ color: #3e2723; }}
    QTabBar::tab {{ background-color: #f4ebd9; color: #78350f; border: 1px solid #e7d8be; border-left: none; }}
    QTabBar::tab:selected {{ background-color: #b45309; color: #ffffff; border-right: 3px solid #92400e; }}
    QPushButton {{ background-color: #f4ebd9; color: #3e2723; border: 1px solid #dfcbb0; }}
    QPushButton:hover {{ background-color: #eaddc0; }}
    QPushButton#primary {{ background-color: #b45309; color: #ffffff; border: none; }}
    QPushButton#primary:hover {{ background-color: #92400e; }}
    QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
        background-color: #fffdfa; color: #3e2723; border: 1px solid #d5c2a3; border-radius: 6px; padding: 5px 8px;
    }}
    QGroupBox {{ border: 1px solid #d5c2a3; border-radius: 8px; margin-top: 10px; padding: 8px; background-color: #fffdfa; color: #b45309; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: #b45309; font-weight: bold; }}
    QTableWidget {{ background-color: #fffdfa; gridline-color: #f4ebd9; color: #3e2723; }}
    QHeaderView::section {{ background-color: #f4ebd9; color: #3e2723; border: 1px solid #d5c2a3; padding: 6px; font-weight: bold; }}
    QTableWidget::item:selected {{ background-color: #b45309; color: white; }}
    """,
}


def qss(theme_name: str) -> str:
    theme_name = {"dark": "black_amoled", "navy": "persian_blue"}.get(theme_name, theme_name)
    return THEMES.get(theme_name, THEMES["black_amoled"])
