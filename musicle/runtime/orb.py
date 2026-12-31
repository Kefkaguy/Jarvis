"""Local-only Windows orb. The canvas receives a small, explicit set of native actions."""
from pathlib import Path
import base64
import json
import re
import time
import threading
from conversation import infer
import apps
import conversation
import localai
import pointer
import russian
from PySide6.QtCore import Qt, QObject, Signal, Slot, QFile, QIODevice, QTimer, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QInputDialog, QMessageBox, QFileDialog
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
import f5_voice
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

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.view = QWebEngineView()
        app.setCentralWidget(self.view)
        self.view.setAcceptDrops(False)
        self.catalog_key = ""
        self.rows = []
        self.request = 0
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.load_catalog)
        self.memory_pending = False
        self.scan_cancel = threading.Event()
        self.scanning = self.scanned_disks = False
        self.model_status = ""
        self.again = False
        self.names = {}
        self.assigned = {}
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        page = self.view.page()
        page.navigationRequested.connect(lambda req: req.reject() if req.url().toString() != "about:blank" else None)
        page.setBackgroundColor(QColor("#000309"))
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, False)
        page.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, False)
        page.settings().setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)
        self.channel = QWebChannel(self)
        self.channel.registerObject("desktop", self)
        page.setWebChannel(self.channel)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        self.previous = None
        self.view.loadFinished.connect(self.boot)
        self.view.load(QUrl("about:blank"))

    def boot(self, ok):
        if not ok:
            return
        here = Path(__file__).parent
        font = base64.b64encode((here.parent / "fonts/Outfit.woff2").read_bytes()).decode()
        channel = QFile(":/qtwebchannel/qwebchannel.js")
        if not channel.open(QIODevice.ReadOnly):
            QMessageBox.critical(self.app,"Musicle","Unable to load the Qt channel.")
            return
        js = "\n;\n".join([bytes(channel.readAll()).decode()] + [(here / name).read_text(encoding="utf8")
                                                             for name in ("visuals.js", "orb.js")])
        self.view.page().runJavaScript(js.replace("FONT_BYTES", font))

    def sync(self):
        a = self.app
        if a.isMinimized() or not self.view.isVisible():
            if self.previous is not None and not self.previous.get("suspended"):
                self.previous["suspended"]=True
                self.state.emit(json.dumps(self.previous))
            return
        listening = a.capturing
        title = ("Listening…" if listening else "Speaking" if a.speaking else
                 a.status if a.waiting or a.transcribing or a.status.startswith("●")
                 else "Go on, I'm listening" if a.ear and not a.ear.once and a.ear.is_open()
                 else "Say what you need")
        wake = ("off" if not a.ear or a.ear.once else "on" if a.ear.ready else "starting")
        phase = ("listening" if listening else "speaking" if a.speaking else
                 "thinking" if a.waiting or a.transcribing or a.rendering else
                 "playing" if a.curr and a.play_label == "Pause" else "idle")
        data = dict(title=title, line=a.answer, wake=wake, phase=phase,
                    level=round(a.ear.level if a.ear and a.capturing else a.energy, 2),
                    track=a.curr["title"] if a.curr else "", artist=a.curr["artist"] if a.curr else "",
                    position=a.position, duration=a.duration, volume=a.level, play=a.play_label,
                    saved=a.saved, video=a.video.isVisible(), count=len(a.queue), status=a.status,loading=a.loading,timing=a.timing,context=a.activity if a.enabled("tracking") else "")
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
            return (brain.call("library"), brain.call("context", learn=False), *found,
                    (localai.scan(), localai.servers()), lib.favorites_from_history(self.app.listener, 8))
        self.app.job(read, self.memory, fail)

    def memory(self, bundle):
        """Turn what Brain remembers and what the detector found into page rows.

        A row is [title, subtitle, button text, action, argument]; "head" marks a section title.
        """
        self.memory_pending = False
        if self.again:
            self.update()
        a = self.app
        vault, profile, running, installed, models, history = bundle
        name = profile["name"]
        self.assigned = profile["apps"]
        self.names = {app["exe"]: app["name"] for app in installed + running}
        head = lambda text: [text, "", "", "head"]
        clear = lambda title, what: [title, "This cannot be undone", "Clear", "wipe", what]
        pages = {
            "Chat": [], "Notes": [["New note", "Stored locally", "Add", "note"]],
            "Music memory": [["Listening preferences", "What Jarvis may learn from", "Manage", "settings"]],
            "Activity": [], "Apps": [], "Scheduled": [["New reminder", "While Musicle is running", "Add", "alarm"]],
            "Computer": [["Apps and games", "“Jarvis, open Deadlock” · «Джарвис, открой Стим»"],
                         ["Files and folders", "Find a file or folder by name, then ask to copy a numbered path"],
                         ["Buttons in any program", "“Open Steam”, then “hit play on Dota 2”"],
                         ["Your Chrome accounts", "“Open Chrome as Ero and search Google for keyboards”"],
                         ["Look things up", "“What will the weather be tomorrow in Moscow?”"],
                         ["No questions", "He does what you ask and says done. He only asks before spending money"]],
            "Voice": [["Say “Jarvis” anywhere in a sentence", "English or Russian, checked on this PC", "Mute" if a.ear else "Enable", "mute"],
                      ["Talk now", "Click the orb to start or finish", "Speak", "record"]],
            "Local AI": self.ai_rows(models),
            "Search": [["Google", "Open a search in your browser", "Search", "google"]],
            "Musicle": [[a.curr["title"] if a.curr else "Player", "Play next or choose a recording", "Queue", "queue"],
                        ["New mood", "Reset conversation and filters", "Start", "reset"]],
            "Library": [["Playlists", "Imported music", "Open", "library"], ["Favorites", "Your saved tracks", "Open", "favorites"],
                        ["Spotify", "Liked songs, saved albums and playlists · Read only", "Connect", "connect"],
                        ["YouTube", "Liked videos and playlists · Read only", "Connect", "youtube"],
                        ["Personal listening history", "Use your own CSV or JSON files for recommendations", "Import", "file"],
                        ["Import playlist", "Add music to Musicle", "Import", "import"]],
            "Settings": [["Personal setup", "Your activities, apps and playlists", "Open", "setup"],
                         ["Voice, memory and reminders", "Choose what to track", "Manage", "settings"],
                         ["English voice", "JARVIS F5 assets installed" if f5_voice.available() else "British Kokoro · F5 access required"]],
            "Account": [["Preferred name", name or "Not set", "Edit", "name"],
                        ["Erase everything", "Name, notes, chats, activity and music memory", "Erase", "wipe", "all"]],
        }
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
            page = {"chat": "Chat", "note": "Notes"}.get(kind, "Scheduled")
            pages[page].append([entry["body"], entry["date"] + " · " + kind, "Remove", "forget", entry["id"]])
            if kind == "note":
                notes.append(entry["body"][:72])
        if pages["Chat"]:
            pages["Chat"].append(clear("Clear saved chats", "chat"))
        if len(pages["Notes"]) > 1 or len(pages["Scheduled"]) > 1:
            pages["Notes"].append(clear("Clear notes and reminders", "notes"))

        songs = []
        for activity, song, video in vault["music"]:
            songs.append(song)
            row = [song, activity or "No activity"]
            pages["Music memory"].append(row + (["Remove", "forget_song", video] if video else []))
        if songs or history:
            pages["Music memory"].append(clear("Clear music memory", "music"))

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
        if pages["Activity"]:
            pages["Activity"].append(clear("Clear all activity", "activity"))

        # Apps: only what is really on this PC, plus any old mapping that points at nothing.
        open_now = {app["exe"] for app in running}
        seen = set()

        def app_row(app):
            seen.update((app["exe"], app["name"].lower()))
            activity = self.assigned.get(app["exe"]) or self.assigned.get(app["name"].lower())
            return [app["name"], activity or "No activity set", "Change" if activity else "Set activity", "assign", app["exe"]]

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

    def ai_rows(self, models):
        """What Jarvis runs on, and every other model on this PC."""
        found, servers = models
        now = localai.current()
        head = lambda text: [text, "", "", "head"]
        gb = lambda size: f"{size / 1e9:.1f} GB"
        enabled = localai.enabled()
        busy = self.app.model_busy
        placement = conversation.placement()
        mode = ("Idle" if placement.get("idle") else "Running") if placement else "Ready" if enabled else "Off"
        subtitle = self.model_status or "One chat model at a time. Switching off frees its memory."
        if placement and not busy:
            part = "expert groups" if now["experts"] else "layers"
            subtitle += f" · {placement['layers']} of {now['layers'] + 1} {part} on GPU"
        label = now["name"] if Path(now["path"]).is_file() else "Choose a local model"
        rows = [[mode + " · " + label, subtitle, "Cancel scan" if self.scanning else "Scan drives",
                 "modelTools", self.scanning, busy],
                head(f"Language models on this PC · {len(found)}")]
        if not found:
            rows.append(["No models found", "Add a folder with GGUF models or scan your local drives."])
        for m in found:
            about = f"{gb(m['size'])} · {m['where']} · {m['why']}" + (" · Vision" if m["eyes"] else "")
            on = enabled and Path(m["path"]) == Path(now["path"])
            rows.append([m["name"], about, "On" if on else "Off", "modelSwitch", m["path"],
                         busy or (not m["fits"] and not on)])
        rows += [head("Other programs · managed by their own apps")]
        rows += [[name, f"Port {port} · {what}"] for name, port, what in servers] or [["No other model servers detected", "Ollama, LM Studio and other local servers appear here"]]
        rows += [head("Other Jarvis models"),
                ["Pointing: Holo 3.1 0.8B", "1.3 GB · finds icons without words · loads when you use the screen"
                 if pointer.available() else "Not installed · only buttons with words can be pressed"],
                ["Hearing: GigaAM v3 and Parakeet v3", "Russian and English · on the processor, no video memory"],
                ["Speaking: Kokoro and Silero", "English and Russian"]]
        rows.append(head("Russian voice"))
        for key, (name, _, _) in russian.VOICES.items():
            picked = key == russian.chosen()
            rows.append([name, "In use" if picked else "Speaks a sample", "Hear again" if picked else "Choose", "russianVoice", key])
        return rows

    def scan_models(self):
        if self.scanning:
            self.scan_cancel.set()
            return
        self.scanning = self.scanned_disks = True
        self.scan_cancel.clear()

        def finish(error=""):
            self.scanning = False
            self.model_status = error or ("Scan cancelled" if self.scan_cancel.is_set() else "Drive scan complete")
            self.update()

        self.update()
        self.app.job(lambda: localai.scan_drives(self.scan_cancel), lambda _: finish(), finish)

    def switch_model(self, path):
        a = self.app
        if a.model_busy:
            return
        a.model_busy = True
        a.interrupt()
        a.agent.waiting = None
        a.set_wake(False, once=True)
        self.model_status = "Loading and checking the model…" if path else "Unloading the model…"
        a.answer = self.model_status
        self.update()

        def finish(message):
            a.model_busy = False
            self.model_status = a.answer = message
            if localai.enabled() and a.api and not a.onboarding and a.prefs.value("brain/wake", True, type=bool):
                a.set_wake(True)
            self.update()

        a.job(lambda: localai.use(path) if path else localai.turn_off(),
              lambda name: finish("Model ready" if name else "Chat is off. Select a model to restart."), finish)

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
            quiet=a.prefs.value("intro/quiet",False,type=bool),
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
            a.answer = "Open System → Local AI to turn on a model."
        self.update()

    @Slot(str,str)
    def action(self,key,arg):
        a = self.app
        if key=="ready":
            self.timer.start(70)
            if a.onboarding:
                self.begin_setup()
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
            return
        elif key=="record":
            return a.record()
        elif key=="mute":
            a.toggle_mic()
        elif key=="settings":
            a.settings()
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
        elif key=="assign":
            name=self.names.get(arg,arg)
            current=self.assigned.get(arg) or self.assigned.get(name.lower()) or ""
            msg,ok=QInputDialog.getText(a,"Jarvis",f"What do you do in {name}? Leave empty for nothing.",text=current)
            if not ok:
                return
            if arg not in self.assigned and name.lower() in self.assigned:
                a.brain.call("assign",exe=name.lower(),activity="")
            a.brain.call("assign",exe=arg,activity=msg.strip())
        elif key=="wipe":
            if arg=="all":
                a.forget_all(a)
            else:
                label=dict(activity="all recorded activity",music="everything learned about your music",
                           notes="your notes and reminders",chat="your saved chats")[arg]
                if QMessageBox.question(a,"Memory",f"Erase {label}? This cannot be undone.")!=QMessageBox.Yes:
                    return
                a.brain.call("wipe",what=arg)
                if arg=="music":
                    lib.clear_learning(a.listener)
                if arg=="activity":
                    a.presence.reset()
                if arg=="chat":
                    a.history.clear()
        elif key=="models":
            if not self.scanned_disks:
                return self.scan_models()
        elif key=="scanModels":
            return self.scan_models()
        elif key=="addModelFolder":
            folder = QFileDialog.getExistingDirectory(a, "Choose a folder containing local models")
            if folder:
                def added(rows):
                    self.model_status = f"Folder added · {len(rows)} models detected"
                    self.update()
                a.job(lambda: localai.add_folder(folder), added)
            return
        elif key=="refreshModels":
            self.model_status = ""
            a.job(lambda: localai.scan(refresh=True), lambda _: self.update())
            return
        elif key=="refresh":
            pass
        elif key=="russianVoice":
            russian.choose(arg)
            a.interrupt()
            a.say("Добрый вечер, сэр. Все системы работают. Чем могу помочь?", a.turn)
        elif key in ("useModel", "stopModel"):
            return self.switch_model(arg if key=="useModel" else "")
        elif key in ("google","name","note","alarm"):
            msg,ok=QInputDialog.getText(a,"Jarvis",dict(google="Search Google",name="What should I call you?",note="Remember",alarm="Reminder")[key])
            if not ok or not msg.strip():
                return
            if key=="google":
                return a.google(msg)
            minutes=0
            if key=="alarm":
                minutes,ok=QInputDialog.getInt(a,"Jarvis","Minutes from now",30,1,525600)
                if not ok:
                    return
            a.brain.call("save",kind=key,body=msg.strip()[:50 if key=="name" else 600],minutes=minutes)
        self.update()

