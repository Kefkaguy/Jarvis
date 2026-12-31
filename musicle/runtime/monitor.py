"""What the PC and each part of Jarvis is doing right now. All of it is measured, unknown values stay None."""
from collections import deque
from pathlib import Path
import json
import threading
import time
import psutil
import requests
import hardware
from assets import HOME
from rpc import method

PORTS = dict(language=18781, pointing=18782, speech=8778)
OURS = {"llama-server.exe", "brain.exe", "node.exe", "python.exe", "pythonw.exe", "qtwebengineprocess.exe"}


class Monitor:
    def __init__(self, emit, active=lambda: False):
        """active() is true while a window shows the numbers. Nobody measures for nobody."""
        self.emit, self.active = emit, active
        self.past = deque(maxlen=90)
        self.closing = threading.Event()
        self.session = requests.Session()
        self.me = psutil.Process()
        self.known = {}
        self.spread = 0
        psutil.cpu_percent()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while not self.closing.wait(1):
            if not self.active():
                continue
            try:
                self.emit("system", self.sample())
            except (psutil.Error, OSError):
                continue

    def close(self):
        self.closing.set()

    def sample(self):
        memory, cards = psutil.virtual_memory(), hardware.graphics()
        card = cards[0] if cards else None
        now = dict(cpu=psutil.cpu_percent(), ram=memory.percent, gpu=card and card["busy"],
                   vram=round(100 * card["used"] / card["vram"], 1) if card and card["used"] is not None else None)
        self.past.append(now)
        self.spread += 1
        if self.spread % 3 == 1:        # walking the processes is the costly part
            self.parts = self.processes()
        return dict(now=now, past=list(self.past), ram=dict(used=memory.total - memory.available, total=memory.total),
                    card=card, parts=self.parts, speed=speeds.last)

    def processes(self):
        """Jarvis and everything he started, as one row per role."""
        found = {}
        family = {self.me.pid} | {p.pid for p in self.me.children(recursive=True)}
        for p in psutil.process_iter(["pid", "name", "exe"]):
            name, exe = (p.info["name"] or "").lower(), (p.info["exe"] or "").lower()
            if name not in OURS or not (p.pid in family or "djkefka" in exe or "\\musicle\\" in exe or "\\jarvis" in exe):
                continue
            try:
                role = self.role(p, name)
                watch = self.known.setdefault(p.pid, p)
                row = found.setdefault(role, dict(role=role, memory=0, cpu=0., count=0))
                row["memory"] += watch.memory_info().private if hasattr(watch.memory_info(), "private") else watch.memory_info().rss
                row["cpu"] += watch.cpu_percent() / psutil.cpu_count()
                row["count"] += 1
            except psutil.Error:
                self.known.pop(p.pid, None)
        return sorted((dict(r, cpu=round(r["cpu"], 1)) for r in found.values()), key=lambda r: -r["memory"])

    def role(self, p, name):
        if name == "llama-server.exe":
            return "Pointing model" if str(PORTS["pointing"]) in p.cmdline() else "Language model"
        if name in ("python.exe", "pythonw.exe"):
            line = " ".join(p.cmdline())
            return "Speech and music" if "api.py" in line else "Launcher" if "launcher.py" in line else "Jarvis"
        return {"brain.exe": "Memory", "node.exe": "Music search", "qtwebengineprocess.exe": "Interface"}[name]

    def answers(self, port, path, headers=None):
        began = time.perf_counter()
        try:
            r = self.session.get(f"http://127.0.0.1:{port}{path}", timeout=1.5, headers=headers)
            return r.status_code, round(1000 * (time.perf_counter() - began))
        except requests.RequestException:
            return None, None

    @method
    def services(self):
        """Asks every service directly whether it is there."""
        import conversation
        import localai
        out = []
        code, ms = self.answers(PORTS["language"], "/health")
        note = conversation.placement()
        chosen = localai.current()
        out.append(dict(id="language", name="Language model", detail=chosen["name"], ms=ms,
                        state="off" if not localai.enabled() else "ready" if code == 200 else "loading" if code == 503 else "resting",
                        layers=[note["layers"], chosen["layers"] + 1] if note else None, idle=bool(note.get("idle"))))
        try:
            key = {"Authorization": "Bearer " + (HOME / "token").read_text().strip()}
        except OSError:
            key = {}
        code, ms = self.answers(PORTS["speech"], "/v1/health", key)
        out.append(dict(id="speech", name="Speech and music", detail="Hearing, voice and song search", ms=ms,
                        state="ready" if code == 200 else "off"))
        code, ms = self.answers(PORTS["pointing"], "/health")
        out.append(dict(id="pointing", name="Pointing model", detail="Loads when the screen is used", ms=ms,
                        state="ready" if code == 200 else "loading" if code == 503 else "resting"))
        return out

    @method
    def storage(self):
        """Room taken by each part of the data folder and by added models."""
        import recommend
        groups = {"Language and vision models": HOME.glob("*.gguf"), "Voices": [*HOME.glob("*.bin"), *HOME.glob("kokoro*.onnx"), HOME / "voices"],
                  "Hearing and wake word": [HOME / "hearing", HOME / "wake"], "Music matching": [HOME / "text"],
                  "Added models": [recommend.folder()], "Memory, music library and conversations": HOME.glob("*.sqlite")}
        rows = [dict(name=name, size=sum(weigh(p) for p in paths)) for name, paths in groups.items()]
        return dict(rows=[r for r in rows if r["size"]], disk=hardware.disk(HOME))


def weigh(path):
    path = Path(path)
    try:
        if path.is_dir():
            return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
        return path.stat().st_size
    except OSError:
        return 0


class Speeds:
    """The engine reports how fast it was after every answer. The last report is kept for the monitor."""
    def __init__(self):
        self.last = None

    def heard(self, timings):
        if not isinstance(timings, dict) or not timings.get("predicted_n"):
            return
        self.last = dict(rate=round(timings.get("predicted_per_second") or 0, 1), words=timings["predicted_n"],
                         first=round((timings.get("prompt_ms") or 0)), at=time.time())


speeds = Speeds()
if __name__ == "__main__":
    watch = Monitor(lambda *_: None)
    time.sleep(1.1)
    print(json.dumps(dict(watch.sample(), past=0), indent=1), json.dumps(watch.services()), json.dumps(watch.storage(), default=str))
