"""The names he listens to. Any word or short phrase can be one: the detector knows pieces of words and not words, so nothing has to be trained.

A new name is tried out before it counts. Voices that are on this PC anyway say it with different accents, and everyday sentences are played
against it. What his hearing makes of it is kept beside the name, because that is how it will stand in the transcript.
"""
from difflib import SequenceMatcher
from functools import lru_cache
import json
import re
import threading
import components
from assets import HOME
from rpc import Problem

FILE = HOME / "names.json"
WAKE = HOME / "wake"
MOST = 5
FIRST = dict(text="Jarvis", on=True, also=["джарвис"], heard=0, of=0)
# Ten accents, so that a name does not only work for one kind of speaker
VOICES = ("am_michael", "af_heart", "bm_george", "em_alex", "if_sara", "hm_omega", "pf_dora", "ff_siwis")
EVERYDAY = ("I went to the market yesterday and bought some bread and milk.", "The weather is going to be nice tomorrow in the afternoon.",
            "Can you please pass me the other one, it is over there.", "No, you have to go over the bridge and then turn left at the lights.")
_lock = threading.RLock()


def load():
    """All names, his first one always among them."""
    try:
        rows = [dict(FIRST, **r) if r.get("text") == FIRST["text"] else dict(dict(on=True, also=[], heard=0, of=0), **r) for r in json.loads(FILE.read_text(encoding="utf8")) if r.get("text")]
    except (OSError, ValueError, AttributeError, TypeError):
        rows = []
    return rows if any(r["text"] == FIRST["text"] for r in rows) else [dict(FIRST), *rows]


def store(rows):
    components.write(FILE, rows)
    spelled.cache_clear()
    write()


def active():
    """What he listens to. Somebody who switched everything off can still call him by his own name."""
    return [r for r in load() if r["on"]] or [dict(FIRST)]


# --- for the detector

@lru_cache(1)
def pieces():
    import sentencepiece
    return sentencepiece.SentencePieceProcessor(model_file=str(WAKE / "bpe.model"))


def line(text):
    """The name in the pieces the detector knows. Other alphabets are written as they sound."""
    from pc import latin
    plain = re.sub(r"[^A-Z' ]+", " ", latin(text).upper())
    cut = pieces().encode(" ".join(plain.split()), out_type=str)
    return " ".join(cut) + " @" + "_".join(plain.split())


def write(rows=None, to=None):
    """The file the detector reads."""
    to = to or WAKE / "name.txt"
    to.write_text("".join(line(r["text"]) + "\n" for r in rows or active()), encoding="utf8")
    return to


# --- for the transcript

@lru_cache(1)
def spelled():
    """Every way an active name can be written, longest first."""
    found = {}
    for r in active():
        for text in (r["text"], *r["also"]):
            if words := tuple(re.findall(r"[^\W\d_]+", text.lower())):
                found[words] = r["text"]
    return sorted(found.items(), key=lambda f: -len(f[0]))


def name_in(text):
    """The parts of the text that are one of his names, allowing for the way speech recognition spells them."""
    words, out, at = list(re.finditer(r"[^\W\d_]+", text)), [], 0
    while at < len(words):
        for name, _ in spelled():
            part = words[at:at + len(name)]
            if len(part) < len(name):
                continue
            want, have = "".join(name), "".join(w[0].lower() for w in part)
            # The shorter a name, the more words look like it.
            if abs(len(want) - len(have)) <= 3 and SequenceMatcher(None, want, have).ratio() >= (.76 if len(want) > 5 else .86 if len(want) > 4 else 1):
                out.append(text[part[0].start():part[-1].end()])
                at += len(name) - 1
                break
        at += 1
    return out


def addressed(text):
    """Whether he is spoken to and not only mentioned. “Friday, play something” is for him, “see you on Friday” is not. His own name is no everyday word, so it counts anywhere."""
    found = name_in(text)
    if not found or name_in_first(found):
        return bool(found)
    bare = re.sub(r"^\W*(?:hey|ok|okay|hi|эй|привет)?\W*", "", text, flags=re.I)
    return any(bare.startswith(f) or re.sub(r"^\W+", "", text).startswith(f) or re.search(re.escape(f) + r"\W*$", text) and re.search(r",\s*" + re.escape(f), text) for f in found)


def name_in_first(found):
    own = ["jarvis", *FIRST["also"]]
    return any(max(SequenceMatcher(None, o, f.lower()).ratio() for o in own) >= .76 for f in found) and any(r["text"] == FIRST["text"] for r in active())


