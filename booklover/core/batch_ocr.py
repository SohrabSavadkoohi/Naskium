"""Library Batch OCR Worker for Naskium (Phase 1).
Performs background OCR across all pages of a selected book without freezing GUI,
extracts text via embedded Tesseract or WinRT OCR, and injects pages into SQLite FTS5 store.db.
"""
import pathlib
from typing import Optional

import fitz  # PyMuPDF
from PyQt6.QtCore import QThread, pyqtSignal

from ..ocr_helper import ocr_page
from . import db


class BatchOcrWorker(QThread):
    """Background worker that performs OCR on an entire book page-by-page."""

    progress = pyqtSignal(int, int)       # (current_page, total_pages)
    pageCompleted = pyqtSignal(int, str)  # (page_num, extracted_text)
    finishedSuccess = pyqtSignal(int)     # (total_pages_ocrd)
    error = pyqtSignal(str)

    def __init__(self, book_id: int, file_path: str, parent=None):
        super().__init__(parent)
        self.book_id = book_id
        self.file_path = file_path
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        p = pathlib.Path(self.file_path)
        if not p.is_file():
            self.error.emit(f"File not found: {self.file_path}")
            return

        con = None
        try:
            doc = fitz.open(str(p))
            total = len(doc)
            con = db.get_library_connection()

            for i in range(total):
                if self._is_cancelled:
                    break

                page_num = i + 1
                self.progress.emit(page_num, total)

                # Check if page already has good text
                page = doc[i]
                raw_text = page.get_text().strip()

                if len(raw_text) > 40:
                    text_to_save = raw_text
                else:
                    # Run OCR on page pixmap
                    pix = page.get_pixmap(dpi=150)
                    text_to_save = ocr_page(pix.tobytes("png")) or ""

                if text_to_save:
                    con.execute(
                        """
                        INSERT OR REPLACE INTO pages (book_id, page_num, content, unit, method)
                        VALUES (?, ?, ?, 'صفحة', 'ocr')
                        """,
                        (self.book_id, page_num, text_to_save),
                    )
                    # Also insert into FTS index
                    try:
                        con.execute(
                            """
                            INSERT OR REPLACE INTO fts (rowid, content, book, author, volume, page)
                            VALUES (?, ?, ?, '', '1', ?)
                            """,
                            (self.book_id * 100000 + page_num, text_to_save, p.stem, page_num),
                        )
                    except Exception:
                        pass

                con.commit()
                self.pageCompleted.emit(page_num, text_to_save)

            doc.close()
            self.finishedSuccess.emit(total)
        except Exception as e:
            self.error.emit(str(e))
        finally:
            if con:
                con.close()
