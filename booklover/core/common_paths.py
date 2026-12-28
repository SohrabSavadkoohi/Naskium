"""Common paths and environmental setup for Naskium.

All data folders are maintained inside the application root in resources/:
    resources/books/    -> User book files (PDF, EPUB, MOBI, DOCX, etc.)
    resources/store/    -> SQLite databases (library.db, store.db, notes.db)
    resources/outputs/  -> Generated exports and cached rendered images
"""
import os
import pathlib
import sys
import time
from typing import Optional

# Prevent PyMuPDF from auto-loading optional ONNX layout models
for _m in ("pymupdf.layout", "pymupdf4llm", "pymupdf4llm.helpers", "pymupdf4llm.helpers.document_layout",
           "pymupdf4llm.helpers.utils", "pymupdf4llm.ocr", "pymupdf4llm.ocr.analyze_page"):
    sys.modules.setdefault(_m, None)

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def open_path(path, verb=None) -> bool:
    """Open a file/folder with the OS default handler.

    verb="print" is honoured on Windows (os.startfile print verb, as
    before); on Linux/macOS the file simply opens for printing there.
    """
    import subprocess
    p = str(path)
    try:
        if IS_WIN:
            if verb:
                os.startfile(p, verb)  # noqa: S606 - Windows only
            else:
                os.startfile(p)  # noqa: S606 - Windows only
        elif IS_MAC:
            subprocess.Popen(["open", p])
        else:
            subprocess.Popen(["xdg-open", p])
        return True
    except Exception:
        return False


def get_app_root() -> pathlib.Path:
    """Return the application directory (where EXE lives if frozen, or Naskium root if script)."""
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).resolve().parent
    # __file__ is in booklover/core/common_paths.py -> parent(core) -> parent(booklover) -> parent(Naskium root)
    return pathlib.Path(__file__).resolve().parent.parent.parent


def get_resources_dir() -> pathlib.Path:
    if getattr(sys, "frozen", False) and not IS_WIN:
        # A frozen Linux/macOS binary may live in a read-only location
        # (AppImage mount, /usr/bin, .app bundle): user data belongs in
        # the per-user data dir, not beside the binary. Windows keeps
        # the established beside-the-exe layout unchanged.
        if IS_MAC:
            base = pathlib.Path.home() / "Library" / "Application Support" / "Naskium"
        else:
            base = pathlib.Path(os.environ.get(
                "XDG_DATA_HOME", str(pathlib.Path.home() / ".local" / "share"))) / "Naskium"
        res = base / "resources"
    else:
        res = get_app_root() / "resources"
    (res / "books").mkdir(parents=True, exist_ok=True)
    (res / "store").mkdir(parents=True, exist_ok=True)
    (res / "outputs").mkdir(parents=True, exist_ok=True)
    return res


def get_books_dir() -> pathlib.Path:
    return get_resources_dir() / "books"


def get_store_dir() -> pathlib.Path:
    return get_resources_dir() / "store"


def get_outputs_dir() -> pathlib.Path:
    return get_resources_dir() / "outputs"


def get_store_db_path() -> pathlib.Path:
    return get_store_dir() / "store.db"


def get_notes_db_path() -> pathlib.Path:
    return get_store_dir() / "notes.db"


def get_progress_path() -> pathlib.Path:
    return get_store_dir() / "progress.json"


def get_images_dir() -> pathlib.Path:
    p = get_outputs_dir() / "page-images"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_now_str() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def resolve_book_file(path_str: str) -> Optional[pathlib.Path]:
    """Find a book file whether it is stored as relative, absolute, or moved."""
    if not path_str:
        return None
    p = pathlib.Path(path_str)
    if p.is_file():
        return p

    # Check relative to resources/books
    b_dir = get_books_dir()
    cands = [
        b_dir / p,
        b_dir / p.name,
        b_dir / p.as_posix().lstrip("/\\"),
    ]
    for c in cands:
        if c.is_file():
            return c
    return None
