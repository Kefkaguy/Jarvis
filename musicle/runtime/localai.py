"""Which AI models are on this PC, which of them it can run, and which one Jarvis thinks with."""
from pathlib import Path
import ctypes
import json
import os
import re
import struct
import threading
import time
import requests
from assets import EYES, HOME, MODEL, POINTER

CHOICE = HOME / "model.json"
FOLDERS = HOME / "model-folders.json"
_seen = (0., [])
_drive_files = []
_scan_lock = threading.Lock()


def settings():
    try:
        data = json.loads(CHOICE.read_text(encoding="utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def enabled():
    choice = settings()
    # A fresh install can omit the default model and use an existing local GGUF instead.
    return choice.get("enabled", True) and Path(choice.get("path") or HOME / MODEL).is_file()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value), encoding="utf8")
    temp.replace(path)


def extra_folders():
    try:
        return [Path(s) for s in json.loads(FOLDERS.read_text(encoding="utf8")) if isinstance(s, str)]
    except (OSError, ValueError, TypeError):
        return []


def add_folder(path):
    folder = Path(path)
    if folder.drive.startswith("\\\\") or not folder.is_dir():
        raise ValueError("Choose a local model folder.")
    save(FOLDERS, list(dict.fromkeys(map(str, [*extra_folders(), folder.resolve()]))))
    return scan(refresh=True)


def places():
    user, local, roaming = Path.home(), Path(os.environ["LOCALAPPDATA"]), Path(os.environ["APPDATA"])
    hf = Path(os.getenv("HF_HOME", user / ".cache/huggingface")) / "hub"
    return [(HOME, "Jarvis"), (Path(os.getenv("HF_HUB_CACHE", hf)), "Hugging Face"),
            (user / ".lmstudio/models", "LM Studio"), (user / ".cache/lm-studio/models", "LM Studio"),
            (roaming / "Jan/data", "Jan"), (local / "nomic.ai/GPT4All", "GPT4All"), (local / "llama.cpp", "llama.cpp"),
            (user / "Downloads", "Downloads"), (user / "models", "models folder"),
            *((folder, "Added folder") for folder in extra_folders())]


def describe(path):
    """The facts a GGUF file states about itself."""
    sizes = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
    keep = {}
    with open(path, "rb") as f:
        def take(kind):
            return struct.unpack("<" + kind, f.read(struct.calcsize("<" + kind)))[0]

        def string():
            length = take("Q")
            if length > 1024 * 1024:
                raise ValueError("Oversized GGUF field")
            return f.read(length)

        def value(kind):
            if kind == 8:
                return string()
            if kind == 9:
                inner, count = take("I"), take("Q")
                if count > 1000000 or inner == 9:
                    raise ValueError("Invalid GGUF array")
                if inner in sizes:
                    f.seek(count * struct.calcsize(sizes[inner]), 1)
                else:
                    for _ in range(count):
                        value(inner)
                return None
            return take(sizes[kind])

        if f.read(4) != b"GGUF" or take("I") < 2:
            raise ValueError("Not a model file")
        take("Q")
        for _ in range(min(4096, take("Q"))):
            key = string().decode("utf8", "replace")
            if key.startswith("tokenizer.ggml") :
                break   # long lists from here on
            found = value(take("I"))
            keep[key] = found.decode("utf8", "replace") if isinstance(found, bytes) else found
    kind = keep.get("general.architecture", "")
    layers, experts = keep.get(kind + ".block_count", 0), keep.get(kind + ".expert_count", 0)
    if not isinstance(layers, int) or not 0 <= layers <= 4096 or not isinstance(experts, int):
        raise ValueError("Invalid architecture")
    return dict(name=keep.get("general.name", ""), kind=kind, layers=layers, experts=experts)


def candidates(root, depth=None, cancel=None):
    """Walk locally without following directory links, junctions or cloud-only placeholders."""
    pending = [(root, 0)]
    visited = 0
    while pending:
        if cancel and cancel.is_set():
            return
        folder, level = pending.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if cancel and cancel.is_set():
                        return
                    name = entry.name.lower()
                    if entry.is_dir(follow_symlinks=False):
                        if depth is not None and level >= depth:
                            continue
                        if name in {"$recycle.bin", "system volume information", "windows", "winsxs",
                                    "node_modules", ".git", "__pycache__", "site-packages"}:
                            continue
                        flags = entry.stat(follow_symlinks=False).st_file_attributes
                        if not flags & (0x400 | 0x1000 | 0x40000):
                            pending.append((Path(entry.path), level + 1))
                    elif name.endswith(".gguf") or name == "config.json":
                        if not entry.stat().st_file_attributes & (0x1000 | 0x40000):
                            yield Path(entry.path)
            visited += 1
            if cancel and visited % 128 == 0:
                cancel.wait(.001)
        except OSError:
            continue


