"""3D models for conversations. The list has three hundred things and weighs as much as one photo, the models themselves stay on the net.

A model is fetched when it is shown, made small, kept for an hour after its last use and then deleted. Some are not files at all: planets,
solids and the like are built by the viewer, and molecules come as positions of their atoms from PubChem.
"""
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse
import base64
import json
import re
import struct
import threading
import time
import requests
from assets import HOME
from rpc import Problem

LIST = Path(__file__).with_name("models3d.json")
KEEP = HOME / "models3d"
HOUR = 3600
HOSTS = {"cdn.jsdelivr.net", "dl.polyhaven.org", "pubchem.ncbi.nlm.nih.gov"}
AGENT = {"User-Agent": "JarvisAssistant/3 (personal desktop assistant)"}
MOST = 14_000_000
SIDE = 512          # texture size, plenty for a card
_one = threading.Lock()


@lru_cache(1)
def catalogue():
    return {m["id"]: m for m in json.loads(LIST.read_text(encoding="utf8"))}


def listed():
    return [dict(id=m["id"], name=m["name"], style=m["style"]) for m in catalogue().values()]


CHOOSE = """Which 3D model shows what request asks for? wanted: the thing in English, one to three words. molecule: the English name of a chemical compound if they want to see
one, such as caffeine or water, otherwise empty. choice: the entry of the list that is this thing, or none. fit: exact when it is the same kind of thing,
similar when it is only close, such as a car for a certain brand of car, none when nothing in the list comes near."""


def find(request):
    import conversation      # the launcher shows models too, before there is anything to think with
    names = [m["name"] for m in catalogue().values()]
    out = json.loads(conversation.turn(CHOOSE, dict(list=names, request=request[:400]), dict(
        type="object", additionalProperties=False, required=["wanted", "molecule", "choice", "fit"], properties=dict(
            wanted=dict(type="string", maxLength=40, minLength=2), molecule=dict(type="string", maxLength=50), choice=dict(type="string", enum=["none", *names]),
            fit=dict(type="string", enum=["exact", "similar", "none"]))), max_tokens=80, temperature=0, slot=2))
    if out["molecule"].strip():
        name = out["molecule"].strip().lower()
        try:
            load("molecule:" + name)
            return dict(type="model_3d", id="molecule:" + name, name=name, title=name, by="PubChem", licence="", exact=True)
        except Problem:
            pass
    m = next((m for m in catalogue().values() if m["name"] == out["choice"]), None)
    if not m or out["fit"] == "none":
        return None
    return card(m["id"], out["fit"] == "exact", out["wanted"])


def card(key, exact=True, wanted=""):
    if key.startswith("molecule:"):
        return dict(type="model_3d", id=key, name=key[9:], title=key[9:], by="PubChem", licence="", exact=True)
    m = catalogue().get(key)
    if not m:
        raise Problem("That model is not in the list.")
    return dict(type="model_3d", id=key, name=m["name"], title=m["name"], by=m["by"], licence=m["licence"], exact=exact, wanted=wanted)


# --- fetching

def fetch(url):
    if urlparse(url).scheme != "https" or urlparse(url).hostname not in HOSTS:
        raise Problem("That is not one of the known 3D collections.")
    try:
        with requests.get(url, headers=AGENT, timeout=(5, 20), stream=True) as r:
            if r.status_code == 404:
                raise Problem("That model is gone from its collection.")
            r.raise_for_status()
            data = b""
            for block in r.iter_content(1 << 16):
                data += block
                if len(data) > MOST:
                    raise Problem("That model is too large.")
            return data
    except requests.RequestException:
        raise Problem("The 3D model could not be fetched.", "Check the internet connection.")


def smaller(raw, side=SIDE):
    """(bytes, type) of a texture that is no larger than the card needs."""
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage
    image = QImage.fromData(raw)
    if image.isNull():
        return raw, "image/png" if raw[:4] == b"\x89PNG" else "image/jpeg"
    if max(image.width(), image.height()) > side:
        image = image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    clear = image.hasAlphaChannel()
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    image.save(out, "PNG" if clear else "JPEG", -1 if clear else 82)
    return bytes(out.data()), "image/png" if clear else "image/jpeg"


