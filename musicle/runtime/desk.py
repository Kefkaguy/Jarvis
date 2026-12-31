"""What the interface may ask of the running app. Each method is one thing a button or field does."""
from pathlib import Path
import base64
import json
import re
import subprocess
import sys
import tempfile
import webbrowser
from PySide6.QtWidgets import QApplication, QFileDialog
import conversation
import f5_voice
import library as lib
import permissions
import russian
import shell
import sound
from assets import PACKAGED
from rpc import Problem, method

FLAGS = dict(speak=True, speak_typed=True, wake=True, overhear=True, checkin=True, stay=True, savechat=False, learn=False, awareness=True,
             occasional=True, reminders=True, autocopy=False, tracking=False, projects=False, hotkey=False, idle_split=True)
NUMBERS = dict(window=(8, 0, 30), minutes=(60, 5, 240), voice_volume=(100, 20, 100))
LOOKS = dict(motion=(True, bool), core=("full", str), deeds=(True, bool), keep=(0, int), microphone=("", str))
UPLOADS = Path(tempfile.gettempdir()) / "jarvis-files"


def spawn(script, *args):
    python = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(python), "-B", "-X", "utf8", str(Path(__file__).with_name(script)), *args], creationflags=subprocess.DETACHED_PROCESS)


class Files:
    """Native pickers, the clipboard and the browser. The launcher uses these as well."""

    def __init__(self, window):
        self.w = window

    @method(window=True)
    def window(self, what):
        dict(move=lambda: self.w.windowHandle().startSystemMove(), max=self.w.maximize, min=self.w.showMinimized, close=self.w.close)[what]()

    @method(window=True)
    def copy(self, text):
        QApplication.clipboard().setText(text[:2_000_000])
        return True

    @method
    def browse(self, address):
        if not re.match(r"https?://", address):
            raise Problem("Only web addresses can be opened.")
        return webbrowser.open(address)

    @method(window=True)
    def folder(self):
        return QFileDialog.getExistingDirectory(self.w, "Choose a folder")

    @method(window=True)
    def setup_file(self):
        return QFileDialog.getOpenFileName(self.w, "Choose a Jarvis setup file", "", "Jarvis setup (*.exe)")[0]

    @method(window=True)
    def save(self, name, text):
        start = str(Path.home() / "Documents" / name)
        path, _ = QFileDialog.getSaveFileName(self.w, "Save", start)
        if path:
            Path(path).write_text(text, encoding="utf8")
        return path

    @method
    def show_log(self):
        from downloads import LOG
        if not LOG.exists():
            raise Problem("Nothing has been logged yet.")
        subprocess.Popen(["notepad.exe", str(LOG)])
        return True


class Desk(Files):
    def __init__(self, app):
        super().__init__(app)
        self.a = app

    # --- talking

    @method(window=True)
    def submit(self, text):
        self.a.heard(text, typed=True)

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
        return dict(out, startup=shell.starts_with_windows(), parallel=self.a.models.options()["parallel"], microphones=self.a.microphones())

    @method(window=True)
    def set(self, key, value):
        a = self.a
        if key == "startup":
            shell.start_with_windows(bool(value))
        elif key == "parallel":
            a.models.choose(parallel=int(value))
        elif key == "wake":
            a.prefs.setValue("brain/wake", bool(value))
            if bool(value) != bool(a.ear and not a.ear.once):
                a.toggle_mic()
        elif key in FLAGS:
            a.prefs.setValue("brain/" + key, bool(value))
        elif key in NUMBERS:
            _, low, high = NUMBERS[key]
            a.prefs.setValue("brain/" + key, max(low, min(high, int(value))))
        elif key in LOOKS:
            a.prefs.setValue("ui/" + key, LOOKS[key][1](value))
        else:
            raise Problem("Unknown setting")
        a.prefs.sync()
        if key == "hotkey":
            a.hotkey()
            if value and not a.enabled("hotkey"):
                raise Problem("Ctrl + Alt + J is used by another program.")
        if key in ("learn", "tracking", "projects", "reminders", "awareness", "minutes"):
            a.brain.call("settings")
            if key == "awareness":
                a.presence.reset()
            a.listen_context = None
            a.sample()
        if key == "microphone" and a.ear and not a.ear.once:
            a.set_wake(False, once=True)
            a.set_wake(True)
        if key == "keep":
            a.chats.tidy()
        conversation.resting = a.prefs.value("brain/idle_split", True, type=bool)
        return self.prefs()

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
        self.a.brain.call("save", kind=kind, body=body.strip()[:50 if kind == "name" else 600], minutes=max(0, min(525600, int(minutes))))
        self.refreshed()

    @method
    def rewrite(self, id, body):
        self.a.brain.call("save", kind="note", body=body.strip()[:600], minutes=0)
        self.a.brain.call("forget", id=id)
        self.refreshed()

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
        elif what in ("activity", "music", "notes", "chat"):
            a.brain.call("wipe", what=what)
            if what == "music":
                lib.clear_learning(a.listener)
            elif what == "activity":
                a.presence.reset()
            elif what == "chat":
                a.history.clear()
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

    def refreshed(self):
        self.a.view.bridge.later(self.a.surface.update)

    @method(window=True)
    def export(self):
        """Everything Jarvis knows about the owner, in one readable file."""
        a = self.a
        vault, profile = a.brain.call("library"), a.brain.call("context", learn=False)
        chats = [a.chats.open(c["id"]) for c in a.chats.list(limit=10000)]
        data = dict(profile=profile, memory=vault, conversations=chats, votes=[dict(v) for v in lib.preferences(a.listener)])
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
