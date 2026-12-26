"""Batch metadata with automatic backup, change log and field-level undo.

Before every run a timestamped copy of store.db is kept (last few) and
every filled field is logged to JSON, so «برگشت آخرین اجرا» can restore
exactly the fields that run changed — and only while they still hold
the value the run wrote, never clobbering a later manual edit.
Behavior otherwise unchanged: user-chosen language, empty fields only.
"""
import datetime
import json
import pathlib
import shutil
import sqlite3

from ..core import db
from ..core.common_paths import get_store_db_path
from .common import _books

FIELDS = ("author", "publisher", "year", "isbn", "description", "cover_url")
LOG_NAME = "batch_metadata_last_run.json"
BACKUP_KEEP = 3


def _backups_dir(db_path=None, backups_dir=None):
    if backups_dir:
        return pathlib.Path(backups_dir)
    base = pathlib.Path(db_path) if db_path else get_store_db_path()
    return base.parent / "backups"


def _log_path(db_path=None, backups_dir=None, log_path=None):
    if log_path:
        return pathlib.Path(log_path)
    return _backups_dir(db_path, backups_dir) / LOG_NAME


def backup_store_db(db_path=None, backups_dir=None, keep=BACKUP_KEEP):
    """Timestamped copy of store.db beside it; keep only the last few."""
    src = pathlib.Path(db_path) if db_path else get_store_db_path()
    if not src.is_file():
        return None
    folder = _backups_dir(db_path, backups_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = folder / f"store-{stamp}.db"
    n = 1
    while dest.exists():
        n += 1
        dest = folder / f"store-{stamp}-{n}.db"
    shutil.copy2(src, dest)
    old = sorted(folder.glob("store-*.db"))
    for extra in old[:-keep] if keep > 0 else old:
        try:
            extra.unlink()
        except OSError:
            pass
    return dest


def _connect(db_path=None):
    if db_path:
        con = sqlite3.connect(str(db_path), timeout=30)
        con.row_factory = sqlite3.Row
        return con
    return db.get_library_connection()


def _load_books(db_path=None):
    if not db_path:
        return _books()
    con = _connect(db_path)
    try:
        return [dict(r) for r in con.execute("SELECT * FROM books")]
    finally:
        con.close()


def _blank(value):
    return not str(value or "").strip()


def batch_metadata(lang, progress_cb=lambda msg: None, fetch=None,
                   db_path=None, backups_dir=None, log_path=None):
    if fetch is None:
        from ..core.metadata_fetcher import fetch_metadata_sequential as fetch
    backup = backup_store_db(db_path, backups_dir)
    changes = []
    books, done, skipped_lang, no_result = _load_books(db_path), 0, 0, 0
    for b in books:
        if (b.get("lang") or "").strip().lower() != lang:
            skipped_lang += 1
            continue
        if all(not _blank(b.get(f)) for f in FIELDS):
            continue
        progress_cb(b.get("title") or "")
        cand = fetch(b.get("title") or "", lang, lambda c, *a: True)
        if not cand:
            no_result += 1
            continue
        updates = {f: cand[f] for f in FIELDS
                   if _blank(b.get(f)) and not _blank(cand.get(f))}
        if updates:
            con = _connect(db_path)
            try:
                con.execute(
                    f"UPDATE books SET {', '.join(f'{k}=?' for k in updates)} WHERE id=?",
                    (*updates.values(), b["id"]))
                con.commit()
            finally:
                con.close()
            for field, value in updates.items():
                changes.append({"book_id": b["id"], "title": b.get("title") or "",
                                "field": field, "old": "", "new": value,
                                "source": cand.get("source") or ""})
            done += 1
    log_file = _log_path(db_path, backups_dir, log_path)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {"started": datetime.datetime.now().isoformat(timespec="seconds"),
               "lang": lang, "backup": str(backup) if backup else "",
               "changes": changes}
    tmp = log_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    tmp.replace(log_file)
    return done, skipped_lang, no_result


def undo_last_batch(db_path=None, backups_dir=None, log_path=None):
    """Restore fields changed by the last run; return fields restored.

    A field is restored only if it still holds the value the run wrote,
    so a later manual edit is never overwritten. The log is consumed.
    """
    log_file = _log_path(db_path, backups_dir, log_path)
    if not log_file.is_file():
        return 0
    try:
        changes = json.loads(log_file.read_text(encoding="utf-8")).get("changes", [])
    except Exception:
        changes = []
    restored = 0
    con = _connect(db_path)
    try:
        for ch in changes:
            field = ch.get("field")
            if field not in FIELDS:
                continue
            cur = con.execute(
                f"UPDATE books SET {field}=? WHERE id=? AND {field}=?",
                (ch.get("old") or "", ch.get("book_id"), ch.get("new")))
            restored += cur.rowcount
        con.commit()
    finally:
        con.close()
    try:
        log_file.unlink()
    except OSError:
        pass
    return restored
