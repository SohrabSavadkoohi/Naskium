"""Report which OCR engines and languages are available on this machine.

Windows built-in OCR (Microsoft) covers English and Arabic when their
language packs are installed with the 'Optical character recognition'
feature. Tesseract (separate install) covers Persian and any other language
you choose to download.
"""
import os
import pathlib
import shutil
import subprocess
import sys

CORE_LANGS = [("fa", "Persian"), ("ar", "Arabic"), ("en", "English")]
EXTRA_LANGS = [("de", "German"), ("fr", "French"), ("es", "Spanish"),
               ("tr", "Turkish"), ("ru", "Russian"), ("uz", "Uzbek"),
               ("id", "Indonesian"), ("hi", "Hindi")]


def find_tesseract():
    exe = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if exe:
        return exe
    cands = [
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tesseract-OCR", "tesseract.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
        "/usr/local/bin/tesseract", "/usr/bin/tesseract",
    ]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return None


def tessdata_prefix() -> str:
    """Where Naskium downloads language packs; the engine honours this dir."""
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tesseract-OCR", "tessdata")


def tesseract_langs(exe: str, extra_prefix: bool = True) -> list:
    env = dict(os.environ)
    td = tessdata_prefix()
    if extra_prefix and os.path.isdir(td):
        env["TESSDATA_PREFIX"] = td
    try:
        r = subprocess.run([exe, "--list-langs"], capture_output=True, timeout=30, env=env)
        txt = (r.stdout or b"").decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for ln in txt.splitlines():
        ln = ln.strip()
        # tesseract prints a header line ("List of available languages in ... (3):")
        if ln and ":" not in ln and ln.replace("_", "").isalpha():
            out.append(ln)
    return out


def win_ocr_tags() -> list:
    # The gift's OCR module expects language codes like 'ar-SA' or 'en-US'.
    # WinRT uses LanguageTag which can be 'ar-SA' or just 'ar'.
    # This matches against both so we list all that are available.
    try:
        from winrt.windows.media.ocr import OcrEngine
        return [str(l.language_tag) for l in OcrEngine.available_recognizer_languages]
    except Exception as e:
        return ["could not query winrt: %s" % e]


def win_ocr_langs() -> list:
    tags = win_ocr_tags()
    # Normalize tags to language codes (ar, en, fa) for common names.
    return sorted(list(set(t.split("-")[0].lower() for t in tags if not t.startswith("could not"))))


def win_ocr_disk_dirs() -> list:
    d = pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "OCR"
    try:
        return [x.name for x in d.iterdir() if x.is_dir()]
    except OSError:
        return []


def report() -> dict:
    tags = win_ocr_tags()
    wlangs = win_ocr_langs() # for comparison with CORE_LANGS
    has_en = "en" in wlangs
    has_ar = "ar" in wlangs
    exe = find_tesseract()
    tlangs = tesseract_langs(exe) if exe else []
    t_fa = "fas" in tlangs
    notes = []
    if tags:
        notes.append("Windows OCR available: %s." % ", ".join(tags))
    else:
        disk = win_ocr_disk_dirs()
        if disk:
            notes.append("Windows OCR language packs present on disk (%s) but the engine could not list them: %s"
                         % (", ".join(disk), "check the winrt packages in the Naskium installer."))

        else:
            notes.append("Windows OCR: no language packs found.")
    if has_en:
        notes.append("English OCR: OK.")
    else:
        notes.append("English OCR is not available. Add it in Windows: Settings -> Time & Language -> "
                     "Language & region -> English -> Optional features -> add 'Optical character recognition'. "
                     "Or install Tesseract with the 'en' pack in this tab.")
    if has_ar:
        notes.append("Arabic OCR: OK.")
    else:
        notes.append("Arabic OCR is not available. Add it in Windows: Settings -> Time & Language -> "
                     "Language & region -> add Arabic -> Optional features -> add 'Optical character "
                     "recognition'. Or install Tesseract with the 'ar' pack in this tab.")
    if exe is None:
        notes.append("Tesseract is not installed, so Persian (and other languages) cannot be OCR'd yet. "
                     "Use 'Install Tesseract' below; text-based books are unaffected.")
    else:
        notes.append("Tesseract found: %s (languages: %s)" % (exe, ", ".join(tlangs) or "none yet"))
        if not t_fa:
            notes.append("Persian is not readable yet: download the 'fa' language pack below.")
    return {"win_tags": tags, "win_disk": win_ocr_disk_dirs(), "tess_exe": exe,
            "tess_langs": tlangs, "has_en": has_en, "has_ar": has_ar, "notes": notes}
