"""Backups of folders to another disk. What is new or changed is copied, and what was replaced or deleted is kept aside under its day, so that a mistake is not
copied over the only good version. Only ever writes inside the folder “Jarvis Backup” of the chosen place."""
from datetime import datetime
from pathlib import Path
import json
import os
import shutil
import threading
import time
import uuid
import components
import pc
from assets import HOME
from rpc import Problem

FILE = HOME / "backups.json"
EVERY = dict(day=86400, week=7 * 86400, hand=0)
SKIP = {"node_modules", "__pycache__", "target", "venv", ".venv", "$recycle.bin", "system volume information"}
CLOUD = 0x1000 | 0x40000 | 0x400000
_lock = threading.RLock()


def load():
    try:
        return [b for b in json.loads(FILE.read_text(encoding="utf8")) if b.get("id") and b.get("sources")]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def _keep(row):
    with _lock:
        components.write(FILE, [*[b for b in load() if b["id"] != row["id"]], row])


def drop(id):
    """He stops making it. What was copied stays where it is."""
    with _lock:
        components.write(FILE, [b for b in load() if b["id"] != id])


def put(data):
    sources = [str(pc.place(str(s), browse=True)) for s in data.get("sources") or []]
    if not sources or not all(Path(s).is_dir() for s in sources):
        raise Problem("Which folders shall be kept safe?")
    target = Path(str(data.get("target") or ""))
    if not target.is_absolute() or not target.is_dir():
        raise Problem("Where shall the backup go?", "An external disk is best.")
    target = Path(os.path.realpath(target))
    for s in sources:
        if target == Path(s) or target.is_relative_to(s):
            raise Problem("A backup cannot lie inside the folder it is made of.")
    old = next((b for b in load() if b["id"] == data.get("id")), {})
    row = dict(id=old.get("id") or uuid.uuid4().hex[:8], name=" ".join(str(data.get("name") or Path(sources[0]).name).split())[:40].strip(". ") or "Backup", sources=sources, target=str(target), every=data.get("every") if data.get("every") in EVERY else "day",
               keep=max(1, min(90, int(data.get("keep") or 10))), on=bool(data.get("on", True)), last=old.get("last", 0), tried=old.get("tried", 0), result=old.get("result", ""), ok=old.get("ok", True), size=old.get("size", 0), files=old.get("files", 0))
    row["name"] = "".join(c for c in row["name"] if c not in '<>:"/\\|?*')
    _keep(row)
    return row


def same_disk(row):
    return any(Path(s).drive.lower() == Path(row["target"]).drive.lower() for s in row["sources"])


def base(row):
    return Path(row["target"], "Jarvis Backup", f"{row['name']} {row['id']}")


def _names(sources):
    """Two folders of the same name must not end up in one."""
    out = {}
    for s in sources:
        name = Path(s).name or Path(s).drive[0]
        n, free = 2, name
        while free in out.values():
            free, n = f"{name} ({n})", n + 1
        out[s] = free
    return out


def _files(folder):
    """{path inside: (size, time)}, and how many lie only in the cloud or could not be read."""
    found, left = {}, 0
    todo = [Path(folder)]
    while todo:
        here = todo.pop()
        try:
            entries = list(os.scandir(here))
        except OSError:
            left += 1
            continue
        for e in entries:
            try:
                s = e.stat(follow_symlinks=False)
                if e.is_symlink() or s.st_file_attributes & 0x400 and not s.st_file_attributes & CLOUD and e.is_dir(follow_symlinks=False):
                    continue
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() not in SKIP:
                        todo.append(Path(e.path))
                elif s.st_file_attributes & CLOUD:
                    left += 1
                elif not e.name.startswith("~$"):
                    found[os.path.relpath(e.path, folder)] = (s.st_size, s.st_mtime)
            except OSError:
                left += 1
    return found, left