def packed(url, include=None):
    """Everything a model consists of as one small file."""
    raw = fetch(url)
    if raw[:4] == b"glTF":
        return raw
    g = json.loads(raw)
    include = include or {}
    where = lambda uri: include.get(uri) or urljoin(url, quote(uri, safe="/%"))
    blob, moved = b"", []

    def add(data):
        nonlocal blob
        blob += b"\0" * (-len(blob) % 4)
        at, blob = len(blob), blob + data
        return at
    for b in g.get("buffers", []):
        data = base64.b64decode(b["uri"].partition(",")[2]) if b["uri"].startswith("data:") else fetch(where(b["uri"]))
        moved.append(add(data))
    for v in g.get("bufferViews", []):
        v["byteOffset"] = v.get("byteOffset", 0) + moved[v.get("buffer", 0)]
        v["buffer"] = 0
    dropped = set()
    for n, image in enumerate(g.get("images", [])):
        uri = image.pop("uri", None)
        if uri is None:
            continue
        if include and uri not in include:      # a map for fine relief, not worth its weight here
            dropped.add(n)
            continue
        data, kind = smaller(base64.b64decode(uri.partition(",")[2]) if uri.startswith("data:") else fetch(where(uri)))
        g["bufferViews"].append(dict(buffer=0, byteOffset=add(data), byteLength=len(data)))
        image.update(bufferView=len(g["bufferViews"]) - 1, mimeType=kind)
    if dropped:
        gone = {n for n, t in enumerate(g.get("textures", [])) if t.get("source") in dropped}
        for m in g.get("materials", []):
            for part in (m, m.get("pbrMetallicRoughness", {})):
                for key in [k for k, v in part.items() if isinstance(v, dict) and v.get("index") in gone]:
                    del part[key]
                    if key == "metallicRoughnessTexture":
                        part.update(metallicFactor=0, roughnessFactor=.75)
        for n in dropped:       # an empty picture keeps the numbering
            pixel = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")
            g["bufferViews"].append(dict(buffer=0, byteOffset=add(pixel), byteLength=len(pixel)))
            g["images"][n].update(bufferView=len(g["bufferViews"]) - 1, mimeType="image/png")
    blob += b"\0" * (-len(blob) % 4)
    g["buffers"] = [dict(byteLength=len(blob))]
    text = json.dumps(g, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 20 + len(text) + 8 + len(blob)) + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(blob), b"BIN\0") + blob)


def molecule(name):
    data = json.loads(fetch(f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{quote(name, safe='')}/record/JSON?record_type=3d"))
    try:
        one = data["PC_Compounds"][0]
        place = one["coords"][0]["conformers"][0]
        atoms = [dict(e=e, x=x, y=y, z=z) for e, x, y, z in zip(one["atoms"]["element"], place["x"], place["y"], place["z"])]
        bonds = one.get("bonds", {})
        return dict(atoms=atoms, bonds=[[a - 1, b - 1, o] for a, b, o in zip(bonds.get("aid1", []), bonds.get("aid2", []), bonds.get("order", []))])
    except (KeyError, IndexError, TypeError):
        raise Problem("There is no 3D structure of that compound.")


def load(key):
    """What the viewer needs. Fetched once, then from the disk until an hour after its last use."""
    if key.startswith("molecule:"):
        if not re.fullmatch(r"molecule:[\w ,()'\-]{1,60}", key):
            raise Problem("That is not a compound.")
        file = KEEP / (re.sub(r"\W+", "_", key) + ".json")
        make = lambda: json.dumps(molecule(key[9:])).encode()
    else:
        m = catalogue().get(key)
        if not m:
            raise Problem("That model is not in the list.")
        if "made" in m:
            return dict(made=m["made"])
        file = KEEP / (key + ".glb")
        make = lambda: packed(m["url"], m.get("include"))
    with _one:
        KEEP.mkdir(parents=True, exist_ok=True)
        if file.exists():
            data = file.read_bytes()
            file.touch()
        else:
            data = make()
            file.write_bytes(data)
    return dict(molecule=json.loads(data)) if key.startswith("molecule:") else dict(glb=base64.b64encode(data).decode(), size=len(data))


def tidy(older=HOUR):
    """Deletes what nobody looked at for an hour."""
    if not KEEP.exists():
        return 0
    gone = 0
    for file in KEEP.iterdir():
        try:
            if file.suffix in (".glb", ".json") and time.time() - file.stat().st_mtime > older:
                file.unlink()
                gone += 1
        except OSError:
            pass
    return gone
