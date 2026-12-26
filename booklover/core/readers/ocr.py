"""القراءةُ الآليّة للصفحات المصوَّرة، بأداة النظام نفسه بلا تنزيل محرّكٍ ولا مفتاح:
    الماك     أداةُ قراءة الحروف في نظام الماك (عبر حزمة PyObjC)، بإعدادات «سَبْر الوارث» المقيسة:
              الدقيقةُ لا السريعة (السريعةُ تُخرج صفرًا من العربيّة)، وبلا تصحيحٍ لغويّ (يحفظ الأعلام)، ولا تُسقط الأسطرَ الصغيرة.
    ويندوز   محرّكُ القراءة في ويندوز (عبر حزم winrt)، ويلزمه أن تكون اللغةُ مضافةً بميزة القراءة الضوئيّة.
              **لم يُختبر على جهاز ويندوز.**
              متعدّدُ اللغات: يُقرئ الصفحةَ كلَّ محرّكٍ متاحٍ في النظام (العربيّة والإنجليزيّة وما أُضيف)،
              ويُرجِع أغزرَها نصًّا؛ فمحرّكُ اللغة الخطأ يُخرج قليلًا أو خربشة.

    تسرَكت (Tesseract)   إن وُجدت على الجهاز (الأمر tesseract) تُستعمل للغاتٍ لا يقرؤها محرّكُ النظام
              (كالفارسيّة في ويندوز)؛ فإن لم يجد النظامُ لغةً أصلًا صارت تسرَكتُ المُعتمدةَ إن نطقت.

engine() يعيد كائنًا فيه ok وreason وname، وrecognize(png) ← [{text, conf, x, y, w, h}] بمواضع نسبيّة من أعلى اليسار.
"""
import sys

_ENGINE = None


class _None:
    ok, name, word_order_check, max_side = False, "لا شيء", False, None

    def __init__(self, reason: str):
        self.reason = reason

    def recognize(self, png: bytes):
        raise RuntimeError(self.reason)


class _Mac:
    name, word_order_check, max_side = "أداةُ قراءة الحروف في نظام الماك", False, None

    def __init__(self):
        self.ok, self.reason = False, ""
        try:
            import objc  # noqa: F401
            import Vision
            from Foundation import NSData  # noqa: F401
        except ImportError:
            self.reason = "حزمةُ القراءة الآليّة غير منصّبة (أعد التنصيب)."
            return
        try:
            req = Vision.VNRecognizeTextRequest.alloc().init()
            req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            langs, _err = req.supportedRecognitionLanguagesAndReturnError_(None)
            langs = [str(x) for x in (langs or [])]
        except Exception as e:
            self.reason = "تعذّر تشغيلُ أداة القراءة في النظام: %s" % e
            return
        self.langs = [x for x in ("ar-SA", "ar") if x in langs]
        if not self.langs:
            self.reason = ("نظامُ الماك في هذا الجهاز لا يقرأ العربيّة آليًّا (يلزمه إصدارٌ أحدث من النظام). "
                           "الكتبُ التي فيها نصٌّ تُقرأ، والمصوَّرةُ لا.")
            return
        self.langs += [x for x in ("en-US",) if x in langs]
        self.ok = True

    def recognize(self, png: bytes):
        import objc
        import Vision
        from Foundation import NSData
        with objc.autorelease_pool():
            data = NSData.dataWithBytes_length_(png, len(png))
            handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)   # قاموسٌ فارغ يُرفض هنا
            req = Vision.VNRecognizeTextRequest.alloc().init()
            req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            req.setRecognitionLanguages_(self.langs)
            req.setUsesLanguageCorrection_(False)
            req.setMinimumTextHeight_(0.0)
            ok, err = handler.performRequests_error_([req], None)
            if not ok:
                raise RuntimeError(str(err))
            out = []
            for obs in req.results() or []:
                cands = obs.topCandidates_(1)
                if not cands:
                    continue
                c = cands[0]
                bb = obs.boundingBox()
                x, y, w, h = bb.origin.x, bb.origin.y, bb.size.width, bb.size.height
                out.append({"text": str(c.string()), "conf": float(c.confidence()),
                            "x": float(x), "y": float(1.0 - y - h), "w": float(w), "h": float(h)})
            return out


