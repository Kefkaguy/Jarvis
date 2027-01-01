"""Watches along, if the owner wants that: which window is in front, what in it is new, whether something went wrong, and whether what somebody is
waiting for has happened.

Looking is cheap and understanding is not. So a tiny picture is compared first, several times a second at most, and only when something changed and
came to rest again the words are read. They are compared with the words from before. What is new is measured against the meaning of trouble, and
only what comes near it is put to the model. Nothing is written to the disk: the last dozen changes stay in memory for some minutes.
"""
from collections import deque
from ctypes import wintypes as wt
import json
import re
import threading
import time
import conversation
import monitors
import presence
import reading
import screen
import sight

WIDE = 480
REST = 2.2              # seconds at least between two readings
# What trouble sounds like, from several sides. New words are compared with it by meaning, so neither their wording nor their language matters.
TROUBLE = ["an error occurred and it failed", "exception thrown, undefined, not defined", "could not be saved, the disk is full", "cannot be reached, no connection", "connection lost, timed out",
           "declined, rejected, access denied", "crashed and is not responding, stopped working", "not found, missing file", "invalid, incorrect, not allowed", "failed to load, unable to start",
           "possible infinite wait, timeout warning", "произошла ошибка, не удалось", "нет подключения, недоступно"]
CALM = ["saved, done, completed successfully", "menu, settings, view, help", "an article, a story, a list of things to read", "play, pause, next, volume", "a friend writes a message about the evening"]
NEAR = .25
WORRY = """new holds the words that just appeared in the window of a program. rest is what else can be read there. Did something go wrong for the person who uses it?
it_is: a failure: an action of theirs did not work, a program stopped, an error message or a failed build or test. a warning: it works, but something wants attention. ordinary: everything else, such as
text that only speaks about errors, such as an article, search results, a program's source, a log that runs well. people talking: they write to each other in a chat or a forum, also when they complain about a crash.
words: the message itself, copied exactly from new, without numbers of lines. means: in at most sixteen words what it means for them, from what stands there alone."""
HAPPENED = """A person asked to be told when something happens on their screen. wish says what. shown is what can be read in that window now, new is what appeared last, before is what stood there when they asked.
Has it happened? yes: shown says so. not yet: it is still going on, or nothing speaks of it. gone wrong: it failed or was cancelled and will not come by itself.
words: the words from shown that say it, copied exactly, empty when not yet."""
HAPPENED_SEEN = """A person asked to be told when something happens on their screen. wish says what. The picture is that window now. Has it happened? yes: it can be seen. not yet: it cannot. gone wrong: it can be
seen that it failed. words: what can be seen that says so, in at most ten words, empty when not yet."""
OFFER = """shown is what a person has on their screen, in program. project is what they work on, if it is known. Is there something their assistant Jarvis could do with exactly this that saves them real work? Jarvis
can explain, translate, sum up, look things up, show how something is done in this program step by step, press and type there, and remember things.
offers: at most two, most of the time none. label: two to five words on a button. request: the order to Jarvis as the person would say it, complete, with the names from the screen. Nothing trivial, nothing
about games while they are played, nothing private, and never something they are visibly doing already."""
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))


def ask(task, data, most=120, image=None, **fields):
    shape = dict(type="object", additionalProperties=False, required=list(fields), properties=fields)
    if image is None:
        return json.loads(conversation.turn(task, data, shape, max_tokens=most, temperature=0, passive=True, slot=3))
    return json.loads(conversation.chat([dict(role="system", content=task), dict(role="user", content=[screen.as_message(image, 1024), dict(type="text", text=json.dumps(data, ensure_ascii=False))])],
                                        shape, max_tokens=most, temperature=0, passive=True, slot=3))


def key(text):
    """The same words with another number or time in them are the same words."""
    return re.sub(r"[\W\d_]+", " ", text.lower()).strip()


def quoted(words, texts):
    """Whether these words really stand there."""
    want = key(words)
    return bool(want) and want in " ".join(key(t) for t in texts)