def scan_drives(cancel):
    """Supplement the fast scan with a cancellable search across local fixed drives."""
    global _drive_files
    drives = ctypes.windll.kernel32.GetLogicalDrives()
    found = []
    for n in range(26):
        root = Path(f"{chr(65+n)}:/")
        if drives & (1 << n) and ctypes.windll.kernel32.GetDriveTypeW(str(root)) == 3:
            found.extend(p for p in candidates(root, cancel=cancel)
                         if p.suffix.lower() == ".gguf" or has_weights(p))
        if cancel.is_set():
            return
    _drive_files = found
    return scan(refresh=True)


def has_weights(config):
    return any((config.parent / name).is_file() for name in (
        "model.safetensors", "model.safetensors.index.json", "pytorch_model.bin", "pytorch_model.bin.index.json"))


def files():
    """Yield one model per real path, including sharded GGUFs and Ollama blobs."""
    found = {}

    def add(path, where):
        name = path.name.lower()
        if name == POINTER.lower() or "mmproj" in name:
            return
        try:
            if not path.is_file():
                return
            key = path.resolve()
            if key in found:
                return
            if name == "config.json":
                if not has_weights(path) or path.stat().st_size > 1024 * 1024:
                    return
                config = json.loads(path.read_text(encoding="utf8"))
                if not isinstance(config, dict) or not any("CausalLM" in str(a) for a in config.get("architectures", [])):
                    return
                size = sum(p.stat().st_size for p in path.parent.iterdir()
                           if p.suffix in (".safetensors", ".bin"))
            else:
                part = re.search(r"-(\d{5})-of-(\d{5})\.gguf$", name)
                if part and part[1] != "00001":
                    return
                if part:
                    group = [p for p in path.parent.iterdir() if p.name.lower().startswith(name[:part.start()] + "-")
                             and p.name.lower().endswith("-of-" + part[2] + ".gguf")]
                    if len(group) != int(part[2]):
                        return
                    size = sum(p.stat().st_size for p in group)
                else:
                    size = path.stat().st_size
            found[key] = (path, size, where)
        except (OSError, ValueError, TypeError, RuntimeError):
            return

    for root, where in places():
        for path in candidates(root, 2 if where == "Downloads" else None if where == "Added folder" else 7):
            add(path, where)
    store = Path(os.getenv("OLLAMA_MODELS", Path.home() / ".ollama/models"))
    for note in (store / "manifests").rglob("*") if (store / "manifests").is_dir() else []:
        try:
            if not note.is_file() or note.stat().st_size > 1024 * 1024:
                continue
            layers = json.loads(note.read_text())["layers"]
            blob = next(x for x in layers if x["mediaType"].endswith("image.model"))
            if re.fullmatch(r"sha256:[a-f0-9]{64}", blob["digest"]):
                add(store / "blobs" / blob["digest"].replace(":", "-"), f"Ollama · {note.parent.name}:{note.name}")
        except (OSError, ValueError, KeyError, StopIteration, TypeError, AttributeError):
            continue
    for path in _drive_files:
        add(path, "Local disk")
    selected = settings().get("path")
    if selected:
        add(Path(selected), "Selected")
    return list(found.values())


def memory():
    """(MiB on the card in all, MiB of RAM free now)."""
    import subprocess

    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]
    ram = Status(ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ram))
    try:
        card = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                                  capture_output=True, text=True, timeout=4,
                                  creationflags=subprocess.CREATE_NO_WINDOW).stdout.splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        card = 0
    return card, ram.free // 2**20


def verdict(size, card, ram):
    need, room = size / 2**20 * 1.08 + 900, max(0, card - 2000)   # Windows needs the rest
    if need <= room:
        return "card", "Fits on the graphics card, fast"
    if need <= room + ram - 3000:
        if not card:
            return "split", "Runs on the CPU using system RAM"
        return "split", "Runs from the card and RAM together, slower"
    return "", f"Too big right now, needs about {need / 1024:.0f} GB"


def scan(refresh=False):
    """Cache quick scans, and serialize them with finalization of a drive scan."""
    with _scan_lock:
        return inventory(refresh)


