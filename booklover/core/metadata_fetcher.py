"""Automated Multi-Source Web Metadata Engine for Naskium v3.5 (Requirement 2).
Supports ISO 639 standard global language classification with strict language-specific sequential ordering:
1. Non-Arabic/Persian: Google Books -> Amazon -> OpenLibrary -> WorldCat
2. Persian: NLAI (کتابخانه ملی ایران) -> Ketab.ir (خانه کتاب) -> NoorLib (noorlib.ir)
3. Arabic: NoorLib -> KetabOnline -> Shamela -> ARUC (الفهرس العربي الموحد) -> Noor-Book -> Neelwafurat
Each provider is queried sequentially. The caller confirmation loop stops at the first approved provider to prevent data mixing.
"""
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Callable, Dict, Generator, List, Optional, Tuple

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Naskium/3.5"
}

# ISO 639-1 / 639-2 Standard Language Definitions for Global Selector
ISO_LANGUAGES = [
    ("fa", "Persian / فارسی (fa / per)"),
    ("ar", "Arabic / العربية (ar / ara)"),
    ("en", "English / انگلیسی (en / eng)"),
    ("fr", "French / Français (fr / fra)"),
    ("de", "German / Deutsch (de / deu)"),
    ("es", "Spanish / Español (es / spa)"),
    ("it", "Italian / Italiano (it / ita)"),
    ("ru", "Russian / Русский (ru / rus)"),
    ("tr", "Turkish / Türkçe (tr / tur)"),
    ("ur", "Urdu / اردو (ur / urd)"),
    ("zh", "Chinese / 中文 (zh / zho)"),
    ("ja", "Japanese / 日本語 (ja / jpn)"),
    ("la", "Latin / Latina (la / lat)"),
    ("el", "Greek / Ελληνικά (el / ell)"),
    ("he", "Hebrew / עברית (he / heb)"),
    ("hi", "Hindi / हिन्दी (hi / hin)"),
]


def clean_book_query_candidates(raw_q: str) -> List[str]:
    """Extract clean title and author candidate queries from messy file names and titles."""
    s = re.sub(r"\.(pdf|epub|mobi|docx?|txt|bok|djvu)$", "", raw_q.strip(), flags=re.I)
    s = re.sub(r"\([^\)]*(?:welib|z-lib|libgen|org|com|net|download|scan)[^\)]*\)", "", s, flags=re.I)
    s = re.sub(r"\[[^\]]*(?:welib|z-lib|libgen|org|com|net|download|scan)[^\]]*\]", "", s, flags=re.I)

    author = ""
    title = s
    if "--" in s:
        parts = s.split("--")
        title = parts[0].strip(" -_")
        author = parts[1].strip(" -_")
    elif " by " in s.lower():
        idx = s.lower().find(" by ")
        title = s[:idx].strip(" -_")
        author = s[idx + 4:].strip(" -_")

    first_author = re.split(r"[,;،]", author)[0].strip() if author else ""
    t_clean = re.sub(r"[,;:]\s*(?:volume|vol\.?|جلد|ج)\s*\d+.*$", "", title, flags=re.I)
    t_clean = re.sub(r"-\s*(?:early|middle|late|meccan|medinan|volume).*$", "", t_clean, flags=re.I)
    t_clean = re.sub(r"[-_]", " ", t_clean).strip()

    candidates = []
    if t_clean and first_author:
        candidates.append(f"{t_clean} {first_author}")
    if title and first_author:
        candidates.append(f"{title} {first_author}")
    if t_clean:
        candidates.append(t_clean)
    if title and title != t_clean:
        candidates.append(title)
    candidates.append(raw_q.strip())

    seen = set()
    res = []
    for c in candidates:
        norm = re.sub(r"\s+", " ", c).strip()
        if norm and norm not in seen:
            seen.add(norm)
            res.append(norm)
    return res


# ─────────────────────────────────────────────────────────────────────────────
# 1. Non-Arabic / Non-Persian Providers (Google Books -> Amazon -> OpenLibrary -> WorldCat)
# ─────────────────────────────────────────────────────────────────────────────

