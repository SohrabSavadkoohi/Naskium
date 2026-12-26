"""Database management and schema initialization for Naskium.

Maintains:
- books: book metadata and relative paths
- pages: full page bodies, footnotes, and layout word boxes
- toc: table of contents hierarchy
- fts: SQLite FTS5 search index
- curated_items: highlights, favorites, and research notes
"""
import json
import sqlite3
import zlib
from typing import Any, Dict, List, Optional, Tuple

from .common_paths import get_notes_db_path, get_now_str, get_store_db_path

LIBRARY_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS books(
  id INTEGER PRIMARY KEY,
  path TEXT UNIQUE NOT NULL,
  source TEXT,
  kind TEXT,
  size INTEGER, mtime REAL, fingerprint TEXT,
  title TEXT, title_source TEXT, author TEXT, death TEXT, fann TEXT, notes TEXT, hints TEXT,
  series TEXT, volume INTEGER,
  unit TEXT DEFAULT 'page', approx INTEGER DEFAULT 0,
  pages INTEGER DEFAULT 0, done_pages INTEGER DEFAULT 0,
  ocr_pages INTEGER DEFAULT 0, weak_pages INTEGER DEFAULT 0, printed_pages INTEGER DEFAULT 0,
  scanned_guess INTEGER DEFAULT 0,
  state TEXT DEFAULT 'pending', error TEXT,
  added TEXT, updated TEXT
);
CREATE TABLE IF NOT EXISTS pages(
  id INTEGER PRIMARY KEY,
  book_id INTEGER NOT NULL,
  n INTEGER NOT NULL,
  printed TEXT, vol INTEGER, method TEXT, conf REAL,
  head TEXT, body TEXT, foot TEXT,
  boxes BLOB,
  UNIQUE(book_id, n)
);
CREATE INDEX IF NOT EXISTS idx_pages_book ON pages(book_id, n);
CREATE TABLE IF NOT EXISTS toc(book_id INTEGER, n INTEGER, level INTEGER, title TEXT);
CREATE INDEX IF NOT EXISTS idx_toc_book ON toc(book_id, n);
"""

FTS_SCHEMA = "CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(norm, rasm, content='', tokenize='unicode61 remove_diacritics 0')"

CURATED_SCHEMA = """
CREATE TABLE IF NOT EXISTS curated_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,         -- 'highlight', 'favorite', 'research_fiche'
    book_id INTEGER NOT NULL,
    rel_path TEXT NOT NULL,
    book_title TEXT NOT NULL,
    author TEXT,
    volume TEXT,
    chapter TEXT,
    section TEXT,
    page_num TEXT,
    quote TEXT NOT NULL,
    color TEXT DEFAULT '#fef08a',   -- Pastel highlight color hex
    user_note TEXT,
    tags TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_curated_cat ON curated_items(category);
CREATE INDEX IF NOT EXISTS idx_curated_book ON curated_items(book_id);
"""


def get_library_connection(readonly: bool = False) -> sqlite3.Connection:
    """Connect to library store database."""
    db_path = get_store_db_path()
    if readonly:
        if not db_path.exists():
            raise FileNotFoundError("Library database not found. Please sync library.")
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=30)
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(db_path), timeout=30)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.executescript(LIBRARY_SCHEMA)
        con.execute(FTS_SCHEMA)
        con.executescript(CURATED_SCHEMA)
        # Dynamic schema migration for rich metadata and language
        for col, ctype in (("lang", "TEXT DEFAULT 'fa'"), ("publisher", "TEXT"), ("year", "TEXT"), ("isbn", "TEXT"), ("description", "TEXT"), ("cover_url", "TEXT")):
            try:
                con.execute(f"ALTER TABLE books ADD COLUMN {col} {ctype}")
            except Exception:
                pass
        con.commit()

    con.row_factory = sqlite3.Row
    return con


def get_notes_connection() -> sqlite3.Connection:
    """Connect to dedicated notes/curated database."""
    db_path = get_notes_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(db_path), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(CURATED_SCHEMA)
    con.commit()
    return con


# ── Curated Items CRUD (Highlights, Favorites, Research Fiches) ──

def add_curated_item(
    category: str,
    book_id: int,
    rel_path: str,
    book_title: str,
    quote: str,
    author: Optional[str] = None,
    volume: Optional[str] = None,
    chapter: Optional[str] = None,
    section: Optional[str] = None,
    page_num: Optional[str] = None,
    color: str = "#fef08a",
    user_note: Optional[str] = None,
    tags: Optional[str] = None,
) -> int:
    """Insert a new curated item into the database."""
    con = get_notes_connection()
    try:
        now = get_now_str()
        cur = con.execute(
            """
            INSERT INTO curated_items (
                category, book_id, rel_path, book_title, author, volume,
                chapter, section, page_num, quote, color, user_note, tags,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                category,
                book_id,
                rel_path,
                book_title,
                author or "",
                volume or "",
                chapter or "",
                section or "",
                str(page_num or ""),
                quote,
                color or "#fef08a",
                user_note or "",
                tags or "",
                now,
                now,
            ),
        )
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def get_curated_items(
    category: Optional[str] = None,
    book_id: Optional[int] = None,
    search_query: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve curated items filtered by category, book or search text."""
    con = get_notes_connection()
    try:
        sql = "SELECT * FROM curated_items WHERE 1=1"
        params: List[Any] = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if book_id is not None:
            sql += " AND book_id = ?"
            params.append(book_id)
        if search_query:
            sql += " AND (quote LIKE ? OR user_note LIKE ? OR book_title LIKE ?)"
            pat = f"%{search_query}%"
            params.extend([pat, pat, pat])

        sql += " ORDER BY id DESC"
        rows = con.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def update_curated_item(
    item_id: int,
    user_note: Optional[str] = None,
    color: Optional[str] = None,
    chapter: Optional[str] = None,
    section: Optional[str] = None,
    tags: Optional[str] = None,
) -> bool:
    """Update note, color or chapter/section details of an existing item."""
    con = get_notes_connection()
    try:
        updates = []
        params: List[Any] = []
        if user_note is not None:
            updates.append("user_note = ?")
            params.append(user_note)
        if color is not None:
            updates.append("color = ?")
            params.append(color)
        if chapter is not None:
            updates.append("chapter = ?")
            params.append(chapter)
        if section is not None:
            updates.append("section = ?")
            params.append(section)
        if tags is not None:
            updates.append("tags = ?")
            params.append(tags)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(get_now_str())
        params.append(item_id)

        sql = f"UPDATE curated_items SET {', '.join(updates)} WHERE id = ?"
        cur = con.execute(sql, params)
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


def delete_curated_item(item_id: int) -> bool:
    """Delete a curated item by ID."""
    con = get_notes_connection()
    try:
        cur = con.execute("DELETE FROM curated_items WHERE id = ?", (item_id,))
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()