class Window:
    """One window that is watched."""

    def __init__(self, handle, name):
        self.handle, self.name = handle, name
        self.camera, self.raw, self.calm, self.read_at, self.moved = sight.Camera(handle, WIDE), None, 0, 0., True
        self.texts = {}         # key -> words, as they were read last
        self.since = time.monotonic()

    def look(self):
        """True when it changed and has come to rest, or keeps moving for so long that waiting is no use."""
        raw, image = self.camera.shoot()
        now = screen.fingerprint(image)
        if self.raw is None or not self.near(now, self.raw):
            self.raw, self.calm, self.moved = now, 0, True
        else:
            self.calm += 1
        return self.moved and (self.calm >= 2 or time.monotonic() - self.read_at > 9)

    @staticmethod
    def near(a, b):
        """A blinking cursor or a clock is no change."""
        return sum(abs(x - y) > 10 for x, y in zip(a, b)) < 12

    def read(self):
        """(all words now, those that were not there before)."""
        image, corner = screen.picture(self.handle) if self.handle == screen.user.GetForegroundWindow() else (sight.picture(self.handle), screen.bounds(self.handle)[:2])
        items = reading.read(self.handle, image, corner)
        first, old = not self.texts, self.texts
        self.texts = {k: i.text for i in items if "password" not in i.kind and len(k := key(i.text)) > 1}
        self.read_at, self.moved = time.monotonic(), False
        return list(self.texts.values()), [] if first else [t for k, t in self.texts.items() if k not in old]

    def close(self):
        self.camera.close()


