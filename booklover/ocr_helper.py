"""Unified Multi-Engine OCR Helper for Naskium.

Prioritizes Tesseract subprocess for 100% thread safety and zero GUI conflicts.
Supports Persian (fas), English (eng), Arabic (ara), and system OCR fallback.
"""
import os
import pathlib
import subprocess
from typing import List, Optional

from . import ocr_check


def ocr_file_tesseract(image_path: str, lang_codes: Optional[List[str]] = None) -> str:
    """Run Tesseract in an isolated subprocess (zero GUI/COM conflicts)."""
    tess_exe = ocr_check.find_tesseract()
    if not tess_exe:
        return ""

    available = ocr_check.tesseract_langs(tess_exe)
    if not available:
        return ""

    if lang_codes:
        wanted = [l for l in lang_codes if l in available]
    else:
        wanted = [l for l in ("fas", "eng", "ara") if l in available]

    if not wanted:
        wanted = available[:2]

    lang_arg = "+".join(wanted)
    try:
        res = subprocess.run(
            [tess_exe, str(image_path), "stdout", "-l", lang_arg, "--psm", "3"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
        )
        return res.stdout.strip()
    except Exception:
        return ""


def ocr_page(png_bytes: bytes, temp_image_path: Optional[str] = None) -> str:
    """Run best available OCR cleanly via Tesseract subprocess or safe WinRT with unique temporary files (Thread-Safe)."""
    import uuid
    # 1. Try Tesseract first (pure subprocess, never hangs or crashes Qt)
    tess_exe = ocr_check.find_tesseract()
    if tess_exe:
        created_temp = False
        if not temp_image_path:
            from .core.common_paths import get_outputs_dir
            temp_image_path = str(get_outputs_dir() / f"temp_ocr_{uuid.uuid4().hex[:8]}.png")
            created_temp = True

        try:
            pathlib.Path(temp_image_path).write_bytes(png_bytes)
            tess_txt = ocr_file_tesseract(temp_image_path)
            if tess_txt and len(tess_txt.strip()) > 5:
                return tess_txt.strip()
        except Exception:
            pass
        finally:
            if created_temp:
                try:
                    p = pathlib.Path(temp_image_path)
                    if p.exists():
                        p.unlink()
                except Exception:
                    pass

    # 2. Fallback: try Windows OCR if Tesseract returned empty.
    # On Linux/macOS without Tesseract there is no OCR engine: say so
    # plainly instead of failing silently.
    import sys as _sys
    if _sys.platform != "win32" and not tess_exe:
        print("[OCR] No OCR engine available on this system "
              "(install tesseract with fas/ara/eng language data).")
        return ""
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

        import asyncio

        async def _run_win():
            for tag in ["ar-SA", "en-US"]:
                try:
                    engine = OcrEngine.try_create_from_language(Language(tag))
                    if engine is None:
                        continue
                    stream = InMemoryRandomAccessStream()
                    writer = DataWriter(stream)
                    writer.write_bytes(png_bytes)
                    await writer.store_async()
                    await writer.flush_async()
                    writer.detach_stream()
                    stream.seek(0)
                    decoder = await BitmapDecoder.create_async(stream)
                    bmp = await decoder.get_software_bitmap_async()
                    res = await engine.recognize_async(bmp)
                    txt = "\n".join(l.text for l in res.lines)
                    if txt and len(txt.strip()) > 10:
                        return txt.strip()
                except Exception:
                    continue
            return ""

        return asyncio.run(_run_win())
    except Exception:
        return ""
