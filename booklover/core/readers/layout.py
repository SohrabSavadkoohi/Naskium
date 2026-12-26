"""تقسيمُ الصفحة: الرأسُ والمتنُ والحاشيةُ ورقمُ الصفحة المطبوع، من أسطرها بمواضعها وأحجامها.

يعمل على أسطر نصّ الملفّ (بحجم خطّها) وعلى أسطر القراءة الآليّة (بارتفاعها)، والمواضعُ نسبيّةٌ (٠–١، أعلى يسار).
قواعدُه من أداة إضافة الكتب (tahyia.py) بعد تعميمها، وهي قواعدُ للكتب المطبوعة الشائعة لا لكلّ كتاب:
  - الرأس: سطرٌ في أعلى الصفحة قبل المتن (اسمُ الكتاب أو الباب يتكرّر في كلّ صفحة).
  - رقمُ الصفحة: سطرٌ أرقامٌ وحدها في أعلاها أو أسفلها.
  - الحاشية: من أوّل سطرٍ يبدأ برقم حاشيةٍ بخطٍّ أصغر من المتن إلى آخر الصفحة؛
    فإن لم يوجد رقم، فالكتلةُ الصغيرةُ الخطّ في أسفل الصفحة.
وما أخطأت فيه يظهر للمستخدم: المتنُ والحاشيةُ يُعرضان منفصلين، وصورةُ الصفحة تحسم.
"""
import re

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ONLY_NUM = re.compile(r"^[\s\-–—_ـ.()\[\]{}<>|/\\*•·0-9٠-٩۰-۹]+$")
_FOOT_MARK = re.compile(r"^\s*[(\[{<]?\s*[0-9٠-٩]{1,3}\s*[)\]}>]?\s*[-–—.:)]?\s+\S|^\s*\*+\s*\S")
# أرقامُ الحواشي كما تقرؤها القراءةُ الآليّة («<٦-» و«)٣(»)؛ من tahyia.py
_JUNK = r"\(\)<>\-\+&@'\\$%!\^;,\*~\?/#_\|\[\]{}\"=:"
_OCR_MARK = re.compile(rf"[{_JUNK}]*([٠-٩]{{1,3}})[{_JUNK}]+|[{_JUNK}]+([٠-٩]{{1,3}})(?=[\s\u0600-\u06FF]|$)")
_OCR_FOOT = re.compile(rf"^[{_JUNK}\s]{{0,4}}([٠-٩]{{1,3}})(?:[{_JUNK}\s]{{0,3}}([٠-٩]{{1,3}}))?[{_JUNK}]{{1,4}}\s")
_OCR_QUOTE = re.compile(r"\(([^()«»\n]{1,60})»")
_OCR_OPEN = re.compile(r"(^|[\s(\[])[!#&/?.'\"]+(?=[\u0621-\u064A][^«»\n]{0,80}»)")


def _num(t: str):
    d = re.sub(r"\D", "", t.translate(_DIGITS))
    return int(d) if d and len(d) <= 5 else None


def _arabic_share(t: str) -> float:
    letters = [c for c in t if c.isalpha()]
    return sum(1 for c in letters if "\u0600" <= c <= "\u06FF") / len(letters) if letters else 0.0


def merge_baselines(lines: list) -> list:
    """أجزاءُ السطر الواحد (تفصلها مسافةٌ أو يختلف خطُّها) تُضمّ سطرًا واحدًا، من اليمين إلى اليسار في العربيّة."""
    lines = sorted(lines, key=lambda l: l["y"])
    rows = []
    for l in lines:
        placed = False
        for row in rows[-3:]:
            top, bot = max(row["y"], l["y"]), min(row["y"] + row["h"], l["y"] + l["h"])
            if bot - top >= 0.6 * min(row["h"], l["h"]) > 0:
                row["parts"].append(l)
                row["y"], row["h"] = min(row["y"], l["y"]), max(row["y"] + row["h"], l["y"] + l["h"]) - min(row["y"], l["y"])
                placed = True
                break
        if not placed:
            rows.append({"y": l["y"], "h": l["h"], "parts": [l]})
    out = []
    for row in rows:
        parts = row["parts"]
        rtl = _arabic_share(" ".join(p["t"] for p in parts)) >= 0.5
        parts.sort(key=lambda p: -(p["x"] + p["w"]) if rtl else p["x"])
        text, prev = "", None
        for p in parts:
            if prev is not None:
                gap = (prev["x"] - (p["x"] + p["w"])) if rtl else (p["x"] - (prev["x"] + prev["w"]))
                text += "  " if gap > 0.08 else " "
            text += p["t"]
            prev = p
        x0 = min(p["x"] for p in parts)
        x1 = max(p["x"] + p["w"] for p in parts)
        size = max(p.get("size") or p["h"] for p in parts)
        conf = [p["conf"] for p in parts if p.get("conf") is not None]
        out.append({"t": text.strip(), "x": x0, "y": row["y"], "w": x1 - x0, "h": row["h"], "size": size,
                    "conf": sum(conf) / len(conf) if conf else None})
    return out


