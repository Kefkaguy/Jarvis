"""Notices what arrives on this PC: downloads that are running or finished, and programs that get installed. It only reads names and sizes in the Downloads
folder and the list Windows keeps of installed programs."""
from pathlib import Path
import os
import re
import threading
import time
import winreg
import psutil
import pc

PARTIAL = (".crdownload", ".part", ".partial", ".download", ".opdownload", ".tmp")
SETUP = re.compile(r"(setup|install|msiexec|update)", re.I)
LISTS = ((winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"), (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
         (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"))


def installed():
    """{key: name} of everything Windows could uninstall."""
    found = {}
    for top, path in LISTS:
        try:
            with winreg.OpenKey(top, path) as keys:
                for i in range(winreg.QueryInfoKey(keys)[0]):
                    try:
                        name = winreg.EnumKey(keys, i)
                        with winreg.OpenKey(keys, name) as one:
                            shown = winreg.QueryValueEx(one, "DisplayName")[0]
                            hidden = False
                            try:
                                hidden = bool(winreg.QueryValueEx(one, "SystemComponent")[0])
                            except OSError:
                                pass
                            if shown and not hidden:
                                found[f"{top}{path}{name}"] = str(shown)[:90]
                    except OSError:
                        continue
        except OSError:
            continue
    return found


class Arrivals:
    def __init__(self, tell, wanted=lambda: True, folder=None, programs=installed):
        """tell(kind, data): progress, downloaded, installing, installed."""
        self.tell, self.wanted, self.programs = tell, wanted, programs
        self.folder = Path(folder) if folder else None
        self.running, self.setups = {}, {}
        self.files, self.known, self.looked = None, None, 0.
        self.stop = threading.Event()

    def start(self):
        threading.Thread(target=self.run, daemon=True, name="arrivals").start()

    def run(self):
        while not self.stop.wait(2):
            try:
                if self.wanted():
                    self.round()
                else:
                    self.files = self.known = None
            except OSError:
                pass

    def round(self):
        self.downloads()
        if time.monotonic() - self.looked > 12:
            self.looked = time.monotonic()
            self.programs_()

    def downloads(self):
        folder = self.folder or pc.known_folder("downloads")
        now, seen = time.time(), {}
        with os.scandir(folder) as entries:
            for e in entries:
                if e.is_file(follow_symlinks=False):
                    s = e.stat()
                    seen[e.name] = (s.st_size, s.st_mtime)
        if self.files is None:      # what lies there already is no news
            self.files = {n: True for n in seen if not n.lower().endswith(PARTIAL)}
        for name, (size, _) in seen.items():
            if name.lower().endswith(PARTIAL):
                old = self.running.get(name, dict(size=size, at=now, since=now, speed=0.))
                if now > old["at"]:
                    old["speed"] = .7 * old["speed"] + .3 * (size - old["size"]) / (now - old["at"])
                self.running[name] = dict(old, name=re.sub(r"\.(crdownload|part|partial|download|opdownload|tmp)$", "", name, flags=re.I), size=size, at=now)
            elif name not in self.files:
                # Finished is what has a size, keeps it, and is not written to any more.
                before = self.setups.get("size " + name)
                if size and before == size:
                    self.setups.pop("size " + name)
                    self.files[name] = True
                    self.tell("downloaded", dict(name=name, path=str(Path(folder, name)), size=size))
                else:
                    self.setups["size " + name] = size
        for name in [n for n in self.running if n not in seen]:
            self.running.pop(name)
        for name in [n for n in self.files if n not in seen]:
            self.files.pop(name)
        if self.running or getattr(self, "told", False):
            self.told = bool(self.running)
            self.tell("progress", self.listed())

    def programs_(self):
        now = self.programs()
        if self.known is None:
            self.known = now
        setups = {}
        folder = str(self.folder or pc.known_folder("downloads")).lower()
        for p in psutil.process_iter(["pid", "name", "exe"]):
            name, exe = p.info["name"] or "", (p.info["exe"] or "").lower()
            if SETUP.search(name) and (exe.startswith(folder) or "\\temp\\" in exe or name.lower() == "msiexec.exe" and len(now) != len(self.known)):
                setups[p.info["pid"]] = Path(name).stem
        for pid, name in setups.items():
            if f"run {pid}" not in self.setups:
                self.tell("installing", dict(name=name))
        ended = [k for k in self.setups if k.startswith("run ") and int(k[4:]) not in setups]
        self.setups.update({f"run {pid}": name for pid, name in setups.items()})
        new = [n for k, n in now.items() if k not in self.known]
        self.known = now
        for name in dict.fromkeys(new):
            self.tell("installed", dict(name=name))
        for k in ended:
            self.setups.pop(k)

    def listed(self):
        return [dict(name=d["name"], size=d["size"], speed=round(max(0, d["speed"])), since=d["since"]) for d in self.running.values()]
