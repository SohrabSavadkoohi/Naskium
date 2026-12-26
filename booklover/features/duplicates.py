"""Split from features_extra.py; behavior unchanged."""
import hashlib, re
from collections import defaultdict
from pathlib import Path
from ..core.common_paths import resolve_book_file
from .common import _books, _norm


def find_duplicates():
    groups = defaultdict(list)
    for b in _books():
        isbn = re.sub(r"[^0-9Xx]", "", b.get("isbn") or "")
        if isbn:
            groups[("isbn", isbn)].append(b)
        key = (_norm(b.get("title")), _norm(b.get("author")))
        if key[0]:
            groups[("title",) + key].append(b)
        try:
            p = resolve_book_file(b.get("path") or "")
            if p and Path(p).exists():
                h = hashlib.sha256()
                with open(p, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
                groups[("hash", h.hexdigest())].append(b)
        except Exception:
            pass
    seen, out = set(), []
    for (kind, *_), items in groups.items():
        ids = tuple(sorted(i["id"] for i in items))
        if len(items) > 1 and ids not in seen:
            seen.add(ids)
            out.append((kind, items))
    return out