def inventory(refresh):
    global _seen
    if not refresh and _seen[0] and time.monotonic() - _seen[0] < 45:
        return _seen[1]
    card, ram = memory()
    rows = []
    for path, size, where in files():
        if path.name.lower() == "config.json":
            folder = path.parent
            name = folder.parent.parent.name if folder.parent.name == "snapshots" else folder.name
            rows.append(dict(path=str(path), name=name.removeprefix("models--").replace("--", "/"),
                             size=size, where=where, fits="", why="Transformers weights · GGUF required", eyes=""))
            continue
        try:
            about = describe(path)
        except (OSError, ValueError, TypeError, OverflowError, KeyError, struct.error):
            continue
        fits, why = verdict(size, card, ram)
        if about["kind"] in ("bert", "nomic-bert", "clip", "whisper", "jina-bert-v2") or not about["layers"]:
            fits, why = "", "Not a chat model"
        eyes = ""
        if path.name == MODEL and (HOME / EYES).exists():
            eyes = str(HOME / EYES)
        elif where != "Jarvis":
            projectors = list(path.parent.glob("*mmproj*.gguf"))
            if len(projectors) == 1:
                eyes = str(projectors[0])
        rows.append(dict(path=str(path), name=re.sub(r"(-00001-of-\d+)?\.gguf$", "", path.name) if "Ollama" not in where
                         else where.split(" · ")[1], size=size, where=where.split(" · ")[0], fits=fits, why=why,
                         eyes=eyes, layers=about["layers"], experts=about["experts"]))
    rows.sort(key=lambda r: (["card", "split", ""].index(r["fits"]), -r["size"]))
    _seen = time.monotonic(), rows
    return rows


def servers():
    """Other local AI programs answering right now."""
    known = {11434: "Ollama", 1234: "LM Studio", 1337: "Jan", 8080: "llama.cpp", 8081: "llama.cpp", 8091: "llama.cpp",
             8000: "vLLM", 5001: "KoboldCpp"}
    out = []
    for port, name in known.items():
        try:
            data = requests.get(f"http://127.0.0.1:{port}/v1/models", timeout=.25, allow_redirects=False).json()["data"]
            out.append((name, port, ", ".join(str(m["id"]) for m in data) or "no models advertised"))
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def current():
    """The selected model stays selected while switched off."""
    chosen = settings()
    if all(k in chosen for k in ("path", "name", "size", "layers", "experts", "eyes")) and Path(chosen["path"]).is_file():
        return chosen
    path, eyes = HOME / MODEL, HOME / EYES
    return dict(path=str(path), name=MODEL.removesuffix(".gguf"), size=path.stat().st_size if path.exists() else 0,
                layers=32, experts=0, eyes=str(eyes) if eyes.exists() else "")


def turn_off():
    """A durable switch shared with the local API. Never stop external model servers."""
    import conversation
    with conversation.session():
        save(CHOICE, dict(current(), enabled=False))
        conversation.shut()
        if conversation.placement():
            raise ValueError("Chat disabled, but the server is still stopping. Check Local AI again.")


def use(path):
    """Load and probe one local model. Keep failed switches out of other inference requests."""
    import conversation
    row = next((r for r in scan() if r["path"] == path), None)
    if not row or not Path(path).is_file():
        raise ValueError("That model is missing. Refresh the list and choose another.")
    if not row["fits"]:
        raise ValueError(row["why"])
    with conversation.session():
        before = settings()
        running = bool(conversation.placement())
        conversation.shut()
        if conversation.placement():
            raise ValueError("The previous model is still running. Try again after it stops.")
        try:
            save(CHOICE, dict(row, enabled=True))
            headers = conversation.boot()
            result = conversation.local.post(conversation.URL + "/v1/chat/completions", headers=headers,
                json=dict(model="front", messages=[dict(role="user", content="Return ready as JSON.")],
                          response_format=dict(type="json_schema", json_schema=dict(name="probe", strict=True,
                              schema=dict(type="object", properties=dict(status=dict(const="ready")),
                                          required=["status"], additionalProperties=False))),
                          max_tokens=32, temperature=0), timeout=45)
            result.raise_for_status()
            if json.loads(result.json()["choices"][0]["message"]["content"]) != {"status": "ready"}:
                raise ValueError("This model cannot return structured answers")
        except Exception as problem:
            conversation.shut()
            save(CHOICE, before)
            if running and enabled():
                try:
                    conversation.boot()
                except Exception:
                    raise ValueError("Neither model started. Check free memory or choose a smaller model.") from problem
            raise ValueError(f"{row['name']} did not start. Restored the previous setting.") from problem
    return row["name"]
