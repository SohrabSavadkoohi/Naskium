"""Ablibrary (کتابخانه اهل بیت - ablibrary.net) gRPC-Web Search Client for Naskium v3.5.
Enables native, fast full-text searching across thousands of Shi'a and Islamic heritage books.
"""
import re
import urllib.parse
import urllib.request
from typing import Dict, List, Optional


def _encode_grpc_web_search(query: str, page: int = 1, page_size: int = 15) -> bytes:
    """Encode query and pagination into protobuf wire format for gRPC-Web."""
    q_bytes = query.encode("utf-8")
    field1 = bytes([0x0A, len(q_bytes)]) + q_bytes

    page_sub = bytes([0x08, page & 0x7F, 0x10, page_size & 0x7F])
    field10 = bytes([0x52, len(page_sub)]) + page_sub

    proto_msg = field1 + field10
    msg_len = len(proto_msg)
    frame = bytes([0x00, (msg_len >> 24) & 0xFF, (msg_len >> 16) & 0xFF, (msg_len >> 8) & 0xFF, msg_len & 0xFF])
    return frame + proto_msg


def _parse_proto_fields(raw: bytes):
    idx = 0
    fields = {}
    while idx < len(raw):
        tag = 0
        shift = 0
        while True:
            if idx >= len(raw):
                return fields
            b = raw[idx]
            idx += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        fn = tag >> 3
        wt = tag & 0x07
        if wt == 0:
            val = 0
            shift = 0
            while True:
                if idx >= len(raw):
                    break
                b = raw[idx]
                idx += 1
                val |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            if fn not in fields:
                fields[fn] = []
            fields[fn].append(("varint", val))
        elif wt == 2:
            length = 0
            shift = 0
            while True:
                if idx >= len(raw):
                    break
                b = raw[idx]
                idx += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            val = raw[idx : idx + length]
            idx += length
            if fn not in fields:
                fields[fn] = []
            fields[fn].append(("bytes", val))
        else:
            break
    return fields


def _extract_strings_recursive(raw_bytes: bytes):
    texts = []
    idx = 0
    while idx < len(raw_bytes):
        tag = 0
        shift = 0
        while True:
            if idx >= len(raw_bytes):
                return texts
            b = raw_bytes[idx]
            idx += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        fn = tag >> 3
        wt = tag & 0x07
        if wt == 0:
            while idx < len(raw_bytes) and (raw_bytes[idx] & 0x80):
                idx += 1
            idx += 1
        elif wt == 2:
            length = 0
            shift = 0
            while True:
                if idx >= len(raw_bytes):
                    break
                b = raw_bytes[idx]
                idx += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            chunk = raw_bytes[idx : idx + length]
            idx += length
            try:
                s = chunk.decode("utf-8")
                if any(ord(c) > 127 for c in s) and len(s.strip()) > 1:
                    texts.append(s.strip())
            except Exception:
                texts.extend(_extract_strings_recursive(chunk))
        else:
            break
    return texts


def _extract_page_matches(f2_bytes: bytes):
    wrapper = _parse_proto_fields(f2_bytes)
    page_results = []
    for pm_wrapper_entry in wrapper.get(1, []):
        if pm_wrapper_entry[0] != "bytes":
            continue
        inner_wrapper = _parse_proto_fields(pm_wrapper_entry[1])
        for pm_entry in inner_wrapper.get(1, []):
            if pm_entry[0] != "bytes":
                continue
            inner_pm = _parse_proto_fields(pm_entry[1])
            page_no = ""
            if 4 in inner_pm:
                try:
                    page_no = inner_pm[4][0][1].decode("utf-8", errors="ignore").strip()
                except Exception:
                    pass
            if not page_no and 1 in inner_pm:
                try:
                    page_no = inner_pm[1][0][1].decode("utf-8", errors="ignore").strip()
                except Exception:
                    pass

            chunks = []
            for sub7_entry in inner_pm.get(7, []):
                if sub7_entry[0] == "bytes":
                    st = _extract_strings_recursive(sub7_entry[1])
                    chunks.extend(st)

            full_page_snippet = " ".join(chunks)
            if full_page_snippet:
                page_results.append({
                    "page": page_no or "1",
                    "snippet": full_page_snippet,
                })
    return page_results


def make_arabic_pattern(term: str) -> str:
    tashkeel_pat = r'[ً-ٰٟ\s=]*'
    parts = []
    for ch in term:
        if ch in 'اأإآ':
            parts.append(r'[اأإآ]' + tashkeel_pat)
        elif ch in 'يىئ':
            parts.append(r'[يىئ]' + tashkeel_pat)
        elif ch in 'هة':
            parts.append(r'[هة]' + tashkeel_pat)
        elif ch == ' ':
            parts.append(r'[\s=]+')
        else:
            parts.append(re.escape(ch) + tashkeel_pat)
    return ''.join(parts)