class _Win:
    name, word_order_check = "محرّكُ القراءة في ويندوز", True

    def __init__(self):
        self.ok, self.reason = False, ""
        try:
            from winrt.windows.media.ocr import OcrEngine
        except ImportError:
            self.reason = "حزمةُ القراءة الآليّة في ويندوز غير منصّبة (أعد التنصيب)."
            return
        try:
            tags = [str(l.language_tag) for l in OcrEngine.available_recognizer_languages]
        except Exception as e:
            self.reason = "تعذّر تشغيلُ محرّك القراءة في ويندوز: %s" % e
            return
        self.tags = list(tags)
        if not self.tags:
            self.reason = ("لا لغةَ قراءةٍ آليّة مضافةٌ في ويندوز. أضفها من: الإعدادات ← الوقت واللغة ← اللغة والمنطقة "
                           "← إضافة لغة ← اختر اللغة (مع ميزة «التعرّف الضوئي على الحروف»)، ثمّ اطلب «حدّث المكتبة». "
                           "الكتبُ التي فيها نصٌّ تُقرأ، والمصوَّرةُ لا.")
            return
        try:        # أكبرُ طولٍ للصورة يقبله المحرّك؛ وما زاد عليه يُرفض، فتُصغَّر الصورةُ إليه
            self.max_side = int(OcrEngine.max_image_dimension) or None
        except Exception:
            self.max_side = 2600
        self.ok = True
        # تسرَكت إن وُجدت: للغاتٍ لا يقرؤها محرّكُ النظام (كالفارسيّة في ويندوز)
        self._tess = _Tesseract(exclude={t.split("-")[0] for t in tags})

    def recognize(self, png: bytes):
        import asyncio
        return asyncio.run(self._recognize(png))

    @staticmethod
    def _score(rs):
        """أغزرُها نصًّا هو الصواب؛ وعند التساوي (فرقٌ دون عشرين حرفًا) يرجح ما فيه أكثرُ من حروفٍ فارسيّةٍ
        خاصّة (پ چ ژ گ ی ک)؛ فمحرّكُ العربيّة في ويندوز يقرأ الفارسيّةَ قراءةً خربشة، وتسرَكت تقرؤها حقًّا."""
        txt = "".join(r["text"] for r in rs)
        n = len(txt)
        p = sum(txt.count(c) for c in "پچژگکی")
        return (n // 20, p)

    async def _recognize(self, png: bytes):
        candidates = []
        for tag in self.tags:
            try:
                candidates.append(await self._recognize_one(png, tag))
            except Exception:
                continue
        # تسرَكت دائمًا في السباق إن كانت لها لغةٌ لا يغطّيها النظام (كالفارسيّة)
        if self._tess is not None and self._tess.ok:
            try:
                candidates.append(self._tess.recognize(png))
            except Exception:
                pass
        return max(candidates, key=self._score, default=[]) if candidates else []

    async def _recognize_one(self, png: bytes, tag: str):
        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
        engine = OcrEngine.try_create_from_language(Language(tag))
        if engine is None:
            return []
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(bytes(png))
        await writer.store_async()
        await writer.flush_async()
        writer.detach_stream()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bmp = await decoder.get_software_bitmap_async()
        W, H = float(bmp.pixel_width) or 1.0, float(bmp.pixel_height) or 1.0
        res = await engine.recognize_async(bmp)
        out = []
        for line in res.lines:
            rects = [w.bounding_rect for w in line.words]
            if not rects:
                continue
            x0 = min(r.x for r in rects)
            y0 = min(r.y for r in rects)
            x1 = max(r.x + r.width for r in rects)
            y1 = max(r.y + r.height for r in rects)
            out.append({"text": str(line.text), "conf": None,
                        "x": x0 / W, "y": y0 / H, "w": (x1 - x0) / W, "h": (y1 - y0) / H})
        return out


class _Tesseract:
    """تسرَكت إن وُجدت على الجهاز: تغطّي لغاتٍ لا يقرؤها محرّكُ النظام (كالفارسيّة في ويندوز)."""
    name = "تسرَكت"
    word_order_check, max_side = False, None
    WANTED = ("fas", "ara", "eng")     # فارسيّة، عربيّة، إنجليزيّة

    @staticmethod
    def _find_exe():
        import os, shutil
        exe = shutil.which("tesseract") or shutil.which("tesseract.exe")
        if exe:
            return exe
        cand = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tesseract-OCR", "tesseract.exe"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
                "/usr/local/bin/tesseract", "/usr/bin/tesseract", "/opt/homebrew/bin/tesseract"]
        for p in cand:
            if p and os.path.isfile(p):
                return p
        return None

    def __init__(self, exclude=frozenset()):
        self.ok, self.reason, self.tags = False, "", []
        import subprocess
        exe = self._find_exe()
        if not exe:
            self.reason = "تسرَكت غير منصّبة (وهي للغاتٍ لا يقرؤها النظام كالفارسيّة في ويندوز)."
            return
        # مجلّدُ لغاتٍ في حساب المستخدم (TESSDATA_PREFIX) إن وُجد، لتُقرأ اللغاتُ المضافة يدويًّا بلا صلاحيّات مدير
        import os
        my_td = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tesseract-OCR", "tessdata")
        if os.path.isdir(my_td):
            os.environ.setdefault("TESSDATA_PREFIX", my_td)
        try:
            r = subprocess.run([exe, "--list-langs"], capture_output=True, timeout=30)
            langs = r.stdout.decode("utf-8", "replace")
        except Exception as e:
            self.reason = "تعذّر سؤالُ تسرَكت عن لغاتها: %s" % e
            return
        have = {ln.strip() for ln in langs.splitlines() if ln.strip() and "Number of" not in ln}
        self.tags = [t for t in self.WANTED if t in have and t not in exclude]
        if not self.tags:
            self.reason = "لا لغةً منصّبةً في تسرَكت تصلح هنا ولم يغطّها النظام (فارسيّة أو عربيّة أو إنجليزيّة)."
            return
        self.exe = exe
        self.ok = True

    def recognize(self, png: bytes):
        import csv, io, os, struct, subprocess, tempfile
        with tempfile.TemporaryDirectory() as td:
            png_path = os.path.join(td, "p.png")
            with open(png_path, "wb") as f:
                f.write(png)
            args = [self.exe, png_path, "stdout", "-l", "+".join(self.tags), "--psm", "1", "tsv"]
            r = subprocess.run(args, capture_output=True, timeout=180)
        # أبعادُ الصورة من ترويسة PNG (بياناتُ TSV بالبكسل المطلق، والمخزنُ يريد مواضع نسبيّة)
        W, H = struct.unpack(">II", png[16:24]) if png[:8] == b"\x89PNG\r\n\x1a\n" else (1.0, 1.0)
        words = []
        for row in csv.DictReader(io.StringIO(r.stdout.decode("utf-8", "replace")), delimiter="\t"):
            try:
                if (row.get("level") or "").strip() != "5" or not (row.get("text") or "").strip():
                    continue
                conf = float(row.get("conf") or -1)
                if conf < 0:
                    continue
                words.append({"text": row["text"].strip(), "conf": conf / 100.0,
                              "key": (int(row["block_num"]), int(row["par_num"]), int(row["line_num"])),
                              "x": float(row["left"]) / W, "y": float(row["top"]) / H,
                              "w": float(row["width"]) / W, "h": float(row["height"]) / H})
            except (ValueError, KeyError, TypeError, ZeroDivisionError):
                continue
        words.sort(key=lambda b: b["key"])
        lines = {}
        for wd in words:
            lines.setdefault(wd["key"], []).append(wd)
        out = []
        for key in sorted(lines):
            ln = lines[key]
            out.append({"text": " ".join(w["text"] for w in ln),
                        "conf": sum(w["conf"] for w in ln) / len(ln),
                        "x": min(w["x"] for w in ln), "y": min(w["y"] for w in ln),
                        "w": max(w["x"] + w["w"] for w in ln) - min(w["x"] for w in ln),
                        "h": max(w["y"] + w["h"] for w in ln) - min(w["y"] for w in ln)})
        return out


def engine():
    global _ENGINE
    if _ENGINE is None:
        if sys.platform == "darwin":
            _ENGINE = _Mac()
        elif sys.platform == "win32":
            _ENGINE = _Win()
        else:
            _ENGINE = _None("القراءةُ الآليّة متاحةٌ في الماك وويندوز وحدهما.")
        if not _ENGINE.ok and not isinstance(_ENGINE, _None):
            reason = _ENGINE.reason
            _ENGINE = _None(reason)
    return _ENGINE