"""Jarvis for Windows. One window around a page, with speech, native audio and video behind it."""
import io, json, logging, os, queue, sys, subprocess, threading, time, wave
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import quote
import requests, numpy as np, sounddevice as sd
from PySide6.QtCore import Qt, QTimer, Signal, QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow, QSizeGrip, QApplication, QWidget, QInputDialog, QFileDialog
from assets import HOME
from assistant import Brain
import access
import cards
from agent import FILES, Agent, tools_for
from chats import Chats
from agenda import Agenda
from mail import Mail
from live import Live
import atlas
import finds
from beside import Beside
from chores import Chores
from companion import Companion
from computer import Computer, answer as about_the_pc, put as set_the_pc
import assets3d
import galaxy
import galaxy_talk
import learned
import mind
import memory
import pc
import you
from desk import Desk
from called import addressed, name_in
from listener import Listener, only_name, request_in
from models_admin import Models
from monitor import Monitor
from native_style import STYLE
from orb import Surface
from sight import Sight
import updates
from updates import Updates
from view import View
import reading
import presence
import clock
import conversation
import localai
import file_search
import permissions
import shell
import sound
import taste
import library as lib
import models3d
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
        self.partial = ""           # their words so far, while they are still speaking
        self.about_pc = ("", "")      # a question about the PC itself, for the worker who answers it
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
        self.opener = None          # what he said first, kept only if somebody answers
        self.steps = []
        self.telling = None         # the turn that is being written into a conversation
        self.taste, self.tasting, self.tasted = "", False, (0, 0)
        self.taste_facts, self.erasing, self.tidied, self.roomy = None, 0., time.monotonic() - 1500, 0.
        self.read_out, self.step, self.typed_at, self.started = "", "", 0., time.monotonic()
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
        self.model_name, self.model_on = "", True
        self.level = int(self.prefs.value("volume", 48))
        self.status, self.answer, self.context = "Starting…", "", ""
        self.saved = False
        self.position = self.duration = 0
        self.play_label = "Play"
        self.view = View("app.js", self)
        self.setCentralWidget(self.view)
        bridge = self.view.bridge
        self.thread = self.prefs.value("ui/thread", "", type=str)     # the conversation of the command page and the voice
        online = lambda: permissions.rule("search") != "off"
        self.sight = Sight(lambda: self.prefs.value("brain/look", True, type=bool) and permissions.rule("look") != "off", online)
        self.chats = Chats(self.chat_event, lambda text, chat: bridge.later(lambda: self.deed(text, chat)), self.known,
                           lambda: self.prefs.value("ui/keep", 0, type=int), self.sight, lambda *a: 0, online,
                           lambda: self.prefs.value("brain/savechat", True, type=bool))
        self.chats.waits = self.brain.waits_for
        self.atlas = atlas.atlas
        self.mind = self.brain.mind = mind.Mind(self.brain.call, self.atlas, lambda: self.chats, notify=lambda: bridge.emit("mind", {}))
        self.chats.learn = self.mind.reflect
        self.galaxy = self.mind.space = galaxy.Galaxy(self.atlas, self.mind, bridge.emit, self)
        self.galaxy_talk = galaxy_talk.Talk(self.galaxy, self.known)
        self.brain.galaxy = self.chats.galaxy = self.galaxy_talk.meant
        self.minding = self.minded = 0.
        self.beside = Beside(self)
        self.brain.beside = self.chats.beside = self.beside_them
        self.chores = Chores(self)
        self.chats.asked_by_task = self.chores.answers
        self.chats.holds_task = lambda: bool(self.agent.waiting)
        self.chats.doing = lambda activity: self.brain.call("plan", track=None, learn=self.enabled("learn"), intent=dict(
            action="talk", reply="", topic="", family="keep", days=0, span=1, activity=activity))
        self.agenda = Agenda(lambda: bridge.emit("calendar", {}), lambda: self.brain.call("context", learn=False))
        self.mail = Mail(bridge.emit, lambda: permissions.rule("mail") != "off", lambda: self.brain.call("context", learn=False))
        self.mail_checked = 0.
        self.live = Live(bridge.emit, lambda: self.isVisible() and not self.isMinimized())
        self.agent.live = self.live
        self.names, self.programs = "Jarvis, Джарвис", []
        self.models = Models(bridge.emit)
        self.monitor = Monitor(bridge.emit, lambda: self.isVisible() and not self.isMinimized())
        self.surface = Surface(self, self.view)
        self.desk = Desk(self)
        self.computer = Computer(bridge.emit, lambda title, text: self.signal.emit(lambda: self.notice(title, text)), lambda kind, **what: self.chores.flows.happened(kind, **what), lambda: not self.waiting and presence.available())
        self.computer.start()
        self.companion = Companion(self)
        for prefix, service in (("app", self.desk), ("chats", self.chats), ("models", self.models), ("monitor", self.monitor), ("calendar", self.agenda), ("mail", self.mail),
                                ("pc", self.computer), ("space", self.galaxy), ("spacetalk", self.galaxy_talk), ("updates", Updates(bridge.emit, lambda: bridge.later(self.quit_app)))):
            bridge.service(prefix, service)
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
            elif e := self.agenda.due():
                russian = conversation.script(e["title"]) == "Russian"
                when = ("сейчас" if russian else "now") if not e["left"] else f"через {e['left']} мин." if russian else "in " + clock.span(e["left"] * 60)
                self.tell(e["title"], f"{e['start'] // 60:02d}:{e['start'] % 60:02d}" + (", " + e["place"] if e["place"] else ""))
                self.say(f"Сэр, {when}: {e['title']}." if russian else f"Sir, {e['title']}, {when}.", self.turn)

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

    # --- one conversation, whether it is typed or spoken

    def thread_now(self):
        """The conversation that is still going on. After half an hour of silence the next words begin a new one."""
        return self.thread if self.thread and time.time() - self.chats.used(self.thread) < 1800 else ""

    def thread_for(self, text):
        self.thread = self.thread_now() or self.chats.begin_thread(text)
        self.prefs.setValue("ui/thread", self.thread)
        if self.opener:
            words, facts = self.opener
            self.chats.outcome(self.thread, words, deed=False, spoken=True, **facts)
            self.opener = None
        return self.thread

    def so_far(self, chat=""):
        """What was said, for understanding the next words."""
        chat = chat or self.thread_now()
        said = self.chats.exchanges(chat) if chat else []
        if self.opener:
            said.append(dict(user="", assistant=self.opener[0], **self.opener[1]))
        return said

    def new_thread(self):
        self.chats.stop(self.thread)
        self.thread, self.opener, self.answer = "", None, ""
        self.prefs.setValue("ui/thread", "")

    def typed_in(self, text):
        """The command page is the same conversation as everything else."""
        if playlists.looks_like(text) or not self.chat_available():
            return self.heard(text, typed=True)
        self.interrupt()
        if self.thread in self.chats.running:       # new words replace an answer that is still being written
            self.chats.stop(self.thread)
            self.chats.running.pop(self.thread, None)
        self.typed = True
        self.answer = ""
        self.volume()
        self.read_out = self.thread_for(text)
        return self.chats.send(text, self.read_out)

    def chat_event(self, kind, data):
        self.view.bridge.emit(kind, data)
        if data.get("chat") != self.thread:
            return
        self.step = data["text"] if data["kind"] == "step" else ""
        if data["kind"] == "done" and self.read_out == data["chat"] and data["message"] and not data["facts"].get("deed") and not data["facts"].get("spoken"):
            self.read_out = ""
            turn, words = self.turn, sound.short(data["body"])
            self.signal.emit(lambda: self.say(words, turn, shown=False))

    def known(self, about="", chat=""):
        """What every answer may lean on: memory, taste and what is on the screen. about is the message it is for."""
        try:
            remembered = self.mind.recall(about, chat) if about else {}
        except Exception as problem:        # an answer without memory is better than none
            print("Nothing recalled:", type(problem).__name__, str(problem)[:120])
            remembered = {}
        return dict(self.brain.call("context", learn=False), **remembered, taste=self.taste, **self.sight.context(), **self.agenda.short())

    def deed(self, text, chat):
        """Something typed in a conversation that asks for more than words."""
        self.heard(text, typed=True, chat=chat)
        if not self.waiting:
            reason = self.answer if self.model_busy or not localai.enabled() else self.status.lstrip("● ")
            self.chats.outcome(chat, reason or "I could not start on that. Please try once more.")

    def write_words(self, turn):
        """Puts what was said aloud into the conversation, once it is clear that it was meant for him."""
        t = self.telling
        if not t or t["turn"] != turn:
            return None
        if not t["chat"]:
            t["chat"] = self.thread_for(t["words"])
            self.chats.heard(t["chat"], t["words"])
        return t

    def told_chat(self, turn, reply, **facts):
        """What he said or did, as part of the conversation. The same words twice are one message with more facts."""
        t = self.write_words(turn)
        if not t:
            return
        if reply and reply not in t["said"]:
            t["key"] = self.chats.outcome(t["chat"], reply, deed=t["typed"], spoken=not t["typed"], more=bool(t["said"]), **facts)
            t["said"].append(reply)
        elif t["key"] and facts:
            self.chats.annotate(t["key"], **facts)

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
                           hear=self.transcribe, device=self.prefs.value("ui/microphone", ""),
                           live=lambda: self.prefs.value("brain/live_words", True, type=bool))
            self.ear = ear
            ear.start()

    def transcribe(self, wav):
        """(text, another reading of the same words or "")."""
        r = self.api.post(URL + "transcribe", data=wav, headers={"Content-Type":"audio/wav", "X-Names": quote(self.names)}, timeout=100)
        r.raise_for_status()
        return r.json()["request"], r.json().get("also", "")

    def name_add(self, text):
        """A further name to call him by. Takes some seconds, he tries it out first."""
        import called
        if not self.api:
            raise Problem("His hearing is still waking up.", "Try again in a moment.")

        def tried(name):
            r = self.api.post(URL + "names/trial", json=dict(name=name), timeout=100)
            r.raise_for_status()
            return r.json()
        rows = called.add(text, tried, self.transcribe)
        self.signal.emit(self.listen_anew)
        return rows

    def listen_anew(self):
        """The detector reads its names when it starts."""
        if self.ear and not self.ear.once:
            self.set_wake(False, once=True)
            self.set_wake(True)

    def wake_ears(self):
        """The first sound of his name is enough, so the ears are awake before the sentence ends."""
        try:
            self.api.post(URL + "ears/wake", timeout=5)
        except (requests.RequestException, AttributeError):
            pass

    def stay_open(self, seconds=None):
        """For a few seconds after each answer nobody has to say the name again."""
        if self.ear and not self.ear.once:
            self.ear.stay_open(self.prefs.value("brain/window", 8, type=int) if seconds is None else seconds)

    def overheard(self, wav, open_mic):
        """A sentence nobody flagged. Without the name, and outside the open seconds, it is forgotten here."""
        turn = self.turn
        if open_mic:
            self.sight.start()

        def done(heard):
            text, also = heard
            if turn != self.turn or self.capturing:
                return
            if addressed(text) or addressed(also):
                self.sight.start()
                self.hello() if only_name(text) else self.heard(request_in(text), spoken=True, also=also)
            elif open_mic:
                self.heard(text, spoken=True, named=False, also=also)

        self.job(lambda: self.transcribe(wav), done, lambda _: None)

    def listen_event(self, kind, data):
        if kind == "overheard":
            return self.overheard(*data)
        if kind == "partial":
            if self.capturing:
                self.partial = request_in(data) or data
            return
        self.partial = "" if kind != "audio" else self.partial
        if kind=="listen":
            reading.warm()
            # Speaking on before he has done anything continues the same request.
            words, self.open_words = self.open_words, None
            self.joins = words[0] if words and time.monotonic() - words[1] < 2.5 else ""
            self.interrupt()
            self.capture_turn=self.turn
            task(self.brain.warm)
            task(self.wake_ears)
            self.sight.start()      # he looks while the words are still being spoken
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
                if sure != "follow" and (not named and sure == "maybe" or named and not addressed(text) and not addressed(also)):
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
        lost = self.companion.take_keys()
        if self.companion.chosen_keys()[0]["talk"] in lost:
            self.prefs.setValue("brain/hotkey", False)
            self.status = f"{self.companion.chosen_keys()[0]['talk'].replace('+', ' + ')} is already in use"
        return lost

    def nativeEvent(self, eventType, message):
        import ctypes.wintypes
        msg = ctypes.wintypes.MSG.from_address(int(message))
        if msg.message == 0x312 and msg.wParam in self.companion.caught:
            QTimer.singleShot(0, lambda number=msg.wParam: self.companion.pressed(number))
            return True, 0
        return super().nativeEvent(eventType, message)

    def forget_all(self):
        self.brain.call("clear")
        you.FILE.unlink(missing_ok=True)
        learned.FILE.unlink(missing_ok=True)
        finds.forget()
        self.mind.now = 0
        self.beside.forget()
        self.chores.forget()
        self.prefs.remove("mind")
        task(lambda: self.atlas.ask("clear"))
        lib.clear_learning(self.listener)
        self.new_thread()
        self.sight.forget()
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
        self.programs = [a["name"] for a in apps.running()][:14]
        self.learn_names()
        import pc
        pc.start_menu(fresh=600)  # refreshed here so nobody waits for it while talking

    def learn_names(self):
        """Words the ears should expect: programs, his music, people and what is in the calendar."""
        name = self.brain.call("context", learn=False)["name"]
        songs = [s for t in [self.curr, *self.queue[:3]] if t for s in (t["artist"], t["title"])]
        artists = [a["name"] for a in taste.profile(self.listener)["artists"][:8]]
        plans = [e["title"] for e in self.agenda.between(datetime.now().date(), datetime.now().date() + timedelta(3))][:6]
        found = ["Jarvis", "Джарвис", name, *self.programs, *songs, *artists, *plans]
        self.names = ", ".join(dict.fromkeys(w.replace(",", " ")[:40] for w in found if w))[:900]

    def sample(self):
        self.make_room()
        if self.mail.connected() and time.monotonic() - self.mail_checked > 300:
            self.mail_checked = time.monotonic()
            self.job(self.mail.count, lambda _: None, lambda _: None)
        if time.monotonic() - self.scanned > 120:
            self.scanned = time.monotonic()
            task(self.scan_apps)
            self.study_music()
            self.keep_diary()
            self.think_back()
            task(models3d.tidy)
            task(lambda: assets3d.tidy(self.galaxy.used()))
        opts = {key: self.enabled(key) for key in ("learn", "tracking", "projects", "reminders")}
        result = self.brain.call("tick", **opts, minutes=self.prefs.value("brain/minutes", 60, type=int))
        context = result["context"]
        if opts["projects"] and opts["tracking"]:       # also when nothing is in front or nobody is there, so that a project comes to an end
            self.job(lambda: self.mind.observe(result), lambda _: None, lambda _: None)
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

    def at_rest(self):
        """Nobody waits for the model. Quiet work may go on."""
        return (self.running and self.warm and not self.model_busy and localai.enabled() and not self.chats.running
                and not (self.waiting or self.capturing or self.transcribing or self.rendering))

    def study_music(self):
        """Learns genre, mood and energy of new songs in the library, a few at a time."""
        if not self.taste:       # what is known already is there from the first minute
            def recall():
                self.taste_facts = taste.profile(self.listener)
                self.taste = self.taste_facts["words"]
            self.job(recall, lambda _: None, lambda _: None)
        if self.tasting or not self.at_rest():
            return
        self.tasting = True

        def study():
            def moved(done, whole):
                self.tasted = done, whole
                self.view.bridge.emit("taste", dict(done=done, whole=whole))
            try:
                if taste.missing():
                    taste.analyse(moved, self.at_rest)
                self.taste_facts = taste.profile(self.listener)
                self.taste = self.taste_facts["words"]
            except Exception as problem:      # tried again in two minutes
                print("Music not studied:", type(problem).__name__, str(problem)[:120])
            finally:
                self.tasting = False
                self.view.bridge.emit("taste", dict(done=self.tasted[0], whole=self.tasted[1], rest=True))
        task(study)

    def make_room(self):
        """Models that fell asleep are closed, so that Jarvis is small while nobody needs him."""
        if time.monotonic() - self.roomy > 12 and not (self.model_busy or self.chats.running or self.waiting):
            self.roomy = time.monotonic()
            self.job(memory.let_go, lambda _: None, lambda _: None)

    # --- beside them: explaining, guiding, watching

    def beside_them(self, purpose, message):
        """What becomes of “how do I…”, “what is this” and “tell me when…”. Nothing, when the screen has no part in it."""
        if purpose in ("pc", "set"):
            self.about_pc = (purpose, message[:300])
            return "do"
        if purpose == "manage" and not self.chores.meant(message) or purpose == "background" and not self.chores.worth_it(message):
            return ""
        if purpose in ("automation", "background", "manage"):
            return dict(automation="automate").get(purpose, purpose)
        if purpose == "watch":
            return "watch_for"
        if purpose == "screen":
            return "explain"
        return "" if self.chores.about_him(message) or not self.beside.fits(message) else "do" if self.beside.way() == "do" else "guide"

    def plan_for(self, task):
        """He carries something out himself that was not ordered in the usual way."""
        return dict(action="do", himself=True, reply="", family=self.family_ids is not None, context=self.activity, task=task[:600], on_screen=True, follow=False, wants=task[:300], earlier=[], said=[],
                    known=dict(name="", notes=[], open_apps=[], activity=self.activity, recent_focus=[], last_results={}))

    def ask_for(self, kind, text):
        """The same as if they had said it, with what shall be done known already."""
        if not self.chat_available():
            return
        self.interrupt()
        self.typed, self.waiting = True, True
        self.telling = dict(turn=self.turn, words=text, chat=self.thread, said=[], key="", typed=False)
        plan = self.plan_for(text)
        self.dispatch(plan if kind == "do" else dict(plan, action=kind), self.turn, text)

    def take_over(self, goal):
        self.ask_for("do", goal)

    def notice(self, title, text):
        """Something about the PC worth knowing, without a word said aloud."""
        if not self.running or not self.enabled("care"):
            return
        self.view.bridge.emit("say", dict(title=title, text=text, bad=False))
        if not self.isVisible() and self.tray:
            self.tray.showMessage(title, text[:200])

    def told_later(self, text, did):
        """Something he says by himself, in the conversation that is open."""
        if self.thread and self.prefs.value("brain/savechat", True, type=bool):
            self.chats.outcome(self.thread, text, deed=False, spoken=True, more=True, did=did)

    def make_way(self, handle):
        """What he shows must be seen: his own window steps aside and the other one comes forward."""
        import screen
        if self.isActiveWindow() or screen.user.GetForegroundWindow() != handle:
            if self.isVisible() and self.frameGeometry().intersects(self.screen().availableGeometry()) and self.isActiveWindow():
                self.showMinimized()
            screen.raise_up(handle)

    def think_back(self):
        """Now and then, when nobody waits: new folders with work in them, the diary of yesterday, and how he shall speak. A model that rests is not woken for it more than once in two hours."""
        if not self.at_rest() or self.minding or time.monotonic() - self.minded < 600:
            return
        self.minding = True

        def done(name, value=None):
            if value is not None:
                self.prefs.setValue("mind/" + name, value)
            return self.prefs.value("mind/" + name)

        def round():
            try:
                if time.monotonic() - self.minded > 7200 or not self.minded or self.model_awake():
                    self.minded = time.monotonic()
                    self.mind.work(done)
            finally:
                self.minding = False
        self.job(round, lambda _: None, lambda _: None)

    @staticmethod
    def model_awake():
        try:
            return requests.get(conversation.URL + "/props", headers=conversation.local_key(), timeout=1).json().get("is_sleeping") is False
        except (requests.RequestException, ValueError):
            return False

    def keep_diary(self):
        """Every few hours one sentence about what is on the screen. The picture itself is never kept."""
        hours = self.prefs.value("brain/diary_hours", 2, type=int)
        last = self.prefs.value("brain/diary_last", 0., type=float)
        if (not self.prefs.value("brain/diary", True, type=bool) or not self.sight.allowed() or not self.at_rest()
                or time.monotonic() - self.started < 900 or time.time() - last < hours * 3600 or presence.idle_seconds() > 240):
            return
        self.prefs.setValue("brain/diary_last", time.time())

        def written(words):
            if words:
                self.brain.call("save", kind="seen", body=words[:240])
                self.surface.update()
        self.job(self.sight.note, written, lambda _: None)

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
        language = conversation.script(next((h["user"] for h in reversed(self.so_far()) if h["user"]), ""))
        observations = dict(snapshot, **session.context())

        def deliver(reply):
            if (not reply or self.turn != turn or not session.generating or not self.can_offer()
                    or time.monotonic() - session.quiet_since < 180
                    or not self.enabled("reminders" if due else "occasional")):
                session.postpone()
                return
            session.postpone(reply)
            self.opener = reply, {}
            self.follow = True
            self.say(reply, turn)

        def think():
            self.sight.start()
            return self.brain.offer(dict(observations, **self.sight.context(8)), due, session.previous, language)

        self.job(think,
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
        self.write_words(turn)
        if plan["action"] == "erase_music":
            return self.asked_to_erase(turn, text)
        if plan["action"] in ("locate", "copy_path"):
            return self.locate(plan, turn, text)
        if plan["action"] == "do" and plan.get("on_screen") and not plan.get("himself") and self.beside.way() in ("explain", "guide"):       # they want to do it themselves
            plan = dict(plan, action="guide")
        self.follow = plan.get("follow", False)
        self.surface.update()
        self.enforce_family()
        self.activity = plan["context"]
        self.context = ("Family   /   " if plan["family"] else "") + (plan["context"] or "Local assistant")
        action = plan["action"]
        self.waiting = action in ("search", "do", "press", "open", "watch", "look_up", "weather", "calendar", "mail", "show", "teach", "guide", "explain", "watch_for", "call_you", "automate", "background", "manage", "galaxy")
        self.searching = self.waiting
        self.acting = self.waiting
        self.status = "Finding a match…" if action == "search" else "Working on it…" if self.waiting else "Jarvis"
        if action not in ("press", "open", "watch", "look_up", "weather", "calendar", "mail", "show", "teach", "guide", "explain", "watch_for", "call_you", "automate", "background", "manage", "galaxy") and self.said != (turn, plan["reply"]):
            self.say(plan["reply"], turn)
        if action == "search":
            self.told_chat(turn, "", music=dict(query=plan["topic"], **plan["direct"]))
        if action in ("do", "press", "open", "watch", "look_up", "weather", "calendar", "mail", "show", "teach", "guide", "explain", "watch_for", "call_you", "automate", "background", "manage", "galaxy"):
            self.carry_out(plan, turn, text)
        elif action == "control" and plan["control"] == "undo" and self.chores.fresh():       # what he did himself a moment ago is meant, and not the program in front
            self.job(self.chores.take_back, lambda outcome: self.task_done(outcome, turn, text))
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
                    rest=t.pop("rest",[])
                    self.start(t,True)
                    self.told_chat(turn,"",did=f"started playing {t['artist']} - {t['title']}"+(" from their own library" if t.get("source")=="Library" else ""))
                    if not self.strict_request:
                        self.told_chat(turn,"",card=self.music_card(t,plan["topic"]))
                    self.line_up(rest)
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

    def line_up(self, songs):
        """More of the listener's own songs that suit the same wish come next, before the radio goes on."""
        if not songs:
            return
        gen = self.gen

        def ready(rows):
            if gen == self.gen:
                self.queue = [r for r in rows if r["id"] not in self.seen and (self.family_ids is None or r["id"] in self.family_ids)] + self.queue
                self.refresh()

        def find():
            out = []
            for s in songs[:4]:
                try:
                    out.append(dict(id=s["id"], artist=s["artist"], title=s["title"], source="Library") if s["id"] else lib.lookup(s))
                except (ValueError, OSError, RuntimeError):
                    continue
            return out
        self.job(find, ready, lambda _: None)

    def music_card(self, track, wish):
        """What plays, and what else it could be: the moods and kinds that are really in his library."""
        known = self.taste_facts or {}
        own = [m["name"] for m in known.get("moods", [])][:6] + [g["name"] for g in known.get("genres", []) if g["share"] > .03][:4]
        wish = wish.lower().removesuffix(" music").strip()
        return dict(type="music", track=track["title"], artist=track["artist"], wish=wish, options=list(dict.fromkeys(own or ["calm", "energetic", "happy", "sad", "party", "focus"]))[:10])

    def asked_to_erase(self, turn, text):
        """The one thing here that asks back, because a misheard word must not cost a whole library."""
        russian = conversation.script(text) == "Russian"
        self.waiting = self.searching = self.acting = False
        self.status = "Jarvis"
        self.volume()
        if time.monotonic() - self.erasing > 150:
            self.erasing, n = time.monotonic(), lib.size()
            reply = (f"Удалить всю музыку, сэр? Песен: {n['songs']}, и всё, что я узнал о вашем вкусе." if russian
                     else f"Shall I delete all your music, sir? That is {n['songs']} songs and everything I learned about your taste.")
            self.follow = True
            self.say(reply, turn)
            yes, no = ("Да, удали всю музыку", "Нет, оставь") if russian else ("Yes, delete all my music", "No, keep it")
            return self.told_chat(turn, "", card=dict(type="questions", title="Начать с нуля?" if russian else "Start from scratch?", questions=[dict(
                ask="Копия сохранится в резервных копиях." if russian else "A backup is made first.", options=[yes, no], several=False)]))
        self.erasing = 0.

        def gone(_):
            self.surface.show_catalog("all")
            self.surface.update()
            self.say("Готово, сэр. Начинаем с чистого листа." if russian else "Done, sir. A clean slate.", turn)
        self.job(self.erase_music, gone, lambda msg: self.say(msg, turn))

    def erase_music(self):
        """Everything in the music section goes. The backup before it is the way back."""
        updates.back_up("Before the music was erased", app=False)
        lib.wipe()
        self.brain.call("wipe", what="music")
        self.taste, self.taste_facts, self.tasted = "", None, (0, 0)
        self.recent_tracks = []

    def play_mood(self, mood):
        """A mood chosen on the Music page."""
        self.interrupt()
        self.dispatch(dict(action="search", reply="", topic=mood, context=self.activity, family=self.family_ids is not None, follow=False,
                           direct=dict(song="", artist="", game="", similar=False)), self.turn, mood)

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

        def look():
            if not plan["copy"] and self.atlas.folders():
                import finder
                card = finder.by_name(plan["name"], [plan["kind"]] if plan["kind"] == "folder" else [])
                if card["items"] and not card["close"]:
                    return dict(reply=cards.lead("files", card, russian), card=card)
                made = self.chats.made("files", plan.get("wants") or plan["name"])
                if made["card"] and (made["card"]["items"] or made["card"].get("named")):
                    return made
            return file_search.search(plan["name"], plan["kind"], current, bases=access.given() or None)

        def came(result):
            if not isinstance(result, dict):
                return found(result)
            if current():
                self.waiting = self.acting = self.searching = False
                self.status = "Jarvis"
                self.answer = result["reply"]
                self.told_chat(turn, result["reply"], card=result["card"])
                self.say(result["reply"], turn, shown=False)
        self.job(look, came, finish)

    @staticmethod
    def meant(text, plan):
        """The repaired wish with the words as they were heard, in case the repair lost something."""
        return plan["wants"] if plan["wants"].lower().strip(" .!?") == text.lower().strip(" .!?") else f"{plan['wants']} (heard as: {text})"

    def carry_out(self, plan, turn, text):
        known = plan["known"]

        def current():
            return self.running and turn == self.turn

        def failed(msg):
            self.task_done(dict(reply=msg if " " in msg else "Something went wrong there, sir.",
                                follow=False, music=None), turn, text)

        def work():
            kind = plan["action"]
            if kind in ("do", "press", "open", "watch") and self.prefs.value("brain/live", True, type=bool) and self.telling:
                self.live.begin(self.telling["chat"], text, kind != "do")
            try:
                return begin()
            finally:
                self.steps = self.live.end()

        def begin():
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
                    show("Searching for " + plan["query"][:50])
                    done = self.agent.look_up_now(plan["query"], text, plan["said"], show, lambda: not current())
                elif kind == "calendar":
                    if permissions.rule("calendar") == "off":
                        raise ValueError("I am not allowed to use the calendar.")
                    show("Looking at your calendar")
                    done = dict(self.agenda.handle(self.meant(text, plan), plan["said"], conversation.script(plan["wants"])), music=None)
                elif kind == "mail":
                    show("Looking at your mail")
                    done = dict(self.mail.handle(self.meant(text, plan), plan["said"], conversation.script(plan["wants"]), show), music=None)
                elif kind == "show":
                    show("Making it")
                    done = self.chats.made(plan["card"], plan["wants"])
                elif kind == "teach":
                    show("Writing that down")
                    habit = learned.teach(self.meant(text, plan), plan["said"], pc.named_in(text))
                    done = dict(reply=learned.confirm(habit, conversation.script(plan["wants"]) == "Russian"), follow=False, music=None, did="learned a habit: " + habit["when"] + ": " + habit["does"])
                elif kind in ("guide", "explain", "watch_for"):
                    done = self.beside.handle(kind, text, show)
                elif kind == "galaxy":
                    show("In your Mindspace")
                    done = dict(self.galaxy_talk.say(text, (), self.galaxy_talk.here), follow=True, music=None)
                    self.view.bridge.emit("galaxy", dict(kind="go", focus=done["focus"], choose=done["choose"]))
                    done["reply"] = done["say"]
                elif kind in ("automate", "background", "manage"):
                    done = self.chores.handle(kind, text, show)
                elif kind == "call_you":
                    show("Trying out the name")
                    rows = self.name_add(plan["name"])
                    done = dict(reply=f"Very well, sir. {rows[-1]['text']} it is." if conversation.script(text) != "Russian" else f"Хорошо, сэр. Теперь я и {rows[-1]['text']}.", follow=False, music=None, did=f"listens to the name {rows[-1]['text']} as well")
                elif kind == "weather":
                    show("Checking the weather")
                    done = self.agent.weather_now(plan["place"], text)
            except Exception as problem:     # the longer way can still get there
                if kind in ("calendar", "mail", "show", "teach", "guide", "explain", "watch_for", "call_you", "automate", "background", "manage", "galaxy"):
                    reason = getattr(problem, "message", "")
                    if not reason:
                        logging.getLogger("jarvis").warning("%s", kind, exc_info=True)
                    return dict(reply=(reason + " " + (getattr(problem, "hint", "") or "")).strip() or "That did not work, sir. Could you say it another way?", follow=True, music=None)
                print("Direct way failed:", type(problem).__name__, str(problem)[:200])
            if done or not current():
                return done
            task = plan.get("task") or text
            (way, said), self.about_pc = self.about_pc, ("", "")
            way = way if said and said[:60] in (text[:60], task[:60]) else ""
            if way == "set":
                if permissions.rule("brightness") != "on":
                    raise ValueError("Controlling the PC is not allowed in my settings.")
                return set_the_pc(text, self.progress(turn))
            if way == "pc":
                return about_the_pc(text, self.progress(turn), lambda: not current())
            tools = FILES if plan.get("files") else (tools_for(text) or (tools_for(task) if task != text else None)) if kind == "do" else None
            return self.agent.run(task, plan.get("full") or text, known, current, self.progress(turn), plan["earlier"], plan.get("on_screen", plan["action"] == "press") and not tools, tools, plan.get("about", ""))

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
        self.follow = outcome.get("follow", False)
        self.said = None
        self.say(outcome["reply"], turn)
        # "Done, sir" alone would leave him guessing what "it" is next time.
        self.told_chat(turn, "", **({"steps": self.steps} if self.steps else {}), **({"card": outcome["card"]} if outcome.get("card") else {}), did=outcome["did"] if "did" in outcome else "; ".join(self.agent.recent[-1]) if self.agent.recent else "", sources=outcome.get("sources") or [])
        if outcome["music"]:
            self.dispatch(dict(action="search", reply="", topic=outcome["music"], context=self.activity,
                               family=self.family_ids is not None, follow=False,
                               direct=dict(song="", artist="", game="", similar=False)), turn, outcome["music"])

    def new_mood(self):
        self.clear_locations()
        self.strict_request=False
        self.interrupt()
        self.new_thread()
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
            self.answer = "What should I call you?"
            self.opener = self.answer, {}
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
            self.sight.start()
            return self.brain.checkin(presence.windows()["open_apps"] if aware else [], dict(self.sight.context(6), **self.agenda.short()))

        def asked(question):
            # Stay quiet if they have already started talking or typing.
            if turn != self.turn or self.capturing or self.waiting or self.transcribing:
                return
            self.opener = question, dict(checkin=True)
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
                self, "Choose the export from Spotify, Google or another service", "", "Music exports (*.zip *.json *.csv)")
            if not paths:
                return

            def imported(counts):
                self.tell(f"{counts[0]:,} new songs" if counts[0] else "Nothing new in there",
                          "Jarvis is getting to know them now." if counts[0] else f"{counts[1]:,} new listening counts" if counts[1] else "")
                self.surface.show_catalog("all")
                self.surface.update()
                self.study_music()

            self.tell("Reading your music")
            self.job(lambda: lib.import_exports(paths, self.listener), imported, lambda msg: self.tell("That did not work", msg, True))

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
        turn, history = self.turn, self.so_far()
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

    def heard(self, text, spoken=False, named=True, also="", typed=False, chat=""):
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
        history, track, learn = self.so_far(chat), self.curr, self.enabled("learn")
        if chat and history and not history[-1]["assistant"]:
            history.pop()       # these very words, already written down
        last_talk = self.chats.used(chat or self.thread)
        self.telling = dict(turn=turn, words=text, chat=chat, said=[], key="", typed=typed)
        aware = self.enabled("awareness")
        state = dict(last_talk=last_talk, named=named, also_heard=also, volume=self.level, music="none" if not self.curr else "paused" if self.user_paused else "playing",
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
            if self.chores.answers(text[:300], take=True):
                return dict(outcome=dict(reply="", follow=False, music=None, did="answered a task"))
            here = chat or self.thread
            if self.galaxy_talk.meant(text) and not (spoken and learned.purpose(text) == "rule"):       # what was typed was asked for that already
                return dict(self.plan_for(text), action="galaxy")
            if here and self.chats.on_the_pc(here, text) == "take back what he did" and self.chores.fresh():
                return dict(outcome=self.chores.take_back(conversation.script(text) == "Russian"))
            if here and self.chats.file_work(here, text) and not (len(text) > 60 and self.chores.worth_it(text)):
                task, about, full = self.chores.file_meant(text)
                return dict(self.plan_for(task), on_screen=False, files=True, about=about, full=full, wants=text[:300])
            guided = self.beside.heard(text[:300])
            if guided is True:
                return dict(outcome=dict(reply="", follow=True, music=None, did="went on with the guide"))
            if guided:
                return self.plan_for(guided)
            state["sounds_like_installed"] = pc.sounds_like(text[:600])
            state.update(self.sight.context(1.2 if spoken else 0))
            state.update(self.beside.eyes.context())
            state["their_music"] = self.taste
            state.update(self.agenda.short())
            if self.mail.pending:
                state["draft_waits_for_yes"] = "a mail to " + self.mail.pending["to"]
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
        self.agenda.close()
        self.beside.close()
        self.chores.close()
        self.computer.close()
        self.companion.close()
        self.galaxy.close()
        self.atlas.close()
        task(self.mail.close)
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
        import ears
        ears.shut()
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
