import os
import pathlib
import sys

# Suppress PyMuPDF from auto-loading optional ONNX layout models
for _m in ("pymupdf.layout", "pymupdf4llm", "pymupdf4llm.helpers", "pymupdf4llm.helpers.document_layout",
           "pymupdf4llm.helpers.utils", "pymupdf4llm.ocr", "pymupdf4llm.ocr.analyze_page"):
    sys.modules.setdefault(_m, None)

# macOS bundle: point QtWebEngine at bundled helper wherever PyInstaller put it
if getattr(sys, 'frozen', False) and sys.platform == 'darwin' and 'QTWEBENGINEPROCESS_PATH' not in os.environ:
    for _root, _dirs, _files in os.walk(getattr(sys, '_MEIPASS', '')):
        if 'QtWebEngineProcess' in _files and 'QTWEBENGINEPROCESS_PATH' not in os.environ:
            os.environ['QTWEBENGINEPROCESS_PATH'] = os.path.join(_root, 'QtWebEngineProcess')
        if 'qtwebengine_resources.pak' in _files and 'QTWEBENGINE_RESOURCES_PATH' not in os.environ:
            os.environ['QTWEBENGINE_RESOURCES_PATH'] = _root

# Add application root to sys.path
app_root = str(pathlib.Path(__file__).resolve().parent)
if app_root not in sys.path:
    sys.path.insert(0, app_root)

# Explicitly add bundled PyQt6 to sys.path
if getattr(sys, 'frozen', False):
    try:
        import PyQt6.QtNetwork
        import PyQt6.QtCore
        import PyQt6.QtGui
        import PyQt6.QtWidgets
    except Exception:
        pass

    # PyInstaller puts libraries in _internal
    internal_path = os.path.join(sys._MEIPASS, '_internal')
    if internal_path not in sys.path:
        sys.path.insert(0, internal_path)

    # Try to find the actual site-packages or PyQt6 directory
    # It might be directly under _internal or deeper
    for root, dirs, files in os.walk(sys._MEIPASS):
        if 'PyQt6' in dirs:
            pyqt_path = os.path.join(root, 'PyQt6')
            if pyqt_path not in sys.path:
                sys.path.insert(0, pyqt_path)
            # Add the Qt6/bin to the system path for DLL loading
            qt_bin_path = os.path.join(pyqt_path, 'Qt6', 'bin')
            if qt_bin_path not in os.environ['PATH']:
                os.environ['PATH'] = qt_bin_path + os.pathsep + os.environ['PATH']
            break

from booklover.ui.main_window import run

main = run

if __name__ == "__main__":
    run()
