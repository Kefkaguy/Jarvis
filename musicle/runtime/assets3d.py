"""Real 3D models that can be put into a room: found by a few words, fetched once, made light and then kept on this PC.

Three collections, none of which needs an account. Objaverse holds about 800,000 models that people gave to Sketchfab under free licences, as files of
their own. Poly Haven has a few hundred very good ones. The third is Jarvis' own small list, see models3d.py. Sketchfab itself is only asked what
there is: its search knows the names, the makers and the licences. Each model keeps its maker, its licence and where it comes from.
"""
from bisect import bisect_left
from pathlib import Path
import base64
import gzip
import json
import re
import struct
import threading
import time
import requests
import finds
import models3d
from assets import HOME
from rpc import Problem

KEEP = HOME / "assets3d"
INDEX = KEEP / "objaverse.index"
LIST = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/object-paths.json.gz"
FILE = "https://huggingface.co/datasets/allenai/objaverse/resolve/main/"
HAVEN = "https://api.polyhaven.com/"
AGENT = {"User-Agent": "JarvisAssistant/4 (personal desktop assistant)"}
MOST = 90_000_000           # a file larger than that is no thing to put on a table
ROOM = 3_000_000_000        # bytes for all of them, what stands nowhere goes first
SIDE = 1024                 # of a texture
FACES = 600_000
RECORD = 18                 # a number of 16 bytes and the folder it lies in
_net = requests.Session()
_lock, _each = threading.Lock(), {}
told = lambda **what: None      # how far something is, for the page: id, done, size


# --- which ones can be had as a file

def ready():
    return INDEX.exists()


def prepare():
    """The list of what can be had: 20 MB once, kept as a small sorted table."""
    with _lock:
        if ready():
            return
        KEEP.mkdir(parents=True, exist_ok=True)
        raw = download(LIST, 40_000_000, "list")
        rows = []
        for uid, path in json.loads(gzip.decompress(raw)).items():
            folder = re.fullmatch(r"glbs/000-(\d{3})/[0-9a-f]{32}\.glb", path)
            if folder and len(uid) == 32:
                rows.append(bytes.fromhex(uid) + struct.pack(">H", int(folder[1])))
        rows.sort()
        new = INDEX.with_suffix(".new")
        new.write_bytes(b"".join(rows))
        new.replace(INDEX)


_table = None


def folder_of(uid):
    """Where its file lies, or nothing when it is not in the collection."""
    global _table
    if not re.fullmatch(r"[0-9a-f]{32}", str(uid)) or not ready():
        return None
    if _table is None:
        _table = INDEX.read_bytes()
    key = bytes.fromhex(uid)

    class Keys:
        def __len__(self):
            return len(_table) // RECORD

        def __getitem__(self, n):
            return _table[n * RECORD:n * RECORD + 16]
    n = bisect_left(Keys(), key)
    if n < len(Keys()) and Keys()[n] == key:
        return struct.unpack(">H", _table[n * RECORD + 16:n * RECORD + 18])[0]
    return None


# --- finding

def haven():
    """The list of Poly Haven, asked for once a week."""
    file = KEEP / "polyhaven.json"
    if file.exists() and time.time() - file.stat().st_mtime < 7 * 86400:
        return json.loads(file.read_text(encoding="utf8"))
    r = _net.get(HAVEN + "assets", params=dict(t="models"), headers=AGENT, timeout=(5, 15))
    r.raise_for_status()
    rows = {k: dict(name=v["name"], words=" ".join([v["name"], *v.get("tags", []), *v.get("categories", [])]).lower(), by=", ".join(v.get("authors", {})), picture=v.get("thumbnail_url", "")) for k, v in r.json().items() if re.fullmatch(r"[\w-]+", k)}
    KEEP.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(rows), encoding="utf8")
    return rows


def search(query, most=18):
    """What can really be put there, the best first."""
    q = re.sub(r"\b(3d|3д|models?|модел[ьи]|low poly)\b", " ", query.lower())        # all of them are 3D models, so these words say nothing
    q = " ".join(q.split())[:60] or query.lower().strip()[:60]
    want = finds.words(q) or {q}
    out = [dict(asset="own:" + m["id"], name=m["name"], by="", licence="", picture="", url="") for m in models3d.listed() if want <= finds.words(m["name"]) | {m["name"]}][:4]
    for key, m in finds.quietly(lambda: list(haven().items())) or []:
        if want <= finds.words(m["words"]):
            out.append(dict(asset="ph:" + key, name=m["name"], by=m["by"] or "Poly Haven", licence="CC0", picture=m["picture"], url=f"https://polyhaven.com/a/{key}", near=want <= finds.words(m["name"])))
    out = sorted(out, key=lambda m: not m.get("near", True))[:8]
    if not ready():
        finds.quietly(lambda: prepare() or [])
    found, page = [], dict(type="models", q=q, count=24, downloadable="true", max_face_count=FACES)
    address, seen = "https://api.sketchfab.com/v3/search", set()
    for _ in range(4):          # the newest ones are not in the collection yet, so it may take a few pages
        got = finds.quietly(lambda: [_net.get(address, params=page, headers=AGENT, timeout=(5, 9)).json()])
        if not got:
            break
        for r in got[0].get("results", []):
            if r.get("uid") in seen or r.get("isAgeRestricted") or folder_of(r.get("uid")) is None:
                continue
            seen.add(r["uid"])
            extra = len(finds.words(r.get("name") or "") - want)
            fits = len(want & finds.words(r.get("name") or "")) / max(1, len(want))
            tags = finds.words(" ".join((t.get("name") or t.get("slug") or "") for t in [*(r.get("tags") or []), *(r.get("categories") or [])]))
            about = (10 if fits == 1 and not extra else 0) + (4 if want <= tags else 0) - 3.5 * min(extra, 5)       # “Dragon” is one. “Gold Pistol Dragon” only bears its name
            found.append((fits * 30 + about + min(14, (r.get("likeCount") or 0) ** .36) - len(found) * .25, dict(asset="sf:" + r["uid"], name=(r.get("name") or query)[:80], by=(r.get("user") or {}).get("displayName", "")[:60],
                                                                                                                    licence=(r.get("license") or {}).get("label", ""), picture=finds.face(r), url=f"https://sketchfab.com/3d-models/{r['uid']}", faces=r.get("faceCount") or 0)))
        address, page = got[0].get("next") or "", {}
        if len(found) >= most or not address.startswith("https://api.sketchfab.com/"):
            break
    found.sort(key=lambda f: -f[0])
    return out + [m for _, m in found][:max(4, most - len(out))]


