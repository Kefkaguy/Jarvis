"""What the interface may ask of the running app. Each method is one thing a button or field does."""
from datetime import datetime
from pathlib import Path
import base64
import json
import re
import tempfile
import threading
import time
from PySide6.QtWidgets import QFileDialog
import conversation
import f5_voice
import access
import atlas
import finds
import learned
import library as lib
import memory
import mind
import components
import models3d
import permissions
import russian
import shell
import sound
from assets import HOME, PACKAGED
from files import Files, spawn
from you import Meeting
import you
from rpc import Problem, method

FLAGS = dict(speak=True, speak_typed=True, wake=True, overhear=True, checkin=True, stay=True, savechat=True, learn=False, awareness=True, look=True, diary=True, live=True, along=False, arrivals=True, flows=True, care=True, live_words=True,
             occasional=True, reminders=True, autocopy=False, tracking=False, projects=False, hotkey=False)
NUMBERS = dict(window=(8, 0, 30), minutes=(60, 5, 240), diary_hours=(2, 1, 12), voice_volume=(100, 20, 100))
LOOKS = dict(motion=(True, bool), core=("full", str), deeds=(True, bool), rail=(True, bool), chatlist=(True, bool), keep=(0, int), microphone=("", str), theme=("void", str), accent=("", str), orb=("closed", str), hud=(False, bool), hud_parts=("clock,next,task,pc,music,words", str), hud_screen=(0, int), keys=("{}", str), widgets=("", str),
             widget_way=("auto", str), opening=(True, bool), dock=(True, bool), dock_width=(460, int), studio=("", str))
WAYS = ("auto", "explain", "guide", "do")
UPLOADS = Path(tempfile.gettempdir()) / "jarvis-files"


