"""Split from features_extra.py; behavior unchanged."""
def _notes_text(items):
    lines = []
    for it in items:
        lines.append(f"{it.get('book_title','')} — {it.get('author') or ''} "
                     f"(p. {it.get('page_num') or ''}) [{it.get('category','')}]")
        lines.append(it.get("quote") or "")
        if it.get("user_note"):
            lines.append(it["user_note"])
        lines.append("")
    return "\n".join(lines)


def export_notes_pdf(items, dest):
    import fitz
    doc, page, y = fitz.open(), None, 0
    for line in _notes_text(items).splitlines():
        if page is None or y > 800:
            page, y = doc.new_page(), 40
        page.insert_text((40, y), line[:110], fontsize=11)
        y += 16
    doc.save(dest)
    doc.close()


def export_notes_docx(items, dest):
    from ..citations.docx_exporter import export_synthesis_to_docx
    return export_synthesis_to_docx("Naskium Notes", _notes_text(items), [], dest)
