"""قارئُ بي دي إف والصور: نصُّ الملفّ أوّلًا، ثمّ القراءةُ الآليّة لما لا نصَّ فيه (من «سَبْر الوارث»).

لكلّ صفحة:
  ١) يُستخرج نصُّها المضمَّن بأسطره وأحجام خطّه.
  ٢) إن قلّ (أقلّ من ٢٥ حرفًا: صفحةٌ مصوَّرة) أو فسد (خريطةُ حروفٍ مكسورة في الملفّ) قُرئت صورتُها آليًّا.
  ٣) إن ظهرت الكلماتُ معكوسة (ملفٌّ حفظ العربيّة بترتيب رسمها) قُلبت الأسطر.
  ٤) تُقسم الصفحة: رأسٌ ومتنٌ وحاشيةٌ ورقمٌ مطبوع (layout.py).
والصورُ (png وjpg وtif…) تُفتح كتابًا صفحاتُه مصوَّرةٌ كلُّها.
"""
import arabic
from readers import ReaderError, make_page
from readers import layout
from readers.arabic_pdf import best_lines, sample_bias

try:
    import pymupdf as fitz          # الاسمُ الجديد للمكتبة
except ImportError:  # pragma: no cover
    try:
        import fitz                 # اسمُها في النسخ الأقدم
    except ImportError:
        fitz = None

TOOL_MARKERS = ("microsoft word", "acdsee", "proprint", "acrobat", "scanner", "untitled", "print job",
                ".pdf", ".doc", ".tif", "adobe", "pdf-xchange", "abbyy", "nitro")
OCR_LONG_SIDE = 3000       # طولُ الصورة المقروءة آليًّا بالنقاط الضوئيّة (سَبْر الوارث قاس ١٨٠٠ فرفعها لدقّة الطباعة القديمة)
MIN_LETTERS = 25           # أقلُّ من هذا في نصّ الملفّ: الصفحةُ مصوَّرة


def usable_meta(raw) -> str:
    """بياناتُ الملفّ تكذب كثيرًا («ACDSee ProPrint Job»، ترميزٌ مكسور): لا تُقبل إلّا عربيّةً صالحة."""
    v = (raw or "").strip()
    if not (4 <= len(v) <= 300) or v.startswith("<") or any(m in v.lower() for m in TOOL_MARKERS):
        return ""
    q = arabic.quality(v)
    return arabic.clean_raw(v) if q["letters"] >= 3 and q["arabic"] >= 0.4 else ""


