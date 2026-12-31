"""Speech to text by several listeners at once. Qwen3-ASR (ears.py) is best at Russian, names and clear English, Cohere Transcribe
(accents.py) at English with an accent. settle() decides whom to believe. Two small models on the processor help with that and stand in for both: GigaAM v3 for Russian, Parakeet v3 for English.

Both small ones listen to every sentence, which takes about a tenth of a second and no video memory. Parakeet hears which
language it is. Russian is then taken from GigaAM, which knows nothing else and hears it far better. The other
reading is passed along, because the two misspell names in different ways.
GigaAM v3 (Sber, MIT). Parakeet TDT 0.6B v3 (NVIDIA, CC BY 4.0). ONNX files by istupakov.
"""
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import lru_cache
import io
import re
import threading
import time
import wave
import numpy as np
import accents
import ears
import memory
from assets import HOME

FOLDER = HOME / "hearing"
REPOS = dict(russian=("istupakov/gigaam-v3-onnx", "7f6d12bba540bd0b3bb1c198ad18d7e5b0f043c2",
                      ("config.json", "v3_e2e_ctc.int8.onnx", "v3_e2e_ctc_vocab.txt")),
             english=("istupakov/parakeet-tdt-0.6b-v3-onnx", "14bad591109f9512ad41f964d38c55b3c5d4a67e",
                      ("config.json", "decoder_joint-model.int8.onnx", "encoder-model.int8.onnx", "vocab.txt")))
_pool = ThreadPoolExecutor(2, thread_name_prefix="hearing")
_large = ThreadPoolExecutor(1, thread_name_prefix="ears")
_accents = ThreadPoolExecutor(1, thread_name_prefix="accents")
_used = time.monotonic()
ALIKE = .6          # how much two Russian readings must agree, measured on recordings


@lru_cache(2)
def model(which):
    import onnx_asr
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 5
    options.enable_cpu_mem_arena = False        # half the memory for the same speed
    name = dict(russian="gigaam-v3-e2e-ctc", english="nemo-parakeet-tdt-0.6b-v3")[which]
    return onnx_asr.load_model(name, str(FOLDER / which), quantization="int8", sess_options=options,
                               providers=["CPUExecutionProvider"])


def available():
    return all((FOLDER / which / name).exists() for which, (_, _, names) in REPOS.items() for name in names)


def warm():
    quiet = np.random.default_rng(0).normal(0, .001, 16000).astype("f")
    for which in REPOS:
        model(which).recognize(quiet, sample_rate=16000)
    if ears.ready():
        try:
            ears.hear(as_wav(quiet))
        except Exception as problem:
            print("Better ears not started:", type(problem).__name__, str(problem)[:120])
    later = threading.Timer(50, accents.ready)      # the language model takes its place on the card first
    later.daemon = True
    later.start()


def awake():
    """Called when somebody begins to speak. Loads what went to rest."""
    global _used
    _used = time.monotonic()
    for which in REPOS:
        _pool.submit(model, which)
    if ears.ready():
        try:
            ears.hear(as_wav(np.random.default_rng(0).normal(0, .001, 6400).astype("f")))
        except Exception as problem:
            print("Better ears not ready:", type(problem).__name__, str(problem)[:120])


def tidy():
    """The small models and the Russian voice leave the memory after a quiet while. They are back within a second or two."""
    while True:
        time.sleep(30)
        if model.cache_info().currsize and time.monotonic() - _used > max(120, memory.seconds()):
            import gc
            import russian
            model.cache_clear()
            russian.model.cache_clear()
            gc.collect()


def samples(raw):
    with wave.open(io.BytesIO(raw), "rb") as f:
        rate = f.getframerate()
        if f.getsampwidth() != 2 or f.getnchannels() not in (1, 2) or not .2 <= f.getnframes() / rate <= 30:
            raise ValueError("Use 0.2 to 30 seconds of 16-bit PCM WAV")
        x = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, f.getnchannels()).mean(1) / 32768
    if rate != 16000:
        from scipy.signal import resample_poly
        x = resample_poly(x, 16000, rate)
    x = (x - x.mean()).astype("f")
    if np.mean(x * x) < 1e-7:
        raise ValueError("No audible input")
    # Loudness by the loud parts, so one click or bump does not leave the voice too quiet.
    loud = float(np.percentile(np.abs(x), 99.5))
    return np.clip(x * min(12., .6 / max(loud, 1e-5)), -1, 1)