class Desk(Files, Meeting):
    def __init__(self, app):
        super().__init__(app)
        self.a = app

    # --- talking

    @method(window=True)
    def submit(self, text):
        return self.a.typed_in(text)

    @method(window=True)
    def fresh(self):
        """A new conversation on the command page and for the voice."""
        self.a.interrupt()
        self.a.new_thread()
        self.a.volume()

    @method(window=True)
    def carry_on(self, chat):
        """What is said next belongs to this conversation."""
        self.a.chats.write("update chats set used=? where id=?", time.time(), chat)
        self.a.thread, self.a.opener = chat, None
        self.a.prefs.setValue("ui/thread", chat)

    @method(window=True)
    def interrupt(self):
        self.a.interrupt()
        self.a.volume()
        self.a.status = "Jarvis"

    @method(window=True)
    def read(self, text):
        words = sound.readable(text)[:6000]
        if not words:
            raise Problem("There is nothing to read aloud here.")
        self.a.interrupt()
        self.a.say(words, self.a.turn, aloud=True, shown=False)

    @method(window=True)
    def action(self, key, arg=""):
        self.a.surface.action(key, arg)

    # --- settings

    @method(window=True)
    def prefs(self):
        p = self.a.prefs
        out = {k: p.value("brain/" + k, v, type=bool) for k, v in FLAGS.items()}
        out |= {k: p.value("brain/" + k, v[0], type=int) for k, v in NUMBERS.items()}
        out |= {k: p.value("ui/" + k, v, type=kind) for k, (v, kind) in LOOKS.items()}
        return dict(out, way=self.a.beside.way(), memory=memory.mode(), startup=shell.starts_with_windows(), parallel=self.a.models.options()["parallel"], microphones=self.a.microphones())

    @method(window=True)
    def displays(self, to=None):
        """All screens, and the window on another one when asked."""
        if to is not None:
            self.a.companion.next_screen(None if to < 0 else to)
        return self.a.companion.screens()

    @method(window=True)
    def compact(self, on=None):
        self.a.companion.compact(on)

    @method(window=True)
    def set(self, key, value):
        a = self.a
        if key == "startup":
            shell.start_with_windows(bool(value))
        elif key == "memory":
            memory.choose(value)
            threading.Thread(target=self.rest_anew, daemon=True).start()
        elif key == "parallel":
            a.models.choose(parallel=int(value))
        elif key == "wake":
            a.prefs.setValue("brain/wake", bool(value))
            if bool(value) != bool(a.ear and not a.ear.once):
                a.toggle_mic()
        elif key == "way":
            a.prefs.setValue("brain/way", value if value in WAYS else "auto")
        elif key in FLAGS:
            a.prefs.setValue("brain/" + key, bool(value))
            if key in ("along", "look"):
                a.beside.eyes.wake()
        elif key in NUMBERS:
            _, low, high = NUMBERS[key]
            a.prefs.setValue("brain/" + key, max(low, min(high, int(value))))
        elif key in LOOKS:
            a.prefs.setValue("ui/" + key, LOOKS[key][1](value))
        else:
            raise Problem("Unknown setting")
        a.prefs.sync()
        if key in ("hotkey", "keys"):
            lost = a.hotkey()
            if lost:
                raise Problem(f"{', '.join(k.replace('+', ' + ') for k in lost)} is used by another program, or is no shortcut for all programs.", "Take one with Ctrl, Alt or the Windows key in it.")
        if key in ("orb", "hud", "hud_parts", "hud_screen", "accent"):
            if key == "hud_screen" and a.companion.hud:
                a.companion.place("hud", a.companion.hud)
            a.companion.settle()
        if key in ("learn", "tracking", "projects", "reminders", "awareness", "minutes"):
            a.brain.call("settings")
            if key == "awareness":
                a.presence.reset()
            a.listen_context = None
            a.sample()
        if key == "microphone" and a.ear and not a.ear.once:
            a.set_wake(False, once=True)
            a.set_wake(True)
        if key == "rail":
            a.place_video()
        if key == "keep":
            a.chats.tidy()
        return self.prefs()

    @staticmethod
    def rest_anew():
        """The model servers read the setting when they start, so they are let go once nobody uses them."""
        import ears
        import pointer
        with conversation.session():
            conversation.shut()
        ears.shut()
        pointer.shut()

    # --- tasks, automations, workspaces

    @method
    def tasks(self):
        return self.a.chores.page()

    @method
    def task(self, id, how, words=""):
        """pause, resume, cancel, now, remove, answer"""
        jobs = self.a.chores.jobs
        if how == "answer":
            jobs.answer(id, words)
        elif how in ("pause", "resume", "cancel", "now", "remove"):
            getattr(jobs, how)(id)
        elif how == "clear":
            jobs.clear()
        else:
            raise Problem("Unknown order")
        return self.a.chores.page()

    @method
    def task_new(self, request):
        if len(request.strip()) < 4:
            raise Problem("What shall he do?")
        self.a.chores.jobs.add(request.strip(), chat=self.a.thread)
        return self.a.chores.page()

    @method
    def take_back(self, batch=""):
        import undo
        done, stays = undo.undo(batch)
        return dict(done=done, stays=stays, **self.a.chores.page())

    @method
    def flow(self, data=None, id="", drop=False, run=False, text=""):
        """One automation: kept from the editor or a sentence, switched, tried or removed."""
        import flows
        if text:
            flows.make(text)
        elif drop:
            flows.drop(id)
        elif run:
            f = next((f for f in flows.load() if f["id"] == id), None)
            if f:
                self.a.chores.flows.fire(f, by_hand=True)
        else:
            flows.put(data)
        return self.a.chores.page()

    @method
    def workspace(self, name, how="open"):
        import workspaces
        if how == "save":
            workspaces.save(name)
        elif how == "drop":
            workspaces.drop(name)
        else:
            space, came, lost = workspaces.restore(name)
            return dict(came=came, lost=lost, **self.a.chores.page())
        return self.a.chores.page()

    # --- what he sees

    @method
    def screens(self):
        """For the settings: the screens, what he waits for, and the programs he keeps out of."""
        import apps
        import monitors
        hidden = monitors.hidden()
        names = {h["name"].lower() for h in hidden}
        running = list({app["name"]: dict(name=app["name"], exe=app.get("exe", "")) for _, app in apps.windows()}.values())
        return dict(screens=[dict(name=m["name"], size=f"{m['right'] - m['left']} x {m['bottom'] - m['top']}") for m in monitors.listed()], wishes=self.a.beside.eyes.listed(), offers=self.a.beside.eyes.offers,
                    hidden=hidden, open=[r for r in running if r["name"].lower() not in names])

    @method
    def keep_out(self, name, exe="", on=True):
        import monitors
        monitors.hide(name, exe, on)
        self.a.sight.last = None
        return self.screens()

    @method
    def never_mind(self, id=0):
        self.a.beside.eyes.never_mind(id)
        return self.screens()

    @method
    def installed(self):
        """Every program on this PC, for choosing one to keep out of."""
        import apps
        return sorted({app["name"]: dict(name=app["name"], exe=app.get("exe", "")) for app in apps.running() + apps.installed()}.values(), key=lambda a: a["name"].lower())

    # --- the names he listens to

    @method
    def names(self):
        import called
        return called.load()

    @method
    def name_add(self, text):
        return self.a.name_add(text)

    @method
    def name_set(self, text, on=True, drop=False):
        import called
        rows = called.drop(text) if drop else called.choose(text, on)
        self.a.view.bridge.later(self.a.listen_anew)
        return rows

    @method
    def permissions(self):
        return permissions.listed()

    @method
    def permit(self, id, value):
        return permissions.choose(id, value)

    @method
    def voices(self):
        now = russian.chosen()
        return dict(english="Your licensed Jarvis voice" if f5_voice.available() else "The British voice made for Jarvis",
                    russian=[dict(key=k, name=v[0], chosen=k == now) for k, v in russian.VOICES.items()])

    @method(window=True)
    def voice(self, key):
        self.a.surface.action("russianVoice", key)
        return self.voices()

    @method(window=True)
    def sample(self, language):
        self.a.interrupt()
        self.a.say("Good evening, sir. All systems are online." if language == "English"
                   else "Добрый вечер, сэр. Все системы работают.", self.a.turn, aloud=True)

    # --- memory

    @method
    def remember(self, kind, body, minutes=0):
        if kind not in ("name", "note", "alarm") or not body.strip():
            raise Problem("There is nothing to remember.")
        self.a.brain.call("save", kind=kind, body=body.strip()[:50 if kind == "name" else 600], minutes=max(0, min(525600, int(minutes))), source="told")
        self.refreshed()

    @method
    def rewrite(self, id, body):
        """Their own words instead of his. Kind and project stay, and what stood there is kept as what was before."""
        old = next((r for r in self.a.mind.memories(all=True) if r["id"] == id), {})
        new = self.a.brain.call("save", kind=old.get("kind", "note"), body=body.strip()[:600], source="told", project=old.get("project", 0))["id"]
        self.a.brain.call("mend", id=id, how="replaced", next=new)
        self.refreshed()

    @method
    def mind(self, all=False):
        """Everything the memory page shows."""
        m = self.a.mind
        rows = m.memories(all=True)
        tasks = [r for r in rows if r["kind"] == "open" and r["state"] in mind.LIVING]
        # “The inventory works”, and two projects have one: these are the ones it can mean.
        choices = {r["id"]: [t["id"] for t in m.can_mean(r["body"], tasks)] for r in rows if r["kind"] == "open" and r["state"] == "doubt"}
        return dict(choices=choices, recent=[p["id"] for p in m.recent()], memories=rows if all else [r for r in rows if r["state"] in mind.LIVING], projects=m.projects(), days=self.a.brain.call("days", most=60)["days"], now=m.now, folders=self.a.atlas.folders(), index=self.a.atlas.ask("state"),
                    follows=self.a.enabled("tracking") and self.a.enabled("projects"), usual=atlas.usual())

    @method
    def mend(self, id, how, project=0, kind="", next=0):
        own = next((r for r in self.a.mind.memories(all=True) if r["id"] == id), {}) if how == "forget" else {}
        if own.get("kind") == "manner" and own["source"] == "seen" and own["state"] == "":
            self.a.brain.call("mend", id=id, how="over")       # he remembers that this was thrown out, or he would notice it again next week
        elif how == "forget":
            self.a.brain.call("forget", id=id)
        else:
            self.a.brain.call("mend", id=id, how=how, project=project, kind=kind, next=next)
        self.refreshed()

    @method
    def task_keep(self, body, project=0):
        """A task for the board."""
        if not body.strip():
            raise Problem("What is to be done?")
        self.a.brain.call("save", kind="open", body=body.strip()[:300], source="told", project=int(project))
        self.refreshed()

    @method
    def web(self):
        """Everything he knows as points, and what connects them: a common project, and a near meaning."""
        m, nodes, edges = self.a.mind, [], []
        rows = [r for r in m.memories(all=True) if r["state"] in mind.LIVING and r["kind"] != "manner"]
        m.near("sync", rows, most=1)       # lays down what is new, so that it has a place as well
        for p in m.projects():
            nodes.append(dict(id=f"project {p['id']}", kind="project", name=p["name"], text=p["about"] or p["name"], at=p["last"], sub="Project"))
        known = {n["id"] for n in nodes}
        for r in rows[:400]:
            nodes.append(dict(id=f"memory {r['id']}", kind="memory", name=r["body"][:60], text=r["body"], at=r["at"], sub={"open": "To finish", "decision": "Decided", "goal": "Aim", "like": "Likes"}.get(r["kind"], "About you")))
            if f"project {r['project']}" in known:
                edges.append([f"memory {r['id']}", f"project {r['project']}", 1.])
        for d in self.a.brain.call("days", most=40)["days"]:
            nodes.append(dict(id=f"day {d['id']}", kind="day", name=f"{datetime.fromtimestamp(d['at']):%d %B}", text=d["body"], at=d["at"], sub="Day"))
        for c in self.a.chats.list()[:60]:
            nodes.append(dict(id=f"talk {c['id']}", kind="talk", name=c["title"], text=c["last"] or c["title"], at=c["used"], sub="Conversation"))
        have = {n["id"] for n in nodes}
        edges += [e for e in self.a.atlas.ask("web", sources=["memory", "day", "project", "talk"], least=.42, most=3)["edges"] if e[0] in have and e[1] in have]
        return dict(nodes=nodes, edges=edges)

    @method
    def studio(self, name="", things=None, drop=False):
        """The rooms of the 3D workspace."""
        file = HOME / "rooms.json"
        try:
            rows = [r for r in json.loads(file.read_text(encoding="utf8")) if r.get("name")]
        except (OSError, ValueError, AttributeError, TypeError):
            rows = []
        if name.strip():
            rows = [r for r in rows if r["name"] != name.strip()]
            if not drop:
                good = [dict(id=str(t["id"])[:80], name=str(t["name"])[:80], at=[float(x) for x in t["at"]][:9]) for t in (things or [])[:60] if len(t.get("at", [])) == 9]
                rows.insert(0, dict(name=name.strip()[:40], things=good))
            components.write(file, rows[:40])
        return rows

    @method
    def chart_file(self, id):
        import numbers_
        return numbers_.chart(self.a.atlas.file(id))

    @method
    def project(self, id=0, how="", name="", about="", folder=None, state=None):
        more = {k: v for k, v in dict(folder=folder, state=state).items() if v is not None}
        if name.strip():
            more["name"] = name.strip()[:60]
        if not id and not name.strip():
            raise Problem("A project needs a name.")
        self.a.brain.call("project", id=id, how=how, about=about.strip()[:300], source="told", **more)
        self.refreshed()

    @method
    def project_open(self, id):
        """What he knows about one project, and the files of its last days."""
        m = self.a.mind
        p = next((p for p in m.projects() if p["id"] == id), None)
        if not p:
            raise Problem("This project is no longer there.")
        files = [f for f in self.a.atlas.ask("touched", since=int(p["last"] - 21 * 86400))["files"] if p["folder"] and mind.inside(f["folder"], p["folder"])][:12]
        return dict(p, memories=m.memories(all=True, project=id), files=files)

    @method
    def today(self):
        """The diary of today, written now."""
        text = self.a.mind.summarise(datetime.now().date())
        if not text:
            raise Problem("There is not enough to write about yet.", "Work a little, or talk with me.")
        return text

    # --- files

    @method
    def folders(self, paths=None):
        if paths is not None:
            self.a.atlas.allow(paths)
        return dict(folders=self.a.atlas.folders(), index=self.a.atlas.ask("state"), whole=access.whole())

    @method
    def access(self, answers):
        """The one question on its own, for those who knew him before he asked it, and from Settings."""
        kept = {k: answers.get(k) for k in ("access", "places", "changes") if answers.get(k)}
        data = you.load()
        you.store(dict(data, answers={**{k: v for k, v in data.get("answers", {}).items() if k not in ("access", "places", "changes")}, **kept}, asked_access=True, opened=True))
        access.chosen(kept)
        return self.folders()

    @method
    def everything(self):
        """All disks of this PC, without what belongs to Windows."""
        self.a.atlas.allow(access.everything())
        return self.folders()

    @method
    def look(self, about=(), kinds=(), time="any", folder="", like=""):
        import finder
        return finder.look(list(about), list(kinds), time, folder, str(like or ""))

    @method
    def find(self, request):
        import finder
        return finder.find(request)

    @method
    def search(self, text, sources=("memory", "talk", "day", "project", "file")):
        """One search over everything he knows."""
        return self.a.atlas.search([text], list(sources), most=30)

    @method
    def filemap(self, hits=(), inside="", wide=2., closed=False):
        return self.a.atlas.ask("map", hits=[int(h) for h in hits], inside=inside, wide=wide, closed=bool(closed))

    @method
    def file_open(self, id, show=False):
        path = self.a.atlas.file(id)
        return atlas.show(path) if show else atlas.open_file(path)

    @method
    def thumb(self, id):
        return atlas.thumb(self.a.atlas.file(id))

    @method
    def habits(self):
        return [dict(h, does=learned.order(h), shown=learned.to_you(learned.situations(h)), asks=learned.to_you(h["varies"])) for h in learned.load()]

    @method
    def habit(self, id, when="", does="", varies="", drop=False):
        learned.drop(id) if drop else learned.change(id, when, does, varies)
        return self.habits()

    @method
    def assign(self, exe, activity):
        s = self.a.surface
        name = s.names.get(exe, exe).lower()
        if exe not in s.assigned and name in s.assigned:
            self.a.brain.call("assign", exe=name, activity="")
        self.a.brain.call("assign", exe=exe, activity=activity.strip()[:60])
        self.refreshed()

    @method(window=True)
    def wipe(self, what):
        a = self.a
        if what == "all":
            a.forget_all()
        elif what in ("activity", "music", "notes", "chat", "projects"):
            a.brain.call("wipe", what=what)
            if what == "music":
                lib.clear_learning(a.listener)
            elif what == "activity":
                a.presence.reset()
            elif what == "chat":
                a.new_thread()
                a.chats.write("delete from chats where spoken=1")
        else:
            raise Problem("Unknown kind of memory")
        a.surface.update()

    @method(window=True)
    def family(self, on=None):
        """Whether the song that is playing may be played in family mode."""
        track = self.a.curr
        if not track:
            return dict(track="", on=False, active=False)
        if on is not None:
            self.a.brain.call("approve", track=track, value=bool(on))
            self.a.enforce_family()
        now = self.a.brain.call("family")
        return dict(track=track["title"], on=track["id"] in now["ids"], active=now["on"])

    @method
    def taste(self):
        """What the library says about the listener."""
        import taste
        return dict(taste.profile(self.a.listener), busy=self.a.tasting, done=self.a.tasted[0], whole=self.a.tasted[1])

    @method
    def music_size(self):
        return lib.size()

    @method
    def music_wipe(self):
        self.a.erase_music()
        self.refreshed()
        return True

    # --- 3D models

    @method(window=True)
    def scene(self):
        """The viewer is large, so the page gets it with the first model."""
        if not getattr(self, "viewer", False):
            self.a.view.page().runJavaScript((Path(__file__).parent / "ui/scene.js").read_text(encoding="utf8"))
            self.viewer = True
        return True

    @method
    def model3d(self, id):
        return models3d.load(id)

    def met(self):
        you.apply(self.a.brain.call, self.a.agenda)
        you.open_up()
        self.refreshed()

    @method
    def photo(self, id):
        return finds.photo(id)

    @method
    def models3d(self):
        return models3d.listed()

    @method
    def card3d(self, id):
        return models3d.card(id)

    @method
    def keep(self, id, data):
        return self.a.chats.keep_tool(id, data)

    @method(window=True)
    def mood(self, mood):
        self.a.play_mood(mood[:80])

    def refreshed(self):
        self.a.view.bridge.later(self.a.surface.update)

    @method(window=True)
    def export(self):
        """Everything Jarvis knows about the owner, in one readable file."""
        a = self.a
        vault, profile = a.brain.call("library"), a.brain.call("context", learn=False)
        chats = [a.chats.open(c["id"]) for c in a.chats.list(limit=10000)]
        data = dict(profile=profile, habits=learned.load(), memory=vault, knowledge=a.mind.memories(all=True), projects=a.mind.projects(), days=a.brain.call("days", most=400)["days"], conversations=chats, calendar=a.agenda.rows("select * from events"), to_do=a.agenda.rows("select * from tasks"), votes=[dict(v) for v in lib.preferences(a.listener)])
        return self.save("Jarvis export.json", json.dumps(data, indent=1, ensure_ascii=False, default=str))

    # --- files for conversations

    @method(window=True)
    def files(self):
        import chats
        kinds = " ".join("*" + k for k in [*chats.PICTURES, *sorted(chats.TEXTS)])
        paths, _ = QFileDialog.getOpenFileNames(self.w, "Add files or pictures", "", f"Text, code and pictures ({kinds})")
        return [self.about(Path(p)) for p in paths[:6]]

    @method
    def receive(self, name, data):
        """A dropped file arrives as bytes, because the page never sees where it lies."""
        UPLOADS.mkdir(exist_ok=True)
        safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", Path(name).name)[-100:] or "file"
        path = Path(tempfile.mkdtemp(dir=UPLOADS)) / safe
        path.write_bytes(base64.b64decode(data, validate=True))
        return self.about(path)

    @staticmethod
    def about(path):
        import chats
        return dict(path=str(path), name=path.name, size=path.stat().st_size, kind="picture" if path.suffix.lower() in chats.PICTURES else "text")

    # --- the launcher

    @method
    def launcher(self):
        spawn("launcher.py", "--manage")

    @method(window=True)
    def restore(self, name):
        """The files are in use here, so the launcher does it after Jarvis has left."""
        spawn("launcher.py", "--restore", name, *(["--app"] if PACKAGED else []))
        self.a.quit_app()
