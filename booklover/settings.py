"""Naskium settings, kept in %APPDATA%\\Naskium\\settings.json.

API keys are NOT stored here — see secrets.py (encrypted with Windows DPAPI,
per user account).
"""
import json
import os
import pathlib

DEFAULTS = {
    "gift_root": None,
    "provider": "gemini",             # gemini (primary with verified working key)
    "model": "gemini-flash-lite-latest",
    "enabled_providers": ["gemini"],  # Only gemini enabled by default (Requirement 6)
    "base_url": None,                 # openai-compatible endpoint (Ollama, LM Studio, ...)
    "theme": "black_amoled",          # black_amoled | light | persian_blue | sepia
    "tess_langs": [],                 # tesseract language codes installed for Naskium
    "first_run_guide_shown": False,   # first-run guide dialog shown once
}


def appdir() -> pathlib.Path:
    import sys
    if os.name == "nt":
        p = pathlib.Path(os.environ.get("APPDATA", str(pathlib.Path.home()))) / "Naskium"
    elif sys.platform == "darwin":
        p = pathlib.Path.home() / "Library" / "Application Support" / "Naskium"
    else:
        p = pathlib.Path(os.environ.get(
            "XDG_CONFIG_HOME", str(pathlib.Path.home() / ".config"))) / "Naskium"
    p.mkdir(parents=True, exist_ok=True)
    return p


def path() -> pathlib.Path:
    return appdir() / "settings.json"


def load() -> dict:
    d = dict(DEFAULTS)
    try:
        d.update(json.loads(path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    if d.get("theme") == "dark":
        d["theme"] = "black_amoled"
    return d


def save(d: dict) -> None:
    tmp = path().with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path())