# --- fetching

def download(url, most, id=""):
    """A file, as long as it is not too large. It may take a while, so the page hears how far it is."""
    try:
        with _net.get(url, headers=AGENT, timeout=(8, 30), stream=True) as r:
            if r.status_code == 404:
                raise Problem("That model is gone from its collection.")
            r.raise_for_status()
            size, data, last = int(r.headers.get("content-length") or 0), bytearray(), 0.
            if size > most:
                raise Problem("That model is too large.", f"{size // 1_000_000} MB.")
            for block in r.iter_content(1 << 17):
                data += block
                if len(data) > most:
                    raise Problem("That model is too large.")
                if time.monotonic() - last > .12:
                    last = time.monotonic()
                    told(id=id, done=len(data), size=size)
            told(id=id, done=len(data), size=len(data))
            return bytes(data)
    except requests.RequestException:
        raise Problem("The 3D model could not be fetched.", "Check the internet connection.")


def light(raw):
    """The same model with pictures no larger than they need to be. Its shape is not touched."""
    if raw[:4] != b"glTF" or len(raw) < 20:
        raise Problem("That file is no 3D model.")
    size = struct.unpack("<I", raw[12:16])[0]
    g = json.loads(raw[20:20 + size])
    at = 20 + size + 8
    if at > len(raw) or len(g.get("buffers", [])) != 1 or any("uri" in i for i in g.get("images", [])):
        return raw
    blob, pictures = raw[at:], {i["bufferView"] for i in g.get("images", []) if "bufferView" in i}
    out, views = bytearray(), g.get("bufferViews", [])
    for n, v in enumerate(views):
        part = blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
        if n in pictures and len(part) > 150_000:
            small, kind = models3d.smaller(part, SIDE)
            if len(small) < len(part):
                part = small
                for i in g["images"]:
                    if i.get("bufferView") == n:
                        i["mimeType"] = kind
        out += b"\0" * (-len(out) % 4)
        v.update(byteOffset=len(out), byteLength=len(part))
        out += part
    out += b"\0" * (-len(out) % 4)
    g["buffers"] = [dict(byteLength=len(out))]
    text = json.dumps(g, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(out)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(out), b"BIN\0") + bytes(out)


def file_of(asset):
    source, _, key = asset.partition(":")
    if source not in ("sf", "ph") or not re.fullmatch(r"[\w-]{1,80}", key):
        raise Problem("That model is not in any collection.")
    return KEEP / f"{source}-{key}.glb"


def load(asset):
    """What the space needs of it. Fetched the first time, then from the disk."""
    source, _, key = asset.partition(":")
    if source == "own":
        return models3d.load(key)
    file = file_of(asset)
    with _lock:
        mine = _each.setdefault(asset, threading.Lock())
    with mine:
        if not file.exists():
            KEEP.mkdir(parents=True, exist_ok=True)
            try:
                raw = fetched(source, key, asset)
            except Exception:
                told(id=asset, done=1, size=1)
                raise
            new = file.with_suffix(".new")
            new.write_bytes(light(raw))
            new.replace(file)
        file.touch()
        data = file.read_bytes()
    told(id=asset, done=1, size=1)       # it is there, also when nobody counted on the way
    return dict(glb=base64.b64encode(data).decode(), size=len(data))


def fetched(source, key, asset):
    if source == "ph":
        return from_haven(key, asset)
    if not ready():
        prepare()
    folder = folder_of(key)
    if folder is None:
        raise Problem("This one can only be shown as a window.", "Its maker does not give the file away.")
    return download(f"{FILE}glbs/000-{folder:03d}/{key}.glb", MOST, asset)


def from_haven(key, asset):
    r = _net.get(f"{HAVEN}files/{key}", headers=AGENT, timeout=(5, 15))
    if r.status_code != 200:
        raise Problem("That model is gone from its collection.")
    sizes = r.json()["gltf"]
    one = sizes.get("1k") or sizes[min(sizes, key=lambda k: int(re.sub(r"\D", "", k) or 99))]
    told(id=asset, done=0, size=one["gltf"].get("size", 0))
    return models3d.packed(one["gltf"]["url"], {k: v["url"] for k, v in one["gltf"].get("include", {}).items()})


def tidy(used=()):
    """When there is too much of it, what stands nowhere and was not looked at for the longest time goes."""
    if not KEEP.is_dir():
        return 0
    files, keep, gone = sorted(KEEP.glob("*.glb"), key=lambda f: -f.stat().st_mtime), {file_of(a).name for a in used if a.startswith(("sf:", "ph:"))}, 0
    total = sum(f.stat().st_size for f in files)
    for f in files[::-1]:
        if total <= ROOM:
            break
        if f.name not in keep:
            total -= f.stat().st_size
            f.unlink(missing_ok=True)
            gone += 1
    return gone
