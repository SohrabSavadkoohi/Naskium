# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Naskium.

import os
import sys

base_dir = os.path.dirname(os.path.abspath(SPEC))

block_cipher = None

# Use collect_all to automatically find all PyQt6 components and dependencies
from PyInstaller.utils.hooks import collect_all, collect_submodules
datas, binaries, hiddenimports = collect_all('PyQt6')
hiddenimports += collect_submodules('booklover')
hiddenimports += collect_submodules('access_parser') + collect_submodules('construct') + ['pyodbc']

a = Analysis(
    [os.path.join(base_dir, 'run.py')],
    pathex=[base_dir],
    binaries=binaries,
    datas=datas + [
        (os.path.join(base_dir, 'booklover'), 'booklover'),
        (os.path.join(base_dir, 'booklover', 'ui', 'icon.png'), 'booklover/ui'),
        (os.path.join(base_dir, 'booklover', 'ui', 'icon.ico'), 'booklover/ui'),
        (os.path.join(base_dir, 'icon.ico'), '.'),
        (os.path.join(base_dir, 'icon.png'), '.'),
        (os.path.join(base_dir, 'booklover', 'assets', 'fonts'), 'booklover/assets/fonts'),
    ],
    hiddenimports=hiddenimports + [
        'sqlite3', '_sqlite3', 'asyncio', 'csv', 'difflib', 'struct', 'unicodedata',
        'xml', 'xml.sax', 'xml.sax.saxutils', 'zipfile', 'zlib', 'hashlib',
        'winrt.windows.media.ocr', 'winrt.windows.globalization', 'winrt.windows.graphics.imaging',
        'winrt.windows.storage.streams', 'winrt.windows.foundation', 'winrt.windows.foundation.collections',
        'pymupdf', 'fitz', 'openpyxl', 'edge_tts', 'aiohttp',
        'PyQt6.QtNetwork', 'PyQt6.QtWebEngineCore', 'PyQt6.QtWebEngineWidgets',
        'booklover.core', 'booklover.core.common_paths', 'booklover.core.db',
        'booklover.core.metadata_fetcher', 'booklover.core.ablibrary_client',
        'booklover.core.batch_ocr', 'booklover.citations',
        'booklover.citations.citation_formatter', 'booklover.citations.academic_exchange',
        'booklover.ai', 'booklover.ai.ai_manager', 'booklover.rendering',
        'booklover.rendering.page_renderer', 'booklover.rendering.flow_engine',
        'booklover.ocr_check', 'booklover.tess_installer', 'booklover.ocr_helper',
        'booklover.translator', 'booklover.translator.translator_engine',
        'booklover.ui.translator_tab', 'booklover.ui.theme', 'booklover.ui.scroll_helper',
        'booklover.ui.library_tab', 'booklover.ui.reader_tab', 'booklover.ui.reader_sidebar',
        'booklover.ui.reader_dialogs', 'booklover.ui.print_dialog', 'booklover.ui.curated_tab',
        'booklover.ui.online_libraries', 'booklover.ui.knowledge_graph',
        'booklover.ui.search_tab', 'booklover.ui.all_results_tab', 'booklover.ui.help_tab',
        'booklover.ui.settings_tab', 'booklover.ui.main_window',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='Naskium',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(base_dir, 'icon.ico'),
)