def run(id, progress=lambda text: None, active=lambda: True):
    row = next((b for b in load() if b["id"] == id), None)
    if not row:
        raise Problem("This backup is no longer there.")
    row.update(tried=time.time())
    if not Path(row["target"]).is_dir():
        _keep(dict(row, ok=False, result="The disk for it is not plugged in."))
        raise Problem(f"The disk for the backup {row['name']} is not plugged in.")
    top, day = base(row), f"{datetime.now():%Y-%m-%d %H.%M}"
    copied = aside = failed = size = files = left = 0
    for source, name in _names(row["sources"]).items():
        if not Path(source).is_dir():       # a folder that is gone must not empty its own backup
            failed += 1
            continue
        want, n = _files(source)
        left += n
        now, _ = _files(top / name) if (top / name).is_dir() else ({}, 0)
        need = sum(s for p, (s, _) in want.items() if now.get(p, (None,))[0] != s)
        if shutil.disk_usage(row["target"]).free < need + (1 << 30):
            _keep(dict(row, ok=False, result="There is not enough room on the disk."))
            raise Problem(f"There is not enough room for the backup {row['name']}.", f"{need / 2**30:.1f} GB are needed.")

        def away(path):
            old = top / "Earlier" / day / name / path
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(top / name / path, old)
        for i, (path, (bytes_, at)) in enumerate(want.items()):
            if not active():
                _keep(dict(row, ok=False, result="It was stopped."))
                return "stopped"
            size, files = size + bytes_, files + 1
            there = now.get(path)
            if there and there[0] == bytes_ and abs(there[1] - at) < 2.1:       # some disks only know every second second
                continue
            if i % 20 == 0:
                progress(f"{name}: {path[-60:]}")
            end = top / name / path
            fresh = end.with_name(end.name + ".jarvis-new")
            try:
                end.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(source, path), fresh)
                if fresh.stat().st_size != Path(source, path).stat().st_size:
                    raise OSError("It changed meanwhile")
                if there:
                    away(path)
                    aside += 1
                fresh.replace(end)
                copied += 1
            except OSError:
                fresh.unlink(missing_ok=True)
                failed += 1
        for path in now.keys() - want.keys():
            # What could not be looked into this time is not taken for deleted.
            if Path(source, path).exists() or not path.endswith(".jarvis-new") and left and not Path(source, path).parent.is_dir() and not _readable(Path(source, path)):
                continue
            try:
                away(path)
                aside += 1
            except OSError:
                failed += 1
    _thin(top / "Earlier", row["keep"])
    text = f"{copied} new or changed" + (f", {aside} earlier versions kept" if aside else "") + (f", {left} only in the cloud or locked" if left else "") + (f", {failed} could not be copied" if failed else "")
    _keep(dict(row, last=time.time(), ok=not failed, result=text, size=size, files=files))
    return text


def _readable(path):
    """Whether the nearest folder above that is still there can be opened at all."""
    for up in path.parents:
        if up.exists():
            return os.access(up, os.R_OK)
    return False


def _thin(folder, keep):
    """Only the newest of the earlier days."""
    if folder.is_dir():
        for old in sorted((d for d in folder.iterdir() if d.is_dir()), key=lambda d: d.name, reverse=True)[keep:]:
            shutil.rmtree(old, ignore_errors=True)


def due(row, now=None):
    now = now or time.time()
    return row["on"] and EVERY[row["every"]] and now - row["last"] > EVERY[row["every"]] and now - row["tried"] > 3600


def restore(id):
    """Puts a copy beside the original. What is there now is never touched."""
    row = next((b for b in load() if b["id"] == id), None)
    if not row or not base(row).is_dir():
        raise Problem("This backup cannot be reached.", "Plug in the disk it lies on.")
    made = []
    for source, name in _names(row["sources"]).items():
        if (base(row) / name).is_dir():
            end = Path(source).with_name(f"{Path(source).name} restored {datetime.now():%Y-%m-%d %H.%M}")
            shutil.copytree(base(row) / name, end)
            made.append(str(end))
    return made


def listed():
    return [dict(b, there=Path(b["target"]).is_dir(), same_disk=same_disk(b), next=b["last"] + EVERY[b["every"]] if b["on"] and EVERY[b["every"]] and b["last"] else 0) for b in load()]
