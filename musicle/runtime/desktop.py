"""Jarvis for Windows. One window around a page, with speech, native audio and video behind it."""
import io, json, logging, os, queue, sys, subprocess, threading, time, wave
from pathlib import Path
import requests, numpy as np, sounddevice as sd
from PySide6.QtCore import Qt, QTimer, Signal, QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow, QMessageBox, QSizeGrip, QApplication, QWidget, QInputDialog, QFileDialog
from assets import HOME
from assistant import Brain
from agent import Agent
from chats import Chats
from desk import Desk
from listener import Listener, name_in, only_name, request_in
from models_admin import Models
from monitor import Monitor
from native_style import STYLE
from orb import Surface
from updates import Updates
from view import View
import reading
import presence
import conversation
import localai
import file_search
import shell
import sound
import library as lib
import playlist_import as playlists
import video as media
from video import ROOT

URL = "http://127.0.0.1:" + os.getenv("DJK_PORT", "8778") + "/v1/"



def task(fn):
    threading.Thread(target=fn, daemon=True).start()


class App(QMainWindow):
    signal = Signal(object)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Jarvis")
        self.resize(1360, 860)
        self.setMinimumSize(980, 660)
        self.prefs = QSettings("KefCore", "Musicle")
        self.listener = "local01"
        self.signal.connect(lambda f: f())
        self.recent_tracks = []
        self.importing = self.strict_request = False
        self.timing = ""
        self.turn = 0
        self.said = None
        self.gen = 0
        self.curr = None
        self.queue = []
        self.seen = set()
        self.api = None
        self.onboarding = not self.prefs.value('intro/done',False,type=bool)
        self.user_paused = False
        self.play_attempt = 0
        self.stream_mode = ''
        self.activity = ''
        self.presence = presence.Presence()
        self.observing = False
        self.model_busy = False
        self.locations = []
        self.path_version = 0
        self.scanned = 0
        self.failures = 0
        self.loading = ''
        self.speaking = False
        self.loaded = False
        self.waiting = False
        self.searching = False
        self.lookup_timing = ""
        self.running = True
        self.brain = Brain(self.listener)
        self.agent = Agent()
        self.tray = None
        self.quitting = False
        self.mic_retries = 0
        self.open_words, self.joins, self.leaving = None, "", False
        self.api_process = None
        self.history = []
        self.family_ids = None
        self.listened = 0
        self.listen_context = None
        self.logged = False
        self.ear = None
        self.capturing = self.transcribing = self.rendering = self.follow = False
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.setWindowIcon(QIcon(str(ROOT / "musicle/Musicle.ico")))
        self.setStyleSheet(STYLE)
        self.energy = 0.
        self.bands = []
        self.acting = self.typed = self.warm = False
        self.chat_turn = None       # (turn, conversation) while a deed from a conversation is carried out
        self.model_name, self.model_on = "", True
        self.level = int(self.prefs.value("volume", 48))
        self.status, self.answer, self.context = "Starting…", "", ""
        self.saved = False
        self.position = self.duration = 0
        self.play_label = "Play"
        self.view = View("app.js", self)
        self.setCentralWidget(self.view)
        bridge = self.view.bridge
        self.chats = Chats(bridge.emit, lambda text, chat: bridge.later(lambda: self.deed(text, chat)),
                           lambda: self.brain.call("context", learn=False), lambda: self.prefs.value("ui/keep", 0, type=int))
        self.models = Models(bridge.emit)
        self.monitor = Monitor(bridge.emit, lambda: self.isVisible() and not self.isMinimized())
        self.surface = Surface(self, self.view)
        self.desk = Desk(self)
        for prefix, service in (("app", self.desk), ("chats", self.chats), ("models", self.models), ("monitor", self.monitor),
                                ("updates", Updates(bridge.emit, lambda: bridge.later(self.quit_app)))):
            bridge.service(prefix, service)
        conversation.resting = self.prefs.value("brain/idle_split", True, type=bool)
        self.know_model()
        self.grip = QSizeGrip(self)
        self.video = QWidget(self)
        self.video.setAttribute(Qt.WA_NativeWindow)
        self.video.hide()
        self.player = media.player(int(self.video.winId()))
        self.native_player=self.player
        self.audio_player=None
        self.staged=None
        self.staging=None
        self.stage_ticket=0
        task(media.music_client.warm)
        self.focused=False
        self.fade=QTimer(self)
        self.fade.setInterval(25)
        self.fade.timeout.connect(self.fade_step)
        self.volume()
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.update_time)
        self.tick.start(350)
        self.wake_up()
        self.match_pending()
        self.sampler = QTimer(self)
        self.sampler.timeout.connect(self.sample)
        self.sampler.start(15000)
        self.sample()
        self.hotkey()
        self.reminders = QTimer(self)
        self.reminders.timeout.connect(self.check_alarm)
        self.reminders.start(3000)

    def check_alarm(self):
        if self.api and not (self.speaking or self.capturing or self.rendering or self.waiting or self.transcribing):
            message = self.brain.call("due").get("reminder")
            if message:
                self.say(message, self.turn)
                self.surface.update()

    def tell(self, title, text="", bad=False):
        """A short note in the corner of the window."""
        self.view.bridge.emit("say", dict(title=title, text=text, bad=bad))

    def know_model(self):
        def look():
            return localai.current()["name"], localai.enabled()

        def found(result):
            self.model_name, self.model_on = result
        self.job(look, found, lambda _: None)

    def microphones(self):
        try:
            host = sd.query_hostapis(sd.default.hostapi)["name"] if sd.default.hostapi is not None else None
            default = sd.query_devices(kind="input")["hostapi"]
            return list(dict.fromkeys(d["name"] for d in sd.query_devices() if d["max_input_channels"] and d["hostapi"] == default and host != d["name"]))
        except (sd.PortAudioError, ValueError, KeyError):
            return []

    def deed(self, text, chat):
        """Something typed in a conversation that asks for more than words."""
        self.heard(text, typed=True)
        if self.waiting:
            self.chat_turn = (self.turn, chat)
        else:
            reason = self.answer if self.model_busy or not localai.enabled() else self.status.lstrip("● ")
            self.chats.outcome(chat, reason or "I could not start on that. Please try once more.")

    def told_chat(self, turn, reply):
        if self.chat_turn and self.chat_turn[0] == turn and reply:
            chat = self.chat_turn[1]
            task(lambda: self.chats.outcome(chat, reply))

    def toggle_mic(self):
        """One click, one change. A microphone that is still starting is not switched off by a second click."""
        if self.ear and not self.ear.once:
            if not self.ear.ready and time.monotonic() - self.ear.born < 12:
                return
            self.set_wake(False)
        else:
            self.mic_retries = 0
            self.set_wake(True)

    def mic_failed(self, reason):
        """Headsets come and go. Try again by itself a few times before giving up."""
        self.ear = None
        self.mic_retries += 1
        if self.mic_retries <= 5 and self.prefs.value("brain/wake", True, type=bool):
            def again():
                if self.running and not self.ear and self.prefs.value("brain/wake", True, type=bool):
                    self.set_wake(True)
            QTimer.singleShot(2500, again)
        else:
            self.error("The microphone did not start")
            self.answer = "Check that it is plugged in and allowed in Windows. " + reason[:140]

    def set_wake(self, on, once=False):
        if on and not self.chat_available():
            return
        if self.ear:
            self.ear.stop.set()
            self.ear = None
        self.capturing = False
        self.volume()
        if not once:
            self.prefs.setValue("brain/wake", on)
        if on:
            def send(kind, data):
                if self.running:
                    self.signal.emit(lambda: self.listen_event(kind, data) if self.ear is ear else None)
            ear = Listener(send, lambda: not self.api or self.onboarding,
                           once=once, output_active=lambda: self.speaking or (
                               self.loaded and not self.focused and not self.user_paused),
                           following=lambda: not (self.speaking or self.rendering or self.waiting or self.transcribing),
                           overhear=lambda: self.prefs.value("brain/overhear", True, type=bool)
                           and not (self.waiting or self.rendering or self.transcribing),
                           # His own voice saying his name must not wake him.
                           echo=lambda: self.speaking and bool(name_in(self.answer)),
                           hear=self.transcribe, device=self.prefs.value("ui/microphone", ""))
            self.ear = ear
            ear.start()

    def transcribe(self, wav):
        """(text, another reading of the same words or "")."""
        r = self.api.post(URL + "transcribe", data=wav, headers={"Content-Type":"audio/wav"}, timeout=100)
        r.raise_for_status()
        return r.json()["request"], r.json().get("also", "")

    def stay_open(self, seconds=None):
        """For a few seconds after each answer nobody has to say the name again."""
        if self.ear and not self.ear.once:
            self.ear.stay_open(self.prefs.value("brain/window", 8, type=int) if seconds is None else seconds)

    def overheard(self, wav, open_mic):
        """A sentence nobody flagged. Without the name, and outside the open seconds, it is forgotten here."""
        turn = self.turn

        def done(heard):
            text, also = heard
            if turn != self.turn or self.capturing:
                return
            if name_in(text) or name_in(also):
                self.hello() if only_name(text) else self.heard(request_in(text), spoken=True, also=also)
            elif open_mic:
                self.heard(text, spoken=True, named=False, also=also)

        self.job(lambda: self.transcribe(wav), done, lambda _: None)

    def listen_event(self, kind, data):
        if kind == "overheard":
            return self.overheard(*data)
        if kind=="listen":
            reading.warm()
            # Speaking on before he has done anything continues the same request.
            words, self.open_words = self.open_words, None
            self.joins = words[0] if words and time.monotonic() - words[1] < 2.5 else ""
            self.interrupt()
            self.capture_turn=self.turn
            task(self.brain.warm)
            self.chats.stop()       # the voice always has the model first
        elif kind in ("audio","timeout") and getattr(self,"capture_turn",None)!=self.turn:
            self.capturing=False
            self.volume()
            return
        if kind != "listen" and self.ear and self.ear.once:
            self.ear = None
        self.capturing = kind == "listen"
        if kind in ("listen","timeout","error"):
            self.volume()
        if kind == "error":
            self.mic_failed(data)
        elif kind == "audio":
            wav, sure, early = data
            self.transcribing = True
            self.volume()
            self.status = "Transcribing…"
            turn = self.turn

            def words():
                if early is not None:
                    try:
                        return early.result(timeout=3)   # written down during the pause already
                    except Exception:
                        pass
                return self.transcribe(wav)

            def done(heard):
                text, also = heard
                if turn != self.turn:
                    return
                self.transcribing = False
                named = bool(name_in(text) or name_in(also))
                if sure == "maybe" and not named:
                    # It only sounded like the name. Carry on as if nothing happened.
                    self.status = "Jarvis"
                    self.volume()
                elif sure != "follow" and only_name(text):
                    self.hello()
                elif text:
                    self.heard(request_in(text), spoken=True, named=named or sure == "sure", also=also)
                elif sure == "follow":
                    self.status = "Jarvis"
                    self.volume()
                else:
                    self.error("Could not hear the request")
            self.job(words, done, lambda _: done(("", "")))
        elif kind == "timeout":
            self.status = "Jarvis"

    def enabled(self, key):
        return self.prefs.value("brain/" + key, key in ("awareness", "occasional", "reminders"), type=bool)

    def hotkey(self):
        import ctypes
        user = ctypes.windll.user32
        hwnd = ctypes.c_void_p(int(self.winId()))
        user.UnregisterHotKey(hwnd, 721)
        if self.enabled("hotkey") and not user.RegisterHotKey(hwnd, 721, 0x4003, 0x4A):
            self.prefs.setValue("brain/hotkey", False)
            self.status = "Ctrl + Alt + J is already in use"

    def nativeEvent(self, eventType, message):
        import ctypes.wintypes
        msg = ctypes.wintypes.MSG.from_address(int(message))
        if msg.message == 0x312 and msg.wParam == 721:
            QTimer.singleShot(0, self.record)
            return True, 0
        return super().nativeEvent(eventType, message)

    def forget_all(self):
        self.brain.call("clear")
        lib.clear_learning(self.listener)
        self.history.clear()
        self.presence.reset()
        self.clear_locations()
        self.context = "Memory cleared"
        self.listened = 0
        self.listen_context = None
        self.scanned = 0
        self.enforce_family()

    def enforce_family(self):
        mode = self.brain.call("family")
        self.family_ids = set(mode["ids"]) if mode["on"] else None
        if mode["on"]:
            self.queue = [t for t in self.queue if t["id"] in self.family_ids]
            if self.curr and self.curr["id"] not in self.family_ids:
                self.gen += 1
                self.player.stop()
                self.loaded = False
                self.curr = None
                self.video.hide()
                self.answer = "Family mode · Approved recordings only"
            self.refresh()

    def scan_apps(self):
        """What is really open, and readable names for the time tracked against it."""
        import apps
        self.brain.call("names", names=apps.names())
        import pc
        pc.start_menu(fresh=600)  # refreshed here so nobody waits for it while talking

    def sample(self):
        if self.api:
            task(conversation.idle_split)
        if time.monotonic() - self.scanned > 120:
            self.scanned = time.monotonic()
            task(self.scan_apps)
        opts = {key: self.enabled(key) for key in ("learn", "tracking", "projects", "reminders")}
        result = self.brain.call("tick", **opts, minutes=self.prefs.value("brain/minutes", 60, type=int))
        context = result["context"]
        self.activity = context
        self.context = ("Family   /   " if self.family_ids is not None else "") + (context or "Local assistant")
        if self.loaded and not self.player.pause and self.curr and opts["learn"]:
            if self.listen_context is None:
                self.listen_context = context
            if self.listened >= 45 and not self.logged:
                self.brain.call("log", kind="listen", track=self.curr, learn=True, context=self.listen_context)
                self.logged = True
        if self.observing or self.onboarding:
            return
        self.observing = True
        aware = self.enabled("awareness")

        def observe(snapshot):
            self.observing = False
            if not self.enabled("awareness"):
                snapshot = {}
            self.presence.tick(snapshot.get("focused_app"), presence.idle_seconds(),
                               self.enabled("reminders"), result["remind"])
            if self.presence.due(self.enabled("occasional")) and self.can_offer():
                self.offer(snapshot)

        self.job(lambda: presence.windows() if aware else {}, observe, lambda _: observe({}))

    def can_offer(self):
        return (self.running and self.api and not self.model_busy and localai.enabled()
                and not self.onboarding and not self.importing
                and not (self.speaking or self.waiting or self.capturing or self.transcribing or self.rendering
                         or self.follow or self.agent.waiting or self.video.isVisible()
                         or (self.loaded and not self.user_paused) or QApplication.activeModalWidget())
                and presence.available())

    def offer(self, snapshot):
        session, turn = self.presence, self.turn
        session.generating = True
        due = session.pending_break
        language = conversation.script(next((h["user"] for h in reversed(self.history) if h["user"]), ""))
        observations = dict(snapshot, **session.context())

        def deliver(reply):
            if (not reply or self.turn != turn or not session.generating or not self.can_offer()
                    or time.monotonic() - session.quiet_since < 180
                    or not self.enabled("reminders" if due else "occasional")):
                session.postpone()
                return
            session.postpone(reply)
            self.history = (self.history + [dict(user="", assistant=reply)])[-6:]
            self.follow = True
            self.say(reply, turn)

        self.job(lambda: self.brain.offer(observations, due, session.previous, language),
                 deliver, lambda _: session.postpone())

    def say(self, reply, turn, aloud=False, shown=True):
        """Speaks piece by piece. The first sentence is heard while the next ones are still being made."""
        if turn != self.turn or not reply:
            return
        if shown:
            self.answer = reply
            self.told_chat(turn, reply)
        wanted = self.prefs.value("brain/speak", True, type=bool) and (not self.typed or self.prefs.value("brain/speak_typed", True, type=bool))
        if not self.api or not (aloud or wanted):
            self.follow = False
            self.volume()
            return self.stay_open()
        self.rendering = True
        self.volume()
        parts = sound.sentences(reply)
        ready = queue.Queue(2)

        def make():
            for part in parts:
                if turn != self.turn or not self.running:
                    break
                try:
                    item = self.synthesize(part)
                except Exception as problem:
                    print("Voice failed:", type(problem).__name__, str(problem)[:160])
                    item = None
                while turn == self.turn and self.running:
                    try:
                        ready.put(item, timeout=.2)
                        break
                    except queue.Full:
                        continue
                if item is None:
                    break

        def pieces():
            for _ in parts:
                while turn == self.turn and self.running:
                    try:
                        item = ready.get(timeout=.1)
                        break
                    except queue.Empty:
                        continue
                else:
                    return
                if item is None:
                    return
                yield item

        def failed(_):
            if turn == self.turn:
                self.rendering = False
                self.follow = False
                self.error("The voice did not start")
                self.volume()

        def first():
            rest = pieces()
            wav = next(rest, None)
            if wav is None:
                raise ValueError("No voice")
            return wav, rest

        task(make)
        self.job(first, lambda found: self.handle(dict(event="speech", wav=found[0], rest=found[1], count=len(parts)), turn), failed)

    def dispatch(self, plan, turn, text):
        if turn != self.turn or not plan:
            return
        self.open_words = None      # from here on it is being done
        self.leaving = plan["action"] == "dismiss"
        if plan["action"] == "ignore":
            self.waiting = self.searching = False
            self.status = "Jarvis"
            self.volume()
            return
        exchange=dict(user=text,assistant=plan["reply"])
        if plan["action"]=="search":
            exchange["music"]=dict(query=plan["topic"],**plan["direct"])
        if plan["action"] in ("locate", "copy_path"):
            return self.locate(plan, turn, text)
        if plan["action"] not in ("do", "press", "open", "watch", "look_up", "weather"):   # a task is remembered with its outcome
            self.remember(exchange)
        self.follow = plan.get("follow", False)
        self.surface.update()
        self.enforce_family()
        self.activity = plan["context"]
        self.context = ("Family   /   " if plan["family"] else "") + (plan["context"] or "Local assistant")
        action = plan["action"]
        self.waiting = action in ("search", "do", "press", "open", "watch", "look_up", "weather")
        self.searching = self.waiting
        self.acting = self.waiting
        self.status = "Finding a match…" if action == "search" else "Working on it…" if self.waiting else "Jarvis"
        if action not in ("press", "open", "watch", "look_up", "weather") and self.said != (turn, plan["reply"]):
            self.say(plan["reply"], turn)
        if action in ("do", "press", "open", "watch", "look_up", "weather"):
            self.carry_out(plan, turn, text)
        elif action == "control":
            def used(outcome):
                self.told_chat(turn, outcome["reply"] or "Done, sir.")
                self.say(outcome["reply"], turn) if outcome["reply"] else self.stay_open()
            self.job(lambda: self.agent.use_now(plan), used)
        elif action == "play":
            self.strict_request=False
            self.start(plan["track"], True)
        elif action == "skip":
            self.advance()
        elif action == "restart":
            self.restart()
        elif action == "volume":
            self.level = plan["level"]
            self.prefs.setValue("volume", self.level)
        elif action in ("pause", "resume") and self.curr:
            self.user_paused = action == "pause"
            self.play_label = "Play" if self.user_paused else "Pause"
        elif action in ("like", "dislike"):
            if action == "dislike" or not self.saved:
                self.vote(1 if action == "like" else -1)
        elif action == "search":
            from picker import desktop_pick
            learn=self.enabled("learn")
            recent=self.recent_tracks[:]
            def prepare():
                started=time.monotonic()
                t=desktop_pick(plan,self.listener,recent,learn)
                return t,round((time.monotonic()-started)*1000)
            def found(result):
                if turn!=self.turn:
                    return
                t,search_ms=result
                picked=time.monotonic()
                replace=self.loaded and not self.video.isVisible() and not self.user_paused
                if self.family_ids is not None and t["id"] not in self.family_ids:
                    return failed("Family mode only plays approved recordings.")
                if replace:
                    self.stage_audio(t["id"],replacement=turn)
                def switch():
                    if not self.running or turn!=self.turn:
                        return
                    elapsed=time.monotonic()-picked
                    if replace and self.loaded and elapsed<3 and not self.video.isVisible():
                        loading=self.staging==t["id"]
                        if self.staged and self.staged[0]==t["id"]:
                            _,deck,stamp=self.staged
                            loading=deck.time_pos is None and (time.monotonic()-stamp<.4 or not deck.idle_active)
                        if loading:
                            QTimer.singleShot(40,switch)
                            return
                    self.strict_request=any(plan["direct"][k] for k in ("song","artist","game"))
                    self.waiting=self.searching=False
                    self.status="Jarvis"
                    self.start(t,True)
                    self.lookup_timing=f"Search {search_ms} ms · Stream preparation {round(elapsed*1000)} ms · "
                    self.volume()
                switch()
            def failed(msg):
                if turn==self.turn:
                    self.error("Try another request")
                    self.say(msg,turn)
            self.job(prepare,found,failed)
        self.volume()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,"video"):
            self.place_video()
        if hasattr(self, "grip"):
            self.grip.move(self.width() - 18, self.height() - 18)
            self.grip.raise_()

    def maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def place_video(self):
        wide = self.width() > 1100 and self.prefs.value("ui/rail", True, type=bool)
        left = 204 if wide else 64      # beside the page list, above the command line
        room, tall = self.width() - left - 96, self.height() - 56 - 200
        w = int(min(room, tall * 16 / 9))
        self.video.setGeometry(left + 48 + (room - w) // 2, 56, w, w * 9 // 16)

    def video_mode(self):
        if self.curr and not self.video.isVisible():
            self.place_video()
            self.video.show()
            self.video.raise_()
            if self.stream_mode != "video":
                self.request_stream("video", self.position, self.loaded and self.user_paused)
        else:
            self.video.hide()

    def progress(self, turn):
        """Shows each step of a task while it runs."""
        def show(step):
            def deliver():
                if turn == self.turn:
                    self.status = step
            self.signal.emit(deliver)
        return show

    def remember(self, exchange):
        self.history = (self.history + [exchange])[-6:]
        if self.enabled("savechat"):
            self.brain.call("save", kind="chat", body=exchange["user"][:600] + "\nJarvis · " + exchange["assistant"][:600])

    def clear_locations(self):
        self.path_version += 1
        self.locations = []
        self.surface.paths.emit("{}")

    def copy_location(self, number):
        if not 1 <= number <= len(self.locations):
            return False
        path = self.locations[number - 1]
        clipboard = QApplication.clipboard()
        clipboard.setText(path)
        return clipboard.text() == path

    def show_locations(self, result, copy=False):
        self.path_version += 1
        self.locations = result.paths
        copied = copy and result.exact == 1 and self.copy_location(1)
        self.surface.paths.emit(json.dumps(dict(version=self.path_version, paths=result.paths,
            exact=result.exact, partial=result.limited or bool(result.skipped), copied=copied)))
        return copied

    def locate(self, plan, turn, text):
        russian = conversation.script(text) == "Russian"

        def finish(reply):
            if self.turn == turn:
                self.waiting = self.searching = False
                self.status = "Jarvis"
                self.history = (self.history + [dict(user=text, assistant=reply)])[-6:]
                self.say(reply, turn)

        if plan["action"] == "copy_path":
            if self.copy_location(plan["number"]):
                return finish("Путь скопирован, сэр." if russian else "Path copied, sir.")
            return finish("Не удалось скопировать путь." if russian else "I couldn't copy that path.")
        self.clear_locations()
        self.waiting = self.acting = True
        self.status = "Searching local drives…"

        def current():
            return self.running and turn == self.turn

        def found(result):
            if not current():
                return
            copied = self.show_locations(result, plan["copy"] or self.enabled("autocopy"))
            reply = result.reply(russian, copied)
            if plan["copy"] and not copied and result.paths:
                reply += " Какой путь скопировать?" if russian else " Which path should I copy?"
            finish(reply)

        self.job(lambda: file_search.search(plan["name"], plan["kind"], current), found, finish)

    def carry_out(self, plan, turn, text):
        known = plan["known"]

        def current():
            return self.running and turn == self.turn

        def failed(msg):
            self.task_done(dict(reply=msg if " " in msg else "Something went wrong there, sir.",
                                follow=False, music=None), turn, text)

        def work():
            kind, done = plan["action"], None
            show = self.progress(turn)
            try:
                if kind == "press":
                    done = self.agent.press_now(plan["what"], text, plan["reply"], current, show, plan["earlier"])
                elif kind == "open":
                    show("Opening " + (plan["program"] or plan["account"] or plan["go_to"])[:50])
                    done = self.agent.open_now(plan["program"], plan["account"], plan["go_to"], text, plan["reply"],
                                               plan["earlier"])
                elif kind == "watch":
                    show("Finding " + plan["query"][:50])
                    done = self.agent.watch_now(plan["query"], plan["newest"], text, plan["reply"])
                elif kind == "look_up":
                    show("Looking up " + plan["query"][:50])
                    done = self.agent.look_up_now(plan["query"], text)
                elif kind == "weather":
                    show("Checking the weather")
                    done = self.agent.weather_now(plan["place"], text)
            except Exception as problem:     # the longer way can still get there
                print("Direct way failed:", type(problem).__name__, str(problem)[:200])
            if done or not current():
                return done
            return self.agent.run(plan.get("task") or text, text, known, current, self.progress(turn), plan["earlier"],
                                  plan.get("on_screen", plan["action"] == "press"))

        self.job(work, lambda outcome: self.task_done(outcome, turn, text), failed)

    def task_done(self, outcome, turn, text):
        if turn != self.turn or not outcome:
            return
        if self.speaking or self.rendering:   # let "Right away, sir" finish first
            QTimer.singleShot(120, lambda: self.task_done(outcome, turn, text))
            return
        self.waiting = self.searching = False
        self.status = "Jarvis"
        if outcome.get("matches"):
            self.show_locations(outcome["matches"])
        # "Done, sir" alone would leave him guessing what "it" is next time.
        self.remember(dict(user=text, assistant=outcome["reply"], did="; ".join(self.agent.recent[-1]) if self.agent.recent else ""))
        self.follow = outcome["follow"]
        self.said = None
        self.say(outcome["reply"], turn)
        if outcome["music"]:
            self.dispatch(dict(action="search", reply="", topic=outcome["music"], context=self.activity,
                               family=self.family_ids is not None, follow=False,
                               direct=dict(song="", artist="", game="", similar=False)), turn, outcome["music"])

    def new_mood(self):
        self.clear_locations()
        self.strict_request=False
        self.interrupt()
        self.history.clear()
        self.brain.call("reset")
        self.enforce_family()
        if self.capturing and self.ear:
            self.ear.finish.set()
        self.volume()
        self.answer = "What shall we play next?"

    def job(self, fn, ok, fail=None):
        def work():
            try:
                val = fn()
                if self.running:
                    self.signal.emit(lambda: ok(val))
            except Exception as e:
                msg = str(e) if isinstance(e, ValueError) else type(e).__name__
                if not isinstance(e, ValueError):
                    logging.getLogger("jarvis").warning("%s", type(e).__name__, exc_info=True)
                if self.running:
                    self.signal.emit(lambda: (fail or self.error)(msg))

        task(work)

    def error(self, msg):
        self.waiting = self.searching = self.acting = False
        self.status = "●   " + msg[:66]
        self.told_chat(self.turn, msg)
        self.volume()
        turn = self.turn
        # An old problem must not colour the window for ever.
        QTimer.singleShot(9000, lambda: setattr(self, "status", "Jarvis") if self.turn == turn and self.status.startswith("●") else None)

    def wake_up(self):
        def failed(message):
            self.error("The voice service did not start. Trying again")
            print("Voice service:", message)
            QTimer.singleShot(8000, lambda: self.wake_up() if self.running and not self.api else None)

        self.job(self.start_api, self.ready, failed)

    def start_api(self):
        launched = False
        for _ in range(120):
            try:
                token = (
                    os.getenv("DJK_API_TOKEN") or (HOME / "token").read_text().strip()
                )
                s = requests.Session()
                s.headers["Authorization"] = "Bearer " + token
                r = s.get(URL + "health", timeout=3)
                r.raise_for_status()
                if (
                    "/v1/assistant/speak"
                    not in s.get(URL + "openapi.json", timeout=4).json()["paths"]
                ):
                    raise ValueError("Restart Jarvis")
                try:
                    s.post(URL + "radio/warm", timeout=10).raise_for_status()
                except requests.RequestException as problem:
                    print("Warming up later:", type(problem).__name__)      # only makes the first answer quicker
                return s
            # Right after an installation everything is read for the first time, so a slow reply is no failure.
            except (FileNotFoundError, requests.ConnectionError, requests.Timeout):
                if not launched:
                    if self.api_process and self.api_process.poll() is None:
                        launched = True     # an earlier attempt is still starting
                        continue
                    self.api_process = subprocess.Popen(
                        [
                            str(Path(sys.executable).with_name("python.exe")), "-B", "-X", "utf8",
                            str(ROOT / "musicle/runtime/api.py"),
                        ],
                        cwd=ROOT,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    launched = True
                time.sleep(0.5)
        raise ValueError("The speech service did not start")

    def ready(self, s):
        self.api = s
        if not self.chat_available():
            return
        def warmed():
            try:
                self.brain.warm()       # the first turn should not pay for loading the model
            finally:
                self.warm = True
        task(warmed)
        self.status = "Jarvis"
        if not self.onboarding:
            self.set_wake(self.prefs.value("brain/wake", True, type=bool))
        if not self.brain.call("context",learn=False)["name"]:
            self.answer = "Say “Jarvis” to begin. What should I call you?"
        elif not self.onboarding and self.prefs.value("brain/checkin", True, type=bool):
            self.check_in()

    def chat_available(self):
        if self.model_busy or not localai.enabled():
            self.answer = "One moment, the model is being changed." if self.model_busy else "Choose a model under Models to begin."
            self.status = "Jarvis"
            return False
        return True

    def check_in(self):
        """Ask what they are working on before getting on with anything else."""
        turn = self.turn

        aware = self.enabled("awareness")

        def ask():
            return self.brain.checkin(presence.windows()["open_apps"] if aware else [])

        def asked(question):
            # Stay quiet if they have already started talking or typing.
            if turn != self.turn or self.capturing or self.waiting or self.transcribing:
                return
            self.history.append(dict(user="", assistant=question, checkin=True))
            self.follow = True
            self.say(question, turn)

        self.job(ask, asked, lambda _: None)

    def synthesize(self,text):
        r=self.api.post(URL+"assistant/speak",json={"request":text[:600]},timeout=30)
        r.raise_for_status()
        return r.content

    def show_playlist(self):
        self.surface.refresh_catalog()

    def match_pending(self):
        self.job(
            lambda: playlists.prepare(
                lambda: self.signal.emit(self.show_playlist), lambda: self.running
            ),
            lambda _: self.show_playlist(),
        )

    def import_links(self, entries):
        if self.importing:
            self.surface.import_event("busy","An import is already running.")
            return
        self.importing=True
        learn=self.enabled("learn")
        def batch():
            done=set()
            failed=[]
            for i,(link,activity) in enumerate(entries,1):
                if not self.running:
                    break
                self.signal.emit(lambda n=i:self.surface.import_event("progress",f"Reading playlist {n} of {len(entries)}…"))
                try:
                    pid=playlists.fetch(link)
                    if learn:
                        lib.associate(self.listener,pid,activity)
                    done.add(pid)
                except Exception:
                    failed.append(link)
            return done,failed
        def finish(result):
            self.importing=False
            done,failed=result
            self.status=f"{len(done)} playlists added"
            if failed:
                self.status+=f" · {len(failed)} unavailable"
            self.answer=self.status
            self.surface.import_event("done",self.status,failed)
            if done:
                self.surface.refresh_catalog()
                self.match_pending()
        self.job(batch,finish,lambda _:finish((set(),[x[0] for x in entries])))

    def transfer(self, kind):
        import accounts
        import account_view
        if kind == "connect":
            client, ok = QInputDialog.getText(
                self, "Connect Spotify",
                "Read liked songs, saved albums and your playlists for this session.\n"
                "Enter a Spotify app client ID registered with this redirect URI\n" + accounts.REDIRECT,
                text=os.getenv("SPOTIFY_CLIENT_ID") or self.prefs.value("client", ""))
            if ok and client.strip():
                self.prefs.setValue("client", client.strip())
                account_view.browse(self, accounts.SPOTIFY, client.strip())
        elif kind == "youtube":
            path = os.getenv("YOUTUBE_OAUTH_JSON")
            if not path:
                path, _ = QFileDialog.getOpenFileName(
                    self, "Read likes and playlists · Choose Google Desktop OAuth JSON", "", "OAuth (*.json)")
            if path:
                account_view.browse(self, accounts.YOUTUBE, path)
        else:
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Import personal playlists or listening history", "", "Music exports (*.json *.csv)")
            if not paths:
                return
            learn = QMessageBox.question(self, "Listening preferences",
                "Use these personal files for local recommendations? This enables learning and saves play counts. "
                "Choose No to import credits only. Choose Cancel to skip the import.",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
            if learn == QMessageBox.Cancel:
                return
            listener = self.listener if learn == QMessageBox.Yes else None

            def imported(counts):
                if listener:
                    self.prefs.setValue("brain/learn", True)
                self.answer = f"{counts[0]:,} new library tracks · {counts[1]:,} new preference entries"
                self.surface.show_catalog("all")
                self.surface.update()

            self.job(lambda: lib.import_exports(paths, listener), imported,
                     lambda msg: QMessageBox.warning(self, "Import music", msg))

    def open_track(self, t):
        self.interrupt()
        self.volume()
        turn=self.turn
        self.strict_request=False
        if t["id"]:
            self.start(t, True)
            return
        self.status = "Finding recording…"

        self.job(lambda: lib.lookup(t), lambda tr: self.start(tr, True) if turn==self.turn else None,
                 lambda msg:self.error(msg) if turn==self.turn else None)

    def voice_focus(self):
        return (self.capturing or self.transcribing or self.speaking or self.rendering
                or (self.waiting and not self.searching) or bool(self.ear and self.ear.follow.is_set()))

    def volume(self):
        # Temporary voice focus never changes the listener's pause preference.
        focus=self.voice_focus()
        released=self.focused and not focus
        self.focused=focus
        if focus:
            self.fade.stop()
            self.player.volume=0
        if self.loaded:
            self.player.pause=bool(self.user_paused or focus)
        if released and self.loaded and not self.user_paused:
            self.fade_start=time.monotonic()
            self.fade.start()
        elif not focus and not self.fade.isActive():
            self.player.volume=self.level

    def fade_step(self):
        if self.focused:
            self.fade.stop()
            return
        fraction=min(1.,(time.monotonic()-self.fade_start)/.2)
        self.player.volume=self.level*fraction
        if fraction>=1:
            self.fade.stop()

    def interrupt(self):
        self.presence.quiet_since = time.monotonic()
        self.turn+=1
        self.speaking=self.follow=self.rendering=self.waiting=self.searching=self.transcribing=self.acting=self.typed=False
        self.energy, self.bands = 0, []
        if self.ear:
            self.ear.follow.clear()

    def record(self):
        if self.onboarding or not self.chat_available():
            return
        if not self.api:
            return self.error("Still waking up")
        if self.capturing and self.ear:
            self.ear.finish.set()
            return
        self.interrupt()
        if self.ear:
            self.ear.follow.set()
            self.volume()
        else:
            self.set_wake(True,once=True)

    def hello(self):
        # Only the wake word was heard. That is not a request, so nothing is planned.
        if not self.chat_available():
            return
        if not self.api:
            return self.error("Still waking up")
        self.interrupt()
        self.waiting = True
        self.status = "Listening…"
        turn, history = self.turn, list(self.history)
        self.volume()

        def greet(reply):
            if turn == self.turn:
                self.waiting = False
                self.status = "Jarvis"
                self.follow = True
                self.say(reply, turn)

        def failed(msg):
            if turn == self.turn:
                self.error(msg)

        self.job(lambda: self.brain.greet(history), greet, failed)

    def heard(self, text, spoken=False, named=True, also="", typed=False):
        text = text.strip()
        if not text:
            return
        if spoken:
            if self.joins:
                text, also, named = self.joins + " " + text, "", True
            self.joins, self.open_words = "", (text, time.monotonic())
            self.stay_open(2.5)
        self.interrupt()
        self.typed = typed
        if playlists.looks_like(text):
            self.volume()
            self.import_links([(link,"") for link in dict.fromkeys(text.split()) if playlists.looks_like(link)])
            return
        if not self.chat_available():
            return
        if not self.api and not typed:      # understanding and doing need no voice service, only hearing does
            return self.error("Still waking up")
        self.waiting = True
        self.status = "Thinking…"
        if spoken:
            self.answer = f"“{text}”"   # what he understood, to see at a glance
        turn = self.turn
        self.volume()
        history, track, learn = list(self.history), self.curr, self.enabled("learn")
        aware = self.enabled("awareness")
        state = dict(named=named, also_heard=also, volume=self.level, paused=self.user_paused,
                     last_results={str(i): p for i, p in enumerate(self.locations, 1)})
        if aware:
            state.update(self.presence.context())
        import pc
        import screen

        def current():
            return self.running and turn == self.turn

        def speak(reply):
            # Start talking while the rest of the plan is still being written.
            def deliver():
                if current() and reply.strip():
                    self.said = (turn, reply.strip())
                    self.say(reply.strip(), turn)
            self.signal.emit(deliver)

        def failed(msg):
            if current():
                self.error(msg)
                self.answer = msg

        def think():
            if self.agent.waiting:
                handled, outcome = self.agent.resume(text[:600], current, self.progress(turn))
                if handled:
                    return dict(outcome=outcome)
            state["sounds_like_installed"] = pc.sounds_like(text[:600])
            if aware:
                state.update(presence.windows())
            else:
                state["front_window"] = screen.front()[1]
            if aware:
                self.agent.glance()
            return self.brain.decide(text[:600], history, track, learn, current,
                                     state=state, on_reply=speak)

        def thought(plan):
            if plan and "outcome" in plan:
                self.task_done(plan["outcome"], turn, text)
            else:
                self.dispatch(plan, turn, text)

        self.job(think, thought, failed)

    def handle(self, e, turn):
        if turn != self.turn:
            return
        if e["event"]=="speech":
            self.speaking = True
            self.rendering = False
            self.volume()

            def speak():
                import itertools
                loud = self.prefs.value("brain/voice_volume", 100, type=int) / 100
                with wave.open(io.BytesIO(e["wav"])) as f:
                    sr = f.getframerate()
                with sd.RawOutputStream(samplerate=sr, channels=1, dtype="int16", blocksize=sr//50, latency="low") as out:
                    sounds = itertools.chain([e["wav"]], e.get("rest", ()))
                    for n, wav in enumerate(sounds, 1):
                        with wave.open(io.BytesIO(wav)) as f:
                            whole = np.frombuffer(f.readframes(f.getnframes()), "<i2")
                        if n < e.get("count", 1):
                            whole = sound.closer(whole, sr)
                        for at in range(0, len(whole), sr // 30):
                            if turn != self.turn or not self.running:
                                break
                            x = whole[at:at + sr // 30]
                            self.energy, self.bands = min(1.0, float(np.std(x)) / 5200), sound.bands(x, sr)
                            out.write((x if loud == 1 else (x * loud).astype("<i2")).tobytes())
                        if turn != self.turn or not self.running:
                            out.abort()
                            break

            def finish(_):
                if self.turn == turn:
                    self.follow = False
                    self.speaking = False
                    self.energy, self.bands = 0, []
                    self.volume()
                    if self.leaving:
                        self.leaving = False
                    else:
                        self.stay_open()

            self.job(speak, finish, finish)

    def start(self, t, new):
        if self.family_ids is not None and t["id"] not in self.family_ids:
            self.answer = "Family mode only plays approved tracks. Start a new mood to exit."
            return
        self.listened = 0
        self.last_position = None
        self.listen_context = None
        self.logged = False
        self.gen += 1
        g = self.gen
        self.curr = t
        self.recent_tracks=(self.recent_tracks+[t["id"]])[-20:]
        self.loaded = False
        if new:
            self.failures = 0
        self.player.stop()
        self.seen.add(t["id"])
        self.saved = any(v["id"] == t["id"] and v["vote"] > 0 for v in lib.preferences(self.listener))
        self.position = self.duration = 0
        self.timing = ""
        self.lookup_timing = ""
        self.request_stream("video" if self.video.isVisible() else "audio")
        if new:
            self.queue = []
            self.surface.queue_changed()
            self.seen = {t["id"]}
        if len(self.queue) < 4:
            self.more(g)

    def more(self, g):
        seed = self.queue[-1]["id"] if self.queue else self.curr["id"]

        activity = self.activity if self.enabled("learn") and not self.strict_request else None
        def fill(rows):
            if g != self.gen:
                return
            used = self.seen | {x["id"] for x in self.queue}
            self.queue.extend(
                x for x in lib.personalize(self.listener, rows, activity) if x["id"] not in used
                and (self.family_ids is None or x["id"] in self.family_ids)
            )
            self.refresh()
            if self.play_label=="Retry" and self.queue and self.failures<=2:
                self.advance()

        self.job(lambda: media.radio(seed), fill, lambda _: fill([]))

    def refresh(self):
        self.surface.queue_changed()
        if self.queue and not self.video.isVisible() and not self.searching:
            self.stage_audio(self.queue[0]["id"])

    def stage_audio(self,vid,replacement=None):
        # The background deck owns only the next track and never outputs sound.
        if (self.staging==vid and replacement is None) or (self.staged and self.staged[0]==vid):
            return
        self.stage_ticket+=1
        ticket=self.stage_ticket
        self.staging=vid
        def ready(urls):
            if ticket!=self.stage_ticket:
                return
            self.staging=None
            if self.video.isVisible():
                return
            if replacement is None and (not self.queue or self.queue[0]["id"]!=vid):
                return
            if replacement is not None and self.turn!=replacement:
                return
            self.staged=None
            try:
                if self.audio_player is None:
                    self.audio_player=media.player(audio_only=True)
                deck=self.native_player if self.player is self.audio_player else self.audio_player
                deck.volume=0
                media.play(deck,urls,paused=True)
                self.staged=(vid,deck,time.monotonic())
            except (OSError,RuntimeError,ValueError):
                # The normal single-player path still owns retry and error display.
                self.staged=None
        def failed(_):
            if ticket==self.stage_ticket:
                self.staging=None
        self.job(lambda:media.resolve(vid),ready,failed)

    def request_stream(self, mode, offset=0, paused=False):
        self.play_attempt += 1
        g, attempt, vid = self.gen, self.play_attempt, self.curr["id"]
        self.user_paused=paused
        self.stream_mode = mode
        self.offset, self.start_paused = offset, paused
        self.loaded = self.has_frame = False
        self.play_label = "Loading…"
        self.loading = {"audio":"Finding audio", "video":"Finding video",
                        "alternate":"Trying another stream"}[mode]
        self.last_position = None
        started = time.monotonic()
        self.player.stop()
        self.stage_ticket+=1
        self.staging=None
        staged,self.staged=self.staged,None
        if staged:
            name,deck,stamp=staged
            if (mode=="audio" and name==vid and not offset and time.monotonic()-stamp<900
                    and not deck.idle_active and deck.time_pos is not None):
                self.player=deck
                self.loaded=True
                self.resolve_ms=0
                self.opened_at=started
                self.volume()
                self.update_time()
                return
            deck.stop()
        if mode=="video":
            self.player=self.native_player
            self.volume()

        def current():
            return self.running and g==self.gen and attempt==self.play_attempt

        def begin(urls):
            if not current():
                return
            try:
                media.play(self.player,urls,offset,self.user_paused or self.voice_focus())
            except Exception:
                self.media_error()
                return
            self.loading = "Starting audio" if mode!="video" else "Starting video"
            self.resolve_ms=round((time.monotonic()-started)*1000)
            self.opened_at=time.monotonic()
            self.loaded = True

        def deadline():
            if current() and not self.has_frame:
                self.media_error()

        QTimer.singleShot(10000,deadline)
        self.job(lambda: media.resolve(vid,mode,fresh=mode=="alternate"),begin,lambda _:deadline())

    def media_error(self):
        self.play_attempt += 1
        self.loaded = False
        self.player.stop()
        if self.stream_mode=="video":
            self.video.hide()
            self.answer = "Video unavailable. Switching to audio."
            self.request_stream("audio",self.offset,self.start_paused)
        elif self.stream_mode=="audio":
            self.request_stream("alternate",self.offset,self.start_paused)
        else:
            self.failures += 1
            self.loading = ""
            self.play_label = "Retry"
            self.answer = "Stream unavailable. Retry or choose another recording."
            if self.queue and self.failures<=2:
                self.answer = "Stream unavailable. Moving to the next track."
                self.advance()

    def update_time(self):
        if not self.loaded:
            return
        p = self.player
        pos = p.time_pos
        dur = p.duration
        if not self.has_frame and pos is None and p.idle_active and time.monotonic()-self.opened_at>.35:
            self.media_error()
            return
        if pos is None or (not self.has_frame and pos<=0 and not p.pause):
            return
        if self.last_position is not None and not p.pause:
            delta = pos - self.last_position
            if 0 < delta < 1.5:
                self.listened += delta
        self.last_position = pos
        if not self.has_frame:
            self.has_frame = True
            self.loading = ""
            self.timing=self.lookup_timing+f"Stream lookup {self.resolve_ms} ms · Player startup {round((time.monotonic()-self.opened_at)*1000)} ms"
            self.failures = 0
        self.play_label = "Play" if self.user_paused else "Pause"
        self.position, self.duration = int(pos), int(dur or 0)
        if p.eof_reached and self.has_frame:
            self.loaded = False
            self.advance()

    def toggle(self):
        if not self.curr:
            return self.record()
        if self.loaded:
            self.user_paused=not self.user_paused
            self.volume()
        elif self.curr:
            self.failures = 0
            self.start(self.curr, False)

    def restart(self):
        if self.loaded:
            self.player.time_pos = 0

    def advance(self):
        if self.queue:
            t = self.queue.pop(0)
            self.start(t, False)
            self.refresh()
        elif self.curr:
            self.play_attempt += 1
            self.loading = ""
            self.player.stop()
            self.loaded = False
            self.play_label = "Play"
            self.status = "Queue empty"

    def vote(self, v):
        if self.curr:
            if v == 1 and any(
                x["id"] == self.curr["id"] and x["vote"] == 1
                for x in lib.preferences(self.listener)
            ):
                v = 0
            if self.enabled("learn"):
                self.brain.call("log", track=self.curr, learn=True,
                                kind={1:"like", 0:"neutral", -1:"dislike"}[v])
            lib.remember(self.listener, self.curr, v)
            self.saved = v > 0
            self.surface.refresh_catalog()
            if v < 0:
                self.advance()
        else:
            self.saved = False

    def bring_up(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self.quitting = True
        self.close()

    def closeEvent(self, e):
        if (not self.quitting and self.tray and self.tray.isVisible()
                and self.prefs.value("brain/stay", True, type=bool)):
            e.ignore()
            self.hide()
            if not self.prefs.value("brain/stay_told", False, type=bool):
                self.prefs.setValue("brain/stay_told", True)
                self.tray.showMessage("Jarvis is still listening", "Click the tray icon to open him, right-click to quit.")
            return
        self.running = False
        self.surface.scan_cancel.set()
        self.view.bridge.closed = True
        self.chats.close()
        self.models.close()
        self.monitor.close()
        if self.tray:
            self.tray.hide()
        if self.ear:
            self.ear.stop.set()
        self.reminders.stop()
        self.tick.stop()
        self.sampler.stop()
        with self.brain.lock:
            self.brain.proc.stdin.close()
        import pointer
        import web
        web.shut()
        pointer.shut()
        self.native_player.terminate()
        if self.audio_player is not None:
            self.audio_player.terminate()
        # Give the video memory back at once instead of after the idle timeout.
        if self.api_process and self.api_process.poll() is None:
            self.api_process.terminate()
        conversation.shut(quitting=True)
        e.accept()
        QApplication.quit()


def main():
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KefCore.Musicle")
    app = QApplication(sys.argv)
    quiet = "--startup" in sys.argv
    leaving = "--quit" in sys.argv
    if shell.already_running("quit" if leaving else "hello" if quiet else "show") or leaving:
        return 0
    # Inno Setup checks this name before replacing an active installation.
    ctypes.windll.kernel32.CreateMutexW.restype = ctypes.c_void_p
    app.install_mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "KefCore.Musicle.Running")
    app.setQuitOnLastWindowClosed(False)
    w = App()
    w.tray = shell.tray(w)
    w.server = shell.answer_other_copies(w.bring_up, w.quit_app)
    # Windows signing out must not be held up by the window hiding itself.
    app.commitDataRequest.connect(lambda _: setattr(w, "quitting", True))
    if not quiet or w.onboarding or not w.tray.isVisible():
        w.show()
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        int(w.winId()), 20, ctypes.byref(ctypes.c_int(1)), 4
    )
    return app.exec()


if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / "desktop.log").open("a", encoding="utf8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        logging.basicConfig(stream=log, level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
        try:
            sys.exit(main())
        except Exception as problem:
            import ctypes
            import traceback
            traceback.print_exc()
            ctypes.windll.user32.MessageBoxW(None, f"{problem}\n\nDetails: {HOME / 'desktop.log'}",
                                             "Jarvis could not start", 0x10)
            raise
