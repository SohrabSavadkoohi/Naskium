"""Decision 2: Multi-engine neural TTS (fa/ar/he/en) with native Windows MCI playback.

Voices (approved in DECISIONS.md):
  fa-IR-DilaraNeural / fa-IR-FaridNeural, ar-SA-HamedNeural,
  he-IL-AvriNeural, en-US-JennyNeural.
Language is auto-detected from Unicode blocks.

Playback runs on ONE dedicated worker thread that owns the MCI alias
for its whole life. MCI aliases are thread-affine on Windows: opening
in the synthesis thread and stopping from the UI thread returns error
263 (device not open) and the sound keeps playing — that was the
"stop button does not work in any language" bug. The worker therefore
synthesizes, opens, plays, polls, and closes on the same thread, and
stop() only sets a flag the worker honours within ~200 ms.
"""
import asyncio
import ctypes
import shutil
import subprocess
import sys
import os
import queue
import re
import tempfile
import threading
import time

VOICES = {
    "fa": "fa-IR-DilaraNeural",
    "fa_male": "fa-IR-FaridNeural",
    "ar": "ar-SA-HamedNeural",
    "he": "he-IL-AvriNeural",
    "en": "en-US-JennyNeural",
}

_PERSIAN_CHARS = set("گچپژ")
_current_alias = "naskium_tts"
_queue: "queue.Queue" = queue.Queue()
_worker = None
_worker_lock = threading.Lock()
_stop_event = threading.Event()
_active = False
_generation = 0


def detect_language(text: str) -> str:
    """Return 'fa' | 'ar' | 'he' | 'en' by dominant script."""
    hebrew = len(re.findall(r"[\u0590-\u05FF]", text))
    arabic_script = len(re.findall(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if hebrew >= max(arabic_script, latin) and hebrew > 0:
        return "he"
    if arabic_script >= latin and arabic_script > 0:
        if any(c in _PERSIAN_CHARS for c in text) or "ی" in text or "ک" in text:
            return "fa"
        return "ar"
    return "en"


def _mci(command: str) -> int:
    try:
        return ctypes.windll.winmm.mciSendStringW(command, None, 0, None)
    except Exception:
        return -1


def _mci_mode() -> str:
    try:
        buf = ctypes.create_unicode_buffer(64)
        ctypes.windll.winmm.mciSendStringW(
            f"status {_current_alias} mode", buf, 64, None)
        return buf.value.strip().lower()
    except Exception:
        return ""


def is_active() -> bool:
    return _active


def stop() -> None:
    """Stop synthesis/playback; honoured by the worker thread itself."""
    global _generation, _active
    _generation += 1
    _stop_event.set()
    _active = False
    # Drop anything queued behind the current utterance.
    try:
        while True:
            _queue.get_nowait()
    except queue.Empty:
        pass


async def _synthesize(text: str, voice: str, out_path: str) -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_path)


def _worker_loop() -> None:
    global _active
    while True:
        text, voice, gen = _queue.get()
        if gen != _generation:
            continue
        _stop_event.clear()
        _active = True
        fd, path = tempfile.mkstemp(suffix=".mp3", prefix="naskium_tts_")
        os.close(fd)
        try:
            asyncio.run(_synthesize(text[:3000], voice, path))
            if gen != _generation or _stop_event.is_set():
                continue
            if sys.platform == "win32":
                _mci(f"stop {_current_alias}")
                _mci(f"close {_current_alias}")
                if _mci(f'open "{path}" type mpegvideo alias {_current_alias}') != 0:
                    continue
                _mci(f"play {_current_alias}")
                while True:
                    if _stop_event.is_set() or gen != _generation:
                        _mci(f"stop {_current_alias}")
                        break
                    if _mci_mode() != "playing":
                        break
                    time.sleep(0.2)
                _mci(f"close {_current_alias}")
            else:
                _play_external(path, gen)
        except Exception as e:
            print(f"[TTS Error] {e}")
        finally:
            _active = False
            try:
                os.unlink(path)
            except Exception:
                pass


def _play_external(path: str, gen: int) -> None:
    """Linux/macOS playback via an installed player; stop() kills it."""
    players = []
    if shutil.which("ffplay"):
        players.append(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path])
    if shutil.which("mpv"):
        players.append(["mpv", "--no-video", "--really-quiet", path])
    if sys.platform == "darwin" and shutil.which("afplay"):
        players.append(["afplay", path])
    if shutil.which("paplay"):
        players.append(["paplay", path])
    if not players:
        print("[TTS] No audio player found (install ffplay or mpv); cannot play speech.")
        return
    proc = subprocess.Popen(players[0], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    while proc.poll() is None:
        if _stop_event.is_set() or gen != _generation:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except Exception:
                proc.kill()
            break
        time.sleep(0.1)


def _ensure_worker() -> None:
    global _worker
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_worker_loop, daemon=True,
                                       name="naskium-tts")
            _worker.start()


def speak(text: str, voice: str | None = None) -> None:
    """Synthesize and play text asynchronously; auto-detects language."""
    global _active
    text = (text or "").strip()
    if not text:
        return
    if voice is None:
        voice = VOICES[detect_language(text)]
    _ensure_worker()
    _active = True
    _queue.put((text, voice, _generation))
