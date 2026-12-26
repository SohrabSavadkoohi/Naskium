"""Centralized Persian and Arabic text normalization layer for Naskium.

Applies deterministic transformations for indexing (FTS5 / vectors)
and querying while keeping the original text untouched for display and citation.
"""
import re
import unicodedata

# Mapping for common variant letters
CHAR_MAP = {
    # Arabic / Persian kaf
    "ك": "ک",  # ك -> ک
    "ڪ": "ک",  # Swash kaf
    # Arabic / Persian yeh
    "ي": "ی",  # ي -> ی
    "ى": "ی",  # ى (alif maqsura) -> ی
    "ے": "ی",  # Yeh barree
    # Alif variants
    "آ": "ا",  # آ -> ا
    "أ": "ا",  # أ -> ا
    "إ": "ا",  # إ -> ا
    "ٱ": "ا",  # ٱ -> ا
    # Teh marbuta
    "ة": "ه",  # ة -> ه
    # Waw variants
    "ؤ": "و",  # ؤ -> و
    # Heh variants
    "ہ": "ه",  # Urdu heh goal
    "ھ": "ه",  # Do-chashmi heh
}

# Arabic & Persian digit normalization to ASCII
DIGIT_MAP = {
    # Arabic-Indic digits
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    # Eastern Arabic-Indic / Persian digits
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4",
    "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
}

# Diacritics (Harakat / Tashkeel) regex
# Covers Fatha, Damma, Kasra, Sukun, Shadda, Tanwin, Superscript Alif, Tatweel/Kashida
DIACRITICS_RE = re.compile(r"[ً-ٰٟـ]")

# Zero-Width Non-Joiner (ZWNJ) & Zero-Width Joiner (ZWJ)
ZW_CHARS_RE = re.compile(r"[‌‍‎‏﻿]")

# Multiple spaces & punctuation whitespace
MULTI_SPACE_RE = re.compile(r"\s+")


def remove_diacritics(text: str) -> str:
    """Strip all Arabic/Persian diacritics, harakat, and tatweel."""
    if not text:
        return ""
    return DIACRITICS_RE.sub("", text)


def normalize_digits(text: str) -> str:
    """Normalize Arabic and Persian digits to ASCII digits."""
    if not text:
        return ""
    return "".join(DIGIT_MAP.get(ch, ch) for ch in text)


def normalize_chars(text: str) -> str:
    """Unify variant Persian/Arabic characters."""
    if not text:
        return ""
    return "".join(CHAR_MAP.get(ch, ch) for ch in text)


def normalize_zwnj(text: str, replace_with: str = " ") -> str:
    """Normalize Zero-Width Non-Joiner (نیم‌فاصله) to standard whitespace."""
    if not text:
        return ""
    return ZW_CHARS_RE.sub(replace_with, text)


def normalize(text: str, keep_zwnj: bool = False) -> str:
    """Full normalization pipeline for Arabic and Persian text.

    1. Unicode NFKC normalization
    2. Character unification (kaf, yeh, alif variants, teh marbuta)
    3. Removal of diacritics, harakat, and tatweel
    4. Digit unification to ASCII
    5. ZWNJ normalization
    6. Whitespace cleanup
    """
    if not text:
        return ""

    # 1. Unicode normalization
    s = unicodedata.normalize("NFKC", text)

    # 2. Characters
    s = normalize_chars(s)

    # 3. Diacritics
    s = remove_diacritics(s)

    # 4. Digits
    s = normalize_digits(s)

    # 5. ZWNJ
    if not keep_zwnj:
        s = normalize_zwnj(s, replace_with=" ")

    # 6. Collapse multiple whitespaces
    s = MULTI_SPACE_RE.sub(" ", s).strip()
    return s


def _search_form(text: str) -> str:
    """Normalized, case-folded, punctuation-free form for title search."""
    return re.sub(r"[^\w]+", " ", normalize(text or "").casefold()).strip()


def matches_title_author(title: str, author: str, query: str) -> bool:
    """True when every query word appears in the title or the author.

    Both sides go through the same normalization, so Arabic/Persian
    ي/ی and ك/ک, diacritics, ZWNJ, digits and Latin case/punctuation
    differences do not block a match. An empty query matches all.
    """
    words = _search_form(query).split()
    if not words:
        return True
    haystack = f"{_search_form(title)} {_search_form(author)}"
    return all(w in haystack for w in words)


def query_variants(term: str) -> list[str]:
    """Generate search variants for a query term (with and without ZWNJ, with kaf/yeh variations)."""
    norm = normalize(term)
    if not norm:
        return []
    variants = {norm}
    # Also add variant without any space if there was ZWNJ
    compact = normalize_zwnj(term, replace_with="")
    if compact and compact != norm:
        variants.add(normalize(compact))
    return list(variants)


def is_arabic_reversed(text: str) -> bool:
    """Heuristic detector for visual/reversed Arabic and Persian text from older PDFs."""
    words = re.findall(r"[؀-ۿ]+", text)
    if not words:
        return False
    score = 0
    for w in words:
        if len(w) >= 2:
            if w.startswith(("ة", "ى", "ئ")):
                score += 3
            if w.endswith("لا") and not w.startswith("لا"):
                score += 2
            if w.startswith(("ال", "لل", "كال", "فال", "بال")):
                score -= 2
            if w.endswith("ة"):
                score -= 3
    return score > 0


def fix_reversed_arabic_text(text: str) -> str:
    """Restores reversed/mirrored Arabic or Persian text (visual order) to logical reading order."""
    if not text:
        return ""
    lines = text.split("\n")
    fixed_lines = []
    for line in lines:
        if not any("؀" <= c <= "ۿ" for c in line):
            fixed_lines.append(line)
            continue
        if is_arabic_reversed(line):
            tokens = re.split(r"(\s+)", line)
            rev_tokens = []
            for tok in tokens:
                if any("؀" <= c <= "ۿ" for c in tok):
                    rev_c = []
                    for ch in reversed(tok):
                        if ch == "«": rev_c.append("»")
                        elif ch == "»": rev_c.append("«")
                        elif ch == "(": rev_c.append(")")
                        elif ch == ")": rev_c.append("(")
                        elif ch == "[": rev_c.append("]")
                        elif ch == "]": rev_c.append("[")
                        elif ch == ">": rev_c.append("<")
                        elif ch == "<": rev_c.append(">")
                        else: rev_c.append(ch)
                    rev_tokens.append("".join(rev_c))
                else:
                    rev_tokens.append(tok)
            fixed_lines.append("".join(reversed(rev_tokens)))
        else:
            fixed_lines.append(line)
    return "\n".join(fixed_lines)