class PdfBook:
    def __init__(self, path, kind: str, ocr=None):
        if fitz is None:
            raise ReaderError("مكتبةُ قراءة بي دي إف غير منصّبة: أعد التنصيب.")
        try:
            self.doc = fitz.open(str(path))
        except Exception as e:
            raise ReaderError("تعذّر فتحُ الملفّ: %s" % e)
        if self.doc.needs_pass:
            raise ReaderError("الملفُّ محميٌّ بكلمة سرّ.")
        self.kind, self.ocr = kind, ocr
        self.unit, self.approx = "صفحة", False
        self.total = self.doc.page_count
        md = self.doc.metadata or {}
        self.title = usable_meta(md.get("title")) if kind == "pdf" else ""
        self.author = ""                   # مؤلّفُ الملفّ في بياناته كثيرًا ما يكون ناسخَه: تلميحٌ لا مؤلّف
        self.hints = {k: usable_meta(md.get(k)) for k in ("title", "author", "subject")} if kind == "pdf" else {}
        self.toc = []
        if kind == "pdf":
            try:
                for lvl, t, pg in self.doc.get_toc(simple=True):
                    t = arabic.clean_raw(t or "")
                    if t and 1 <= pg <= self.total:
                        self.toc.append((lvl, t, pg))
            except Exception:
                self.toc = []
        self.scanned_guess = kind == "image" or self._guess_scanned()
        self.bias = [0, 0, 0] if self.scanned_guess else sample_bias(self.doc, fitz, self.total)

    def _guess_scanned(self) -> bool:
        """عيّنةٌ من خمس صفحاتٍ متباعدة: أفيها نصٌّ مضمَّن؟ (لترتيب القراءة: النصّيُّ أوّلًا لأنّه أسرع)."""
        if not self.total:
            return False
        idx = sorted({min(self.total - 1, int(self.total * f)) for f in (0.1, 0.3, 0.5, 0.7, 0.9)})
        letters = 0
        for i in idx:
            try:
                letters += sum(1 for c in self.doc[i].get_text("text") if c.isalpha())
            except Exception:
                pass
        return letters / len(idx) < MIN_LETTERS

    def close(self) -> None:
        try:
            self.doc.close()
        except Exception:
            pass

    def pages(self, start: int = 1):
        for i in range(max(0, start - 1), self.total):
            yield self.read(i)

    # ───────────────────── الصفحة ─────────────────────

    def read(self, i: int) -> dict:
        n = i + 1
        try:
            page = self.doc[i]
        except Exception as e:
            return make_page(n, method="error", weak=True, body="", head="تعذّرت قراءةُ الصفحة: %s" % e)
        lines, self.last_variant = ([], None) if self.kind == "image" else best_lines(page, fitz, self.bias)
        raw = "\n".join(l["t"] for l in lines)
        q = arabic.quality(raw)
        needs_ocr = self.kind == "image" or q["letters"] < MIN_LETTERS or arabic.is_garbage(q)
        # تعذّر بناءُ السطر في كتابٍ تغلب فيه الصيغةُ المبنيّة: فنصُّه كما هو معيبٌ (مركّباتٌ معكوسة)، والقراءةُ الآليّة أصدق
        if self.last_variant == "تعذّر البناء" and max(self.bias[1], self.bias[2]) > self.bias[0]:
            needs_ocr = True
        if needs_ocr:
            if self.ocr is not None and self.ocr.ok:
                return self._ocr(page, n)
            # بلا قراءةٍ آليّة: يُحفظ ما وُجد، وتُعلَّم الصفحة ضعيفة إن كان فيها شيءٌ لم يُقرأ
            has_image = bool(page.get_images(full=False)) if self.kind != "image" else True
            if not lines:
                return make_page(n, method="none", weak=has_image)
        if self.last_variant in ("كما هو", "تعذّر البناء") and arabic.looks_reversed(arabic.normalize(raw)):
            for l in lines:
                l["t"] = arabic.unreverse_line(l["t"])
        rec = layout.split_page(lines, ocr=False)
        return make_page(n, rec["body"], rec["foot"], rec["head"], rec["printed"], "text", None, rec["boxes"],
                         weak=arabic.is_garbage(q))

    def _ocr(self, page, n: int) -> dict:
        W, H = page.rect.width or 1, page.rect.height or 1
        side = min(OCR_LONG_SIDE, getattr(self.ocr, "max_side", None) or OCR_LONG_SIDE)
        z = max(1.0, min(6.0, side / max(W, H)))
        try:
            pix = page.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY, alpha=False)
            got = self.ocr.recognize(pix.tobytes("png"))
        except Exception as e:
            return make_page(n, method="ocr", weak=True, head="تعذّرت القراءةُ الآليّة: %s" % e)
        lines = [{"t": arabic.clean_raw(g["text"]), "x": g["x"], "y": g["y"], "w": g["w"], "h": g["h"],
                  "size": g["h"], "conf": g.get("conf")} for g in got if g.get("text", "").strip()]
        if not lines:
            return make_page(n, method="ocr", conf=0.0, weak=False)
        raw = "\n".join(l["t"] for l in lines)
        if arabic.looks_reversed(arabic.normalize(raw)):
            for l in lines:
                l["t"] = arabic.unreverse_line(l["t"])
        elif getattr(self.ocr, "word_order_check", False) and looks_word_reversed(arabic.normalize(raw)):
            for l in lines:
                l["t"] = " ".join(reversed(l["t"].split()))
        rec = layout.split_page(lines, ocr=True)
        confs = [l["conf"] for l in lines if l.get("conf") is not None]
        conf = round(sum(confs) / len(confs), 3) if confs else None
        q = arabic.quality(rec["body"] + "\n" + rec["foot"])
        # ثقةُ أداة الماك في العربيّة بين ٠٫٣ و٠٫٥ والنصُّ صالح (قيس على كتابين مصوَّرين)؛ فالضعيفُ ما دون ٠٫٢٥ أو ما فسد
        weak = (conf is not None and conf < 0.25) or arabic.is_garbage(q)
        return make_page(n, rec["body"], rec["foot"], rec["head"], rec["printed"], "ocr", conf, rec["boxes"], weak)

    def render(self, n: int, zoom: float = 2.0):
        """صورةُ الصفحة (لأداة الصور)."""
        page = self.doc[n - 1]
        return page, page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)


_BIGRAMS = [("صلي", "الله"), ("رضي", "الله"), ("رسول", "الله"), ("بسم", "الله"), ("الله", "عليه"),
            ("عليه", "وسلم"), ("قال", "رسول"), ("الله", "تعالي")]


def looks_word_reversed(norm_text: str) -> bool:
    """كلماتُ السطر سليمةٌ وترتيبُها معكوس (قد تفعله بعضُ محرّكات القراءة الآليّة): أزواجٌ شائعةٌ تظهر مقلوبة."""
    w = norm_text.split()
    pairs = list(zip(w, w[1:]))
    fwd = sum(1 for p in pairs if p in _BIGRAMS)
    rev = sum(1 for a, b in pairs if (b, a) in _BIGRAMS)
    return rev >= 2 and rev > 2 * fwd
