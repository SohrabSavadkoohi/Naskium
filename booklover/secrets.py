"""API-key storage: Windows DPAPI (CryptProtectData/CryptUnprotectData).

The blob is written to %APPDATA%\\Naskium\\keys.json. It can only be
unprotected on the same Windows account. Unlike a base64 fallback, a key
that cannot be encrypted is NOT saved — it lives in process memory for the
session only, and the UI says so.
"""
import base64
import ctypes
import ctypes.wintypes
import json

from . import settings


def _dpapi(protect: bool, data: bytes) -> "bytes | None":
    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = DATA_BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        return None
    out = ctypes.string_at(dst.pbData, dst.cbData)
    ctypes.windll.kernel32.LocalFree(dst.pbData)
    return out


def _file():
    return settings.appdir() / "keys.json"


def store_key(provider: str, key: str) -> tuple[bool, str]:
    """Save an encrypted key. Returns (ok, message)."""
    enc = _dpapi(True, key.encode("utf-8"))
    if enc is None:
        return False, "Could not encrypt the key (DPAPI unavailable). It is kept in memory for this session only."
    d = {}
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    d[provider] = base64.b64encode(enc).decode("ascii")
    _file().write_text(json.dumps(d, indent=1), encoding="utf-8")
    return True, "Key saved, encrypted with Windows (DPAPI, this account only)."


def load_key(provider: str) -> str:
    try:
        blob = base64.b64decode(json.loads(_file().read_text(encoding="utf-8"))[provider])
        out = _dpapi(False, blob)
        return out.decode("utf-8") if out else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def has_key(provider: str) -> bool:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return provider in d
    except (OSError, ValueError):
        return False
