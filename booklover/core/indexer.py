"""Background Book & Page Indexer for Naskium.

Extracts text from PDF, EPUB, TXT, DOCX, and BOK files,
populating the 'pages' and 'fts' full-text search tables.
"""
import html
import os
import pathlib
import re
from typing import Callable, Optional

import fitz  # PyMuPDF

from ..normalization import normalize
from .common_paths import get_books_dir, get_store_db_path
from .db import get_library_connection


def strip_html_tags(text: str) -> str:
    """Remove HTML/XML tags and unescape entities for clean full-text indexing (Task 2)."""
    if not text:
        return ""
    # Remove script and style blocks
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    # Remove XML/HTML tags
    t = re.sub(r"<[^>]+>", " ", t)
    # Unescape HTML entities
    t = html.unescape(t)
    # Collapse whitespace
    return re.sub(r"\s+", " ", t).strip()


def index_unindexed_books(progress_cb: Optional[Callable[[str, int, int], None]] = None) -> int:
    """Index any books in the database that have not had their pages extracted yet."""
    con = get_library_connection()
    try:
        # Books never indexed (done_pages=0 / pending) plus books
        # marked done but with no extracted pages at all (e.g. .bok
        # Shamela books, which the old extension list skipped, stayed
        # unsearchable forever). Persian/Arabic search depends on this.
        books = con.execute(
            "SELECT id, path, title, pages, done_pages FROM books "
            "WHERE done_pages = 0 OR state = 'pending' "
            "OR NOT EXISTS (SELECT 1 FROM pages WHERE pages.book_id = books.id)"
        ).fetchall()
        if not books:
            return 0

        books_dir = get_books_dir()
        total_indexed_pages = 0

        for b_idx, (b_id, rel_p, title, pages, done_pages) in enumerate(books, 1):
            p = books_dir / rel_p if not os.path.isabs(rel_p) else pathlib.Path(rel_p)
            if not p.exists():
                p = books_dir / pathlib.Path(rel_p).name
            if not p.exists():
                continue

            ext = p.suffix.lower()
            # Re-indexing must not duplicate pages/FTS rows: clear any
            # previous extraction for this book first (FTS is
            # contentless, so delete with the recomputed norm text).
            try:
                old = con.execute("SELECT id, body FROM pages WHERE book_id = ?", (b_id,)).fetchall()
                for old_id, old_body in old:
                    norm_old = normalize(strip_html_tags(old_body or ""))
                    try:
                        con.execute(
                            "INSERT INTO fts(fts, rowid, norm, rasm) VALUES('delete', ?, ?, ?)",
                            (old_id * 2, norm_old, norm_old))
                    except Exception:
                        pass
                if old:
                    con.execute("DELETE FROM pages WHERE book_id = ?", (b_id,))
                    con.commit()
            except Exception:
                con.rollback()
            if progress_cb:
                progress_cb(f"Indexing: {title}", b_idx, len(books))

            if ext == ".pdf":
                try:
                    doc = fitz.open(str(p))
                    page_count = len(doc)
                    for idx, page in enumerate(doc, 1):
                        raw = page.get_text()
                        if not raw.strip():
                            continue
                        cur = con.execute(
                            "INSERT INTO pages(book_id, n, body, method) VALUES (?, ?, ?, ?)",
                            (b_id, idx, raw, "text"),
                        )
                        pid = cur.lastrowid
                        norm_text = normalize(raw)
                        con.execute("INSERT INTO fts(rowid, norm, rasm) VALUES (?, ?, ?)", (pid * 2, norm_text, norm_text))
                        total_indexed_pages += 1

                    con.execute("UPDATE books SET pages = ?, done_pages = ?, state = 'done' WHERE id = ?", (page_count, page_count, b_id))
                    con.commit()
                    doc.close()
                except Exception as e:
                    con.execute("UPDATE books SET state = 'error', error = ? WHERE id = ?", (str(e), b_id))
                    con.commit()
            elif ext in (".epub", ".txt", ".md", ".docx", ".bok",
                         ".html", ".htm", ".mobi", ".azw", ".azw3"):
                try:
                    from ..rendering.flow_engine import FlowDocument
                    flow_doc = FlowDocument(str(p))
                    sec_count = len(flow_doc.sections)
                    for idx, sec in enumerate(flow_doc.sections, 1):
                        raw = sec.get("content", "")
                        if not raw.strip():
                            continue
                        cur = con.execute(
                            "INSERT INTO pages(book_id, n, head, body, method) VALUES (?, ?, ?, ?, ?)",
                            (b_id, idx, sec.get("title", ""), raw, "flow"),
                        )
                        pid = cur.lastrowid
                        clean_raw = strip_html_tags(raw)
                        norm_text = normalize(clean_raw)
                        con.execute("INSERT INTO fts(rowid, norm, rasm) VALUES (?, ?, ?)", (pid * 2, norm_text, norm_text))
                        total_indexed_pages += 1

                    con.execute("UPDATE books SET pages = ?, done_pages = ?, state = 'done' WHERE id = ?", (sec_count, sec_count, b_id))
                    con.commit()
                except Exception as e:
                    con.execute("UPDATE books SET state = 'error', error = ? WHERE id = ?", (str(e), b_id))
                    con.commit()

        return total_indexed_pages
    finally:
        con.close()