# --- a new name

def sound(text, voice_name):
    """Somebody says it. 16000 numbers a second."""
    import numpy as np
    from scipy.signal import resample_poly
    import voice
    studio, _, tokenizer = voice.studio()
    with np.load(HOME / "voices-v1.0.bin") as voices:
        style = voices[voice_name]
    tokens = tokenizer.tokenize(tokenizer.phonemize(text, lang="en-us"))[:300]
    raw = studio.run(None, dict(tokens=[[0, *tokens, 0]], style=style[len(tokens)], speed=np.array([1.], np.float32)))[0].reshape(-1)
    return (resample_poly(raw, 2, 3) * .7).astype("float32")


def notices(spotter, x):
    import numpy as np
    stream, x = spotter.create_stream(), np.concatenate([np.zeros(4800, "float32"), x, np.zeros(8000, "float32")])
    hits = 0
    for i in range(0, len(x), 1280):
        stream.accept_waveform(16000, x[i:i + 1280])
        while spotter.is_ready(stream):
            spotter.decode_stream(stream)
            if spotter.get_result(stream):
                hits += 1
                spotter.reset_stream(stream)
    return hits


def trial(text):
    """Runs in the speech worker. {heard, of, wrong, sounds}: how many voices he heard, how often everyday speech fooled him, and the sounds themselves for the transcript."""
    import base64
    import tempfile
    from pathlib import Path
    import numpy as np
    from listener import Wake, as_wav
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file = write([dict(text=text)], Path(folder) / "name.txt")
        spotters = [Wake.spotter(WAKE, *how, file) for how in Wake.EARS]
        said = [sound(text + ".", v) for v in VOICES]
        heard = sum(any(notices(s, x) for s in spotters) for x in said)
        wrong = sum(notices(spotters[0], sound(t, v)) for t, v in zip(EVERYDAY, VOICES))
    wav = lambda x: base64.b64encode(as_wav([(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()])).decode()
    return dict(heard=heard, of=len(said), wrong=wrong, sounds=[wav(x) for x in said[:5]])


def fitting(text):
    """The name as it will be kept, or the reason why it cannot be one."""
    text = " ".join(re.sub(r"[^\w' ]+", " ", text).split())[:40]
    words = text.split()
    if not words or re.search(r"\d", text):
        raise Problem("A name needs letters.", "Write numbers as words.")
    if len(words) > 3:
        raise Problem("That is too long for a name.", "One to three words work best.")
    if len(re.sub(r"\W", "", text)) < 4 or len(line(text).split(" @")[0].split()) < 3:
        raise Problem("That is too short to be told apart from other words.", "Take a longer one, or put a word before it, such as “Hey”.")
    if any(r["text"].lower() == text.lower() for r in load()):
        raise Problem("He listens to that name already.")
    if len(load()) > MOST:
        raise Problem(f"{MOST} names besides his own are the most.", "Remove one first.")
    return text


def add(text, tried, transcribe):
    """tried(text) is the trial in the speech worker, transcribe(wav) his hearing. Nothing is kept when nobody was heard."""
    import base64
    text = fitting(text)
    found = tried(text)
    if found["heard"] < found["of"] * .5:
        raise Problem(f"He only heard {found['heard']} of {found['of']} voices say that.", "Try a name with clearer sounds, or two words.")
    also = []
    for wav in found["sounds"]:
        try:
            written = " ".join(re.findall(r"[^\W\d_]+", transcribe(base64.b64decode(wav))[0].lower()))
        except (ValueError, OSError, RuntimeError):
            continue
        # How it is misheard counts, but not something altogether different.
        if written and written != text.lower() and written not in also and SequenceMatcher(None, written, text.lower()).ratio() >= .5 and len(written) > 3:
            also.append(written)
    with _lock:
        store([*load(), dict(text=text, on=True, also=also[:4], heard=found["heard"], of=found["of"], wrong=found["wrong"])])
    return load()


def choose(text, on):
    with _lock:
        rows = [dict(r, on=bool(on)) if r["text"] == text else r for r in load()]
        if not any(r["on"] for r in rows):
            raise Problem("He needs at least one name to listen to.")
        store(rows)
    return load()


def drop(text):
    with _lock:
        rows = [r for r in load() if r["text"] != text or text == FIRST["text"]]
        if not any(r["on"] for r in rows):
            rows = [dict(r, on=r["on"] or r["text"] == FIRST["text"]) for r in rows]
        store(rows)
    return load()
