"""Install Tesseract OCR (on demand, per user request) and download
language packs (traineddata) into the per-user data directory the engine
reads (TESSDATA_PREFIX = %LOCALAPPDATA%\\Tesseract-OCR\\tessdata).

Nothing is installed unless the user clicks it in the Settings tab.
"""
import os
import pathlib
import shutil
import subprocess
import urllib.request

from . import ocr_check

WINGET_ID = "UB-Mannheim.TesseractOCR"   # per-user install, no admin rights
TESSDATA_FAST = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/%s.traineddata"
# Known-good sizes (fast variants) as a sanity floor, not checksums.
MIN_SIZE = {"eng": 400_000, "ara": 400_000, "fas": 300_000}


def winget() -> "str | None":
    return shutil.which("winget")


def install_tesseract(log=print) -> tuple[bool, str]:
    """Install Tesseract via winget (silent, per-user)."""
    ex = winget()
    if ex is None:
        return False, "winget was not found; install Tesseract manually (tesseract-ocr.github.io) and restart Naskium."
    if ocr_check.find_tesseract():
        return True, "Tesseract is already installed."
    cmd = [ex, "install", "-e", "--id", WINGET_ID, "--silent",
           "--accept-package-agreements", "--accept-source-agreements"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode == 0:
        msg = "Tesseract installed."
    elif r.returncode == 0x80070005:  # Access denied (winget requires admin for machine-wide, but we use per-user)
        return False, "winget failed: Access denied. This may happen if a machine-wide install exists or if winget is misconfigured. Try running the command in an admin PowerShell: winget install -e --id UB-Mannheim.TesseractOCR"
    elif r.returncode == 0x800B0118:  # -19786: app already installed
        msg = "Tesseract was already installed."
    else:
        return False, "winget failed (code %x): %s %s" % (r.returncode, (r.stdout or "").strip()[:300], (r.stderr or "").strip()[:300])
    exe = ocr_check.find_tesseract()
    log(msg + (" Found: %s" % exe if exe else " (restart Naskium to pick it up)"))
    return exe is not None, msg


def download_lang(code: str, log=print) -> tuple[bool, str]:
    """Download one traineddata pack into the per-user tessdata dir."""
    td = pathlib.Path(ocr_check.tessdata_prefix())
    td.mkdir(parents=True, exist_ok=True)
    dest = td / ("%s.traineddata" % code)
    if dest.is_file() and dest.stat().st_size >= MIN_SIZE.get(code, 50_000):
        log("%s: already present." % code.upper())
        return True, "%s already present." % code.upper()
    url = TESSDATA_FAST % code
    log("Downloading %s …" % code.upper())
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Naskium"})
        with urllib.request.urlopen(req, timeout=300) as f, open(dest.with_suffix(".part"), "wb") as out:
            while chunk := f.read(1 << 16):
                out.write(chunk)
    except (OSError, urllib.error.URLError) as e:
        if dest.with_suffix(".part").exists():
            dest.with_suffix(".part").unlink()
        return False, "Download failed: %s" % e
    n = dest.with_suffix(".part").stat().st_size
    if n < MIN_SIZE.get(code, 50_000):
        dest.with_suffix(".part").unlink()
        return False, "%s download looks corrupt (%d bytes); try again." % (code.upper(), n)
    dest.with_suffix(".part").rename(dest)
    log("%s downloaded (%d KB)." % (code.upper(), n // 1024))
    return True, "%s ready." % code.upper()


def install_langs(codes: list, log=print) -> tuple[bool, str]:
    """Per-user install of Tesseract + the chosen language packs."""
    ok, msg = install_tesseract(log)
    if not ok:
        return False, msg
    for c in codes:
        ok2, m2 = download_lang(c, log)
        if not ok2:
            return False, m2
    exe = ocr_check.find_tesseract()
    if exe is None:
        return True, "Tesseract installed, but the executable was not found in its usual locations. Restart Naskium and check again."
    have = ocr_check.tesseract_langs(exe)
    missing = [c for c in codes if c not in have]
    if missing:
        return True, "Language packs downloaded, but Tesseract does not report: %s. Restart Naskium and check again." % ", ".join(missing)
    return True, "Tesseract languages ready: %s." % ", ".join(codes)


# ── aliases used by the UI workers ───────────────────────────────────

def install_tesseract_winget(log=print) -> tuple[bool, str]:
    return install_tesseract(log)


def download_language(code: str, log=print) -> str:
    ok, msg = download_lang(code, log)
    if not ok:
        raise RuntimeError(msg)
    return msg