def mended(russian, english):
    """GigaAM sometimes writes half a foreign word in Latin letters. Those words are taken from the other reading."""
    a, b = russian.split(), english.split()
    out = []
    for kind, i1, i2, j1, j2 in SequenceMatcher(None, [w.lower() for w in a], [w.lower() for w in b]).get_opcodes():
        mixed = any(re.search("[a-zA-Z]", w) and re.search("[а-яё]", w, re.I) for w in a[i1:i2])
        out += b[j1:j2] if kind == "replace" and mixed else a[i1:i2]
    return " ".join(out)


def as_wav(x):
    """Loud enough and clean, the way every model likes it."""
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        f.writeframes((x * 32767).astype("<i2").tobytes())
    return out.getvalue()


def small(x):
    """(text, other reading) from the two small models on the processor."""
    first, second = (_pool.submit(model(which).recognize, x, sample_rate=16000) for which in ("english", "russian"))
    english, russian = first.result().strip(), second.result().strip()
    letters = re.findall("[a-zа-яё]", english.lower())
    if letters and sum("а" <= c <= "я" or c == "ё" for c in letters) > len(letters) / 2 or not letters:
        return mended(russian, english), english
    return english, ""


def cyrillic(text):
    letters = [c for c in text.lower() if c.isalpha()]
    return bool(letters) and sum("а" <= c <= "я" or c == "ё" for c in letters) > len(letters) / 2


def settle(large, little, english):
    """(what was said, second opinion) from up to three readings: Qwen, the small models, and Cohere, which knows no Russian.

    Accented English comes out of the first two as Russian nonsense, and each writes another nonsense. Real Russian they write alike. That
    tells the languages apart."""
    flat = lambda t: re.sub(r"[\W_]+", "", t.lower())
    if not flat(large):
        # Without Qwen the small models decide the language, and Cohere is better at everything that is not Russian.
        return (english, little) if flat(english) and not cyrillic(little) else (little, english)
    if not flat(english):
        return large, little
    if cyrillic(large) and not (cyrillic(little) and SequenceMatcher(None, flat(large), flat(little)).ratio() >= ALIKE):
        return english, large
    return large, english


def hear(raw, names=""):
    """(what was said, another reading when it differs). names are words that may well come up."""
    global _used
    _used = time.monotonic()
    x = samples(raw)
    plain = lambda t: re.sub(r"[\W_]+", " ", t.lower()).strip()
    large = _large.submit(ears.hear, as_wav(x), names) if ears.ready() else None
    accented = _accents.submit(accents.hear, x) if accents.ready() else None
    little, spare = small(x) if available() else ("", "")

    def told(job):
        try:
            text = job.result(timeout=9) if job else ""
            return text if ears.usable(text) else ""
        except Exception as problem:        # the others have the words already
            print("One listener is out:", type(problem).__name__, str(problem)[:120])
            return ""
    text, other = settle(told(large), little, told(accented))
    other = other or spare
    if not plain(text):
        text, other = other, ""
    if not plain(text):
        raise ValueError("No words detected")
    return text, other if plain(other) != plain(text) else ""


def install():
    import requests
    for which, (repo, revision, names) in REPOS.items():
        (FOLDER / which).mkdir(parents=True, exist_ok=True)
        for name in names:
            target = FOLDER / which / name
            if not target.exists():
                with requests.get(f"https://huggingface.co/{repo}/resolve/{revision}/{name}", stream=True, timeout=120) as r:
                    r.raise_for_status()
                    part = target.with_suffix(".part")
                    with part.open("wb") as out:
                        for block in r.iter_content(1 << 20):
                            out.write(block)
                    part.replace(target)


if __name__ == "__main__":
    install()
