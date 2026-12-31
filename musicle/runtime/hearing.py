"""Speech to text on the processor: GigaAM v3 for Russian, Parakeet v3 for English.

Both listen to every sentence, which takes about a tenth of a second and no video memory. Parakeet hears which
language it is. Russian is then taken from GigaAM, which knows nothing else and hears it far better. The other
reading is passed along, because the two misspell names in different ways.
GigaAM v3 (Sber, MIT). Parakeet TDT 0.6B v3 (NVIDIA, CC BY 4.0). ONNX files by istupakov.
"""
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import lru_cache
import io
import re
import wave
import numpy as np
from assets import HOME

FOLDER = HOME / "hearing"
REPOS = dict(russian=("istupakov/gigaam-v3-onnx", "7f6d12bba540bd0b3bb1c198ad18d7e5b0f043c2",
                      ("config.json", "v3_e2e_ctc.int8.onnx", "v3_e2e_ctc_vocab.txt")),
             english=("istupakov/parakeet-tdt-0.6b-v3-onnx", "14bad591109f9512ad41f964d38c55b3c5d4a67e",
                      ("config.json", "decoder_joint-model.int8.onnx", "encoder-model.int8.onnx", "vocab.txt")))
_pool = ThreadPoolExecutor(2, thread_name_prefix="hearing")


@lru_cache(2)
def model(which):
    import onnx_asr
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 5
    name = dict(russian="gigaam-v3-e2e-ctc", english="nemo-parakeet-tdt-0.6b-v3")[which]
    return onnx_asr.load_model(name, str(FOLDER / which), quantization="int8", sess_options=options,
                               providers=["CPUExecutionProvider"])


def available():
    return all((FOLDER / which / name).exists() for which, (_, _, names) in REPOS.items() for name in names)


def warm():
    quiet = np.random.default_rng(0).normal(0, .001, 16000).astype("f")
    for which in REPOS:
        model(which).recognize(quiet, sample_rate=16000)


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


def hear(raw):
    """(what was said, the other reading when it differs)."""
    x = samples(raw)
    first, second = (_pool.submit(model(which).recognize, x, sample_rate=16000) for which in ("english", "russian"))
    english, russian = first.result().strip(), second.result().strip()
    letters = re.findall("[a-zа-яё]", english.lower())
    if letters and sum("а" <= c <= "я" or c == "ё" for c in letters) > len(letters) / 2 or not letters:
        text, other = mended(russian, english), english
    else:
        text, other = english, ""
    plain = lambda t: re.sub(r"[\W_]+", " ", t.lower()).strip()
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
