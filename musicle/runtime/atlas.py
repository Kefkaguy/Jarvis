"""The side of atlas.exe: everything that can be found on this PC, by name, by words and by meaning. It works in Rust in a process of
its own, needs about 20 MB and no model. He only looks into folders the owner has allowed."""
from datetime import datetime
import base64
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
import pc
import permissions
from assets import HOME, PROGRAM
from rpc import Problem

WORDS = HOME / "meaning/words.bin"
DB = HOME / "atlas.sqlite"
EXE = PROGRAM / "target/release/atlas.exe"
USUAL = ("desktop", "documents", "downloads", "pictures", "music", "videos")


class Atlas:
    def __init__(self, db=None, words=None, exe=None):
        self.paths = str(exe or EXE), str(db or DB), str(words or WORDS)
        self.lock, self.proc, self.closed = threading.Lock(), None, False

    def ask(self, op, **more):
        """One question, one answer. A process that was lost is started again once."""
        with self.lock:
            for attempt in range(2):
                if self.closed:
                    raise Problem("Jarvis is closing.")
                try:
                    if not self.proc or self.proc.poll() is not None:
                        self.proc = subprocess.Popen(self.paths, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf8",
                                                     creationflags=subprocess.CREATE_NO_WINDOW)
                    self.proc.stdin.write(json.dumps(dict(op=op, **more), ensure_ascii=False) + "\n")
                    self.proc.stdin.flush()
                    raw = self.proc.stdout.readline()
                    if not raw:
                        raise BrokenPipeError
                    break
                except OSError:
                    self.proc = None
                    if attempt:
                        raise Problem("The file search did not start.", "Repair it under Models.") from None
        answer = json.loads(raw)
        if set(answer) == {"error"} and re.search("malformed|not a database|corrupt", answer["error"]) and not more.get("again"):
            self.anew()
            return self.ask(op, **more, again=True)
        if set(answer) == {"error"}:
            raise ValueError("The search failed: " + answer["error"])
        return answer

    def anew(self):
        """A damaged index is made again from the same folders. Nothing in it exists only there."""
        with self.lock:
            if self.proc:
                self.proc.kill()
                self.proc.wait(5)
                self.proc = None
            for tail in ("", "-wal", "-shm"):
                Path(self.paths[1] + tail).unlink(missing_ok=True)
        if (kept := self.kept()):
            self.ask("roots", set=kept, again=True)

    def kept(self):
        try:
            return [p for p in json.loads(Path(self.paths[1] + ".folders").read_text(encoding="utf8")) if isinstance(p, str)]
        except (OSError, ValueError):
            return []

    def close(self):
        self.closed = True
        if self.proc and self.proc.poll() is None:
            self.proc.stdin.close()

    # --- folders he may look into

    def folders(self):
        return self.ask("roots")["roots"]

    def allow(self, paths):
        rows = self.ask("roots", set=[str(p) for p in paths])["roots"]
        Path(self.paths[1] + ".folders").write_text(json.dumps([r["path"] for r in rows], ensure_ascii=False), encoding="utf8")
        return rows

    def search(self, texts=(), sources=("file",), **more):
        if "file" in sources and permissions.rule("find_files") == "off":
            sources = [s for s in sources if s != "file"]
            if not sources:
                raise Problem("Looking for files is switched off.", "Allow it under Settings, Permissions.")
        return self.ask("search", texts=[t for t in texts if t.strip()], sources=list(sources), **more)["found"]

    def file(self, id):
        """A file of the index by its number, so the page can only name what was really found."""
        row = next((r for r in self.ask("files", ids=[int(id)])["found"]), None)
        if not row or not Path(row["key"]).exists():
            raise Problem("This file is no longer there.")
        return Path(row["key"])


def usual():
    """The folders everybody has, offered to be allowed."""
    found = {}
    for name in USUAL:
        try:
            path = pc.known_folder(name)
            if path.is_dir():
                found[str(path)] = dict(path=str(path), name=path.name)
        except OSError:
            pass
    return list(found.values())


def when(at):
    days = (datetime.now().date() - datetime.fromtimestamp(at).date()).days if at > 0 else 9999
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{datetime.fromtimestamp(at):%A}" if days < 7 else f"{datetime.fromtimestamp(at):%d %B}" if days < 300 else f"{datetime.fromtimestamp(at):%B %Y}"


def start_of(span):
    day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    return dict(today=day, week=day - 7 * 86400, month=day - 31 * 86400, year=day - 366 * 86400).get(span, 0)


def thumb(path, edge=220):
    """A small picture of a picture. Anything that does not open as one has none."""
    from PySide6.QtCore import QBuffer, QSize, Qt
    from PySide6.QtGui import QImageReader
    if os.stat(path).st_file_attributes & 0x441000:       # it lives in the cloud, looking would fetch it
        return ""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 120_000_000:
        return ""
    reader.setScaledSize(size.scaled(QSize(edge, edge), Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        return ""
    out = QBuffer()
    out.open(QBuffer.WriteOnly)
    image.convertToFormat(image.Format.Format_RGB32).save(out, "JPG", 78)
    return base64.b64encode(bytes(out.data())).decode()


def show(path):
    """Opens the folder with the file marked."""
    subprocess.Popen(f'explorer /select,"{path}"')


def open_file(path):
    if path.suffix.lower() in pc.PROGRAMS:        # something that would run is only shown
        show(path)
        return "shown"
    os.startfile(path)
    return "opened"


atlas = Atlas()