def extract_smart_snippet(full_text: str, query: str, max_chars: int = 550) -> str:
    """Extract a generous context snippet centered around the matched query with Arabic tashkeel tolerance (Requirement 11)."""
    if not full_text:
        return ""
    if not query:
        return full_text[:max_chars].strip() + ("…" if len(full_text) > max_chars else "")

    clean_q = re.sub(r'["\']', '', query).strip()
    candidates = [clean_q] + [w for w in clean_q.split() if len(w) >= 3]

    match_pos = -1
    match_len = 0
    for cand in candidates:
        try:
            pat = re.compile(make_arabic_pattern(cand), re.IGNORECASE)
            m = pat.search(full_text)
            if m:
                match_pos = m.start()
                match_len = m.end() - m.start()
                break
        except Exception:
            continue

    if match_pos == -1:
        return full_text[:max_chars].strip() + ("…" if len(full_text) > max_chars else "")

    before_len = 120
    start = max(0, match_pos - before_len)
    if start > 0:
        sp_idx = full_text.find(" ", start)
        if sp_idx != -1 and sp_idx < match_pos:
            start = sp_idx + 1

    end = min(len(full_text), start + max_chars)
    if end < len(full_text):
        sp_idx = full_text.rfind(" ", match_pos + match_len, end)
        if sp_idx != -1 and sp_idx > match_pos:
            end = sp_idx

    prefix = "… " if start > 0 else ""
    suffix = " …" if end < len(full_text) else ""
    snippet = prefix + full_text[start:end].strip() + suffix
    snippet = re.sub(r'[\x00-\x1f=]', '', snippet)
    return snippet


def search_ablibrary(query: str, page: int = 1, page_size: int = 15, timeout: int = 25) -> List[Dict[str, str]]:
    """Search Ahl al-Bayt digital library (ablibrary.net) and return card-ready result dicts."""
    body = _encode_grpc_web_search(query, page=page, page_size=page_size)
    headers = {
        "content-type": "application/grpc-web+proto",
        "x-grpc-web": "1",
        "accept": "application/grpc-web+proto",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    }
    import ssl
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    req = urllib.request.Request(
        "https://grpc.ablibrary.net/ablibrary.services.search_service.SearchService/Search",
        data=body,
        headers=headers,
    )

    cards = []
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = resp.read()
            if len(data) < 5:
                return cards
            msg_len = int.from_bytes(data[1:5], "big")
            payload = data[5 : 5 + msg_len]
            top_fields = _parse_proto_fields(payload)

            for hit_entry in top_fields.get(1, []):
                if hit_entry[0] != "bytes":
                    continue
                hf = _parse_proto_fields(hit_entry[1])
                info_list = [v[1] for v in hf.get(1, []) if v[0] == "bytes"]
                if not info_list:
                    continue
                info = _parse_proto_fields(info_list[0])

                b_id_val = [v[1] for v in info.get(1, []) if v[0] == "bytes"]
                book_id = b_id_val[0].decode("utf-8", errors="ignore") if b_id_val else ""

                title_val = [v[1] for v in info.get(2, []) if v[0] == "bytes"]
                title = title_val[0].decode("utf-8", errors="ignore") if title_val else ""

                details = []
                for fn, vals in info.items():
                    if fn in (1, 2):
                        continue
                    for t_type, v in vals:
                        if t_type == "bytes":
                            try:
                                s = v.decode("utf-8", errors="ignore")
                                matches = re.findall(r"[؀-ۿ\s]{2,}", s)
                                clean_matches = [m.strip() for m in matches if len(m.strip()) > 1]
                                details.extend(clean_matches)
                            except Exception:
                                pass

                author_or_tag = details[0] if details else "کتابخانه اهل بیت"

                matched_pages = []
                f2_hit = [v[1] for v in hf.get(2, []) if v[0] == "bytes"]
                if f2_hit:
                    matched_pages = _extract_page_matches(f2_hit[0])

                first_page = matched_pages[0] if matched_pages else {"page": "1", "snippet": ""}
                page_str = first_page.get("page", "1")
                snippet = first_page.get("snippet", "")
                if not snippet:
                    snippet = f"شاهد و نتیجهٔ مطابقت در «{title}» ({author_or_tag}) در پایگاه کتابخانه اهل بیت (ablibrary.net)."

                download_url = f"https://grpc.ablibrary.net/static/abx/{book_id}.abx" if book_id else "https://ablibrary.net"
                smart_snippet = extract_smart_snippet(snippet, query, max_chars=550)

                cards.append({
                    "source": "کتابخانه اهل بیت (ablibrary.net)",
                    "title": title or "کتاب بدون عنوان",
                    "author": author_or_tag,
                    "vol": "1",
                    "page": page_str,
                    "snippet": smart_snippet,
                    "url": download_url,
                })
    except Exception:
        pass
    return cards
