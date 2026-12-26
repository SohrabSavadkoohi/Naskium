"""Split from features_extra.py; behavior unchanged."""
import math
from collections import Counter
from ..core import db
from .common import _books, _norm


def index_status():
    con = db.get_library_connection(readonly=True)
    try:
        books = con.execute("SELECT COUNT(*) FROM books").fetchone()[0]
        try:
            fts = con.execute("SELECT COUNT(*) FROM fts").fetchone()[0]
        except Exception:
            fts = 0
        indexed = con.execute(
            "SELECT COUNT(DISTINCT book_id) FROM pages").fetchone()[0]
        return books, indexed, fts
    finally:
        con.close()


def semantic_search(query, limit=20):
    docs = [(b, f"{b.get('title','')} {b.get('author','')} {b.get('description','')}")
            for b in _books()]
    toks = [Counter(_norm(t).split()) for _, t in docs]
    df = Counter(w for c in toks for w in c)
    n = max(1, len(docs))
    q = Counter(_norm(query).split())
    scored = []
    for (b, _), c in zip(docs, toks):
        score = sum((1 + math.log(c[w])) * math.log(1 + n / df[w])
                    for w in q if c.get(w))
        if score:
            scored.append((score, b))
    return [b for _, b in sorted(scored, key=lambda x: -x[0])[:limit]]
