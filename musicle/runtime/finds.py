"""Pictures and 3D models from the internet, for the conversation.

Pictures come from Wikipedia and from Openverse, the search of Creative Commons, and are kept as files beside the conversations. 3D models are shown by
Sketchfab's own player in a closed frame: it cannot reach Jarvis, and Jarvis downloads nothing. Only the name of the thing is sent, never the sentence
it stood in. All of this is open to everybody and needs no account.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import base64
import hashlib
import json
import re
import time
import requests
from assets import HOME
from rpc import Problem

KEEP = HOME / "pictures"
ROOM = 250_000_000          # bytes for all kept pictures, the oldest go first
HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org", "api.openverse.org")
AGENT = {"User-Agent": "JarvisAssistant/4 (personal desktop assistant)"}
_net = requests.Session()
_many = ThreadPoolExecutor(6, thread_name_prefix="finds")

WHAT = """What does request want to see? Write only what it names and add nothing: for “a dog” it is dog, not a kind, a colour or a portrait of one.
But keep every word that narrows it, such as at night, old or where it comes from: somebody from a game is one thing together with the game, “Geralt Witcher”.
separate: how many different things they want to see. “A cat and a fox” is 2. “Geralt from the Witcher”, “a tower at night”, “a house with a garden” are 1, one thing with more about it.
said: each thing in the very words of request, without “a picture of”, “a 3D model of” and the like. Two animals are two things.
search: the same things in the same order in English, as one would type them into a search. Names of games, films, people and places stay as they are.
molecule: the English name of a chemical compound, only when they want to see that molecule, otherwise empty."""


def meant(request):
    """(names to show, words to search for, molecule)"""
    import conversation
    text = dict(type="string", minLength=2, maxLength=50)
    got = json.loads(conversation.turn(WHAT, dict(request=request[:400]), dict(type="object", additionalProperties=False, required=["separate", "said", "search", "molecule"], properties=dict(separate=dict(type="integer", minimum=1, maximum=3),
        said=dict(type="array", minItems=1, maxItems=3, items=text), search=dict(type="array", minItems=1, maxItems=3, items=text), molecule=dict(type="string", maxLength=50))),
        max_tokens=110, temperature=0, slot=2))
    search = list(dict.fromkeys(s.strip() for s in got["search"]))
    said = list(dict.fromkeys(s.strip().strip(".") for s in got["said"]))
    if got["separate"] == 1:        # taken apart all the same: put together again, in the order they said it
        search, said = [" ".join(search)], [" ".join(said)]
    return said if all(words(s) <= words(request) for s in said) else search, search, got["molecule"].strip().lower()


def words(text):
    return {w.removesuffix("s") for w in re.findall(r"\w{3,}", text.lower())}


def ask(url, **params):
    r = _net.get(url, params=params, headers=AGENT, timeout=(5, 9))
    r.raise_for_status()
    return r.json()


def together(names):
    return ", ".join(names)


def in_turn(lists, most):
    """One of each first, then the second of each."""
    out = []
    for n in range(max(map(len, lists), default=0)):
        out += [found[n] for found in lists if n < len(found)]
    return out[:most]


# --- pictures

def encyclopedia(thing):
    """The picture at the head of the article about exactly this thing."""
    pages = ask("https://en.wikipedia.org/w/api.php", action="query", format="json", generator="search", gsrsearch=thing, gsrlimit=5, prop="pageimages|info", inprop="url",
                piprop="thumbnail", pithumbsize=960, pilicense="any").get("query", {}).get("pages", {}).values()
    out = []
    for p in sorted(pages, key=lambda p: p.get("index", 9)):
        title = words(re.sub(r"\(.*?\)", "", p["title"]))
        whole = words(thing) <= title | words(p["title"]) | {"the", "game", "film", "movie", "anime", "series", "from"}
        if "thumbnail" in p and (whole and (len(words(thing)) > 1 or title <= words(thing)) or p.get("index") == 1 and len(words(thing)) > 1 and title <= words(thing)):
            out.append(dict(src=p["thumbnail"]["source"], title=p["title"], by="Wikipedia", url=p["fullurl"]))
    return out[:1]


def commons(thing):
    """Photos by people who allow others to use them."""
    rows = ask("https://api.openverse.org/v1/images/", q=thing, page_size=16, mature="false", category="photograph").get("results", [])
    fit = [r for r in rows if words(thing) <= words(r.get("title") or "")]      # nearly right is wrong: a demonstration is no anime
    fit = list({(r.get("title"), r.get("creator")): r for r in reversed(fit)}.values())[::-1]
    return [dict(src=f"https://api.openverse.org/v1/images/{r['id']}/thumb/", title=(r.get("title") or thing)[:90], by=(r.get("creator") or "")[:60] or r.get("source", ""),
                 licence="CC " + (r.get("license") or "").upper(), url=r.get("foreign_landing_url") or "") for r in fit if re.fullmatch(r"[0-9a-f-]{36}", r.get("id", ""))][:8]


def archive(thing):
    """Wikimedia Commons, when the other one has nothing or has had enough of questions."""
    pages = ask("https://commons.wikimedia.org/w/api.php", action="query", format="json", generator="search", gsrnamespace=6, gsrsearch=f"filetype:bitmap {thing}", gsrlimit=12,
                prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=800).get("query", {}).get("pages", {}).values()
    out = []
    for p in sorted(pages, key=lambda p: p.get("index", 99)):
        info, title = (p.get("imageinfo") or [{}])[0], re.sub(r"^File:|\.\w{3,4}$", "", p["title"])
        if info.get("thumburl") and words(thing) <= words(title):
            about = info.get("extmetadata", {})
            out.append(dict(src=info["thumburl"], title=title[:90], by=re.sub(r"<[^>]+>", "", about.get("Artist", {}).get("value", "")).strip()[:60] or "Wikimedia Commons",
                            licence=about.get("LicenseShortName", {}).get("value", ""), url=info.get("descriptionurl", "")))
    return out[:6]


def more(thing):
    return quietly(commons, thing) or quietly(archive, thing)


def fetched(item):
    """The picture as a file of our own. It is read and written anew, so nothing but the picture gets through."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    if urlparse(item["src"]).scheme != "https" or urlparse(item["src"]).hostname not in HOSTS:
        return None
    try:
        with _net.get(item["src"], headers=AGENT, timeout=(5, 12), stream=True) as r:
            r.raise_for_status()
            raw = b""
            for block in r.iter_content(1 << 16):
                raw += block
                if len(raw) > 9_000_000:
                    return None
    except requests.RequestException:
        return None
    image = QImage.fromData(raw)
    if image.isNull() or min(image.width(), image.height()) < 120:
        return None
    if max(image.width(), image.height()) > 1100:
        image = image.scaled(1100, 1100, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    KEEP.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(raw).hexdigest()[:24]
    paper = QImage(image.size(), QImage.Format_RGB32)       # a drawing without background would turn black
    paper.fill(0xffffffff)
    from PySide6.QtGui import QPainter
    painter = QPainter(paper)
    painter.drawImage(0, 0, image)
    painter.end()
    if not paper.save(str(KEEP / (name + ".jpg")), "JPG", 86):
        return None
    return dict(id=name, title=item["title"], by=item["by"], licence=item.get("licence", ""), url=item["url"], wide=image.width(), tall=image.height())


def quietly(fn, *args):
    try:
        return fn(*args)
    except (requests.RequestException, ValueError, KeyError, TypeError) as problem:
        print("Not found:", fn.__name__, type(problem).__name__, str(problem)[:90])
        return []


def photos(request, most=5):
    """A card with real pictures, or None."""
    names, search, _ = meant(request)
    jobs = [(_many.submit(quietly, encyclopedia, t), _many.submit(more, t)) for t in search]
    found = in_turn([a.result() + b.result() for a, b in jobs], most + 3)
    got = [p for p in _many.map(fetched, found) if p]
    got = list({p["id"]: p for p in got}.values())[:most]
    tidy()
    return dict(type="photos", title=together(names), items=got) if got else None


def photo(key):
    if not re.fullmatch(r"[0-9a-f]{24}", str(key)):
        raise Problem("That is not a picture.")
    file = KEEP / (key + ".jpg")
    if not file.exists():
        raise Problem("This picture is no longer kept.")
    return base64.b64encode(file.read_bytes()).decode()


def forget():
    """What was looked at says something about a person, so it goes with their memory."""
    for file in KEEP.glob("*.jpg"):
        file.unlink(missing_ok=True)


def tidy():
    files = sorted((f for f in KEEP.glob("*.jpg")), key=lambda f: f.stat().st_mtime, reverse=True) if KEEP.is_dir() else []
    total = 0
    for f in files:
        total += f.stat().st_size
        if total > ROOM:
            f.unlink(missing_ok=True)


# --- 3D

def sketches(thing, most=6):
    """Models that bear the name, the liked ones first. None that is too heavy to turn or not for everybody."""
    rows = ask("https://api.sketchfab.com/v3/search", type="models", q=thing, count=24).get("results", [])
    good = [r for r in rows if not r.get("isAgeRestricted") and re.fullmatch(r"[0-9a-f]{32}", r.get("uid", "")) and (r.get("faceCount") or 0) < 1_500_000]
    named = [r for r in good if words(thing) <= words(r.get("name") or "")] or [r for r in good if words(thing) & words(r.get("name") or "")] or good
    place = {r["uid"]: n for n, r in enumerate(rows)}
    extra = lambda r: len(words(r.get("name") or "") - words(thing))       # “Dragon” comes before “Dragon Girl”
    named.sort(key=lambda r: -((r.get("likeCount") or 0) ** .5) / (1 + .8 * extra(r)) + 2.2 * place[r["uid"]])
    return [dict(uid=r["uid"], name=(r.get("name") or thing)[:80], by=(r.get("user") or {}).get("displayName", "")[:60], url=f"https://sketchfab.com/3d-models/{r['uid']}", picture=face(r)) for r in named[:most]]


def face(row):
    """The smallest picture of a model that is still worth looking at."""
    shots = sorted(((i.get("width") or 0, i.get("url") or "") for i in (row.get("thumbnails") or {}).get("images", [])), key=lambda p: p[0])
    return next((u for w, u in shots if w >= 200), shots[-1][1] if shots else "")


def thumb(url):
    """Such a picture as data, because the page itself reaches nothing outside."""
    if urlparse(url).scheme != "https" or urlparse(url).hostname not in ("media.sketchfab.com", "cdn.polyhaven.com"):
        raise Problem("That is not a picture of a model.")
    r = _net.get(url, headers=AGENT, timeout=(5, 9))
    r.raise_for_status()
    if len(r.content) > 900_000 or not r.headers.get("content-type", "").startswith("image/"):
        raise Problem("That is not a picture of a model.")
    return f"data:{r.headers['content-type'].split(';')[0]};base64," + base64.b64encode(r.content).decode()


def models(request):
    """A card with 3D models: a molecule from PubChem, otherwise Sketchfab, and his own small collection when the net has nothing or is not there."""
    import models3d
    names, search, name = meant(request)
    if name:
        try:
            models3d.load("molecule:" + name)
            return models3d.card("molecule:" + name)
        except Problem:
            pass
    found = in_turn([f.result() for f in [_many.submit(quietly, sketches, t) for t in search]], 8)
    if found:
        return dict(type="sketch", title=together(names), items=found)
    return models3d.find(request)
