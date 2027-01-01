"""The page's view of the running app: its state several times a second, its memory, music and models as rows."""
from pathlib import Path
import json
import re
import time
import threading
from conversation import infer
import apps
import localai
import sight
import you
import russian
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QFileDialog
import library as lib
import playlist_import as playlists


class Surface(QObject):
    library = Signal(str)
    setup = Signal(str)
    suggested = Signal(str)
    executable = Signal(str)
    importing = Signal(str)
    inventory = Signal(str)
    catalog = Signal(str)
    paths = Signal(str)
    state = Signal(str)

    def __init__(self, app, view):
        super().__init__(app)
        self.app = app
        self.view = view
        for name in ("library", "setup", "suggested", "importing", "inventory", "catalog", "paths", "state"):
            # These already are JSON, so they are wrapped rather than read and written again.
            getattr(self, name).connect(lambda raw, name=name: view.bridge.event.emit('{"type":"' + name + '","data":' + raw + "}"))
        self.executable.connect(lambda name: view.bridge.emit("executable", name))
        self.catalog_key = ""
        self.rows = []
        self.request = 0
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.load_catalog)
        self.memory_pending = False
        self.scan_cancel = threading.Event()
        self.scanning = False
        self.again = False
        self.names = {}
        self.assigned = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        self.previous = None

    def phase(self):
        a = self.app
        if a.capturing:
            return "listening"
        if a.speaking:
            return "speaking"
        if a.model_busy:
            return "loading"
        if a.status.startswith("●"):
            return "error"
        if a.waiting and a.acting:
            return "acting"
        if a.waiting or a.transcribing or a.rendering or a.thread in a.chats.running:
            return "thinking"
        if not a.api:
            return "loading"
        if a.models.manager.busy() or a.chats.running:
            return "working"
        if not a.model_on:
            return "asleep"
        return "idle"

    def pace(self, pause):
        """Twenty looks a second are only needed while his voice or theirs moves the core."""
        if self.timer.interval() != pause:
            self.timer.setInterval(pause)

    def sync(self):
        a = self.app
        if a.isMinimized() or not self.view.isVisible():
            if self.previous is not None and not self.previous.get("suspended"):
                self.previous["suspended"] = True
                self.state.emit(json.dumps(self.previous))
            return self.pace(300)
        phase = self.phase()
        self.pace(50 if phase in ("listening", "speaking") else 110)
        busy = a.status.rstrip("…") if a.waiting or a.transcribing or a.status.startswith("●") else ""
        if a.thread in a.chats.running:
            busy = a.step or "Thinking"
        title = ("Listening" if phase == "listening" else "Speaking" if phase == "speaking" else "Loading the model" if a.model_busy
                 else busy.lstrip("● ") if busy else "Waking up" if not a.api
                 else "Go on, I'm listening" if a.ear and not a.ear.once and a.ear.is_open()
                 else "No model is switched on" if phase == "asleep" else "Say what you need")
        wake = "off" if not a.ear or a.ear.once else "on" if a.ear.ready and a.api else "starting"
        bands = a.ear.bands if a.ear and a.capturing else a.bands if a.speaking else []
        data = dict(title=title, line=f"“{a.partial}”" if a.partial and (a.capturing or a.transcribing) else a.answer, thread=a.thread_now(), wake=wake, phase=phase, bands=bands, progress=1 if a.warm else .7 if a.api else .3,
                    ready=bool(a.api), suspended=False, model=a.model_name, chatOn=a.model_on, task=a.status if phase == "acting" else "",
                    track=a.curr["title"] if a.curr else "", artist=a.curr["artist"] if a.curr else "",
                    position=int(a.position or 0), duration=a.duration, volume=a.level, play=a.play_label, saved=a.saved, video=a.video.isVisible(),
                    count=len(a.queue), status=a.status, loading=a.loading, timing=a.timing, context=a.activity if a.enabled("tracking") else "")
        if data != self.previous:
            self.previous = data
            self.state.emit(json.dumps(data))

    def update(self):
        if self.memory_pending:
            self.again = True
            return
        self.again = False
        self.memory_pending = True
        brain = self.app.brain
        def fail(msg):
            self.memory_pending = False
            self.app.error(msg)
        def read():
            found = apps.running(), apps.installed()
            brain.call("names", names=apps.names())
            return brain.call("library"), brain.call("context", learn=False), *found, lib.favorites_from_history(self.app.listener, 8)
        self.app.job(read, self.memory, fail)

    def memory(self, bundle):
        """Turn what Brain remembers and what the detector found into page rows.

        A row is [title, subtitle, button text, action, argument]; "head" marks a section title.
        """
        self.memory_pending = False
        if self.again:
            self.update()
        a = self.app
        vault, profile, running, installed, history = bundle
        name = profile["name"]
        self.assigned = profile["apps"]
        self.names = {app["exe"]: app["name"] for app in installed + running}
        head = lambda text: [text, "", "", "head"]
        pages = {"Chat": [], "Notes": [], "Music memory": [], "Activity": [], "Apps": [], "Scheduled": []}
        if history:
            pages["Music memory"].append(head("Personal listening history" + ("" if a.enabled("learn") else " · Paused")))
            pages["Music memory"].extend([[t["title"], t["artist"] + f" · {t['plays']} plays or saves"] for t in history])
        notes, sessions = [], {}
        for entry in vault["records"]:
            kind = entry["kind"]
            if kind == "name":
                continue
            if kind == "session":
                sessions.setdefault(entry["date"][:10], []).append(
                    [entry["body"], "You told Jarvis · " + entry["date"][11:16], "Remove", "forget", entry["id"]])
                continue
            if kind == "seen":
                sessions.setdefault(entry["date"][:10], []).append(
                    [entry["body"][:1].upper() + entry["body"][1:], "Seen on your screen · " + entry["date"][11:16], "Remove", "forget", entry["id"]])
                continue
            page = {"chat": "Chat", "note": "Notes", "learned": "Notes"}.get(kind, "Scheduled")
            said = {"learned": "picked up from what you said"}.get(kind, kind)
            pages[page].append([entry["body"], entry["date"] + " · " + said, "Remove", "forget", entry["id"]])
            if page == "Notes":
                notes.append(entry["body"][:72])

        songs = []
        for activity, song, video in vault["music"]:
            songs.append(song)
            row = [song, activity or "No activity"]
            pages["Music memory"].append(row + (["Remove", "forget_song", video] if video else []))

        # Activity: one section per day, what they said they were doing and the apps they used.
        used = {}
        for entry in vault["used"]:
            used.setdefault(entry["day"], []).append(entry)
        for day in sorted(set(used) | set(sessions), reverse=True):
            title = {vault["today"]: "Today", vault["yesterday"]: "Yesterday"}.get(day, day)
            pages["Activity"].append(head(title))
            pages["Activity"].extend(sessions.get(day, []))
            for entry in used.get(day, []):
                minutes = max(1, round(entry["seconds"] / 60))
                spent = f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"
                pages["Activity"].append([entry["name"], spent, "Remove", "forget_app", day + "|" + entry["app"]])

        # Apps: only what is really on this PC, plus any old mapping that points at nothing.
        open_now = {app["exe"] for app in running}
        seen = set()

        def app_row(app):
            seen.update((app["exe"], app["name"].lower()))
            activity = self.assigned.get(app["exe"]) or self.assigned.get(app["name"].lower())
            return [app["name"], activity or sight.about(app["name"]) or "No activity set", "Change" if activity else "Set activity", "assign", app["exe"]]

        pages["Apps"].append(head(f"Open now · {len(running)}"))
        pages["Apps"].extend(app_row(app) for app in running)
        others = [app for app in installed if app["exe"] not in open_now]
        pages["Apps"].append(head(f"Installed · {len(others)}"))
        pages["Apps"].extend(app_row(app) for app in others)
        missing = [(exe, label) for exe, label in self.assigned.items() if exe not in seen]
        if missing:
            pages["Apps"].insert(0, head("Saved, but not found among your apps"))
            pages["Apps"][1:1] = [[exe, label, "Remove", "unassign", exe] for exe, label in missing]

        today = [entry["name"] for entry in vault["used"] if entry["day"] == vault["today"]][:6]
        graph = {"Activity": today, "Notes": notes, "Music": songs[:10]}
        for activity, song, _ in vault["music"][:30]:
            if activity:
                graph.setdefault(activity, []).append(song)
        self.library.emit(json.dumps(dict(graph=graph, pages=pages, name=name,
                                          activities=list(dict.fromkeys(self.assigned.values())))))

    def scan_models(self):
        if self.scanning:
            self.scan_cancel.set()
            return
        self.scanning = True
        self.scan_cancel.clear()
        self.app.tell("Searching all drives", "This can take a few minutes. Press again to stop.")

        def finish(error=""):
            self.scanning = False
            self.app.tell(error or ("Search stopped" if self.scan_cancel.is_set() else "All drives searched"), bad=bool(error))

        self.app.job(lambda: localai.scan_drives(self.scan_cancel), lambda _: finish(), finish)

    def switch_model(self, path):
        a = self.app
        if a.model_busy:
            return
        a.model_busy = True
        a.interrupt()
        a.chats.stop()
        a.agent.waiting = None
        a.set_wake(False, once=True)

        def finish(message, bad=False):
            a.model_busy = False
            a.know_model()
            a.tell(message, bad=bad)
            if localai.enabled() and a.api and not a.onboarding and a.prefs.value("brain/wake", True, type=bool):
                a.set_wake(True)

        a.job(lambda: localai.use(path) if path else localai.turn_off(),
              lambda name: finish("The model is ready" if name else "The model is switched off, its memory is free"), lambda m: finish(m, True))

    def refresh_catalog(self):
        if self.catalog_key and self.catalog_key!="queue" and not self.debounce.isActive():
            self.debounce.start(900)

    def queue_changed(self):
        if self.catalog_key=="queue":
            self.load_catalog()

    def show_catalog(self, key):
        self.catalog_key=key
        self.load_catalog()

    def load_catalog(self):
        self.request += 1
        version, key = self.request, self.catalog_key
        if not key:
            return
        def publish(result):
            if version != self.request or key != self.catalog_key:
                return
            self.rows, groups, total = result
            data = [[r["title"],r["artist"],bool(r["id"])] for r in self.rows]
            self.catalog.emit(json.dumps(dict(key=key,rows=data,groups=groups,total=total,version=version)))
        if key=="queue":
            publish((self.app.queue[:], [], len(self.app.queue)))
            return
        def read():
            groups=list(playlists.lists())
            if key=="favorites":
                rows=[r for r in lib.preferences(self.app.listener) if r["vote"]>0]
            elif key=="all":
                rows=lib.imported()
            else:
                total, rows=playlists.contents(key)
                return rows, groups, total
            return rows, groups, len(rows)
        self.app.job(read,publish)

    def begin_setup(self):
        a=self.app
        a.onboarding=True
        a.video.hide()
        profile=a.brain.call("context",learn=False)
        self.setup.emit(json.dumps(dict(name=profile["name"],interests=profile["interests"] or "",
            apps=profile["apps"],detected=self.detected(),learn=a.enabled("learn"),tracking=a.enabled("tracking"),
            quiet=a.prefs.value("intro/quiet",False,type=bool),met=bool(you.load().get("done")),
            wake=a.prefs.value("brain/wake",True,type=bool))))

    def detected(self):
        """Every real app, open ones first, for the setup screen."""
        running = apps.running()
        found = {app["exe"]: dict(exe=app["exe"], name=app["name"], open=True) for app in running}
        for app in apps.installed():
            found.setdefault(app["exe"], dict(exe=app["exe"], name=app["name"], open=False))
        return list(found.values())

    def suggest_apps(self, text):
        def suggest():
            if not localai.enabled():
                return {}
            real = {app["name"].lower(): app["exe"] for app in self.detected()}
            fields={k:dict(type="string") for k in ("activity1","apps1","activity2","apps2","activity3","apps3")}
            result=infer("Extract up to three hobbies or kinds of work from this description. For each give a short activity name and the comma-separated names of the apps used for it, copied exactly from installed_apps. Choose only apps that clearly belong to that activity; leave the apps empty rather than guess. Leave unused fields empty.",
                         {"description":text,"installed_apps":sorted(real)},fields)
            chosen={}
            for i in "123":
                label=result["activity"+i].strip()[:45]
                for item in result["apps"+i].split(","):
                    # Anything that is not really installed is dropped.
                    exe=real.get(item.strip().lower())
                    if label and exe:
                        chosen[exe]=label
            return chosen
        def finish(result):
            self.suggested.emit(json.dumps(dict(text=text,apps=result)))
        self.app.job(suggest,finish,lambda _:finish({}))

    def import_event(self,kind,message,failed=None):
        self.importing.emit(json.dumps(dict(kind=kind,message=message,failed=failed or [])))

    def import_many(self, data):
        links={}
        for item in data:
            activity=item.get("activity","").strip()[:60]
            for link in item.get("link","").split():
                if link and len(link)<=2048:
                    links[link]=activity
        if links:
            self.app.import_links(list(links.items()))
        else:
            self.import_event("empty","Paste at least one playlist link.")

    def complete_setup(self,data):
        a=self.app
        if not a.onboarding:
            return
        if not data.get("skip"):
            apps={k.strip().lower().removesuffix(".exe"):v.strip()[:60] for k,v in data["apps"].items()
                  if re.fullmatch(r"[\w .+-]{1,70}",k) and v.strip()}
            a.brain.call("profile",name=data["name"].strip()[:50],interests=data["interests"][:600],apps=apps)
            for flag in ("learn","tracking","wake"):
                a.prefs.setValue("brain/"+flag,bool(data[flag]))
            a.brain.call("settings")
            a.sample()
            if data.get("links"):
                self.import_many(data["links"])
            a.answer="Say “Jarvis” or type a request." if data["wake"] else "Click the orb or type a request."
        a.prefs.setValue("intro/done",True)
        a.onboarding=False
        if a.api:
            a.set_wake(a.prefs.value("brain/wake",True,type=bool))
        if not localai.enabled():
            a.answer = "Choose a model under Models to begin."
        self.update()

    def action(self,key,arg):
        a = self.app
        if key=="ready":
            self.timer.start(50)
            you.apply(a.brain.call, a.agenda)       # answers given in the setup, before he had a memory
            you.open_up()
            self.update()
            if a.onboarding:
                self.begin_setup()
            elif not you.load():                    # he was here before these questions were
                self.setup.emit(json.dumps(dict(meet=True)))
            elif not you.load().get("asked_access") and not you.load().get("answers", {}).get("access"):        # and these before he asked what he may see
                you.store(dict(you.load(), asked_access=True))
                self.setup.emit(json.dumps(dict(meet="access")))
        elif key=="setup":
            return self.begin_setup()
        elif key=="suggest":
            return self.suggest_apps(arg[:600])
        elif key=="scanApps":
            if a.onboarding:
                a.job(self.detected, lambda found: self.inventory.emit(json.dumps(found)))
            return
        elif key=="browseApp":
            if a.onboarding:
                path,_=QFileDialog.getOpenFileName(a,"Choose an application","","Windows applications (*.exe)")
                if path:
                    self.executable.emit(Path(path).stem)
            return
        elif key=="complete":
            return self.complete_setup(json.loads(arg))
        elif key=="move":
            a.windowHandle().startSystemMove()
            return
        elif key=="max":
            return a.maximize()
        elif key=="min":
            a.showMinimized()
            return
        elif key=="close":
            a.close()
            return
        elif key=="submit":
            a.heard(arg)
            return
        elif key=="typing":
            a.presence.quiet_since = time.monotonic()
            if time.monotonic() - a.typed_at > 20:      # by the time it is sent he has already looked
                a.typed_at = time.monotonic()
                a.sight.start()
                threading.Thread(target=a.brain.warm, daemon=True).start()       # awake before the sentence is written
            return
        elif key=="record":
            return a.record()
        elif key=="mute":
            a.toggle_mic()
        elif key=="copyPath":
            version, _, number = arg.partition(":")
            if version == str(a.path_version) and number.isdecimal():
                a.answer = "Path copied" if a.copy_location(int(number)) else "Could not copy path"
            return
        elif key in ("queue","library","favorites","catalog"):
            return self.show_catalog(arg if key=="catalog" else "all" if key=="library" else key)
        elif key=="dismiss":
            self.catalog_key=""
            self.rows=[]
            return
        elif key=="hideVideo":
            return a.video.hide()
        elif key=="select":
            version, idx = map(int,arg.split(":"))
            if version != self.request or not 0<=idx<len(self.rows):
                return
            t = self.rows[idx]
            if self.catalog_key=="queue":
                a.queue=[r for r in a.queue if r["id"]!=t["id"]]
                self.catalog_key=""
                a.start(t,False)
                a.refresh()
            else:
                self.catalog_key=""
                a.open_track(t)
            return
        elif key=="volume":
            a.level=max(0,min(100,int(arg)))
            a.prefs.setValue("volume",a.level)
            return a.volume()
        elif key=="seek":
            if a.loaded:
                a.player.time_pos=max(0,min(a.duration,int(arg)))
            return
        elif key in ("toggle","restart","next","save","reject","video"):
            if a.curr:
                {"toggle":a.toggle, "restart":a.restart,"next":a.advance,
                 "save":lambda:a.vote(1),"reject":lambda:a.vote(-1),"video":a.video_mode}[key]()
                self.sync()
            return
        elif key=="batch":
            return self.import_many(json.loads(arg))
        elif key in ("connect","youtube","file"):
            return a.transfer(key)
        elif key=="quietIntro":
            if a.onboarding:
                a.prefs.setValue("intro/quiet",arg=="1")
            return
        elif key=="reset":
            a.new_mood()
        elif key=="forget":
            a.brain.call("forget",id=int(arg))
        elif key=="forget_song":
            a.brain.call("forget_song",song=arg)
        elif key=="forget_app":
            day,app=arg.split("|",1)
            a.brain.call("forget_app",day=day,app=app)
        elif key=="unassign":
            a.brain.call("assign",exe=arg,activity="")
        elif key=="scanModels":
            return self.scan_models()
        elif key=="addModelFolder":
            folder = QFileDialog.getExistingDirectory(a, "Choose a folder containing local models")
            if folder:
                a.job(lambda: localai.add_folder(folder), lambda rows: a.tell("Folder added", f"{len(rows)} models on this PC"))
            return
        elif key=="refresh":
            pass
        elif key=="russianVoice":
            russian.choose(arg)
            a.interrupt()
            a.say("Добрый вечер, сэр. Все системы работают. Чем могу помочь?", a.turn, aloud=True)
        elif key in ("useModel", "stopModel"):
            return self.switch_model(arg if key=="useModel" else "")
        self.update()
