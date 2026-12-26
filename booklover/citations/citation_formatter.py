"""Comprehensive 20-Style Academic and Traditional Citation Engine for Naskium.

Implements standard academic, scientific, legal, theological, and reference-manager
citation formats worldwide. Every format includes the actual quote text followed
by the formatted scholarly citation.
"""
from typing import Any, Dict, Optional


def format_citation(style_key: str, data: Dict[str, Any]) -> str:
    """Format a research note or item in the requested style, including the quote text."""
    title = (data.get("book_title") or "Untitled Book").strip()
    author = (data.get("author") or "Unknown Author").strip()
    vol = str(data.get("volume") or "").strip()
    chapter = str(data.get("chapter") or "").strip()
    section = str(data.get("section") or "").strip()
    page = str(data.get("page_num") or "").strip()
    quote = (data.get("quote") or "").strip()
    year = str(data.get("death") or data.get("year") or "n.d.").strip()
    publisher = (data.get("publisher") or "").strip()
    city = (data.get("city") or "").strip()

    loc_str = ""
    if vol and page:
        loc_str = f"vol. {vol}, p. {page}"
    elif page:
        loc_str = f"p. {page}"
    elif chapter and section:
        loc_str = f"ch. {chapter}, sec. {section}"
    elif chapter:
        loc_str = f"ch. {chapter}"

    vol_clause = f", vol. {vol}" if vol else ""
    page_clause = f", p. {page}" if page else (f", {loc_str}" if loc_str else "")

    # Quote block prepended to every style
    quote_prefix = f"«{quote}»\n\n" if quote else ""

    # ── 1. APA 7th Edition ──
    if style_key == "apa":
        v_part = f" (Vol. {vol})" if vol else ""
        p_part = f", p. {page}." if page else "."
        cite = f"{author} ({year}). {title}{v_part}{p_part}"

    # ── 2. Chicago 17th (Notes & Bibliography) ──
    elif style_key == "chicago_notes":
        pub_part = f" ({city}: {publisher}, {year})" if (city or publisher) else f" ({year})"
        cite = f'{author}, "{title}"{vol_clause}{pub_part}{page_clause}.'

    # ── 3. Chicago 17th (Author-Date) ──
    elif style_key == "chicago_author_date":
        cite = f"{author}. {year}. {title}{vol_clause}{page_clause}."

    # ── 4. MLA 9th Edition ──
    elif style_key == "mla":
        v_str = f", vol. {vol}" if vol else ""
        p_str = f", p. {page}" if page else ""
        pub = f", {publisher}" if publisher else ""
        cite = f"{author}. {title}{v_str}{pub}, {year}{p_str}."

    # ── 5. Harvard Referencing ──
    elif style_key == "harvard":
        cite = f"{author} ({year}) {title}{vol_clause}. {page_clause}."

    # ── 6. Vancouver System ──
    elif style_key == "vancouver":
        pub_info = f"{city}: {publisher}; " if (city or publisher) else ""
        p_info = f":{page}." if page else "."
        cite = f"{author}. {title}{vol_clause}. {pub_info}{year}{p_info}"

    # ── 7. IEEE Citation Style ──
    elif style_key == "ieee":
        cite = f'{author}, "{title}", {vol_clause}, {year}{page_clause}.'

    # ── 8. SBL 2nd Edition (Biblical & Religious Studies) ──
    elif style_key == "sbl":
        pub_info = f" ({city}: {publisher}, {year})" if (city or publisher) else f" ({year})"
        pg = f", {page}" if page else ""
        cite = f"{author}, {title}{vol_clause}{pub_info}{pg}."

    # ── 9. Turabian 9th Edition ──
    elif style_key == "turabian":
        cite = f"{author}. {title}. {year}{vol_clause}{page_clause}."

    # ── 10. AMA 11th Edition (American Medical Association) ──
    elif style_key == "ama":
        p_info = f":{page}" if page else ""
        cite = f"{author}. {title}. {year}{vol_clause}{p_info}."

    # ── 11. MHRA 3rd Edition (Modern Humanities) ──
    elif style_key == "mhra":
        pub_str = f" ({city}: {publisher}, {year})" if (city or publisher) else f" ({year})"
        cite = f"{author}, {title}{vol_clause}{pub_str}{page_clause}."

    # ── 12. OSCOLA 4th Edition (Oxford Legal) ──
    elif style_key == "oscola":
        v_str = f" vol {vol}" if vol else ""
        pg = f" {page}" if page else ""
        cite = f"{author}, {title} ({year}){v_str}{pg}."

    # ── 13. Bluebook (Legal Citation) ──
    elif style_key == "bluebook":
        pg = f" {page}" if page else ""
        cite = f"{author}, {title}{pg} ({year})."

    # ── 14. ASA 6th Edition (American Sociological Association) ──
    elif style_key == "asa":
        cite = f"{author}. {year}. {title}{vol_clause}{page_clause}."

    # ── 15. APSA (American Political Science Association) ──
    elif style_key == "apsa":
        cite = f"{author}. {year}. {title}{vol_clause}{page_clause}."

    # ── 16. CSE (Council of Science Editors - Citation-Sequence) ──
    elif style_key == "cse":
        p_str = f" p. {page}." if page else "."
        cite = f"{author}. {year}. {title}{vol_clause}.{p_str}"

    # ── 17. AIP Style (American Institute of Physics) ──
    elif style_key == "aip":
        cite = f"{author}, {title}{vol_clause} ({year}){page_clause}."

    # ── 18. ACS Style (American Chemical Society) ──
    elif style_key == "acs":
        p_str = f", p {page}" if page else ""
        cite = f"{author}; {title}; {year}{vol_clause}{p_str}."

    # ── 19. Traditional Islamic / Seminary Style (شیوه حوزوی / اسلامی) ──
    elif style_key == "islamic_seminary":
        parts = [f"«{title}»"]
        if author:
            parts.insert(0, author)
        if vol:
            parts.append(f"ج {vol}")
        if chapter:
            parts.append(f"باب/فصل: {chapter}")
        if section:
            parts.append(f"بخش: {section}")
        if page:
            parts.append(f"ص {page}")
        cite = "، ".join(parts) + "."

    # ── 20. BibTeX Standard Record ──
    elif style_key == "bibtex":
        key = f"ref_{abs(hash(title)) % 10000}"
        return (
            f"{quote_prefix}@book{{{key},\n"
            f'  author = {{{author}}},\n'
            f'  title = {{{title}}},\n'
            f'  volume = {{{vol}}},\n'
            f'  pages = {{{page}}},\n'
            f'  year = {{{year}}}\n'
            f"}}"
        )

    else:
        cite = f"{author}, {title}{vol_clause}{page_clause}."

    return f"{quote_prefix}[ارجاع: {cite}]"


