"""Cohere Transcribe 2.0 (Apache 2.0) for English, above all English with an accent, where it hears far better than the others.

It knows fourteen languages but no Russian, so hearing.py decides when to believe it. It runs inside the speech service on transcribe.cpp
(MIT) with Vulkan, which works on NVIDIA, AMD and Intel cards. Without the part, or without room for it, everything goes on as before.
"""
import os
import sys
import threading
import time
import conversation
from assets import HOME

FOLDER = HOME / "hearing/cohere"
MODEL, ENGINE = FOLDER / "cohere-transcribe-2.0-Q8_0.gguf", FOLDER / "engine"
NEED = 2900         # MB of video memory
REST = 1200         # seconds without a word until it makes room again
_lock = threading.Lock()
_held, _used, _refused, _loading = None, 0., 0., False


def available():
    return MODEL.exists() and (ENGINE / "transcribe.dll").exists() and (ENGINE / "transcribe_cpp/__init__.py").exists()


def load():
    global _held, _used, _refused, _loading
    with _lock:
        if _held:
            return
        try:
            free = conversation.free_vram()
            if free is None or free < NEED:
                raise ValueError("No room for the accent model")
            os.environ["TRANSCRIBE_LIBRARY"] = str(ENGINE / "transcribe.dll")
            if str(ENGINE) not in sys.path:
                sys.path.append(str(ENGINE))
            import transcribe_cpp
            model = transcribe_cpp.Model(str(MODEL))
            _held, _used, _refused = (model, model.session()), time.monotonic(), 0.
            threading.Thread(target=rest, daemon=True).start()
        except Exception as problem:
            _refused = time.monotonic()
            print("Accent model not loaded:", type(problem).__name__, str(problem)[:120])
        finally:
            _loading = False


def ready():
    """True when it can answer at once. Otherwise it is fetched in the background, and this sentence does without it."""
    global _loading
    if _held:
        return True
    if available() and not _loading and time.monotonic() - _refused > (300 if _refused else -1):
        _loading = True
        threading.Thread(target=load, daemon=True).start()
    return False


def hear(x):
    """The words of 16 kHz samples, taken as English."""
    global _used
    with _lock:
        if not _held:
            return ""
        _used = time.monotonic()
        return _held[1].run(x, language="en", transcript_style="clean").text.strip()


def rest():
    """Gives the video memory back after a quiet while."""
    while _held:
        time.sleep(30)
        if time.monotonic() - _used > REST:
            shut()


def shut():
    global _held
    with _lock:
        if _held:
            model, session = _held
            _held = None
            session.close()
            model.close()
