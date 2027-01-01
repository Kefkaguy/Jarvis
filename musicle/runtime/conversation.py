"""Low latency local conversational front end."""

import json, msvcrt, requests, threading, time, subprocess
import ctypes as ct
from ctypes import wintypes as wt
from contextlib import contextmanager, nullcontext
from assets import HOME, PROGRAM
import localai
import memory
import re
from models import server_args
from speeds import speeds

PORT = 18781
URL = f"http://127.0.0.1:{PORT}"
guard = threading.Lock()
exiting = threading.Event()
local = requests.Session()


def free_vram():
    """MiB really free on the card. llama.cpp's own Vulkan figure ignores other programs."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
        return int(out.stdout.splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


def layers_that_fit(model):
    """How many layers keep their weights on the card, with 1.5 GB left for a game to grow and RAM
    carrying the rest. In a mixture of experts only the experts move out, few are used at a time."""
    total = model["layers"] + 1
    free = free_vram()
    if free is None:
        return 0
    if not model["size"]:
        return total
    each = model["size"] / 2**20 / total
    return max(0, min(total, int((free - 1500 - 800 - (1300 if model["eyes"] else 0)) / each)))


class Starting:
    """Only one program may start the model. The app and its speech service both ask at launch."""
    def __init__(self, name="front.lock"):
        self.file, self.name = None, name

    def claim(self):
        if self.file is None:
            file = (HOME / self.name).open("a+b")
            try:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                file.close()
                return False
            self.file = file
        return True

    def release(self):
        if self.file:
            self.file.seek(0)
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            self.file.close()
            self.file = None


@contextmanager
def session():
    """Serialise inference and placement changes across both the Qt app and its local API."""
    with guard:
        busy = Starting("inference.lock")
        deadline = time.monotonic() + 100
        while not busy.claim():
            if time.monotonic() >= deadline:
                raise TimeoutError("Local model busy")
            time.sleep(.05)
        try:
            yield
        finally:
            try:
                (HOME / "front.used").touch()
            finally:
                busy.release()


def process_birth(pid):
    """Only switch a server started by this installation, even after Windows reuses a PID."""
    kernel = ct.WinDLL("kernel32")
    kernel.OpenProcess.restype = wt.HANDLE
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        status = wt.DWORD()
        if not kernel.GetExitCodeProcess(wt.HANDLE(handle), ct.byref(status)) or status.value != 259:
            return None
        times = [ct.c_ulonglong() for _ in range(4)]
        if kernel.GetProcessTimes(wt.HANDLE(handle), *(ct.byref(t) for t in times)):
            return times[0].value
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def placement():
    try:
        note = json.loads((HOME / "front.json").read_text())
        if isinstance(note, dict) and note.get("birth") and process_birth(note["pid"]) == note["birth"]:
            return note
    except (ValueError, OSError, KeyError):
        pass
    return {}


def engine():
    """The NVIDIA build when it is there, about an eighth faster than the general one."""
    own = PROGRAM / "llama/llama-server.exe"
    return str(own) if own.exists() else "llama-server"


def stop_server(pid):
    # Matching the name as well keeps a reused process number safe.
    subprocess.run(["taskkill", "/F", "/FI", f"PID eq {pid}", "/FI", "IMAGENAME eq llama-server.exe"],
                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def shut(quitting=False):
    if quitting:
        exiting.set()
    note = placement()
    if note:
        stop_server(note["pid"])


def local_key():
    try:
        return {"Authorization": "Bearer " + (HOME / "front.key").read_text().strip()}
    except OSError:
        return {}


def asleep(headers, url=""):
    try:
        return bool(local.get((url or URL) + "/props", headers=headers, timeout=2).json().get("is_sleeping"))
    except (requests.RequestException, ValueError):
        return False


def crowded(headers):
    """A resting model would wake with the layers it had. When a game took the card meanwhile, it has to start anew with fewer."""
    note = placement()
    if not note or not asleep(headers):
        return False
    try:
        return layers_that_fit(localai.current()) < note["layers"] - 2
    except (KeyError, TypeError):
        return False


def boot(passive=False):
    import secrets

    if not localai.enabled():
        raise ValueError("Chat is off. Turn on a model in System → Local AI.")
    token = HOME / "front.key"
    if not token.exists():
        token.write_text(secrets.token_hex(32))
    key = token.read_text().strip()
    headers = {"Authorization": "Bearer " + key}
    proc = None
    if crowded(headers):
        stop_server(placement()["pid"])
        time.sleep(.4)
    starting = Starting()
    deadline = time.monotonic() + 90
    try:
        while time.monotonic() < deadline:
            if exiting.is_set():
                if proc and proc.poll() is None:
                    proc.terminate()
                raise RuntimeError("Jarvis is closing")
            try:
                r = local.get(URL + "/v1/models", headers=headers, timeout=2)
                if r.ok and r.json()["data"][0]["id"] == "front":
                    return headers
                if r.status_code != 503:
                    raise RuntimeError("Port occupied")
            except requests.ConnectionError:
                # Look once more after getting the lock, another program may just have finished.
                if proc is None and starting.file:
                    args = server_args(PORT, key)
                    args[0] = engine()
                    model = localai.current()
                    layers = layers_that_fit(model)
                    spot = args.index("-fitt")
                    args[spot:spot + 2] = ["-fit", "off"] + (
                        ["-ngl", "999", "-ncmoe", str(min(model["layers"], model["layers"] + 1 - layers))] if model["experts"] and layers
                        else ["-ngl", str(layers)])
                    args[args.index("-c") + 1] = "24576"       # one room for all four, nobody needs a quarter for himself
                    args[args.index("-np") + 1] = "7"  # talking, tasks, looking, quiet work in the background, and one for each small question that comes with every message
                    args[args.index("-t") + 1] = "8"
                    args[args.index("-m") + 1] = model["path"]
                    args[args.index("--alias") + 1] = "front"
                    args += ["--log-disable", "--kv-unified", "--cache-ram", "128", "--no-cache-idle-slots", "--ctx-checkpoints", "2", *memory.lean()]
                    args += ["--mmproj", model["eyes"]] if model["eyes"] else ["--no-mmproj"]
                    with (HOME / "front.log").open("wb") as f:
                        proc = subprocess.Popen(args, stdout=f, stderr=f,
                                                creationflags=subprocess.CREATE_NO_WINDOW)
                    (HOME / "front.json").write_text(json.dumps(dict(pid=proc.pid, birth=process_birth(proc.pid),
                                                                    layers=layers)))
                elif proc is None and starting.claim():
                    continue
            except requests.Timeout:
                pass
            if proc and proc.poll() is not None:
                raise RuntimeError("Front model startup failed")
            time.sleep(0.25)
        raise TimeoutError()
    finally:
        starting.release()


SPOKEN = re.compile(r'"action"\s*:\s*"(\w+)"\s*,\s*"reply"\s*:\s*("(?:[^"\\]|\\.)*")')


def turn(task, data, schema, on_reply=None, max_tokens=300, temperature=0.3, passive=False, slot=0):
    """One constrained answer to one block of data."""
    return chat([dict(role="system", content=task),
                 dict(role="user", content=json.dumps(data, ensure_ascii=False))],
                schema, on_reply, max_tokens, temperature, slot=slot, passive=passive)


def chat(messages, schema, on_reply=None, max_tokens=300, temperature=0.3, slot=0, passive=False):
    """One constrained answer. on_reply(action, reply) fires once the spoken line
    is complete, while the rest of the plan is still being generated.
    Only talking and tasks (slots 0 and 1) hold the lock. Looking and quiet work must never make speech wait."""
    if slot > 1:
        with session():
            headers = boot(passive=passive)
        held = nullcontext()
    else:
        held = session()
    with held:
        if slot <= 1:
            headers = boot(passive=passive)
        with local.post(
            URL + "/v1/chat/completions",
            headers=headers,
            json=dict(
                model="front",
                stream=True,
                temperature=temperature,
                max_tokens=max_tokens,
                id_slot=slot,
                messages=messages,
                response_format=dict(
                    type="json_schema",
                    json_schema=dict(name="turn", strict=True, schema=schema),
                ),
            ),
            stream=True,
            timeout=35,
        ) as r:
            r.raise_for_status()
            text = ""
            for row in r.iter_lines(chunk_size=None):
                if not row.startswith(b"data: ") or row.endswith(b"[DONE]"):
                    continue
                data = json.loads(row[6:])
                speeds.heard(data.get("timings"))
                choices = data.get("choices")
                if not choices:
                    continue
                text += choices[0]["delta"].get("content") or ""
                if on_reply and (spoken := SPOKEN.search(text)):
                    on_reply(spoken[1], json.loads(spoken[2]))
                    on_reply = None
    return text


def write(task, request, max_tokens=1200, temperature=.4, slot=2, grammar=None):
    """Free text without a form around it, or text that keeps to a grammar."""
    with session():
        headers = boot()
    r = local.post(URL + "/v1/chat/completions", headers=headers, timeout=90, json=dict(
        model="front", temperature=temperature, max_tokens=max_tokens, id_slot=slot, messages=[dict(role="system", content=task), dict(role="user", content=request)],
        **(dict(grammar=grammar) if grammar else {})))
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def route(data, custom=None):
    fields = dict(
        action=dict(type="string", enum=["search", "talk", "skip", "like", "dislike"]),
        reply=dict(type="string"),
        similar=dict(type="boolean"),
        reference=dict(type="string"),
        topic=dict(type="string"),
    )
    schema = dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )
    task = """Classify the latest message for a DJ. search = request music, including follow-up refinements. talk = casual conversation or feelings alone, Your reply for feelings MUST end with a question about their desired music. Feedback actions only apply to the playing song. reply = one short natural spoken response in the language the user is speaking, even if they want songs in another language. For search acknowledge the vibe in under twelve words while looking. For a named reference simply say you will look for something similar without guessing genre. Never give suggestions, names, or commentary on artists. similar = true if requesting similar music. reference = verbatim artist or song copied from input if a music reference is supplied, empty otherwise. topic = concise public search terms for a music playlist, retain any game title, era and style. Use the requested music language for search. No URLs or personal details."""
    task += " Speak like a composed British personal assistant with understated wit and precise diction. No slang, filler or hype. Genres and styles are topics, never artist references. Use an empty reference for these."
    if custom:
        task, fields = custom
        schema.update(properties=fields, required=list(fields))
    with session():
        h = boot()
        with local.post(
            URL + "/v1/chat/completions",
            headers=h,
            json=dict(
                model="front",
                stream=not custom,
                temperature=0.86 if "spoken" in fields else 0.18,
                max_tokens=160,
                messages=[
                    dict(role="system", content=task),
                    dict(role="user", content=json.dumps(data, ensure_ascii=False)),
                ],
                response_format=dict(
                    type="json_schema",
                    json_schema=dict(name="turn", strict=True, schema=schema),
                ),
            ),
            stream=True,
            timeout=35,
        ) as r:
            r.raise_for_status()
            if custom:
                result = json.loads(r.json()["choices"][0]["message"]["content"])
                if not all(key in result for key in fields):
                    raise ValueError("Incomplete metadata")
                yield result
                return
            buf = ""
            sent = False
            for row in r.iter_lines(chunk_size=128):
                if not row.startswith(b"data: ") or row.endswith(b"[DONE]"):
                    continue
                buf += json.loads(row[6:])["choices"][0]["delta"].get("content") or ""
                if not sent and '"reply"' in buf and ":" in buf:
                    try:
                        msg = json.JSONDecoder().raw_decode(
                            buf.split('"reply"', 1)[1].split(":", 1)[1].lstrip()
                        )[0]
                    except ValueError:
                        continue
                    sent = True
                    search = re.search(r'"action"\s*:\s*"search"', buf)
                    retry = search and (
                        "?" in msg or script(data["request"]) != script(msg)
                    )
                    if not retry:
                        yield msg
            try:
                result = json.loads(buf)
            except json.JSONDecodeError:
                request = json.loads(r.request.body)
                request.update(stream=False, max_tokens=320, temperature=0.1)
                fallback = local.post(
                    URL + "/v1/chat/completions", headers=h, json=request, timeout=35
                )
                fallback.raise_for_status()
                result = json.loads(fallback.json()["choices"][0]["message"]["content"])
                if sent and not retry:
                    result["reply"] = msg
                if not sent:
                    yield result["reply"]
    if sent and retry:
        result["reply"] = infer(
            "You are a DJ starting a music search. Tell the listener what you are looking for in your own words, in first person, one warm brief sentence. Do not echo the input. Use the language of the original sentence, not the language requested for songs. No questions, titles or claims of playback.",
            dict(sentence=data["request"], reply_language=script(data["request"])),
            dict(text=dict(type="string")),
        )["text"]
        yield result["reply"]
    yield result


def script(text):
    scripts = {"English": "[a-zA-Z]", "Russian": "[а-яА-ЯёЁ]", "Armenian": "[Ա-ֆ]"}
    count = {k: len(re.findall(v, text)) for k, v in scripts.items()}
    # Names stay in Latin letters inside a Russian sentence, so a third of the letters is enough.
    if count["Russian"] * 2 >= max(1, count["English"]):
        return "Russian"
    return max(count, key=count.get)


def infer(task, data, fields):
    for n in range(2):
        try:
            return next(route(data, (task, fields)))
        except (ValueError, KeyError, IndexError):
            if n:
                raise
            task += " Return only a valid JSON object."
