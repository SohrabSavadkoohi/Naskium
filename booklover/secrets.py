"""API-key storage: Windows DPAPI (CryptProtectData/CryptUnprotectData).

The blob is written to %APPDATA%\\Naskium\\keys.json. It can only be
unprotected on the same Windows account. Unlike a base64 fallback, a key
that cannot be encrypted is NOT saved — it lives in process memory for the
session only, and the UI says so.
"""
import base64
import ctypes
import json
import os
import sys

IS_WIN = os.name == "nt"
if IS_WIN:
    import ctypes.wintypes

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


def _keyring():
    try:
        import keyring
        if keyring.get_keyring() is None:
            return None
        return keyring
    except Exception:
        return None


def store_key(provider: str, key: str) -> tuple[bool, str]:
    """Save a key. Returns (ok, message). Windows: DPAPI as before.
    Linux/macOS: system keyring when available, else a 0600 file that
    is NOT encrypted and is labelled as such."""
    if not IS_WIN:
        kr = _keyring()
        if kr is not None:
            try:
                kr.set_password("Naskium", provider, key)
                return True, "Key saved in the system keyring."
            except Exception:
                pass
        d = {}
        try:
            d = json.loads(_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        d[provider] = "plain:" + base64.b64encode(key.encode("utf-8")).decode("ascii")
        f = _file()
        f.write_text(json.dumps(d, indent=1), encoding="utf-8")
        try:
            os.chmod(f.parent, 0o700)
            os.chmod(f, 0o600)
        except OSError:
            pass
        return True, ("Key saved in a private file (permissions 0600). "
                      "It is NOT encrypted; no system keyring was available.")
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
    if not IS_WIN:
        kr = _keyring()
        if kr is not None:
            try:
                v = kr.get_password("Naskium", provider)
                if v:
                    return v
            except Exception:
                pass
        try:
            v = json.loads(_file().read_text(encoding="utf-8"))[provider]
            if isinstance(v, str) and v.startswith("plain:"):
                return base64.b64decode(v[6:]).decode("utf-8")
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return ""
    try:
        blob = base64.b64decode(json.loads(_file().read_text(encoding="utf-8"))[provider])
        out = _dpapi(False, blob)
        return out.decode("utf-8") if out else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def has_key(provider: str) -> bool:
    if not IS_WIN and load_key(provider):
        return True
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return provider in d
    except (OSError, ValueError):
        return False
