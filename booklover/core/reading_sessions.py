"""Persisted reading sessions: seconds and pages read per book.

Stored as reading_stats.json beside progress.json in resources/store.
Writes are atomic (tmp file + replace). Keys are the book id as text
when the book is in the library, else its file path.
"""
import json
import pathlib

from .common_paths import get_store_dir

FILE_NAME = "reading_stats.json"


def sessions_path(path=None):
    return pathlib.Path(path) if path else get_store_dir() / FILE_NAME


def load_sessions(path=None):
    try:
        data = json.loads(sessions_path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def record_session(key, seconds, pages_read=0, last_page=None,
                   total_pages=None, title="", path=None):
    """Accumulate one finished reading session for a book."""
    if not key or seconds is None or float(seconds) < 1:
        return None
    file = sessions_path(path)
    data = load_sessions(file)
    entry = data.get(str(key)) or {}
    entry["seconds"] = round(float(entry.get("seconds") or 0) + float(seconds), 1)
    entry["pages_read"] = int(entry.get("pages_read") or 0) + max(0, int(pages_read or 0))
    entry["sessions"] = int(entry.get("sessions") or 0) + 1
    if last_page:
        entry["last_page"] = int(last_page)
    if total_pages:
        entry["total_pages"] = int(total_pages)
    if title:
        entry["title"] = title
    data[str(key)] = entry
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(file)
    return entry


def pages_delta(old_page, new_page):
    """Pages genuinely turned between two page reports.

    Forward steps of 1..5 count; jumps (table of contents, search
    hits) and going backwards do not inflate pages read.
    """
    try:
        delta = int(new_page) - int(old_page)
    except (TypeError, ValueError):
        return 0
    return delta if 1 <= delta <= 5 else 0


def reading_speed(pages_read, seconds):
    """Pages per hour, or None until there is enough real data."""
    if not pages_read or not seconds or float(seconds) < 60:
        return None
    return round(float(pages_read) * 3600.0 / float(seconds), 1)


def format_duration(seconds):
    """Seconds as H:MM:SS (or M:SS under an hour)."""
    total = int(round(float(seconds or 0)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
