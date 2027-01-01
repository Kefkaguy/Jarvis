"""The galaxy: a space of their own in which ideas, goals, thoughts and things of every sort stand, connected with each other and with what
Jarvis remembers. Here is what it holds and how it is kept. How it looks is up to the interface, what Jarvis does in it stands in galaxy_talk.py.

Every change can be taken back. What they put here is also laid down for the search by meaning, so that it is there in every conversation.
"""
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import base64
import json
import re
import sqlite3
import threading
import time
from PySide6.QtWidgets import QFileDialog
import atlas as maps
from assets import HOME
from rpc import Problem, method

THOUGHTS = ("idea", "goal", "thought", "note")
KINDS = (*THOUGHTS, "tasks", "timeline", "model", "image", "document", "folder", "website", "video", "audio", "chart", "whiteboard", "code", "widget")
OF_MEMORY = dict(open="task", decision="decision", goal="goal")
COLOURS = ("", "blue", "teal", "green", "amber", "red", "violet", "white")
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
SOUNDS = {".mp3": "mpeg", ".wav": "wav", ".ogg": "ogg", ".opus": "ogg", ".flac": "flac", ".m4a": "mp4"}
FILMS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
ASKED_FOR = dict(image="Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)", audio="Sound (*.mp3 *.wav *.ogg *.opus *.flac *.m4a)", video="Videos (*.mp4 *.mkv *.mov *.webm *.avi *.m4v)", chart="Tables (*.csv *.tsv *.txt)", document="All files (*.*)")
ROOM = 400_000       # letters one thing may hold, a whiteboard with many lines included


def words(r):
    """What a thing says, for the search and for Jarvis."""
    d, parts = r["data"], [r["title"], r["body"]]
    if r["kind"] == "goal" and d.get("progress") is not None:
        parts.append(f"{d['progress']} percent done" + (f", due {d['due']}" if d.get("due") else ""))
    parts += [("done: " if t.get("done") else "to do: ") + t["text"] for t in d.get("items", []) if r["kind"] == "tasks"]
    parts += [f"{t.get('when', '')}: {t['text']}" for t in d.get("items", []) if r["kind"] == "timeline"]
    parts += [str(d.get(k, "")) for k in ("url", "about", "name", "text", "code")]
    return ". ".join(" ".join(str(p).split()) for p in parts if str(p).strip())[:3000]


