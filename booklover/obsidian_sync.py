"""Real Obsidian connection for Naskium.

Two-way sync with an Obsidian vault (a folder of Markdown files):
- Export: every book -> Books/<title>.md (frontmatter + metadata),
  every curated item (highlight/favorite/comment/note/annotation/
  fiche) -> Notes/<id>-<slug>.md with [[wikilinks]] to its book and
  to [[concepts]] found in the note/tags, plus a Naskium Index.md.
  Obsidian's own graph then shows the same network as the in-app
  knowledge graph, from real files.
- Import: edits made in Obsidian to a fiche note's body (below the
  `---` marker line) are read back into the item's user_note.
Files carry `naskium_id` frontmatter so re-sync updates in place and
never duplicates. Nothing outside the chosen vault folder is touched.
"""
import pathlib
import re

from .core import db

_MARKER = "<!-- naskium:note-below -->"
_ILLEGAL = re.compile(r'[\\/:*?"<>|#^\[\]]')


def _safe_name(text: str, fallback: str = "untitled") -> str:
    name = _ILLEGAL.sub(" ", (text or "")).strip()
    name = re.sub(r"\s+", " ", name)[:80].strip()
    return name or fallback


def _frontmatter(pairs) -> str:
    lines = ["---"]
    for k, v in pairs:
        v = str(v if v is not None else "").replace('"', "'").replace("\n", " ")
        lines.append(f'{k}: "{v}"')
    lines.append("---")
    return "\n".join(lines)


def export_vault(vault: pathlib.Path) -> dict:
    vault = pathlib.Path(vault)
    books_dir = vault / "Books"
    fiches_dir = vault / "Notes"
    books_dir.mkdir(parents=True, exist_ok=True)
    fiches_dir.mkdir(parents=True, exist_ok=True)

    con = db.get_library_connection(readonly=True)
    books = [dict(r) for r in con.execute(
        "SELECT id, title, author, fann, volume, lang, publisher, year, isbn, path FROM books")]
    con.close()
    book_note = {}
    for b in books:
        name = _safe_name(b.get("title"), f"book-{b['id']}")
        book_note[b["id"]] = name
        body = [
            _frontmatter([
                ("naskium_book_id", b["id"]), ("title", b.get("title")),
                ("author", b.get("author")), ("category", b.get("fann")),
                ("volume", b.get("volume")), ("language", b.get("lang")),
                ("publisher", b.get("publisher")), ("year", b.get("year")),
                ("isbn", b.get("isbn")), ("tags", "naskium/book"),
            ]),
            "", f"# {b.get('title') or name}", "",
            f"- Author: {b.get('author') or ''}",
            f"- Category: {b.get('fann') or ''}",
            f"- Volume: {b.get('volume') or ''}",
            f"- File: `{b.get('path') or ''}`", "",
        ]
        (books_dir / f"{name}.md").write_text("\n".join(body), encoding="utf-8")

    items = db.get_curated_items()
    for it in items:
        slug = _safe_name(it.get("user_note") or it.get("quote") or it.get("category"),
                          "fiche")
        fname = f"{it['id']}-{slug}.md"
        book_link = book_note.get(it.get("book_id")) or _safe_name(it.get("book_title"), "book")
        concepts = sorted(set(re.findall(r"\[\[(.*?)\]\]",
                                         f"{it.get('user_note') or ''} {it.get('tags') or ''}")))
        lines = [
            _frontmatter([
                ("naskium_id", it["id"]), ("category", it.get("category")),
                ("book", it.get("book_title")), ("page", it.get("page_num")),
                ("tags", "naskium/fiche"),
            ]),
            "", f"Book: [[{book_link}]]  ·  Page: {it.get('page_num') or ''}", "",
            "> " + (it.get("quote") or "").replace("\n", "\n> "), "",
            _MARKER, "", it.get("user_note") or "", "",
        ]
        if concepts:
            lines.append("Concepts: " + " ".join(f"[[{c.strip()}]]" for c in concepts if c.strip()))
        (fiches_dir / fname).write_text("\n".join(lines), encoding="utf-8")

    index = ["# Naskium Index", "",
             f"Books: {len(books)}  ·  Fiches: {len(items)}", "",
             "## Books", ""]
    index += [f"- [[{book_note[b['id']]}]]" for b in books]
    (vault / "Naskium Index.md").write_text("\n".join(index), encoding="utf-8")
    return {"books": len(books), "fiches": len(items), "vault": str(vault)}


def import_vault(vault: pathlib.Path) -> dict:
    """Read back note-body edits made in Obsidian into user_note."""
    fiches_dir = pathlib.Path(vault) / "Notes"
    updated = 0
    if not fiches_dir.is_dir():
        return {"updated": 0}
    existing = {it["id"]: it for it in db.get_curated_items()}
    for f in fiches_dir.glob("*.md"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'naskium_id:\s*"?(\d+)"?', text)
        if not m or _MARKER not in text:
            continue
        item_id = int(m.group(1))
        if item_id not in existing:
            continue
        body = text.split(_MARKER, 1)[1].strip()
        body = re.sub(r"\nConcepts:.*$", "", body, flags=re.S).strip()
        if body != (existing[item_id].get("user_note") or "").strip():
            db.update_curated_item(item_id, user_note=body)
            updated += 1
    return {"updated": updated}


def sync_vault(vault) -> dict:
    imported = import_vault(vault)
    exported = export_vault(vault)
    return {**exported, **imported}