AVAILABLE_CITATION_STYLES = [
    ("apa", "APA 7th Edition"),
    ("chicago_notes", "Chicago 17th (Notes & Bibliography)"),
    ("chicago_author_date", "Chicago 17th (Author-Date)"),
    ("mla", "MLA 9th Edition"),
    ("harvard", "Harvard Referencing"),
    ("vancouver", "Vancouver Medical Style"),
    ("ieee", "IEEE Citation Style"),
    ("sbl", "SBL 2nd (Biblical & Theological)"),
    ("turabian", "Turabian 9th Edition"),
    ("ama", "AMA 11th Edition (Medical)"),
    ("mhra", "MHRA 3rd Edition (Humanities)"),
    ("oscola", "OSCOLA 4th Edition (Oxford Legal)"),
    ("bluebook", "Bluebook Uniform Legal Citation"),
    ("asa", "ASA 6th (Sociology)"),
    ("apsa", "APSA (Political Science)"),
    ("cse", "CSE (Council of Science Editors)"),
    ("aip", "AIP Style (Physics)"),
    ("acs", "ACS Style (Chemistry)"),
    ("islamic_seminary", "شیوهٔ سنتی حوزوی"),
    ("bibtex", "BibTeX Standard Format"),
]


def format_all_20_styles(data: Dict[str, Any]) -> Dict[str, str]:
    """Generate all 20 citations at once with the quote included."""
    return {k: format_citation(k, data) for k, _ in AVAILABLE_CITATION_STYLES}