def _body_size(lines: list) -> float:
    zone = [l for l in lines if 0.08 <= l["y"] <= 0.85] or lines
    pairs = sorted((l["size"], max(1, len(l["t"]))) for l in zone)
    half, acc = sum(w for _, w in pairs) / 2, 0
    for s, w in pairs:
        acc += w
        if acc >= half:
            return s
    return pairs[-1][0] if pairs else 0


def clean_ocr(t: str) -> str:
    def rep(m):
        return "(%s)" % (m.group(1) or m.group(2))
    t = _OCR_MARK.sub(rep, t)
    t = _OCR_QUOTE.sub(r"«\1»", t)
    t = _OCR_OPEN.sub(r"\1«", t)
    t = re.sub(r"«[!#&/?.']+", "«", t)
    return re.sub(r"\s+", " ", t).strip()


def clean_ocr_foot(t: str) -> str:
    m = _OCR_FOOT.match(t)
    if not m:
        return clean_ocr(t)
    a, b = m.group(1), m.group(2)
    return ("(%s-%s)" % (a, b) if b else "(%s)" % a) + " " + clean_ocr(t[m.end():])


def split_page(lines: list, ocr: bool = False) -> dict:
    """lines: [{t, x, y, w, h, size, conf}] ← {head, body, foot, printed, boxes}."""
    lines = [l for l in merge_baselines([l for l in lines if l["t"].strip()]) if l["t"]]
    if not lines:
        return {"head": "", "body": "", "foot": "", "printed": None, "boxes": []}
    size = _body_size(lines)
    layer = ["b"] * len(lines)
    printed = None
    # رقمُ الصفحة: أرقامٌ وحدها في أعلى الصفحة أو أسفلها (والأسفلُ أولى)
    for i in sorted(range(len(lines)), key=lambda i: -lines[i]["y"]):
        l = lines[i]
        if (l["y"] > 0.86 or l["y"] + l["h"] < 0.10) and _ONLY_NUM.match(l["t"]) and _num(l["t"]) is not None:
            layer[i] = "n"
            printed = _num(l["t"]) if _num(l["t"]) >= 1 else None
            break
    # الرأس: ما في أعلى الصفحة قبل أوّل سطرٍ من المتن، وليس أكبرَ خطًّا من المتن (العنوانُ الكبير متن)
    for i, l in enumerate(lines):
        if layer[i] == "n":
            continue
        if l["y"] + l["h"] < (0.085 if ocr else 0.09) and l["size"] <= size * 1.08 and i < 3:
            layer[i] = "h"
        else:
            break
    if sum(1 for x in layer if x == "b") < 2:      # لا رأسَ لصفحةٍ لا متنَ بعده (سطرٌ واحد في أعلاها متنُها)
        layer = ["b" if x == "h" else x for x in layer]
    body_idx = [i for i in range(len(lines)) if layer[i] == "b"]
    # الحاشية: أوّلُ سطرٍ يبدأ برقم حاشيةٍ بخطٍّ أصغر، بعد متنٍ، في النصف الأسفل تقريبًا
    small = 0.86 if ocr else 0.9
    start = None
    for k, i in enumerate(body_idx):
        l = lines[i]
        mark = (_OCR_FOOT.match(l["t"]) or _FOOT_MARK.match(l["t"])) if ocr else _FOOT_MARK.match(l["t"])
        if k > 0 and l["y"] > 0.3 and l["size"] <= size * small and mark:
            start = k
            break
    if start is None:   # بلا رقمٍ: الكتلةُ الصغيرةُ الخطّ المتّصلةُ بأسفل الصفحة
        k = len(body_idx)
        while k > 1 and lines[body_idx[k - 1]]["size"] <= size * (small - 0.04) and lines[body_idx[k - 1]]["y"] > 0.45:
            k -= 1
        if k < len(body_idx):
            start = k
    if start is not None:
        for i in body_idx[start:]:
            layer[i] = "f"
    head = [lines[i]["t"] for i in range(len(lines)) if layer[i] == "h"]
    body = [lines[i]["t"] for i in range(len(lines)) if layer[i] == "b"]
    foot = [lines[i]["t"] for i in range(len(lines)) if layer[i] == "f"]
    if ocr:
        body = [clean_ocr(t) for t in body]
        foot_out = []
        for t in foot:   # سطرٌ يبدأ برقمٍ حاشيةٌ جديدة، وما سواه تكملةٌ لما قبله
            if _OCR_FOOT.match(t) or _FOOT_MARK.match(t) or not foot_out:
                foot_out.append(clean_ocr_foot(t))
            else:
                foot_out[-1] += " " + clean_ocr(t)
        foot = foot_out
    boxes = [{"t": l["t"], "x": round(l["x"], 4), "y": round(l["y"], 4), "w": round(l["w"], 4),
              "h": round(l["h"], 4), "l": layer[i]} for i, l in enumerate(lines)]
    return {"head": " ".join(head), "body": "\n".join(body), "foot": "\n".join(foot), "printed": printed,
            "boxes": boxes}
