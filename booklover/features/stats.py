"""Reading stats: progress plus recorded session time/speed."""
import json
from ..core.common_paths import get_progress_path
from ..core.reading_sessions import load_sessions, reading_speed
from .common import _books


def reading_stats(sessions_path=None, progress_path=None):
    """Return (total_pages, done_pages, unfinished, has_data).

    unfinished is a list of dicts: title, done (current page), pages,
    seconds (recorded reading time), pages_read, speed (pages/hour or
    None when not enough recorded data yet).
    """
    books = _books()
    progress = {}
    try:
        progress = json.loads(
            (progress_path or get_progress_path()).read_text(encoding="utf-8"))
    except Exception:
        pass
    sessions = load_sessions(sessions_path)
    unfinished, total_pages, done_pages = [], 0, 0
    for b in books:
        pages = b.get("pages") or 0
        entry = progress.get(str(b["id"])) or progress.get(b.get("path") or "") or {}
        session = sessions.get(str(b["id"])) or sessions.get(b.get("path") or "") or {}
        current = 0
        if isinstance(session, dict):
            current = int(session.get("last_page") or 0)
        if isinstance(entry, dict):
            current = max(current, int(entry.get("page") or entry.get("done_pages") or 0))
        if not current:
            # Legacy fallback: done_pages is the indexer's page count,
            # so it only means "read" when strictly inside the book.
            legacy = b.get("done_pages") or 0
            current = legacy if pages and legacy < pages else 0
        total_pages += pages
        done_pages += min(current, pages) if pages else current
        if pages and 0 < current < pages:
            seconds = float(session.get("seconds") or 0) if isinstance(session, dict) else 0
            read = int(session.get("pages_read") or 0) if isinstance(session, dict) else 0
            unfinished.append({
                "title": b.get("title") or "", "done": current, "pages": pages,
                "seconds": seconds, "pages_read": read,
                "speed": reading_speed(read, seconds),
            })
    return total_pages, done_pages, unfinished, bool(progress or sessions)
