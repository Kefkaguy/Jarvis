"""Jarvis in Russian: Silero v5.6 on the CPU, with stress placed by the model itself.

The voices are Silero's own (CC BY-NC-SA, personal use). "Deep" is the same speaker set lower and
calmer. Silero reads only Cyrillic, so numbers and foreign names are written out first.
"""
from functools import lru_cache
import hashlib
import re
import numpy as np
from assets import HOME

FILE = HOME / "voices/silero_ru_v5_6.pt"
SOURCE = "https://models.silero.ai/models/tts/ru/v5_6_ru.pt"
RATE = 48000
VOICES = {
    "eugene-deep": ("Eugene, deep", "eugene", "low"), "eugene": ("Eugene", "eugene", "medium"),
    "aidar-deep": ("Aidar, deep", "aidar", "low"), "aidar": ("Aidar", "aidar", "medium"),
}
DEFAULT = "eugene-deep"
CHOICE = HOME / "voices/russian.txt"

PAIRS = [("chr", "хр"), ("tch", "тч"), ("sch", "ш"), ("igh", "ай"), ("sh", "ш"), ("ch", "ч"), ("th", "т"), ("ph", "ф"), ("oo", "у"),
         ("ee", "и"), ("ea", "и"), ("ou", "ау"), ("ck", "к"), ("qu", "кв"), ("wh", "в"), ("ay", "эй"), ("ai", "эй"),
         ("kh", "х"), ("zh", "ж"), ("ya", "я"), ("yu", "ю")]
SINGLE = dict(zip("abcdefghijklmnopqrstuvwxyz", "а б к д е ф г х и дж к л м н о п к р с т у в в кс й з".split()))
UNITS = {"%": " процентов", "°c": " градусов", "°": " градусов", "₽": " рублей", "$": " долларов", "€": " евро",
         "&": " и ", "+": " плюс ", "=": " равно "}


def cyrillic(word):
    if len(word) <= 4 and word.isupper():
        letters = "эй би си ди и эф джи эйч ай джей кей эл эм эн оу пи кью ар эс ти ю ви дабл-ю экс уай зед".split()
        return "-".join(letters[ord(c) - 65] for c in word)
    out, low = "", word.lower()
    while low:
        pair = next((p for p in PAIRS if low.startswith(p[0])), None)
        if pair:
            out, low = out + pair[1], low[len(pair[0]):]
        elif low == "e" and out:
            break   # silent at the end, as in "Chrome"
        else:
            out, low = out + SINGLE.get(low[0], ""), low[1:]
    return out


def spoken(text):
    from num2words import num2words
    text = re.sub(r"(?<=\d)[ \u00a0](?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d)\s*°\s*[CcСс]\b", " градусов", text)
    for sign, word in UNITS.items():
        text = text.replace(sign, word)
    text = re.sub(r"(?<![\w])[-−](?=\d)", "минус ", text)

    def number(found):
        raw = found[0].replace(",", ".")
        value = float(raw) if "." in raw else int(raw)
        return num2words(value, lang="ru") if abs(value) < 1e12 else raw

    text = re.sub(r"\d+(?:[.,]\d+)?", number, text)
    text = re.sub(r"[A-Za-z]+", lambda found: cyrillic(found[0]), text)
    return re.sub(r"[^а-яёА-ЯЁ0-9 ,.!?:;()—–\-+\n]", " ", text).strip()


def chosen():
    try:
        name = CHOICE.read_text().strip()
        return name if name in VOICES else DEFAULT
    except OSError:
        return DEFAULT


def choose(name):
    if name in VOICES:
        CHOICE.write_text(name)


@lru_cache(1)
def model():
    import torch
    loaded = torch.package.PackageImporter(str(FILE)).load_pickle("tts_models", "model")
    loaded.to(torch.device("cpu"))
    return loaded


def speak(text, voice=None):
    """float samples at 48 kHz."""
    _, speaker, pitch = VOICES[voice if voice in VOICES else chosen()]
    parts, line = [], ""
    # The model takes short passages, so long answers go sentence by sentence.
    for sentence in re.split(r"(?<=[.!?])\s+", spoken(text)):
        if len(line) + len(sentence) > 700 and line:
            parts.append(line)
            line = ""
        line += " " + sentence[:800]
    parts.append(line)
    sound = []
    for part in parts:
        if re.search("[а-яё]", part.lower()):
            ssml = f'<speak><prosody pitch="{pitch}" rate="medium">{part.strip()}</prosody></speak>'
            sound.append(model().apply_tts(ssml_text=ssml, speaker=speaker, sample_rate=RATE).numpy())
    if not sound:
        raise ValueError("Nothing to say in Russian")
    return np.concatenate(sound)


def finish(samples):
    """Close and calm, with a trace of a room. Far lighter than the English voice's treatment."""
    from scipy.signal import butter, sosfilt
    x = sosfilt(butter(2, 65, fs=RATE, btype="highpass", output="sos"), samples)
    x = x + .16 * sosfilt(butter(2, [110, 260], fs=RATE, btype="bandpass", output="sos"), x)
    y = x.copy()
    for ms, gain in ((17, .05), (29, -.03)):
        n = RATE * ms // 1000
        y[n:] += gain * x[:-n]
    return .86 * y / max(.2, float(np.abs(y).max()))


def install():
    import requests
    if FILE.exists() and hashlib.sha256(FILE.read_bytes()).hexdigest() == DIGEST:
        return
    data = requests.get(SOURCE, timeout=180)
    data.raise_for_status()
    if hashlib.sha256(data.content).hexdigest() != DIGEST:
        raise ValueError("The Russian voice did not match its checksum")
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_bytes(data.content)


DIGEST = "04cc9b1d08ce38bcaa9d02c488d80d3e6806d17f7eaa7c95982f36a3cbf50b2e"

if __name__ == "__main__":
    install()
