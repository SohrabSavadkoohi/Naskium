# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Naskium on macOS (.app bundle, onedir).
# UNSIGNED: no Apple Developer ID, so Gatekeeper will warn on first
# launch; users must right-click -> Open (documented for the release
# notes). User data goes to ~/Library/Application Support/Naskium
# (see common_paths); the .app itself stays read-only-safe.
# Build on the target architecture: macos-latest runners are Apple
# Silicon (arm64); macos-13 runners are Intel (x86_64).
import os

base_dir = os.path.dirname(os.path.abspath(SPEC))

from PyInstaller.utils.hooks import collect_all, collect_submodules
# Do NOT collect_all('PyQt6') on macOS: it duplicates Qt .framework
# entries and COLLECT dies on a symlink collision
# (Versions/Current/QtQuickControls2Macos, run #2 2026-12-28).
# PyInstaller's PyQt6 hooks collect the needed frameworks/plugins.
datas, binaries, hiddenimports = [], [], []
# QtWebEngineProcess helper is not collected by hooks (run #6 smoke:
# app aborts searching Frameworks/.../Helpers/QtWebEngineProcess.app).
# Add the helper .app explicitly at the searched location.
try:
    import PyQt6 as _pyqt6
    _qt6 = os.path.join(os.path.dirname(_pyqt6.__file__), 'Qt6')
    _helper = os.path.join(_qt6, 'lib', 'QtWebEngineCore.framework',
                           'Helpers', 'QtWebEngineProcess.app')
    for _sub in ('resources', 'translations'):
        _src = os.path.join(_qt6, _sub)
        if os.path.isdir(_src):
            datas.append((_src, os.path.join('PyQt6', 'Qt6', _sub)))
    if os.path.isdir(_helper):
        datas.append((_helper,
                      'PyQt6/Qt6/lib/QtWebEngineCore.framework/Helpers/QtWebEngineProcess.app'))
except Exception:
    pass
for _pkg in ('keyring',):
    try:
        _d, _b, _h = collect_all(_pkg)
        datas += _d; binaries += _b; hiddenimports += _h
    except Exception:
        pass
hiddenimports += collect_submodules('booklover')
hiddenimports += collect_submodules('access_parser') + collect_submodules('construct')

a = Analysis(
    [os.path.join(base_dir, 'run.py')],
    pathex=[base_dir],
    binaries=binaries,
    datas=datas + [
        (os.path.join(base_dir, 'booklover'), 'booklover'),
        (os.path.join(base_dir, 'icon.png'), '.'),
        (os.path.join(base_dir, 'booklover', 'assets', 'fonts'),
         'booklover/assets/fonts'),
    ],
    hiddenimports=hiddenimports + [
        'sqlite3', '_sqlite3', 'asyncio', 'csv', 'difflib', 'struct',
        'unicodedata', 'xml', 'xml.sax', 'xml.sax.saxutils', 'zipfile',
        'zlib', 'hashlib', 'pymupdf', 'fitz', 'openpyxl', 'edge_tts',
        'aiohttp', 'PyQt6.QtNetwork', 'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebEngineWidgets',
    ],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter', 'winrt', 'pyodbc'],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='Naskium', debug=False, strip=False, upx=False,
    console=False, icon=os.path.join(base_dir, 'icon.icns'),
    target_arch=os.environ.get('NASKIUM_TARGET_ARCH') or None,
)
coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name='Naskium',
)
app = BUNDLE(
    coll,
    name='Naskium.app',
    icon=os.path.join(base_dir, 'icon.icns'),
    bundle_identifier='io.github.sohrabsavadkoohi.naskium',
    info_plist={
        'CFBundleDisplayName': 'Naskium',
        'NSHighResolutionCapable': True,
    },
)