class Galaxy:
    def __init__(self, atlas=None, mind=None, emit=lambda kind, data: None, window=None, file=None):
        self.atlas, self.mind, self.emit, self.window = atlas, mind, emit, window
        self.lock, self.fresh, self.timer = threading.RLock(), set(), None
        self.db = sqlite3.connect(file or HOME / "galaxy.sqlite", check_same_thread=False)
        self.db.executescript("""PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS things(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT, body TEXT DEFAULT '', data TEXT DEFAULT '{}', at TEXT DEFAULT '[]', colour TEXT DEFAULT '', grp TEXT DEFAULT '', made INTEGER, changed INTEGER);
            CREATE TABLE IF NOT EXISTS links(a TEXT, b TEXT, label TEXT DEFAULT '', PRIMARY KEY(a,b));
            CREATE TABLE IF NOT EXISTS places(id TEXT PRIMARY KEY, at TEXT);
            CREATE TABLE IF NOT EXISTS hidden(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS past(id INTEGER PRIMARY KEY AUTOINCREMENT, what TEXT);
            CREATE TABLE IF NOT EXISTS said(id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, body TEXT, about TEXT DEFAULT '[]', at INTEGER);""")
        self.from_rooms()

    def close(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
            self.db.close()

    def used(self):
        """Which models stand somewhere, so that their files stay."""
        return {r["data"].get("asset", "") for r in self.rows() if r["kind"] == "model"}

    # --- reading

    def rows(self, ids=None):
        with self.lock:
            found = self.db.execute("SELECT id,kind,title,body,data,at,colour,grp,made,changed FROM things ORDER BY id").fetchall()
        out = [dict(id=f"o{r[0]}", kind=r[1], title=r[2], body=r[3], data=json.loads(r[4]), at=json.loads(r[5]), colour=r[6], group=r[7], made=r[8], changed=r[9]) for r in found]
        return out if ids is None else [r for r in out if r["id"] in set(ids)]

    def links(self):
        with self.lock:
            return [dict(a=a, b=b, label=l) for a, b, l in self.db.execute("SELECT a,b,label FROM links")]

    def places(self):
        with self.lock:
            return {k: json.loads(v) for k, v in self.db.execute("SELECT id,at FROM places")}

    def others(self):
        """What he remembers, in the same form as their own things. It stays where it is kept, here it is only seen."""
        if not self.mind:
            return []
        import mind
        with self.lock:
            hidden = {i for i, in self.db.execute("SELECT id FROM hidden")}
        projects = {p["id"]: p for p in self.mind.projects()}
        out = [dict(id=f"project {p['id']}", kind="project", title=p["name"], body=p["about"], data={}, made=p["last"]) for p in projects.values()]
        for r in self.mind.memories():
            if r["state"] in mind.LIVING and r["kind"] != "manner":
                about = projects.get(r["project"], {}).get("name", "")
                out.append(dict(id=f"memory {r['id']}", kind=OF_MEMORY.get(r["kind"], "memory"), title=r["body"][:70], body=r["body"] + (f" ({about})" if about else ""), data={}, made=r["at"]))
        return [r for r in out if r["id"] not in hidden]

    def remembered(self, text, most=8):
        """Numbers of memories and projects that speak of the same."""
        try:
            return [f"{f['source']} {f['key'].split(':')[0]}" for f in self.atlas.search([text], ["memory", "project"], most=most, least=.24)] if self.atlas and text.strip() else []
        except Exception:
            return []

    @method
    def hide(self, ids, back=False):
        """Out of this space and not out of his memory."""
        with self.lock:
            for i in ids[:400]:
                self.db.execute("DELETE FROM hidden WHERE id=?" if back else "INSERT OR REPLACE INTO hidden VALUES(?)", (str(i)[:60],))
            if back and not ids:
                self.db.execute("DELETE FROM hidden")
            self.db.commit()
        self.emit("galaxy", dict(kind="changed"))
        return True

    def spoken(self, most=40):
        with self.lock:
            return [dict(id=i, who=w, body=b, about=json.loads(a), at=t) for i, w, b, a, t in self.db.execute("SELECT id,who,body,about,at FROM said ORDER BY id DESC LIMIT ?", (most,))][::-1]

    # --- changing, always so that it can be taken back

    def remember(self, ids):
        """How things stood before. One entry is one thing they did, however many objects it touched."""
        what = dict(things={i: None for i in ids}, links=self.links())
        what["things"].update({r["id"]: r for r in self.rows(ids)})
        self.db.execute("INSERT INTO past(what) VALUES(?)", (json.dumps(what, ensure_ascii=False),))
        self.db.execute("DELETE FROM past WHERE id<=(SELECT max(id) FROM past)-120")

    def write(self, r, key=None):
        values = (r["kind"], r["title"][:160], r["body"][:20000], json.dumps(r["data"], ensure_ascii=False), json.dumps(r["at"]), r["colour"], r["group"], r["made"], r["changed"])
        if key is None:
            return f"o{self.db.execute('INSERT INTO things(kind,title,body,data,at,colour,grp,made,changed) VALUES(?,?,?,?,?,?,?,?,?)', values).lastrowid}"
        self.db.execute("INSERT OR REPLACE INTO things(kind,title,body,data,at,colour,grp,made,changed,id) VALUES(?,?,?,?,?,?,?,?,?,?)", (*values, int(key[1:])))
        return key

    @staticmethod
    def proper(fields, old=None):
        """Only what a thing can have, in the form it has to be in."""
        r = dict(old or dict(kind="note", title="", body="", data={}, at=[], colour="", group="", made=int(time.time())))
        if old is None and fields.get("kind") not in KINDS:
            raise Problem("There is no such thing in the galaxy.")
        if "kind" in fields and fields["kind"] in KINDS:
            r["kind"] = fields["kind"]
        for key in ("title", "body", "group"):
            if key in fields:
                r[key] = str(fields[key]).strip() if key != "body" else str(fields[key])
        if fields.get("colour") in COLOURS:
            r["colour"] = fields["colour"]
        if isinstance(fields.get("data"), dict):
            r["data"] = {k: v for k, v in {**r["data"], **fields["data"]}.items() if v is not None}
            if len(json.dumps(r["data"])) > ROOM * (8 if r["kind"] in ("image",) else 1):
                raise Problem("That is too much for one thing.")
        if isinstance(fields.get("at"), list) and len(fields["at"]) in (3, 7):
            at = [float(x) for x in fields["at"]]
            r["at"] = at if len(at) == 7 else at + (r["at"][3:] if len(r["at"]) == 7 else [0., 0., 0., 1.])
        r["changed"] = int(time.time())
        return r

    @method
    def add(self, items, links=()):
        """Puts new things in. links: [[index or id, index or id, words]] so that a copy of a group keeps its connections."""
        with self.lock:
            fresh = [self.proper(i) for i in items[:200]]
            ids = [self.write(r) for r in fresh]
            self.remember([])
            what = json.loads(self.db.execute("SELECT what FROM past ORDER BY id DESC LIMIT 1").fetchone()[0])
            what["things"] = {i: None for i in ids}
            self.db.execute("UPDATE past SET what=? WHERE id=(SELECT max(id) FROM past)", (json.dumps(what, ensure_ascii=False),))
            for a, b, *label in links:
                self.join(ids[a] if isinstance(a, int) else a, ids[b] if isinstance(b, int) else b, label[0] if label else "")
            self.db.commit()
        self.told(ids)
        return self.rows(ids)

    @method
    def change(self, items, quietly=False):
        """quietly: a whiteboard that is being drawn on or a tick is no step of its own to take back."""
        with self.lock:
            old = {r["id"]: r for r in self.rows([i.get("id") for i in items])}
            if not old:
                raise Problem("That is not there any more.")
            if not quietly:
                self.remember(list(old))
            for i in items:
                if i.get("id") in old:
                    self.write(self.proper(i, old[i["id"]]), i["id"])
            self.db.commit()
        if any(set(i) - {"id", "at", "group"} for i in items):
            self.told(list(old))
        return self.rows(list(old))

    @method
    def remove(self, ids):
        with self.lock:
            ids = [r["id"] for r in self.rows(ids)]
            self.remember(ids)
            for i in ids:
                self.db.execute("DELETE FROM things WHERE id=?", (int(i[1:]),))
                self.db.execute("DELETE FROM links WHERE a=? OR b=?", (i, i))
            self.db.commit()
        self.told(())
        return ids

    @method
    def place(self, id, at):
        """Where something he remembers shall stand."""
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO places VALUES(?,?)", (str(id)[:60], json.dumps([float(x) for x in at][:3])))
            self.db.commit()

    def join(self, a, b, label=""):
        a, b = sorted((str(a), str(b)))
        if a != b:
            self.db.execute("INSERT OR REPLACE INTO links VALUES(?,?,?)", (a, b, str(label)[:60]))

    @method
    def link(self, a, b, label="", off=False):
        with self.lock:
            self.remember([])
            if off:
                self.db.execute("DELETE FROM links WHERE a=? AND b=?", tuple(sorted((a, b))))
            else:
                self.join(a, b, label)
            self.db.commit()
        self.told([i for i in (a, b) if i.startswith("o")])
        return self.links()

    @method
    def undo(self):
        with self.lock:
            last = self.db.execute("SELECT id,what FROM past ORDER BY id DESC LIMIT 1").fetchone()
            if not last:
                return False
            what = json.loads(last[1])
            for key, r in what["things"].items():
                if r is None:
                    self.db.execute("DELETE FROM things WHERE id=?", (int(key[1:]),))
                else:
                    self.write(r, key)
            self.db.execute("DELETE FROM links")
            for l in what["links"]:
                self.join(l["a"], l["b"], l["label"])
            self.db.execute("DELETE FROM past WHERE id=?", (last[0],))
            self.db.commit()
        self.told(())
        return True

    # --- what Jarvis knows of it

    def told(self, ids):
        """Lays the words down for the search by meaning, and lets him think about what they say of the person."""
        self.emit("galaxy", dict(kind="changed"))
        threading.Thread(target=self.learn, args=(list(ids),), daemon=True).start()

    def learn(self, ids):
        try:
            self.sync()
        except Exception as problem:       # found by its name all the same
            print("Galaxy not laid down:", type(problem).__name__, str(problem)[:100])
        # A goal or an idea says something about a person. What exactly, he finds the same way as in a conversation, but only once nobody waits for him.
        with self.lock:
            self.fresh |= {r["id"] for r in self.rows(ids) if r["kind"] in THOUGHTS and r["changed"] - r["made"] < 3 and not r["data"].get("from")}
            if self.timer:
                self.timer.cancel()
            self.timer = threading.Timer(25, self.reflect) if self.fresh and self.mind else None
            if self.timer:
                self.timer.daemon = True
                self.timer.start()

    def reflect(self):
        try:
            with self.lock:
                mine, self.fresh = self.rows(self.fresh)[-6:], set()
            how = dict(goal="My goal is: ", idea="I have an idea: ", thought="", note="")
            if mine:
                self.mind.reflect([how.get(r["kind"], "") + (r["title"] + ". " + r["body"]).strip(" .") for r in mine], chat="galaxy")
        except Exception as problem:
            print("Nothing learned from the galaxy:", type(problem).__name__, str(problem)[:100])

    def sync(self):
        if self.atlas and self.mind:
            self.mind.sync("space", {f"{r['id']}:{r['changed']}": (words(r), r["title"], r["changed"]) for r in self.rows()})

    def near(self, text, most=8, least=.3):
        """Things that speak of the same, best first: by their name, then by meaning."""
        rows = {r["id"]: r for r in self.rows()}
        want = {w for w in re.findall(r"\w{3,}", text.lower())}
        score = lambda r: len(want & set(re.findall(r"\w{3,}", r["title"].lower()))) / max(1, len(set(re.findall(r"\w{3,}", r["title"].lower()))))
        by_name = sorted((r for r in rows.values() if score(r) >= .5), key=lambda r: -score(r))
        try:
            found = [f["key"].split(":")[0] for f in self.atlas.search([text], ["space"], most=most * 2, least=least)] if self.atlas and text.strip() else []
        except Exception:
            found = []
        return list({r["id"]: r for r in [*by_name, *(rows[k] for k in found if k in rows)]}.values())[:most]

    def connected(self, id):
        """[(the other, words on the connection)]"""
        names = {r["id"]: r["title"] for r in self.rows()}
        return [(names.get(other) or self.name_of(other), l["label"]) for l in self.links() if id in (l["a"], l["b"]) for other in [l["b"] if l["a"] == id else l["a"]]]

    def name_of(self, id):
        """Something he remembers, by its number."""
        kind, _, number = id.partition(" ")
        try:
            if kind == "memory":
                return next(r["body"] for r in self.mind.memories(all=True) if str(r["id"]) == number)
            if kind == "project":
                return next(p["name"] for p in self.mind.projects(all=True) if str(p["id"]) == number)
        except (StopIteration, AttributeError, Problem):
            pass
        return ""

    def recall(self, text):
        """What of it matters for a message, with what it hangs together with. Goals are always known by their name."""
        rows = self.near(text, 4, .36)
        out = [dict(what=r["kind"], says=words(r)[:420], **(dict(connected_with=[n + (f" ({l})" if l else "") for n, l in near if n][:6]) if (near := self.connected(r["id"])) else {})) for r in rows]
        goals = [words(r)[:110] for r in self.rows() if r["kind"] == "goal" and r["id"] not in {x["id"] for x in rows}][:5]
        return {k: v for k, v in dict(in_their_galaxy=out, their_goals=goals).items() if v}

    # --- the page asks

    @method
    def load(self):
        """Everything of theirs. What he remembers comes from app.web."""
        return dict(things=self.rows(), links=self.links(), places=self.places(), hidden=[i for i, in self.db.execute("SELECT id FROM hidden")], said=self.spoken(), undo=bool(self.db.execute("SELECT 1 FROM past LIMIT 1").fetchone()))

    @method(window=True)
    def pick(self, kind):
        """A file or folder they choose themselves. That is the permission for it."""
        if kind == "folder":
            paths = [QFileDialog.getExistingDirectory(self.window, "Choose a folder")]
        else:
            paths = QFileDialog.getOpenFileNames(self.window, "Choose", "", ASKED_FOR.get(kind, ASKED_FOR["document"]))[0]
        return [p for p in paths if p][:12]

    @method
    def file(self, path):
        """A thing made of a file: what it is, and what can be seen of it."""
        p = Path(path)
        if not p.exists():
            raise Problem(f"{p.name} is not there any more.")
        ending = p.suffix.lower()
        if p.is_dir():
            return dict(kind="folder", title=p.name or str(p), data=dict(path=str(p), entries=inside(p)))
        data = dict(path=str(p), name=p.name, size=p.stat().st_size)
        if ending in PICTURES:
            return dict(kind="image", title=p.stem, data=dict(data, src=small(p)))
        if ending in SOUNDS:
            return dict(kind="audio", title=p.stem, data=data)
        if ending in FILMS:
            return dict(kind="video", title=p.stem, data=data)
        if ending in (".csv", ".tsv"):
            import numbers_
            try:
                return dict(kind="chart", title=p.stem, data=dict(data, card=dict(numbers_.chart(p), type="chart")))
            except (Problem, ValueError, OSError):
                pass
        return dict(kind="document", title=p.name, data=dict(data, text=self.written(p)))

    def written(self, p):
        """The beginning of a text. Word and PDF files are read by the map, if they lie in a folder it knows."""
        raw = p.read_bytes()[:60000]
        if b"\0" not in raw[:3000]:
            for code in ("utf-8-sig", "cp1251"):
                try:
                    return raw.decode(code, "strict")[:6000]
                except UnicodeDecodeError:
                    continue
        try:
            found = next((f for f in self.atlas.search([p.name], most=6) if f["name"].lower() == p.name.lower()), None) if self.atlas else None
            return (found or {}).get("text", "")[:3000]
        except Exception:
            return ""

    def path_of(self, id):
        r = next(iter(self.rows([id])), None)
        path = Path(r["data"].get("path", "")) if r and r["data"].get("path") else None
        if not path or not path.exists():
            raise Problem("That file is not there any more.")
        return path

    @method
    def open(self, id):
        r = next(iter(self.rows([id])), None)
        if r and r["data"].get("url"):
            import webbrowser
            if not re.match(r"https?://", r["data"]["url"]):
                raise Problem("Only web addresses can be opened.")
            return webbrowser.open(r["data"]["url"])
        return maps.open_file(self.path_of(id))

    @method
    def sound(self, id):
        path = self.path_of(id)
        if path.suffix.lower() not in SOUNDS or path.stat().st_size > 40_000_000:
            raise Problem("That sound is too long to play here.", "It can be opened instead.")
        return f"data:audio/{SOUNDS[path.suffix.lower()]};base64," + base64.b64encode(path.read_bytes()).decode()

    @method
    def models(self, query):
        """3D things by a few words. All of them become real things in the space and no windows."""
        import assets3d
        return assets3d.search(query) if len(query.strip()) > 1 else []

    @method
    def model(self, asset):
        import assets3d
        assets3d.told = lambda **what: self.emit("asset", what)
        return assets3d.load(asset)

    @method
    def real(self, id):
        """A model that stood there as a window so far. When its file can be had, it becomes a real one."""
        import assets3d
        r = next(iter(self.rows([id])), None)
        if not r or r["kind"] != "model" or not r["data"].get("sketch"):
            return None
        if not assets3d.ready():
            assets3d.prepare()
        if assets3d.folder_of(r["data"]["sketch"]) is None:
            return None
        return self.change([dict(id=id, data=dict(asset="sf:" + r["data"]["sketch"], sketch=None))], quietly=True)[0]

    @method
    def thumb(self, url):
        import finds
        return finds.thumb(url)

    @method
    def pictures(self, query):
        import finds
        return (finds.photos(query, 8) or {}).get("items", [])

    @method
    def site(self, address):
        return site(address)

    @method
    def make(self, kind, request):
        """A chart or something to use, built by him from a wish."""
        import cards
        card = cards.make(dict(widget="tool").get(kind, kind), request)
        if not card:
            raise Problem("Nothing useful came of that.", "Try to say it in other words.")
        return dict(kind=kind, title=(card.get("title") or request)[:80], data=dict(card=card))

    def from_rooms(self):
        """What stood in the rooms of the old workspace comes along, each room as a group."""
        file = HOME / "rooms.json"
        if self.rows() or not file.exists():
            return
        try:
            for n, room in enumerate(json.loads(file.read_text(encoding="utf8"))):
                for t in room.get("things", []):
                    x, y, z, *rest = t["at"]
                    self.write(self.proper(dict(kind="model", title=t["name"], group=f"room{n}", data=dict(model=t["id"]), at=[x * 3 + n * 24, y * 3, z * 3 - 10, rest[0], rest[1], rest[2], rest[3] * 3])))
            self.db.commit()
        except (OSError, ValueError, KeyError, TypeError) as problem:
            print("Old rooms not taken over:", type(problem).__name__)


def inside(folder, most=40):
    """What lies in a folder, folders first."""
    try:
        found = sorted((p for p in folder.iterdir() if not p.name.startswith((".", "~$", "desktop.ini"))), key=lambda p: (not p.is_dir(), p.name.lower()))
        return [dict(name=p.name, folder=p.is_dir()) for p in found[:most]]
    except OSError:
        return []


def small(path, side=900):
    """A picture as large as it needs to be here."""
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage, QImageReader
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise Problem(f"{path.name} is not a picture that can be read.")
    if max(image.width(), image.height()) > side:
        image = image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    clear = image.hasAlphaChannel()
    (image if clear else image.convertToFormat(QImage.Format_RGB888)).save(out, "PNG" if clear else "JPG", -1 if clear else 84)
    return f"data:image/{'png' if clear else 'jpeg'};base64," + base64.b64encode(bytes(out.data())).decode()


def youtube(address):
    """The number of a video, or nothing."""
    u = urlparse(address)
    host = (u.hostname or "").removeprefix("www.").removeprefix("m.")
    found = u.path.strip("/") if host == "youtu.be" else parse_qs(u.query).get("v", [""])[0] or (u.path.split("/")[2] if re.match(r"/(shorts|embed|live)/", u.path) else "") if host in ("youtube.com", "music.youtube.com") else ""
    return found if re.fullmatch(r"[\w-]{11}", found) else ""


def site(address):
    """A website as a thing: its name, what it says about itself, and its picture. A video address becomes a video."""
    import web
    import research
    address = address.strip()
    if "://" not in address:
        address = "https://" + address
    url = web.address(address)        # refuses what is no public address
    if video := youtube(url):
        title = ""
        try:
            title = web.feed("https://www.youtube.com/oembed", url=f"https://www.youtube.com/watch?v={video}", format="json").json().get("title", "")
        except Exception:
            pass
        return dict(kind="video", title=title or "Video", data=dict(url=url, video=video))
    host = (urlparse(url).hostname or "").removeprefix("www.")
    title, about = host, ""
    try:
        got = web.feed(url)
        text = got.text[:400_000]
        tag = lambda *names: next((m[1] or m[2] for n in names if (m := re.search(rf'<meta[^>]+(?:name|property)=["\']{n}["\'][^>]+content=(?:"([^"]*)"|\'([^\']*)\')', text, re.I))), "")
        title = research.plain(tag("og:title") or (re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I) or ["", ""])[1]).strip()[:140] or host
        about = research.plain(tag("og:description", "description")).strip()[:400]
    except Exception:       # many sites open only in a browser, and the address is enough to go there
        pass
    return dict(kind="website", title=title, data=dict(url=url, host=host, about=about))
