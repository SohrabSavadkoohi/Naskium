"""Page-cited AI answers and Research Pack export for Naskium (pure logic, no Qt).

Retrieval candidates (pages from the library FTS index or from the open
document) are ranked locally, numbered as sources [S1..], and handed to the
AI with a grounded prompt: answer only from those sources, cite every claim
as [S#], never invent page numbers.  Citations in the answer are validated
against the source list.  A session of Q&A can be exported as a Research
Pack (.zip with .md/.html/.json).

A "candidate" is a plain dict:
    book_id, book_title, author, volume, page, printed_page, path, text
where ``text`` is the full page/section text; excerpts are cut here.
"""
import html as _html
import json
import re
import zipfile
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..normalization import normalize

MAX_SOURCES = 8
EXCERPT_CHARS = 900
_TOKEN_RE = re.compile(r"[^\w]+", re.UNICODE)
_CITATION_RE = re.compile(r"\[\s*S(\d+)\s*\]", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")

# Question words / function words that carry no retrieval signal (fa/ar/en).
STOPWORDS = {
    # Persian
    "در", "از", "به", "با", "که", "این", "آن", "را", "است", "های", "ها",
    "می", "شود", "شد", "چه", "چرا", "چگونه", "آیا", "کدام", "کی", "کجا",
    "برای", "بر", "تا", "هم", "نیز", "یا", "اگر", "اما", "ولی", "پس",
    "من", "تو", "او", "ما", "شما", "آنها", "خود", "هر", "هیچ", "بسیار",
    "درباره", "مورد", "نظر", "گفته", "میگوید", "گوید", "کتاب", "صفحه",
    # Arabic (normalized forms)
    "في", "من", "الى", "علي", "ان", "ما", "لا", "هو", "هي", "كان",
    "يكون", "هذا", "هذه", "ذلك", "مع", "عن", "بعد", "قبل", "عند",
    "لدى", "بين", "غير", "كل", "اي", "كيف", "لماذا", "متى", "اين",
    "قال", "يقول", "الكتاب", "الصفحة",
    # English
    "the", "a", "an", "of", "in", "on", "to", "and", "or", "is", "are",
    "was", "were", "what", "why", "how", "when", "where", "who", "which",
    "does", "do", "did", "about", "this", "that", "it", "its", "for",
    "with", "from", "by", "as", "at", "be", "book", "page", "say", "says",
}


def tokenize_query(query: str) -> List[str]:
    """Normalized content terms of a question, stopwords removed, order kept."""
    norm = normalize(query or "").lower()
    terms: List[str] = []
    for tok in _TOKEN_RE.split(norm):
        tok = tok.strip()
        if len(tok) < 2 or tok in STOPWORDS or tok in terms:
            continue
        terms.append(tok)
    return terms


def fts_or_expression(terms: Sequence[str]) -> str:
    """FTS5 MATCH expression: OR of quoted normalized terms."""
    clean = [re.sub(r'["*^~:()]', "", t) for t in terms]
    clean = [t for t in clean if t]
    return " OR ".join(f'"{t}"' for t in clean)


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", text or "")).strip()


def score_text(terms: Sequence[str], text: str) -> float:
    """Rank score: distinct-term coverage dominates, frequency breaks ties."""
    if not terms or not text:
        return 0.0
    norm = normalize(text).lower()
    counts = Counter(_TOKEN_RE.split(norm))
    hits = [t for t in terms if counts.get(t)]
    if not hits:
        # Substring fallback for attached prefixes/suffixes (fa/ar morphology).
        hits = [t for t in terms if t in norm]
        if not hits:
            return 0.0
        return float(len(hits))
    coverage = len(hits) / len(terms)
    freq = sum(min(counts[t], 5) for t in hits)
    return coverage * 100.0 + freq


def make_excerpt(text: str, terms: Sequence[str], limit: int = EXCERPT_CHARS) -> str:
    """Excerpt of ``text`` centred on the first term hit, whitespace-collapsed."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) <= limit:
        return clean
    norm = normalize(clean).lower()
    pos = -1
    for t in terms:
        i = norm.find(t)
        if i >= 0 and (pos < 0 or i < pos):
            pos = i
    if pos < 0:
        return clean[:limit].rstrip() + "…"
    start = max(0, pos - limit // 3)
    end = min(len(clean), start + limit)
    start = max(0, end - limit)
    out = clean[start:end].strip()
    if start > 0:
        out = "…" + out
    if end < len(clean):
        out = out + "…"
    return out


def rank_candidates(
    terms: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    max_sources: int = MAX_SOURCES,
    excerpt_chars: int = EXCERPT_CHARS,
) -> List[Dict[str, Any]]:
    """Score, dedupe (same book+page), sort and number candidates as [S1..]."""
    best: Dict[Tuple[Any, Any], Dict[str, Any]] = {}
    for cand in candidates:
        text = cand.get("text") or ""
        score = score_text(terms, text)
        if score <= 0:
            continue
        key = (cand.get("book_id"), cand.get("page"))
        if key in best and best[key]["score"] >= score:
            continue
        src = dict(cand)
        src["score"] = round(score, 2)
        src["excerpt"] = make_excerpt(text, terms, excerpt_chars)
        best[key] = src
    ranked = sorted(best.values(), key=lambda s: -s["score"])[:max_sources]
    for i, src in enumerate(ranked, 1):
        src["id"] = f"S{i}"
    return ranked


_NOT_FOUND = {
    "fa": "در منابع یافت نشد",
    "ar": "لم يُعثر عليه في المصادر",
    "en": "Not found in the sources",
}
_LANG_NAME = {"fa": "Persian", "ar": "Arabic", "en": "English"}


def build_grounded_prompt(
    question: str,
    sources: Sequence[Dict[str, Any]],
    lang: str = "fa",
    scope_label: str = "",
) -> Tuple[str, str]:
    """Return (system, user) prompts that ground the answer in the sources."""
    lang = lang if lang in _NOT_FOUND else "fa"
    system = (
        "You are a precise research assistant inside a personal library app. "
        "Answer ONLY from the numbered sources [S1], [S2], ... given below. "
        "Every factual claim must carry its source citation in the form [S#] "
        "immediately after the claim. Never use general knowledge, never guess, "
        "and never invent book titles, authors or page numbers: the only page "
        "numbers you may mention are those printed in the source headers. "
        f"If the answer is not in the sources, reply exactly: «{_NOT_FOUND[lang]}» "
        f"and nothing else. Write the answer in {_LANG_NAME[lang]}."
    )
    lines = []
    if scope_label:
        lines.append(f"Scope: {scope_label}")
    lines.append("Sources:")
    for s in sources:
        head = f"[{s['id']}] {s.get('book_title') or ''}"
        if s.get("author"):
            head += f" — {s['author']}"
        if s.get("volume"):
            head += f", vol. {s['volume']}"
        head += f", p. {s.get('page')}"
        if s.get("printed_page"):
            head += f" (printed p. {s['printed_page']})"
        lines.append(head)
        lines.append(s.get("excerpt") or "")
        lines.append("")
    lines.append(f"Question:\n{question}")
    return system, "\n".join(lines)


def validate_citations(answer: str, sources: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Check [S#] citations in ``answer`` against the source list."""
    valid_ids = {s["id"].upper() for s in sources}
    cited = [f"S{n}" for n in _CITATION_RE.findall(answer or "")]
    unknown = sorted({c for c in cited if c not in valid_ids},
                     key=lambda c: int(c[1:]))
    used = sorted({c for c in cited if c in valid_ids},
                  key=lambda c: int(c[1:]))
    return {"cited": cited, "used": used, "unknown": unknown,
            "has_citations": bool(cited)}


def source_label(src: Dict[str, Any], lang: str = "fa") -> str:
    """Human citation label: title — author, vol. X, p. Y."""
    page_word = {"fa": "ص", "ar": "ص", "en": "p."}.get(lang, "p.")
    vol_word = {"fa": "جلد", "ar": "المجلد", "en": "vol."}.get(lang, "vol.")
    label = str(src.get("book_title") or "")
    if src.get("author"):
        label += f" — {src['author']}"
    if src.get("volume"):
        label += f" — {vol_word} {src['volume']}"
    label += f" — {page_word} {src.get('page')}"
    if src.get("printed_page"):
        label += f" ({src['printed_page']})"
    return label


def qa_record(question: str, answer: str, sources: Sequence[Dict[str, Any]],
              scope: str, provider: str = "", model: str = "",
              lang: str = "fa", timestamp: Optional[str] = None) -> Dict[str, Any]:
    """One session Q&A entry, ready for display bookkeeping and export."""
    return {
        "question": question,
        "answer": answer,
        "scope": scope,
        "provider": provider,
        "model": model,
        "lang": lang,
        "timestamp": timestamp or datetime.now().isoformat(timespec="seconds"),
        "sources": [
            {k: s.get(k) for k in
             ("id", "book_id", "book_title", "author", "volume", "page",
              "printed_page", "path", "excerpt", "score")}
            for s in sources
        ],
        "citation_check": validate_citations(answer, sources),
    }


_LABELS = {
    "fa": {"pack": "Research Pack", "question": "پرسش", "answer": "پاسخ",
           "sources": "منابع", "scope": "دامنه", "provider": "ارائه‌دهنده",
           "model": "مدل", "date": "تاریخ", "unknown": "ارجاع نامعتبر در پاسخ"},
    "ar": {"pack": "Research Pack", "question": "السؤال", "answer": "الجواب",
           "sources": "المصادر", "scope": "النطاق", "provider": "المزود",
           "model": "النموذج", "date": "التاريخ", "unknown": "إحالات غير صالحة في الجواب"},
    "en": {"pack": "Research Pack", "question": "Question", "answer": "Answer",
           "sources": "Sources", "scope": "Scope", "provider": "Provider",
           "model": "Model", "date": "Date", "unknown": "Invalid citations in answer"},
}


def pack_dict(qas: Sequence[Dict[str, Any]], lang: str = "fa",
              timestamp: Optional[str] = None) -> Dict[str, Any]:
    return {
        "app": "Naskium",
        "kind": "research-pack",
        "version": 1,
        "lang": lang,
        "exported_at": timestamp or datetime.now().isoformat(timespec="seconds"),
        "qa_count": len(qas),
        "qa": list(qas),
    }


def render_markdown(qas: Sequence[Dict[str, Any]], lang: str = "fa") -> str:
    L = _LABELS.get(lang, _LABELS["fa"])
    out = [f"# {L['pack']}", ""]
    for i, qa in enumerate(qas, 1):
        out.append(f"## {i}. {L['question']}")
        out.append("")
        out.append(qa.get("question", ""))
        out.append("")
        out.append(f"### {L['answer']}")
        out.append("")
        out.append(qa.get("answer", ""))
        out.append("")
        meta = [f"{L['scope']}: {qa.get('scope', '')}",
                f"{L['provider']}: {qa.get('provider', '')}",
                f"{L['model']}: {qa.get('model', '')}",
                f"{L['date']}: {qa.get('timestamp', '')}"]
        out.append(" · ".join(meta))
        unknown = (qa.get("citation_check") or {}).get("unknown") or []
        if unknown:
            out.append("")
            out.append(f"⚠ {L['unknown']}: " + ", ".join(f"[{u}]" for u in unknown))
        out.append("")
        out.append(f"### {L['sources']}")
        out.append("")
        for s in qa.get("sources", []):
            out.append(f"- **[{s.get('id')}]** {source_label(s, lang)}")
            if s.get("excerpt"):
                out.append(f"  > {s['excerpt']}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def render_html(qas: Sequence[Dict[str, Any]], lang: str = "fa") -> str:
    L = _LABELS.get(lang, _LABELS["fa"])
    rtl = lang in ("fa", "ar")
    direction = "rtl" if rtl else "ltr"
    align = "right" if rtl else "left"
    esc = _html.escape
    parts = [
        "<!DOCTYPE html>",
        f'<html lang="{lang}" dir="{direction}">',
        "<head><meta charset=\"utf-8\">",
        f"<title>{esc(L['pack'])}</title>",
        "<style>"
        f"body{{font-family:Tahoma,'Segoe UI',sans-serif;direction:{direction};"
        f"text-align:{align};margin:2em;line-height:1.9;color:#1a1a1a}}"
        "h1{font-size:1.5em}h2{font-size:1.2em;margin-top:1.6em}"
        "h3{font-size:1.05em}.meta{color:#666;font-size:.85em}"
        ".src{margin:.6em 0}.excerpt{color:#444;border-inline-start:3px solid #ccc;"
        "padding-inline-start:.8em;margin:.3em 0}.warn{color:#b91c1c}"
        "sup.cite{color:#2563eb;font-weight:bold}"
        "</style></head><body>",
        f"<h1>{esc(L['pack'])}</h1>",
    ]
    for i, qa in enumerate(qas, 1):
        answer_html = esc(qa.get("answer", "")).replace("\n", "<br>")
        answer_html = _CITATION_RE.sub(
            lambda m: f'<sup class="cite">[S{m.group(1)}]</sup>', answer_html)
        parts.append(f"<h2>{i}. {esc(L['question'])}</h2>")
        parts.append(f"<p>{esc(qa.get('question', '')).replace(chr(10), '<br>')}</p>")
        parts.append(f"<h3>{esc(L['answer'])}</h3>")
        parts.append(f"<p>{answer_html}</p>")
        meta = " · ".join([
            f"{L['scope']}: {qa.get('scope', '')}",
            f"{L['provider']}: {qa.get('provider', '')}",
            f"{L['model']}: {qa.get('model', '')}",
            f"{L['date']}: {qa.get('timestamp', '')}",
        ])
        parts.append(f'<p class="meta">{esc(meta)}</p>')
        unknown = (qa.get("citation_check") or {}).get("unknown") or []
        if unknown:
            parts.append(f'<p class="warn">⚠ {esc(L["unknown"])}: '
                         + esc(", ".join(f"[{u}]" for u in unknown)) + "</p>")
        parts.append(f"<h3>{esc(L['sources'])}</h3>")
        for s in qa.get("sources", []):
            parts.append(f'<div class="src"><b>[{esc(str(s.get("id", "")))}]</b> '
                         f"{esc(source_label(s, lang))}")
            if s.get("excerpt"):
                parts.append(f'<div class="excerpt">{esc(s["excerpt"])}</div>')
            parts.append("</div>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


def write_pack_zip(path: str, qas: Sequence[Dict[str, Any]],
                   lang: str = "fa") -> str:
    """Write the Research Pack as a .zip holding .md/.html/.json. Returns path."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = f"research-pack-{stamp}"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base}.md", render_markdown(qas, lang))
        zf.writestr(f"{base}.html", render_html(qas, lang))
        zf.writestr(f"{base}.json",
                    json.dumps(pack_dict(qas, lang), ensure_ascii=False, indent=2))
    return path