def query_google_books(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    """Query Google Books via public GData Feed (zero rate limits/no 429) with API fallback."""
    candidates = clean_book_query_candidates(query)
    ns = {'atom': 'http://www.w3.org/2005/Atom', 'dc': 'http://purl.org/dc/terms'}
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36'}

    from .. import settings
    api_key = settings.load().get("google_books_key", "")

    for cand in candidates[:2]:
        # 1. Primary: Official Google Books GData Feed (Reliable 200 OK, No 429 quota exhaustion)
        try:
            feed_url = 'https://www.google.com/books/feeds/volumes?q=' + urllib.parse.quote(cand) + '&max-results=3'
            req_f = urllib.request.Request(feed_url, headers=headers)
            with urllib.request.urlopen(req_f, timeout=timeout) as resp_f:
                root = ET.fromstring(resp_f.read())
                entries = root.findall('atom:entry', ns)
                results_list = []
                for entry in entries[:3]:
                    id_elem = entry.find('atom:id', ns)
                    vol_id = id_elem.text.split('/')[-1] if id_elem is not None and id_elem.text else ''

                    # Always fetch the full detailed entry: the feed search
                    # result carries a truncated description ending in '...'
                    if vol_id:
                        try:
                            detail_url = f'https://www.google.com/books/feeds/volumes/{vol_id}'
                            req_d = urllib.request.Request(detail_url, headers=headers)
                            with urllib.request.urlopen(req_d, timeout=timeout) as resp_d:
                                entry = ET.fromstring(resp_d.read())
                        except Exception:
                            pass

                    titles = [el.text for el in entry.findall('dc:title', ns) if el.text]
                    title = titles[0] if titles else ''
                    if not title:
                        continue
                    creators = [el.text for el in entry.findall('dc:creator', ns) if el.text]
                    author = ', '.join(creators)
                    publishers = [el.text for el in entry.findall('dc:publisher', ns) if el.text]
                    publisher = ', '.join(publishers)
                    dates = [el.text for el in entry.findall('dc:date', ns) if el.text]
                    year = dates[0][:4] if dates else ''
                    langs = [el.text for el in entry.findall('dc:language', ns) if el.text]
                    lang = langs[0] if langs else 'en'
                    subjects = [el.text for el in entry.findall('dc:subject', ns) if el.text]
                    fann = ', '.join(subjects) or 'عمومی'

                    isbns = []
                    for id_el in entry.findall('dc:identifier', ns):
                        if id_el.text and 'ISBN:' in id_el.text:
                            isbns.append(id_el.text.replace('ISBN:', '').strip())
                    isbn = isbns[0] if isbns else ''

                    descs = [el.text for el in entry.findall('dc:description', ns) if el.text]
                    desc = '\n'.join(descs)
                    if vol_id and (desc.rstrip().endswith('...') or len(desc) < 400):
                        try:
                            jurl = f'https://www.googleapis.com/books/v1/volumes/{vol_id}'
                            req_j = urllib.request.Request(jurl, headers=headers)
                            with urllib.request.urlopen(req_j, timeout=timeout) as resp_j:
                                jdata = json.loads(resp_j.read().decode('utf-8'))
                            jdesc = ((jdata.get('volumeInfo') or {}).get('description') or '')
                            jdesc = re.sub(r'<[^>]+>', ' ', jdesc).strip()
                            if len(jdesc) > len(desc):
                                desc = jdesc
                        except Exception:
                            pass

                    thumb = ''
                    for link in entry.findall('atom:link', ns):
                        if 'thumbnail' in link.attrib.get('rel', ''):
                            thumb = link.attrib.get('href', '')
                            break

                    results_list.append({
                        'title': title,
                        'author': author,
                        'fann': fann,
                        'volume': '1',
                        'lang': lang,
                        'publisher': publisher,
                        'year': year,
                        'isbn': isbn,
                        'description': desc,
                        'cover_url': thumb,
                        'source': 'Google Books',
                    })
                if results_list:
                    return results_list
        except Exception:
            pass

        # 2. Secondary: If user provided Google API Key, query json api
        if api_key:
            try:
                url = f"https://www.googleapis.com/books/v1/volumes?q={urllib.parse.quote(cand)}&maxResults=3&key={api_key}"
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    for it in (data.get("items") or []):
                        v = it.get("volumeInfo") or {}
                        title = v.get("title") or ""
                        if not title:
                            continue
                        authors = ", ".join(v.get("authors") or [])
                        pub = v.get("publisher") or ""
                        year = (v.get("publishedDate") or "")[:4]
                        desc = v.get("description") or ""
                        isbns = [id_obj.get("identifier") for id_obj in (v.get("industryIdentifiers") or []) if id_obj.get("identifier")]
                        isbn = isbns[0] if isbns else ""
                        imgs = v.get("imageLinks") or {}
                        cover = imgs.get("thumbnail") or imgs.get("smallThumbnail") or ""
                        lang = v.get("language") or "en"
                        categories = ", ".join(v.get("categories") or []) or "عمومی"
                        return {
                            "title": title,
                            "author": authors,
                            "fann": categories,
                            "volume": "1",
                            "lang": lang,
                            "publisher": pub,
                            "year": year,
                            "isbn": isbn,
                            "description": desc,
                            "cover_url": cover,
                            "source": "Google Books (API)",
                        }
            except Exception:
                pass
    return None


def query_amazon(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    """Query Amazon.com Books search index with strict search-banner junk filtering (Point 2)."""
    candidates = clean_book_query_candidates(query)
    for cand in candidates[:2]:
        try:
            url = "https://www.amazon.com/s?k=" + urllib.parse.quote(cand) + "&i=stripbooks"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
                "Accept-Language": "en-US,en;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                html_txt = resp.read().decode("utf-8", errors="ignore")
                # Look specifically for item cards and avoid header banners
                t_match = re.search(r'<div[^>]*data-component-type="s-search-result"[^>]*>.*?<h2[^>]*>.*?<span[^>]*>(.*?)</span>', html_txt, re.I | re.S)
                if not t_match:
                    t_match = re.search(r'data-cy="title-recipe"[^>]*>.*?<span[^>]*>(.*?)</span>', html_txt, re.I | re.S)
                if t_match:
                    title = html.unescape(re.sub(r'<[^>]+>', '', t_match.group(1)).strip())
                    # Discard any junk result counter or search banner text (Point 2)
                    if any(j in title.lower() for j in ["result for", "results for", "results of", "results", "of ", "results"]) or len(title) < 4:
                        continue

                    # Extract author
                    a_match = re.search(r'class="a-size-base[^"]*">\s*by\s*<a[^>]*>(.*?)</a>', html_txt, re.I | re.S)
                    author = html.unescape(a_match.group(1).strip()) if a_match else ""
                    # Extract image
                    img_match = re.search(r'class="s-image"[^>]*src="([^"]+)"', html_txt, re.I)
                    cover = img_match.group(1) if img_match else ""
                    # Extract year
                    y_match = re.search(r'\b(19\d\d|20\d\d)\b', html_txt)
                    year = y_match.group(1) if y_match else ""

                    return {
                        "title": title,
                        "author": author,
                        "fann": "عمومی",
                        "volume": "1",
                        "lang": "en",
                        "publisher": "Amazon Books",
                        "year": year,
                        "isbn": "",
                        "description": "",
                        "cover_url": cover,
                        "source": "Amazon.com",
                    }
        except Exception:
            pass
    return None


def query_openlibrary(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    candidates = clean_book_query_candidates(query)
    for cand in candidates[:2]:
        try:
            url = "https://openlibrary.org/search.json?q=" + urllib.parse.quote(cand) + "&limit=3"
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for d in (data.get("docs") or []):
                    title = d.get("title") or ""
                    if not title:
                        continue
                    authors = ", ".join(d.get("author_name") or [])
                    pub = ", ".join((d.get("publisher") or [])[:2])
                    year = str(d.get("first_publish_year") or "")
                    isbns = d.get("isbn") or []
                    isbn = isbns[0] if isbns else ""
                    cover_id = d.get("cover_i")
                    cover = f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg" if cover_id else ""
                    subjects = ", ".join((d.get("subject") or [])[:3]) or "عمومی"
                    lang = (d.get("language") or ["en"])[0]
                    desc = ""
                    work_key = d.get("key") or ""
                    if work_key:
                        try:
                            req_w = urllib.request.Request("https://openlibrary.org" + work_key + ".json", headers=HEADERS)
                            with urllib.request.urlopen(req_w, timeout=timeout) as resp_w:
                                work = json.loads(resp_w.read().decode("utf-8"))
                            wd = work.get("description") or ""
                            desc = wd.get("value", "") if isinstance(wd, dict) else str(wd)
                            if not desc:
                                desc = work.get("first_sentence", {}).get("value", "") if isinstance(work.get("first_sentence"), dict) else ""
                        except Exception:
                            desc = ""
                    return {
                        "title": title,
                        "author": authors,
                        "fann": subjects,
                        "volume": "1",
                        "lang": lang,
                        "publisher": pub,
                        "year": year,
                        "isbn": isbn,
                        "description": desc,
                        "cover_url": cover,
                        "source": "OpenLibrary",
                    }
        except Exception:
            pass
    return None


def query_worldcat(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    candidates = clean_book_query_candidates(query)
    for cand in candidates[:2]:
        try:
            url = "https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(cand) + "&rows=3"
            req = urllib.request.Request(url, headers={"User-Agent": "Naskium/3.5 (mailto:researcher@textum.org)"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for it in (data.get("message", {}).get("items") or []):
                    titles = it.get("title") or []
                    title = titles[0] if titles else ""
                    if not title:
                        continue
                    authors_list = []
                    for a in (it.get("author") or []):
                        name = f"{a.get('given', '')} {a.get('family', '')}".strip()
                        if name:
                            authors_list.append(name)
                    pub = it.get("publisher") or ""
                    year_parts = it.get("issued", {}).get("date-parts", [[]])[0]
                    year = str(year_parts[0]) if year_parts else ""
                    isbns = it.get("ISBN") or []
                    isbn = isbns[0] if isbns else ""
                    desc = re.sub(r"<[^>]+>", " ", it.get("abstract") or "").strip()
                    return {
                        "title": title,
                        "author": ", ".join(authors_list),
                        "fann": "عمومی",
                        "volume": "1",
                        "lang": "en",
                        "publisher": pub,
                        "year": year,
                        "isbn": isbn,
                        "description": desc,
                        "cover_url": "",
                        "source": "WorldCat / CrossRef",
                    }
        except Exception:
            pass
    return None



# ─────────────────────────────────────────────────────────────────────────────
# Shared helpers (verified live against each site from the user's PC,
# 2026-12-23: NLAI/Ketab.ir/NoorLib/Shamela/Neelwafurat answer but their
# markup/API shapes had drifted from the old parsers; ketabonline.com and
# noor-book.com return HTTP 403 to this client even for their home pages,
# so those two stay in the chain and simply fall through.)
# ─────────────────────────────────────────────────────────────────────────────

def _cookie_opener():
    """Opener with a cookie jar. ketab.ir 307-redirect-loops without
    cookies; NLAI keeps its search session in a cookie too."""
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _open_text(opener, url, timeout, headers=None, data=None):
    req = urllib.request.Request(url, headers=headers or HEADERS, data=data)
    with opener.open(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _norm_title(text: str) -> str:
    text = (text or "").translate(str.maketrans("يكةؤإأآ", "یکهوااا"))
    text = re.sub(r"[\u064b-\u0652\u0640\u200c]", "", text)
    return re.sub(r"[^\w\s]", " ", text.lower()).strip()


def _title_score(query: str, title: str) -> float:
    """How well a result title matches the searched title (0..1+)."""
    q, t = _norm_title(query), _norm_title(title)
    if not q or not t:
        return 0.0
    if q == t:
        return 2.0
    score = 0.0
    if q in t or t in q:
        score += 1.0
    qw, tw = set(q.split()), set(t.split())
    if qw:
        score += len(qw & tw) / len(qw)
    # Prefer the shorter, closer title when scores tie (a long title
    # that merely contains the query is usually a different book).
    return score - min(len(t), 200) / 1000.0


def _pick_best(query: str, items: list, title_of) -> Optional[object]:
    """Best title match; keeps the site's own ranking as tie-break."""
    best, best_score = None, -1.0
    for it in items:
        sc = _title_score(query, title_of(it))
        if sc > best_score:
            best, best_score = it, sc
    return best

# ─────────────────────────────────────────────────────────────────────────────
# 2. Persian Providers (NLAI -> Ketab.ir -> NoorLib)
# ─────────────────────────────────────────────────────────────────────────────



def query_nlai(query: str, timeout: int = 12) -> Optional[Dict[str, str]]:
    """NLAI OPAC simple search. Result rows link to
    briefListSearch.do?command=FULL_VIEW&id=<id> (verified live
    2026-12-23); the full record page carries سرشناسه / عنوان /
    مشخصات نشر as numeric-entity-encoded text."""
    for cand in clean_book_query_candidates(query)[:1]:
        for base in ("opac-prod", "opacprod"):
            try:
                opener = _cookie_opener()
                url = (f"https://opac.nlai.ir/{base}/search/bibliographicSimpleSearchProcess.do"
                       f"?simpleSearch.value={urllib.parse.quote_plus(cand)}"
                       "&bibliographicLimitQueryBuilder.biblioDocType=&command=I"
                       "&simpleSearch.tokenized=true&classType=0&pageStatus=0"
                       "&bibliographicLimitQueryBuilder.useDateRange=null"
                       "&bibliographicLimitQueryBuilder.year=&documentType=")
                page = _open_text(opener, url, timeout)
                links = re.findall(
                    r'href="(/opac-prod/search/briefListSearch\.do\?command=FULL_VIEW&id=\d+[^"]*)"[^>]*>(.*?)</a>',
                    page, re.S)
                rows = []
                for href, raw_title in links:
                    title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                    if title:
                        rows.append((href.replace("&amp;", "&"), title))
                if not rows:
                    continue
                href, title = _pick_best(cand, rows, lambda r: r[1])
                result = {"title": title, "author": "", "publisher": "", "year": "",
                          "isbn": "", "description": "",
                          "source": "NLAI (کتابخانه ملی ایران)"}
                try:
                    rec_html = _open_text(opener, "https://opac.nlai.ir" + href, timeout)
                    rec = html.unescape(html.unescape(
                        re.sub(r"<[^>]+>", " ", rec_html)))
                    rec = re.sub(r"\s+", " ", rec).replace("\u200f", "").replace("\u202b", "")
                    for labels, key in ((("سرشناسه", "پدیدآور"), "author"),
                                        (("مشخصات نشر", "ناشر"), "publisher"),
                                        (("شابک",), "isbn")):
                        for label in labels:
                            mm = re.search(label + r"\s*[:：]\s*(.{2,140}?)(?=\s+(?:سرشناسه|عنوان|مشخصات|شابک|موضوع|رده|یادداشت|زبان|وضعیت)\b|\s{2,}|$)", rec)
                            if mm:
                                result[key] = mm.group(1).strip(" :：")[:140]
                                break
                    pub_ascii = result.get("publisher", "").translate(
                        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
                    ym = re.search(r"(1[34]\d\d)", pub_ascii)
                    if ym:
                        result["year"] = ym.group(1)
                    if result.get("isbn"):
                        result["isbn"] = re.split(r"\s+(?:يادداشت|یادداشت)\b",
                                                  result["isbn"])[0].strip(" \u202a\u202b\u202c\u202d")
                    for label in ("چکیده", "یادداشت", "توضیحات"):
                        mm = re.search(label + r"\s*[:：]\s*(.{20,}?)(?=\s+(?:موضوع|رده|زبان|وضعیت)\b|$)", rec)
                        if mm:
                            result["description"] = mm.group(1).strip()
                            break
                except Exception:
                    pass
                return result
            except Exception:
                continue
    return None


def query_ketab_ir(query: str, timeout: int = 12) -> Optional[Dict[str, str]]:
    """Ketab.ir (خانه کتاب): HTML search at /search/{query}, book page
    /book/{uuid}. Requires cookies — without them the site answers
    307 in a redirect loop (verified live 2026-12-23)."""
    for cand in clean_book_query_candidates(query)[:2]:
        try:
            opener = _cookie_opener()
            try:
                _open_text(opener, "https://ketab.ir/", timeout)
            except Exception:
                pass
            page = _open_text(opener, "https://ketab.ir/search/" + urllib.parse.quote(cand, safe=""), timeout)
            rows = []
            seen = set()
            for href, raw_title in re.findall(r'href="(/book/[0-9a-fA-F-]{20,})"[^>]*>(.*?)</a>', page, re.S):
                title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                if title and href not in seen:
                    seen.add(href)
                    rows.append((href, title))
            if not rows:
                continue
            href, title = _pick_best(cand, rows, lambda r: r[1])
            result = {"title": title, "author": "", "publisher": "", "year": "",
                      "isbn": "", "description": "", "source": "Ketab.ir (خانه کتاب)"}
            try:
                book = _open_text(opener, "https://ketab.ir" + href, timeout)
                text = html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", book)))
                text = re.sub(r"\s+", " ", text)
                for label, key in (("ناشر", "publisher"), ("تاریخ نشر", "year"),
                                   ("سال نشر", "year"), ("شابک", "isbn"),
                                   ("نویسنده", "author"), ("پدیدآور", "author")):
                    if result.get(key):
                        continue
                    mm = re.search(label + r"\s*[:：]\s*([^|]{2,90}?)(?=\s+(?:ناشر|تاریخ نشر|سال نشر|شابک|نویسنده|پدیدآور|مترجم|ویراستار|تعداد صفحات|قطع|نوبت چاپ|قیمت)\b|\s{2,}|$)", text)
                    if mm:
                        result[key] = mm.group(1).strip(" :：")[:90]
                if not result["author"]:
                    authors = re.findall(r'href="/search/author/[^"]*"[^>]*>(.*?)</a>', book, re.S)
                    if authors:
                        result["author"] = html.unescape(re.sub(r"<[^>]+>", "", authors[0])).strip()
                ym = re.search(r"(1[34]\d\d)", result.get("year", ""))
                if ym:
                    result["year"] = ym.group(1)
                dm = re.search(r'(?:معرفی کتاب|توضیحات|چکیده)\s*[:：]?\s*(.{30,}?)(?=\s+(?:مشخصات کتاب|ناشر|تاریخ نشر|شابک)\b|$)', text)
                if not dm:
                    dm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', book, re.I)
                if dm:
                    result["description"] = html.unescape(dm.group(1)).strip()
            except Exception:
                pass
            return result
        except Exception:
            continue
    return None


def query_noorlib(query: str, timeout: int = 12) -> Optional[Dict[str, str]]:
    """NoorLib JSON API: generalSearchPhrase returns
    data.resultList[].itemList[] (verified live 2026-12-23), and the
    RIS citation endpoint fills author/publisher/year."""
    headers = dict(HEADERS)
    headers.update({"Content-Type": "application/json", "Origin": "https://noorlib.ir",
                    "Referer": "https://noorlib.ir/"})
    for cand in clean_book_query_candidates(query)[:2]:
        try:
            payload = json.dumps({"origin": "noorlib.web.app", "language": "fa", "query": cand,
                                  "sp.display_type": "details", "sp.grouping": "book",
                                  "page_size": 20, "page_number": 1, "sort": "rank-desc"}).encode()
            req = urllib.request.Request("https://noorlib.ir/api/search/generalSearchPhrase",
                                         data=payload, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            items = []
            for grp in ((data.get("data") or {}).get("resultList") or []):
                if isinstance(grp, dict):
                    items.extend([it for it in (grp.get("itemList") or [])
                                  if isinstance(it, dict) and it.get("title")])
            if not items:
                continue
            first = _pick_best(cand, items, lambda it: it.get("title", ""))
            book_id = first.get("id") or first.get("bookId")
            title = first.get("title") or ""
            authors = []
            for cr in (first.get("creators") or []):
                for loc in (cr.get("localize") or []):
                    if loc.get("languageCode") == "fa" and loc.get("fullName"):
                        authors.append(loc["fullName"])
                        break
            publisher = ""
            for pub in (first.get("publishers") or []):
                for loc in (pub.get("localize") or []):
                    if loc.get("languageCode") == "fa" and loc.get("name"):
                        publisher = loc["name"]
                        break
                if publisher:
                    break
            cover = first.get("cover") or ""
            if cover.startswith("/"):
                cover = "https://noorlib.ir" + cover
            result = {"title": title, "author": "؛ ".join(authors),
                      "publisher": publisher, "year": "", "isbn": "",
                      "volume": str(first.get("numberOfVolumes") or "1"),
                      "lang": "fa", "cover_url": cover,
                      "description": "", "source": "NoorLib (noorlib.ir)"}
            if book_id:
                try:
                    cit_url = ("https://noorlib.ir/api/citation/getCitationFile?format=RIS&bookId="
                               + str(book_id) + "&language=fa&volumeNumber=1")
                    req2 = urllib.request.Request(cit_url, headers=headers)
                    with urllib.request.urlopen(req2, timeout=timeout) as r2:
                        ris = r2.read().decode("utf-8", "replace")
                    fields = {}
                    for line in ris.splitlines():
                        if "  - " in line:
                            k, v = line.split("  - ", 1)
                            fields.setdefault(k.strip(), []).append(v.strip())
                    if fields.get("T1"):
                        result["title"] = fields["T1"][0]
                    if fields.get("AU"):
                        result["author"] = "؛ ".join(fields["AU"])
                    if fields.get("PB"):
                        result["publisher"] = fields["PB"][0]
                    result["year"] = (fields.get("PY") or [""])[0][:4]
                    result["description"] = "\n".join(fields.get("N2", []) + fields.get("AB", []))
                except Exception:
                    pass
            if result["title"]:
                return result
        except Exception:
            continue
    return None

def query_ketabonline(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    """Query KetabOnline (موقع الكتاب آنلاین - ketabonline.com)."""
    candidates = clean_book_query_candidates(query)
    for cand in candidates[:2]:
        try:
            url = "https://ketabonline.com/ar/books/search?q=" + urllib.parse.quote(cand)
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                t_match = re.search(r'<h3[^>]*class="book-title"[^>]*>\s*<a[^>]*>(.*?)</a>', raw, re.I | re.S)
                if t_match:
                    title = html.unescape(re.sub(r'<[^>]+>', '', t_match.group(1)).strip())
                    a_match = re.search(r'<span[^>]*class="author-name"[^>]*>(.*?)</span>', raw, re.I | re.S)
                    author = html.unescape(re.sub(r'<[^>]+>', '', a_match.group(1)).strip()) if a_match else ""
                    img_match = re.search(r'<img[^>]*class="[^"]*cover[^"]*"[^>]*src="([^"]+)"', raw, re.I)
                    cover = img_match.group(1) if img_match else ""
                    return {
                        "title": title,
                        "author": author,
                        "fann": "التراث الإسلامي",
                        "volume": "1",
                        "lang": "ar",
                        "publisher": "الكتاب أونلاين",
                        "year": "",
                        "isbn": "",
                        "description": "",
                        "cover_url": cover,
                        "source": "KetabOnline",
                    }
        except Exception:
            pass
    return None




def query_shamela(query: str, timeout: int = 15) -> Optional[Dict[str, str]]:
    """Shamela official MCP: initialize handshake then shamela_find.
    The tool returns JSON with layers[].results[] of
    {book_id, page_id, title, author, preview} (verified live
    2026-12-23) — pick the result whose title matches the query."""
    headers = dict(HEADERS)
    headers.update({"Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream"})
    def rpc(payload):
        req = urllib.request.Request("https://mcp.shamela.ws",
                                     data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
        for line in raw.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                line = line[5:].strip()
            if line.startswith("{"):
                try:
                    return json.loads(line)
                except Exception:
                    continue
        return {}
    for cand in clean_book_query_candidates(query)[:1]:
        try:
            rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                            "clientInfo": {"name": "Naskium", "version": "3.5"}}})
            rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
            resp = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": "shamela_find", "arguments": {"keywords": cand}}})
            content = (resp.get("result") or {}).get("content") or []
            text = "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
            if not text.strip():
                continue
            results = []
            try:
                obj = json.loads(text)
                for layer in (obj.get("layers") or []):
                    results.extend([r for r in (layer.get("results") or [])
                                    if isinstance(r, dict) and r.get("title")])
            except Exception:
                results = []
            if results:
                best = _pick_best(cand, results, lambda r: r.get("title", ""))
                return {"title": best.get("title", ""), "author": best.get("author", ""),
                        "publisher": "المكتبة الشاملة", "year": "", "isbn": "",
                        "lang": "ar", "fann": "التراث الإسلامي", "volume": "1",
                        "description": (best.get("preview") or "").strip(),
                        "source": "Al-Maktaba Al-Shamela (MCP)"}
            first = [ln.strip(" #*") for ln in text.splitlines()
                     if ln.strip() and not ln.strip().startswith("{")]
            if first:
                return {"title": first[0][:160], "author": "", "publisher": "",
                        "year": "", "description": text,
                        "source": "Al-Maktaba Al-Shamela (MCP)"}
        except Exception:
            continue
    return None

def query_ablibrary(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    """Query Ahl al-Bayt digital library (ablibrary.net) via native gRPC-Web (Points 3 & 4)."""
    try:
        from .ablibrary_client import search_ablibrary
        cards = search_ablibrary(query, page=1, page_size=5, timeout=timeout)
        if cards:
            c = cards[0]
            return {
                "title": c.get("title", ""),
                "author": c.get("author", ""),
                "fann": "التراث والعلوم الإسلامية",
                "volume": c.get("vol", "1"),
                "lang": "ar" if any("؀" <= ch <= "ۿ" for ch in c.get("title", "")) else "fa",
                "publisher": "کتابخانه اهل بیت (ablibrary.net)",
                "year": "",
                "isbn": "",
                "description": c.get("snippet", ""),
                "cover_url": "",
                "source": "کتابخانه اهل بیت (ablibrary.net)",
            }
    except Exception:
        pass
    return None



def query_aruc(query: str, timeout: int = 10) -> Optional[Dict[str, str]]:
    """ARUC (الفهرس العربي الموحد). The old /web/guest/search URL is
    gone (404); the current site is Drupal with content search at
    /ar/search/content?keys= (verified live 2026-12-23). It indexes
    site content, not full bibliographic records, so a result is
    returned only when a search hit title actually matches."""
    for cand in clean_book_query_candidates(query)[:1]:
        try:
            url = "https://www.aruc.org/ar/search/content?keys=" + urllib.parse.quote(cand)
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            rows = []
            for href, raw_title in re.findall(
                    r'<h[23][^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', raw, re.S):
                title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                if title:
                    rows.append((href, title))
            if not rows:
                continue
            href, title = _pick_best(cand, rows, lambda r: r[1])
            if _title_score(cand, title) < 0.5:
                continue
            return {"title": title, "author": "", "fann": "فهرس عام",
                    "volume": "1", "lang": "ar", "publisher": "", "year": "",
                    "isbn": "", "description": "", "cover_url": "",
                    "source": "ARUC (الفهرس العربي الموحد)"}
        except Exception:
            continue
    return None

def query_noor_book(query: str, timeout: int = 7) -> Optional[Dict[str, str]]:
    """Query Noor-Book (مكتبة نور - noor-book.com)."""
    candidates = clean_book_query_candidates(query)
    for cand in candidates[:2]:
        try:
            url = "https://www.noor-book.com/search?q=" + urllib.parse.quote(cand)
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                t_match = re.search(r'<h3[^>]*class="book-title"[^>]*>\s*<a[^>]*>(.*?)</a>', raw, re.I | re.S)
                if not t_match:
                    t_match = re.search(r'<a[^>]*class="book-link"[^>]*title="([^"]+)"', raw, re.I)
                if t_match:
                    title = html.unescape(t_match.group(1).strip())
                    a_match = re.search(r'<a[^>]*class="author-link"[^>]*>(.*?)</a>', raw, re.I | re.S)
                    author = html.unescape(re.sub(r'<[^>]+>', '', a_match.group(1)).strip()) if a_match else ""
                    img_match = re.search(r'<img[^>]*class="book-img"[^>]*src="([^"]+)"', raw, re.I)
                    cover = img_match.group(1) if img_match else ""
                    return {
                        "title": title,
                        "author": author,
                        "fann": "كتب عامة",
                        "volume": "1",
                        "lang": "ar",
                        "publisher": "مكتبة نور",
                        "year": "",
                        "isbn": "",
                        "description": "",
                        "cover_url": cover,
                        "source": "Noor-Book (مكتبة نور)",
                    }
        except Exception:
            pass
    return None



def query_neelwafurat(query: str, timeout: int = 12) -> Optional[Dict[str, str]]:
    """Neelwafurat locate.aspx search. Book rows are
    <div class='book-main'><b><a href='.../itempage.aspx?id=..&search=books'>
    TITLE</a></b><div class='author-locate'><span>لـ AUTHOR</span> |
    PUBLISHER | ... (single-quoted, verified live 2026-12-23)."""
    for cand in clean_book_query_candidates(query)[:2]:
        try:
            url = ("https://www.neelwafurat.com/locate.aspx?search=books&entry="
                   + urllib.parse.quote_plus(cand) + "&Mode=0")
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                page = r.read().decode("utf-8", "replace")
            rows = []
            for href, raw_title, author, publisher in re.findall(
                    r"<div class='book-main'><b><a href='([^']*itempage\.aspx\?id=[^']+)'>(.*?)</a></b>"
                    r"<div class='author-locate'><span>لـ\s*(.*?)</span>\s*\|\s*([^|<]+)",
                    page, re.S):
                title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                if title:
                    rows.append((href, title,
                                 html.unescape(re.sub(r"<[^>]+>", "", author)).strip(),
                                 html.unescape(publisher).strip()))
            if not rows:
                continue
            href, title, author, publisher = _pick_best(cand, rows, lambda r: r[1])
            result = {"title": title, "author": author, "publisher": publisher,
                      "year": "", "isbn": "", "lang": "ar", "volume": "1",
                      "description": "", "source": "Neelwafurat (نيل وفرات)"}
            try:
                detail_url = href if href.startswith("http") else "https://www.neelwafurat.com/" + href.lstrip("/")
                req2 = urllib.request.Request(detail_url, headers=HEADERS)
                with urllib.request.urlopen(req2, timeout=timeout) as r2:
                    detail = html.unescape(re.sub(r"<[^>]+>", " ", r2.read().decode("utf-8", "replace")))
                detail = re.sub(r"\s+", " ", detail)
                ym = re.search(r"تاريخ النشر\s*[:：]?\s*\d{1,2}/\d{1,2}/(\d{4})", detail)
                if ym:
                    result["year"] = ym.group(1)
                dm = re.search(r"(?:نبذة عن الكتاب|نبذة الناشر|عن الكتاب)\s*[:：]?\s*(.{30,}?)(?=\s+(?:الناشر|تاريخ النشر|عدد الصفحات)\b|$)", detail)
                if dm:
                    result["description"] = dm.group(1).strip()
                pm = re.search(r"الناشر\s*[:：]\s*([^|]{2,80})", detail)
                if pm and not result["publisher"]:
                    result["publisher"] = pm.group(1).strip()
            except Exception:
                pass
            return result
        except Exception:
            continue
    return None

# ─────────────────────────────────────────────────────────────────────────────
# 4. Strict Sequential Query Chains by Language (Requirement 2)
# ─────────────────────────────────────────────────────────────────────────────

def get_ordered_providers_for_language(lang_code: str) -> List[Tuple[str, Callable[[str], Optional[Dict[str, str]]]]]:
    """User decision 23 Nov 2026 — exact order, Google Books #1 all languages.
    fa: Google -> NLAI -> ketab.ir -> noorlib
    ar: Google -> noorlib -> ketabonline -> shamela -> aruc -> noor-book -> neelwafurat
    other: Google -> Amazon -> OpenLibrary -> WorldCat"""
    lang_code = (lang_code or "").strip().lower()
    if lang_code in ("fa", "per", "fas", "farsi", "persian"):
        return [
            ("Google Books", query_google_books),
            ("NLAI (کتابخانه ملی ایران)", query_nlai),
            ("Ketab.ir (خانه کتاب)", query_ketab_ir),
            ("NoorLib (noorlib.ir)", query_noorlib),
        ]
    elif lang_code in ("ar", "ara", "arabic"):
        # ketabonline/aruc/noor-book have no verified public search; their
        # query functions stay in chain in this order and return None on failure.
        return [
            ("Google Books", query_google_books),
            ("NoorLib (noorlib.ir)", query_noorlib),
            ("KetabOnline (ketabonline.com)", query_ketabonline),
            ("المكتبة الشاملة (MCP)", query_shamela),
            ("ARUC (الفهرس العربي الموحد)", query_aruc),
            ("Noor-Book (مكتبة نور)", query_noor_book),
            ("Neelwafurat (neelwafurat.com)", query_neelwafurat),
        ]
    else:
        return [
            ("Google Books", query_google_books),
            ("Amazon.com", query_amazon),
            ("OpenLibrary", query_openlibrary),
            ("WorldCat", query_worldcat),
        ]

def fetch_metadata_sequential(
    query: str,
    lang_code: str,
    on_candidate_found: Callable
) -> Optional[Dict[str, str]]:
    """Queries providers one by one.
    When candidate(s) are returned, calls on_candidate_found(cand, index, total_candidates) for each candidate.
    If confirmed, immediately returns that dictionary. If rejected, moves to next candidate or next provider (Point 3).
    """
    providers = get_ordered_providers_for_language(lang_code)

    for prov_name, prov_func in providers:
        try:
            res = prov_func(query)
            if not res:
                continue

            cand_list = res if isinstance(res, list) else [res]
            total_cand = len(cand_list)
            for idx, cand in enumerate(cand_list, 1):
                if cand and cand.get("title"):
                    try:
                        confirmed = on_candidate_found(cand, idx, total_cand)
                    except TypeError:
                        confirmed = on_candidate_found(cand)
                    if confirmed:
                        # Prefer the fullest description among this
                        # provider's candidates (snippets end with "...").
                        best = max(cand_list,
                                   key=lambda c: len((c or {}).get("description") or ""))
                        if len((best or {}).get("description") or "") > len(cand.get("description") or ""):
                            cand = {**cand, "description": best["description"]}
                        return cand
        except Exception:
            continue
    return None


def fetch_metadata(query: str, timeout: int = 8) -> List[Dict[str, str]]:
    """Legacy backward-compatible multi-candidate fetcher."""
    res = query_google_books(query, timeout=timeout)
    if res:
        return [res]
    res2 = query_openlibrary(query, timeout=timeout)
    if res2:
        return [res2]
    res3 = query_worldcat(query, timeout=timeout)
    if res3:
        return [res3]
    return []
