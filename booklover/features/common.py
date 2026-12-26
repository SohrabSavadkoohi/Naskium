"""Split from features_extra.py; behavior unchanged."""
import re, unicodedata
from ..core import db

LANGS = [('fa', 'فارسی'), ('ar', 'العربية'), ('en', 'English'), ('he', 'עברית')]


def _books():
    con = db.get_library_connection(readonly=True)
    try:
        return [dict(r) for r in con.execute("SELECT * FROM books")]
    finally:
        con.close()


def _norm(s):
    s = unicodedata.normalize("NFKC", (s or "").lower())
    s = re.sub(r"[\u064b-\u0652\u0640]", "", s).replace("ي", "ی").replace("ك", "ک")
    return re.sub(r"[^\w]+", " ", s).strip()
