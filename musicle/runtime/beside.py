"""Sitting beside the person: explains what is on the screen, shows how something is done, tells when something has happened, and speaks up when
something went wrong. This part only connects: eyes.py watches, guide.py thinks, overlay.py draws, agent.py does.
"""
import json
import time
from PySide6.QtCore import QTimer
import conversation
import guide
import monitors
import presence
import reading
import screen
import sight
from eyes import ONE, TEXT, Eyes
from overlay import Overlay, Panel
from rpc import Problem

FITS = """A person wants to know how to do goal. program and title are the window in front of them. Can it be shown on their PC, step by step?
here: in this program. elsewhere: on this PC, but in another program or in Windows itself. no: it is not done by clicking in a program, such as cooking, or it is knowledge, such as how a line of code is written."""
READY = """A person wants to be told when something happens on their screen. wish is what they said, program the window in front of them.
seen_by: words: some text there will say it, such as a finished download, a message, a number. looks: only the picture changes, such as a colour, a person who comes in, a light.
say: what Jarvis shall say to them when it has happened, one short sentence in the language of wish, with “sir”, or “сэр” in Russian."""
WHERE = """A person asks about what is on their screens. Which one do they mean? The front window, unless question names another screen or something that can only be there."""
SORRY = dict(en=dict(off="Looking at your screen is switched off, sir.", private="That window is private, sir. I do not look at it.", none="There is no window in front, sir.",
                     show="I shall show you, sir.", watch="I shall keep an eye on it, sir.", closed="The window I was watching was closed, sir.",
                     stuck="I am stuck there, sir. Shall I try it myself?", failed="I lost the thread there, sir."),
             ru=dict(off="Смотреть на экран мне сейчас нельзя, сэр.", private="Это личное окно, сэр. Туда я не смотрю.", none="Впереди нет ни одного окна, сэр.",
                     show="Сейчас покажу, сэр.", watch="Я прослежу, сэр.", closed="Окно, за которым я следил, закрыли, сэр.",
                     stuck="Я застрял, сэр. Сделать это самому?", failed="Тут я сбился, сэр."))


class Notice(Panel):
    """A few words in the corner with something to choose. It goes by itself."""
    BUTTONS = (("explain", "Explain"), ("fix", "Show me the fix"), ("stop", "Dismiss"))


