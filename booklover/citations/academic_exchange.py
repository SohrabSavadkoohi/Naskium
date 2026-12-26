"""Academic Exchange: Zotero & EndNote BibTeX (.bib) and RIS (.ris) Import/Export.
Provides bidirectional exchange for books and research notes in Naskium (Phase 1).
"""
import os
import pathlib
import re
from typing import Dict, List


def export_to_bibtex(books: List[dict], file_path: str) -> bool:
    """Export a list of books/fiches to standard BibTeX (.bib) format."""
    try:
        entries = []
        for b in books:
            b_id = b.get("id", "book")
            title = b.get("title") or "Untitled"
            author = b.get("author") or "Unknown"
            year = b.get("year") or ""
            publisher = b.get("publisher") or ""
            vol = b.get("volume") or ""
            key = re.sub(r'[^a-zA-Z0-9]', '', author.split()[0] if author else "Book") + str(b_id)

            bib_entry = [f"@book{{{key},"]
            bib_entry.append(f"  title = {{{title}}},")
            bib_entry.append(f"  author = {{{author}}},")
            if year:
                bib_entry.append(f"  year = {{{year}}},")
            if publisher:
                bib_entry.append(f"  publisher = {{{publisher}}},")
            if vol:
                bib_entry.append(f"  volume = {{{vol}}},")
            bib_entry.append("}\n")
            entries.append("\n".join(bib_entry))

        pathlib.Path(file_path).write_text("\n".join(entries), encoding="utf-8")
        return True
    except Exception:
        return False


def export_to_ris(books: List[dict], file_path: str) -> bool:
    """Export a list of books/fiches to standard Research Information Systems (.ris) format."""
    try:
        entries = []
        for b in books:
            lines = [
                "TY  - BOOK",
                f"TI  - {b.get('title') or 'Untitled'}",
                f"AU  - {b.get('author') or 'Unknown'}",
            ]
            if b.get("year"):
                lines.append(f"PY  - {b.get('year')}")
            if b.get("publisher"):
                lines.append(f"PB  - {b.get('publisher')}")
            if b.get("volume"):
                lines.append(f"VL  - {b.get('volume')}")
            lines.append("ER  - \n")
            entries.append("\n".join(lines))

        pathlib.Path(file_path).write_text("\n".join(entries), encoding="utf-8")
        return True
    except Exception:
        return False


def import_from_bibtex(file_path: str) -> List[dict]:
    """Parse and import bibliographic records from a BibTeX (.bib) file."""
    try:
        content = pathlib.Path(file_path).read_text(encoding="utf-8", errors="replace")
        entries = []
        raw_items = re.findall(r"@\w+\s*\{([^,]+),\s*(.*?)\n\}", content, flags=re.DOTALL)
        for key, body in raw_items:
            item = {"cite_key": key.strip()}
            fields = re.findall(r"(\w+)\s*=\s*[\"{](.*?)[\"}]", body, flags=re.DOTALL)
            for f_name, f_val in fields:
                item[f_name.lower().strip()] = f_val.strip()
            entries.append({
                "title": item.get("title", key),
                "author": item.get("author", ""),
                "year": item.get("year", ""),
                "publisher": item.get("publisher", ""),
                "volume": item.get("volume", "1"),
            })
        return entries
    except Exception:
        return []


def import_from_ris(file_path: str) -> List[dict]:
    """Parse and import bibliographic records from a RIS (.ris) file."""
    try:
        content = pathlib.Path(file_path).read_text(encoding="utf-8", errors="replace")
        entries = []
        records = content.split("ER  -")
        for rec in records:
            if not rec.strip():
                continue
            item = {}
            for line in rec.splitlines():
                if " - " in line:
                    tag, val = line.split(" - ", 1)
                    tag = tag.strip().upper()
                    val = val.strip()
                    if tag in ("TI", "T1"):
                        item["title"] = val
                    elif tag in ("AU", "A1"):
                        item["author"] = item.get("author", "") + (", " if "author" in item else "") + val
                    elif tag in ("PY", "Y1"):
                        item["year"] = val[:4]
                    elif tag == "PB":
                        item["publisher"] = val
                    elif tag == "VL":
                        item["volume"] = val
            if item.get("title"):
                entries.append(item)
        return entries
    except Exception:
        return []