class Eyes:
    def __init__(self, allowed, along, tell, alike, understanding=lambda: True, known=lambda: {}):
        """allowed(): may he look at all. along(): does he watch by himself. tell(kind, data) goes to the window's thread. alike(texts, to) compares meanings. understanding(): is the model
        free and awake enough for a small question. known(): the project, for offers."""
        self.allowed, self.along, self.tell, self.alike, self.understanding, self.known = allowed, along, tell, alike, understanding, known
        self.moments = deque(maxlen=12)
        self.wishes, self.windows, self.lock = [], {}, threading.RLock()
        self.told, self.offered, self.offers = {}, 0., []
        self.ids = 0
        self.go, self.stop = threading.Event(), threading.Event()
        threading.Thread(target=self.run, daemon=True, name="eyes").start()

    # --- what others ask of it

    def wake(self):
        self.go.set()

    def close(self):
        self.stop.set()
        self.go.set()

    def forget(self):
        with self.lock:
            self.moments.clear()
            self.wishes, self.told, self.offers = [], {}, []

    def wait_for(self, wish, handle, name, looks=False):
        """Remembers what somebody waits for, in the window that is in front now."""
        with self.lock:
            self.ids += 1
            one = dict(id=self.ids, wish=wish[:200], handle=handle, program=name, looks=looks, at=time.time(), asked=0., before=[], new=[], fresh=True)
            self.wishes = [*self.wishes, one][-5:]
        self.go.set()
        return one

    def never_mind(self, id=0):
        with self.lock:
            self.wishes = [w for w in self.wishes if id and w["id"] != id]
        return self.listed()

    def listed(self):
        return [dict(id=w["id"], wish=w["wish"], program=w["program"], at=w["at"]) for w in self.wishes]

    def context(self):
        """What changed on the screen in the last minutes, newest first."""
        now = time.monotonic()
        recent = [dict(seconds_ago=round(now - m["at"]), program=m["program"], appeared=m["new"][:6]) for m in reversed(self.moments) if now - m["at"] < 300][:4]
        return dict(changed_on_screen=recent) if recent else {}

    # --- the round

    def busy(self):
        return bool(self.allowed() and (self.along() or self.wishes))

    def run(self):
        while not self.stop.is_set():
            if not self.busy():
                self.leave()
                self.go.wait(30)
                self.go.clear()
                continue
            began = time.perf_counter()
            try:
                self.round()
            except Exception as problem:        # a window that closes meanwhile is no news
                print("Not seen:", type(problem).__name__, str(problem)[:90])
            # The longer a round took, the longer the pause: watching must not be felt. Somebody who waits for something is told sooner.
            self.stop.wait(max(.45, min(1.2 if self.wishes else 4., 8 * (time.perf_counter() - began))))

    def leave(self, but=()):
        for handle in [h for h in self.windows if h not in but]:
            self.windows.pop(handle).close()

    def round(self):
        wanted = {}
        away = presence.idle_seconds() > 150
        if self.along() and not away:
            handle, name = screen.front()
            if handle and not sight.private(handle, name):
                wanted[handle] = name
        for w in list(self.wishes):
            if not screen.user.IsWindow(wt.HWND(w["handle"])):
                self.never_mind(w["id"]) if len(self.wishes) > 1 else self.wishes.clear()
                self.tell("happened", dict(w, how="closed", words=""))
            elif sight.private(w["handle"], w["program"]):
                self.wishes.remove(w)
            elif not screen.user.IsIconic(wt.HWND(w["handle"])):
                wanted[w["handle"]] = w["program"]
        self.leave(wanted)
        for handle, name in wanted.items():
            if handle not in self.windows:
                self.windows[handle] = Window(handle, name)
                if self.offers:
                    self.offers = []
                    self.tell("offers", [])
            window = self.windows[handle]
            if window.look() and time.monotonic() - window.read_at > REST:
                texts, new = window.read()
                if new:
                    self.moments.append(dict(at=time.monotonic(), program=name, new=new[:20]))
                self.changed(window, texts, new)
            self.still(window)

    def changed(self, window, texts, new):
        for w in [w for w in self.wishes if w["handle"] == window.handle]:
            w["fresh"], w["new"] = True, [*w["new"], *new][-20:]
            w["before"] = w["before"] or texts[:25]
        if self.along() and new and len(new) < 40:
            self.trouble(window, texts, new)

    def still(self, window):
        """What is thought about while the window rests."""
        for w in [w for w in self.wishes if w["handle"] == window.handle and w["fresh"] and time.monotonic() - w["asked"] > (8 if w["looks"] else 4)]:
            w["asked"], w["fresh"] = time.monotonic(), False
            self.check(w, window)
        if self.along() and not self.offers and window.calm > 30 and time.monotonic() - window.since > 20 and time.monotonic() - self.offered > 240 and self.understanding() and presence.available():
            self.offered = time.monotonic()
            self.offer(window)

    def check(self, w, window):
        texts = list(window.texts.values())
        data = dict(wish=w["wish"], program=w["program"])
        how = ONE("not yet", "yes", "gone wrong")
        if w["looks"]:
            got = ask(HAPPENED_SEEN, data, 70, sight.picture(w["handle"]), words=TEXT(80), happened=how)
        else:
            got = ask(HAPPENED, dict(data, before=w["before"][:25], new=w["new"][-15:], shown=texts[:70]), 90, words=TEXT(120), happened=how)
            if got["happened"] != "not yet" and not quoted(got["words"], texts):        # he would only have wished it
                return
        if got["happened"] != "not yet":
            self.wishes = [x for x in self.wishes if x["id"] != w["id"]]
            self.tell("happened", dict(w, how=got["happened"], words=got["words"]))

    def trouble(self, window, texts, new):
        """New words that sound like trouble go to the model. The same message is told once in half an hour."""
        lines = [t for t in new if 6 <= len(t) <= 400 and time.monotonic() - self.told.get(key(t), -1e9) > 1800]
        if not lines:
            return
        near, calm = self.alike(lines, TROUBLE), self.alike(lines, CALM)
        odd = [t for t, n, c in zip(lines, near, calm) if n >= NEAR and n > c] if near and calm else []
        if not odd or not self.understanding():
            return
        for t in odd:
            self.told[key(t)] = time.monotonic()
        got = ask(WORRY, dict(program=window.name, new=odd[:8], rest=[t for t in texts if t not in odd][:30]), 130, words=TEXT(200), means=TEXT(120), it_is=ONE("ordinary", "people talking", "a warning", "a failure"))
        if got["it_is"] == "a failure" and quoted(got["words"], texts):
            self.told[key(got["words"])] = time.monotonic()
            self.tell("trouble", dict(program=window.name, handle=window.handle, words=got["words"], means=got["means"]))

    def offer(self, window):
        texts = list(window.texts.values())
        if sum(map(len, texts)) < 120:
            return
        got = ask(OFFER, dict(program=window.name, about=sight.about(window.name), project=self.known(), shown=texts[:60]), 150, offers=dict(type="array", maxItems=2, items=dict(
            type="object", additionalProperties=False, required=["label", "request"], properties=dict(label=TEXT(40, 3), request=TEXT(160, 8)))))
        self.offers = [dict(o, program=window.name) for o in got["offers"]]
        if self.offers:
            self.tell("offers", self.offers)