class Beside:
    def __init__(self, app):
        self.app = app
        self.overlay = Overlay(self.gone)
        self.guide = guide.Guide(app.agent.take, app.agent.locate, lambda *a: self.ui(self.step, *a), lambda text: self.ui(self.aloud, text), lambda *a: self.ui(self.ended, *a))
        self.notice, self.worry, self.woken = None, None, 0.
        self.eyes = Eyes(app.sight.allowed, lambda: app.prefs.value("brain/along", False, type=bool) and not app.agent.waiting, lambda kind, data: self.ui(getattr(self, kind), data),
                         lambda texts, to: app.atlas.ask("alike", texts=texts, to=to)["near"], self.understanding, self.project)

    def ui(self, fn, *args):
        """From any thread to the window's."""
        if self.app.running:
            self.app.signal.emit(lambda: fn(*args))

    def way(self):
        way = self.app.prefs.value("brain/way", "auto", type=str)
        return way if way in guide.WAYS else "auto"

    def understanding(self):
        """A small question is fine while the model is awake and free. A sleeping one is woken at most every five minutes."""
        if not self.app.at_rest():
            return False
        if self.app.model_awake():
            return True
        if time.monotonic() - self.woken < 300:
            return False
        self.woken = time.monotonic()
        return True

    def project(self):
        m = self.app.mind
        return next((f"{p['name']}: {p['about']}" for p in m.projects() if p["id"] == m.now), "") if m.now else ""

    def close(self):
        self.eyes.close()
        self.guide.stop("new")
        self.overlay.clear("new")
        self.overlay.quiet()
        if self.notice:
            self.notice.hide()

    def forget(self):
        self.eyes.forget()

    # --- what was asked for. Runs on a worker and returns what he says

    def front(self, text):
        """(handle, program, "") or what he says instead."""
        words = SORRY["ru" if conversation.script(text) == "Russian" else "en"]
        if not self.app.sight.allowed():
            return None, "", words["off"]
        handle, name = screen.front()
        if not handle:
            return None, "", words["none"]
        return (None, "", words["private"]) if sight.private(handle, name) else (handle, name, "")

    def small(self, task, data, **fields):
        return json.loads(conversation.turn(task, data, dict(type="object", additionalProperties=False, required=list(fields), properties=fields), max_tokens=70, temperature=0, slot=3))

    def fits(self, goal):
        """Whether “how do I…” is something that can be shown here at all. Cooking is not."""
        handle, name, _ = self.front(goal)
        try:
            return self.small(FITS, dict(goal=goal[:300], program=name, title=sight.title(handle)[:120] if handle else ""), it_can_be_shown=ONE("here", "elsewhere", "no"))["it_can_be_shown"] != "no"
        except (ValueError, KeyError):
            return False

    def handle(self, kind, text, show):
        words = SORRY["ru" if conversation.script(text) == "Russian" else "en"]
        say = lambda reply, **more: dict(dict(reply=reply, follow=False, music=None, did=more.pop("did", "")), **more)
        handle, name, trouble = self.front(text)
        if trouble:
            return say(trouble)
        if kind == "explain":
            show("Looking at your screen")
            handle, name = self.meant(text, handle, name)
            if sight.private(handle, name):
                return say(words["private"])
            reply, marks = guide.explain(text, handle, name, self.app.agent.take, reading.selected(handle), self.project())
            self.ui(self.mark, marks, handle, max(9., 3.2 * len(marks) + .06 * len(reply)))
            return say(reply, follow=True, did=f"explained what is on the screen in {name}")
        if kind == "watch_for":
            ready = self.small(READY, dict(wish=text[:300], program=name), seen_by=ONE("words", "looks"), say=TEXT(120, 4))
            wish = self.eyes.wait_for(text, handle, name, ready["seen_by"] == "looks")
            wish["say"] = ready["say"]
            self.ui(self.wishes)
            return say(words["watch"], did=f"watches {name} for: {text[:120]}")
        # kind == "guide"
        if self.way() == "explain":
            show("Looking at your screen")
            reply, marks = guide.explain(text, handle, name, self.app.agent.take, reading.selected(handle), self.project())
            self.ui(self.mark, marks, handle, 14.)
            return say(reply, follow=True, did=f"explained how it is done in {name}")
        self.ui(self.begin, text, handle, name)
        return say(words["show"], did=f"shows step by step how to: {text[:120]}")

    def meant(self, text, handle, name):
        """With several screens the question may be about another one."""
        screens = [m for m in monitors.overview() if m["handle"]]
        if len(screens) < 2:
            return handle, name
        names = {m["name"]: m["handle"] for m in screens}
        try:
            where = self.small(WHERE, dict(question=text[:300], screens={m["name"]: m["windows"][:2] for m in screens}), screen=ONE("the front window", *names))["screen"]
        except (ValueError, KeyError):
            return handle, name
        if where not in names:
            return handle, name
        import apps
        return names[where], next((app["name"] for h, app in apps.windows() if h == names[where]), name)

    def heard(self, text):
        """What is said while a guide runs. True when it was about the guide, a goal when he shall do it himself, False when it was something else."""
        if not self.guide.active():
            return False
        what = self.guide.heard(text)
        if what == "goes on":
            self.guide.went()
        elif what == "cannot find it":
            self.guide.went("hindered", text[:160])
        elif what == "stop":
            self.ui(self.guide.stop, "asked")
        elif what == "do it":
            return self.take_over()
        return what != "something else"

    def take_over(self):
        """(goal, steps so far) for the worker, and the guide ends."""
        job = self.guide.job
        if not job:
            return False
        self.guide.stop("new")
        self.ui(self.tidy)
        return job["goal"] + (". Done already: " + " ".join(job["done"][-8:]) if job["done"] else "")

    # --- the window's thread

    def mark(self, marks, handle, seconds):
        if handle and marks:
            self.app.make_way(handle)
        self.overlay.show(marks, handle, seconds)

    def begin(self, goal, handle, name):
        self.app.make_way(handle)
        QTimer.singleShot(350, lambda: self.guide.start(goal, handle, name))

    def step(self, marks, handle, text, count, busy):
        if not self.guide.active():
            return
        box = marks[0]["box"] if marks else None
        self.overlay.show(marks, handle, 0, dim=True) if marks else self.overlay.clear("new")
        self.overlay.tell(text, count, self.pressed, box, busy)

    def pressed(self, key):
        if key == "next":
            self.guide.went()
        elif key == "stop":
            self.guide.stop("asked")
        elif key == "do" and (goal := self.take_over()):
            self.app.take_over(goal)

    def gone(self, why):
        """The marks went away. Clicked means the step is done, Escape ends everything."""
        if self.guide.active():
            if why == "clicked":
                self.guide.went()
            elif why == "escape":
                self.guide.stop("asked")

    def tidy(self):
        self.overlay.clear("new")
        self.overlay.quiet()

    def ended(self, why, goal, done, text=""):
        self.tidy()
        words = SORRY["ru" if conversation.script(goal) == "Russian" else "en"]
        if why == "finished":
            self.aloud(text)
        elif why in ("stuck", "failed"):
            self.aloud(words[why])
        if why in ("finished", "stuck", "failed"):
            self.app.told_later(text or words[why], f"guided them through: {goal[:120]}")

    def aloud(self, text, tries=0):
        """Said as soon as he is not saying something else."""
        a = self.app
        if a.speaking or a.rendering or a.capturing or a.waiting:
            if tries < 40:
                QTimer.singleShot(150, lambda: self.aloud(text, tries + 1))
            return
        if text:
            a.say(text, a.turn, shown=False)

    # --- what the eyes saw

    def trouble(self, data):
        if not presence.available() or self.guide.active() or self.app.capturing:
            return
        self.worry = data
        self.tell(f"{data['program']}: “{data['words'][:150]}”\n{data['means']}", self.react)
        self.app.view.bridge.emit("trouble", dict(program=data["program"], words=data["words"], means=data["means"]))

    def tell(self, text, chosen, seconds=16):
        if not self.notice:
            self.notice = Notice()
            self.notice.chosen.connect(lambda key: self.chosen(key))
            self.passing = QTimer()
            self.passing.setSingleShot(True)
            self.passing.timeout.connect(lambda: self.notice.hide())
        self.chosen = chosen
        self.notice.tell(text, 0)
        from PySide6.QtGui import QGuiApplication
        room = QGuiApplication.primaryScreen().availableGeometry()
        self.notice.move(room.right() - self.notice.width() - 22, room.bottom() - self.notice.height() - 22)
        self.notice.show()
        self.passing.start(seconds * 1000)

    def react(self, key):
        self.notice.hide()
        if key == "stop" or not self.worry:
            return
        w, words = self.worry, self.worry["words"][:200]
        self.app.ask_for("explain" if key == "explain" else "guide", f"Explain this error in {w['program']}: “{words}”" if key == "explain" else f"Fix this error in {w['program']}: “{words}”")

    def happened(self, w):
        how = w["how"]
        ru = conversation.script(w["wish"]) == "Russian"
        text = SORRY["ru" if ru else "en"]["closed"] if how == "closed" else w.get("say", "") if how == "yes" else (f"Что-то пошло не так, сэр: “{w['words']}”" if ru else f"Something went wrong there, sir: “{w['words']}”")
        self.wishes()
        self.app.view.bridge.emit("say", dict(title=text, text=w["program"], bad=how == "gone wrong"))
        if self.app.tray:
            self.app.tray.showMessage("Jarvis", text)
        self.app.told_later(text, f"had watched {w['program']} for: {w['wish'][:120]}")
        self.aloud(text)

    def offers(self, offers):
        self.app.view.bridge.emit("offers", offers)

    def wishes(self):
        self.app.view.bridge.emit("wishes", self.eyes.listed())
