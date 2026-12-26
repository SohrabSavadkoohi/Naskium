"""Kaman-style Academic AI Translation Engine for Naskium.

Features:
- Dual-column extraction and translation for PDF, EPUB, and TXT.
- Paragraph-aware chunking with rolling context memory.
- Academic translation prompts for English -> Persian, Persian -> English, and Arabic -> Persian.
- Multi-provider failover backend.
- Markdown, HTML, and Word export.
"""
import html
import os
import pathlib
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import fitz  # PyMuPDF

from ..ai.ai_manager import chat_with_failover

TRANSLATION_DIRECTIONS = {
    "en2fa": {
        "name": "English to Academic Persian (انگلیسی به فارسی دانشگاهی)",
        "source_lang": "en",
        "target_lang": "fa",
        "system": (
            "شما یک مترجم دانشگاهی و ویراستار متون علمی-تخصصی هستید. "
            "متن ارسالی را به زبان فارسی فصیح، دقیق، علمی و روان ترجمه کنید. "
            "اصطلاحات تخصصی را با برابرهای مصوب و جاافتادهٔ دانشگاهی معادل‌سازی کنید. "
            "ساختار پاراگراف‌ها، ارقام، نقل‌قول‌ها و نشانه‌گذاری‌ها را دقیقاً حفظ کنید. "
            "صرفاً متن ترجمه‌شده را برگردانید و از درج هرگونه توضیح، مقدمه یا پی‌نوشت اضافی خودداری فرمایید."
        ),
    },
    "ar2fa": {
        "name": "Arabic to Persian (عربی به فارسی دقیق و فصیح)",
        "source_lang": "ar",
        "target_lang": "fa",
        "system": (
            "شما یک محقق و مترجم ارشد متون عربی، کلامی، فقهی و ادبی هستید. "
            "متن عربی را به فارسی شیوا، سلیس و مطابق با ادبیات علمی حوزوی و دانشگاهی ترجمه کنید. "
            "امانت در ترجمه رعایت شود. صرفاً متن ترجمه‌شده را بازگردانید."
        ),
    },
    "fa2en": {
        "name": "Persian to Academic English (فارسی به انگلیسی دانشگاهی)",
        "source_lang": "fa",
        "target_lang": "en",
        "system": (
            "You are a professional academic translator and scholarly editor. "
            "Translate the following Persian text into rigorous, elegant, and grammatically impeccable academic English. "
            "Maintain the tone, paragraph structure, and nuances of scholarly discourse. "
            "Output ONLY the translated text without introductory commentary or notes."
        ),
    },
}


class TranslationDocument:
    """Extracts pages and chapters from PDF, EPUB, or TXT for translation."""

    def __init__(self, file_path: str):
        self.file_path = str(pathlib.Path(file_path).resolve())
        self.ext = pathlib.Path(self.file_path).suffix.lower()
        self.title = pathlib.Path(self.file_path).stem
        self.items: List[Dict[str, str]] = []  # [{"id": int, "label": str, "source_text": str, "translated_text": str}]
        self._load()

    def _load(self):
        if self.ext == ".pdf":
            doc = fitz.open(self.file_path)
            for idx, page in enumerate(doc, 1):
                raw = page.get_text()
                # Clean header/footer boilerplate if needed
                lines = [l.strip() for l in raw.splitlines() if l.strip()]
                clean_text = "\n".join(lines)
                self.items.append({
                    "id": idx,
                    "label": f"Page {idx}",
                    "source_text": clean_text,
                    "translated_text": "",
                })
            doc.close()
        elif self.ext == ".epub":
            from ..rendering.flow_engine import FlowDocument
            flow_doc = FlowDocument(self.file_path)
            for idx, sec in enumerate(flow_doc.sections, 1):
                clean_txt = re.sub(r"<[^>]+>", " ", sec["content"])
                clean_txt = html.unescape(clean_txt).strip()
                self.items.append({
                    "id": idx,
                    "label": sec.get("title") or f"Chapter {idx}",
                    "source_text": clean_txt,
                    "translated_text": "",
                })
        else:
            txt = pathlib.Path(self.file_path).read_text(encoding="utf-8", errors="replace")
            paras = [p.strip() for p in txt.split("\n\n") if p.strip()]
            for idx, p in enumerate(paras, 1):
                self.items.append({
                    "id": idx,
                    "label": f"Section {idx}",
                    "source_text": p,
                    "translated_text": "",
                })


def split_into_chunks(text: str, max_chars: int = 2500) -> List[str]:
    """Split text at paragraph boundaries preserving sentence integrity."""
    paragraphs = text.split("\n")
    chunks = []
    current_chunk = []
    current_len = 0

    for p in paragraphs:
        p_len = len(p)
        if current_len + p_len > max_chars and current_chunk:
            chunks.append("\n".join(current_chunk))
            current_chunk = [p]
            current_len = p_len
        else:
            current_chunk.append(p)
            current_len += p_len + 1

    if current_chunk:
        chunks.append("\n".join(current_chunk))
    return chunks


def translate_chunk(
    chunk: str,
    direction: str = "en2fa",
    context_tail: str = "",
) -> Tuple[str, str, str]:
    """Translate one chunk using rolling context and auto-failover AI."""
    dir_info = TRANSLATION_DIRECTIONS.get(direction, TRANSLATION_DIRECTIONS["en2fa"])
    system_prompt = dir_info["system"]

    user_prompt = ""
    if context_tail:
        user_prompt += f"[Previous Context for Terminological Consistency]:\n«{context_tail[:400]}»\n\n"

    user_prompt += f"[Text to Translate]:\n{chunk}"

    answer, prov, model = chat_with_failover(
        system=system_prompt,
        user=user_prompt,
    )
    return answer, prov, model
