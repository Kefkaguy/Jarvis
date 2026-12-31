"""The better ears: Qwen3-ASR 1.7B (Alibaba, Apache 2.0) on the engine that also runs the language model.

It is told beforehand which names may come up, such as programs, songs and people, and so hears them right. It sits beside the
language model with its own small server and sleeps after a while. If there is no room for it, hearing.py goes on with the two small
models on the processor.
"""
import base64
import json
import re
import subprocess
import time
import requests
import conversation
import memory
from assets import HOME

FOLDER = HOME / "hearing/qwen"
MODEL, AUDIO = FOLDER / "Qwen3-ASR-1.7B-Q8_0.gguf", FOLDER / "mmproj-Qwen3-ASR-1.7B-Q8_0.gguf"
PORT = 18783
URL = f"http://127.0.0.1:{PORT}"
NEED = 3300         # MB of video memory
session = requests.Session()
_proc, _refused = None, 0.


def available():
    return MODEL.exists() and AUDIO.exists()


def headers():
    return {"Authorization": "Bearer " + (HOME / "front.key").read_text().strip()}


def boot(wait=40):
    global _proc, _refused
    starting = conversation.Starting("ears.lock")
    end = time.monotonic() + wait
    try:
        while time.monotonic() < end:
            try:
                r = session.get(URL + "/v1/models", headers=headers(), timeout=2)
                if r.ok:
                    return headers()
            except requests.ConnectionError:
                if _proc is None or _proc.poll() is not None:
                    if not starting.file and not starting.claim():
                        time.sleep(.2)
                        continue
                    free = conversation.free_vram()
                    if free is None or free < NEED:
                        _refused = time.monotonic()
                        raise ValueError("No room for the better ears")
                    _proc = subprocess.Popen(
                        [conversation.engine(), "--offline", "-m", str(MODEL), "--mmproj", str(AUDIO), "--host", "127.0.0.1", "--port", str(PORT),
                         "--api-key", headers()["Authorization"][7:], "--alias", "ears", "-c", "1024", "-np", "1", "-t", "4", "-ngl", "99",
                         "--log-disable", "--cache-ram", "0", "--ctx-checkpoints", "0", "-ub", "256", "-b", "256", *memory.lean()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                    (HOME / "ears.json").write_text(json.dumps(dict(pid=_proc.pid)))
            except requests.Timeout:
                pass
            time.sleep(.1)
        raise TimeoutError
    finally:
        starting.release()


def hear(raw, names=""):
    """The words of a WAV recording."""
    r = session.post(URL + "/v1/chat/completions", headers=boot(), timeout=20, json=dict(
        model="ears", temperature=0, max_tokens=220, messages=[
            *([dict(role="system", content=names)] if names else []),
            dict(role="user", content=[dict(type="input_audio", input_audio=dict(data=base64.b64encode(raw).decode(), format="wav"))])]))
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"].strip()
    if names and parroted(text, names):      # nothing was understood, so it recited the list
        return hear(raw)
    return text


def parroted(text, names):
    listed = [n.strip().lower() for n in names.split(",") if len(n.strip()) > 2]
    said = [p.strip(" .").lower() for p in text.split(",")]
    return sum(p in listed for p in said) >= 3


def usable(text):
    """Only the two languages of the house. Anything else is noise that was taken for speech."""
    letters = re.findall(r"[^\W\d_]", text)
    return bool(letters) and sum(bool(re.match("[a-zA-Zа-яА-ЯёЁ]", c)) for c in letters) >= .97 * len(letters)


def ready():
    """Whether it is worth asking now. After a refusal for lack of memory it is left alone for two minutes."""
    return available() and time.monotonic() - _refused > (120 if _refused else -1)


def shut():
    try:
        conversation.stop_server(json.loads((HOME / "ears.json").read_text())["pid"])
    except (OSError, ValueError, KeyError):
        pass
