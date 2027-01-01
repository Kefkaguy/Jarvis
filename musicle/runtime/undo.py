"""What he changed on this PC, kept so that it can be taken back. Only things that can really be put back are written down, and nothing is put back over
something newer."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import shutil
import sqlite3
import struct
import threading
import time
from assets import HOME
from rpc import Problem

DB = HOME / "undo.sqlite"
KEPT = 400
_lock, _now = threading.RLock(), threading.local()
_open = {}


def db():
    """One connection for each file, so that tests have their own."""
    with _lock:
        if str(DB) not in _open:
            _open[str(DB)] = c = sqlite3.connect(DB, check_same_thread=False)
            c.executescript("create table if not exists acts(id integer primary key autoincrement, batch text, job integer, at real, kind text, data text, words text, undone real);")
        return _open[str(DB)]


@contextmanager
def batch(job=0, name=""):
    """Everything inside belongs together and is taken back together."""
    before = getattr(_now, "batch", None)
    _now.batch = before or (name or f"{time.time():.6f}-{threading.get_ident()}", job)
    try:
        yield
    finally:
        _now.batch = before


def note(kind, words, **data):
    key, job = getattr(_now, "batch", None) or (f"{time.time():.6f}", 0)
    with _lock, db() as c:
        c.execute("insert into acts(batch,job,at,kind,data,words) values(?,?,?,?,?,?)", (key, job, time.time(), kind, json.dumps(data), words[:200]))
        c.execute("delete from acts where id<=(select max(id) from acts)-?", (KEPT,))


def listed(most=40, job=0):
    """The last acts, one line for what belongs together."""
    with _lock:
        rows = db().execute("select batch,job,max(at),group_concat(words,' · '),max(undone) from acts where (?=0 or job=?) group by batch order by max(at) desc limit ?", (job, job, most)).fetchall()
    return [dict(batch=b, job=j, at=at, words=w, undone=bool(u)) for b, j, at, w, u in rows]


def clear():
    with _lock, db() as c:
        c.execute("delete from acts")


def since(job, at):
    """What a task has changed from that moment on, each thing in its own words."""
    with _lock:
        return [w for w, in db().execute("select words from acts where job=? and at>=? and undone is null order by id", (job, at))][-30:]


# --- the Recycle Bin, which knows where each thing came from

def binned(path, at=None):
    """(the thing in the bin, its note) for what was deleted from this place, at that time when it is known. The same name can lie there many times."""
    found, want = [], os.path.normcase(str(path))
    for drive in {Path(path).anchor or "C:\\"}:
        for note_ in Path(drive, "$Recycle.Bin").glob("S-1-5-21-*/$I*"):
            try:
                raw = note_.read_bytes()
                version, _, when = struct.unpack_from("<QQQ", raw)
                name = raw[28:].decode("utf-16-le").rstrip("\0") if version == 2 else raw[24:].decode("utf-16-le").split("\0")[0]
                held = note_.with_name("$R" + note_.name[2:])
                if os.path.normcase(name) == want and held.exists():
                    found.append((when, held, note_))
            except (OSError, ValueError, struct.error):
                continue
    if not found:
        return None
    # Windows counts in tenths of a millionth of a second since 1601.
    return (max(found) if at is None else min(found, key=lambda f: abs(f[0] / 1e7 - 11644473600 - at)))[1:]


def state(path):
    """Size and time of a file, or how much a folder holds."""
    path = Path(path)
    if path.is_dir():
        files = [f for f in path.rglob("*") if f.is_file()]
        return [sum(f.stat().st_size for f in files), len(files)]
    s = path.stat()
    return [s.st_size, int(s.st_mtime)]


def same(path, data):
    """Nobody has touched it since."""
    try:
        return Path(path).exists() and state(path) == data.get("state")
    except OSError:
        return False


def back(kind, d):
    """Takes one act back. Returns what stands in the way, or nothing."""
    import pc
    if kind == "made":
        if not Path(d["path"]).exists():
            return ""
        if not same(d["path"], d):
            return f"{Path(d['path']).name} was changed since, so it stays."
        pc.recycle(d["path"], quiet=True)
    elif kind == "moved":
        if not Path(d["to"]).exists():
            return f"{Path(d['to']).name} is no longer where I put it."
        if Path(d["path"]).exists():
            return f"There is something else at {Path(d['path']).name} now."
        Path(d["path"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(d["to"], d["path"])
    elif kind == "deleted":
        if Path(d["path"]).exists():
            return f"There is something else at {Path(d['path']).name} now."
        held = binned(d["path"], d.get("at"))
        if not held:
            return f"{Path(d['path']).name} is no longer in the Recycle Bin."
        Path(d["path"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(held[0], d["path"])
        held[1].unlink(missing_ok=True)
    elif kind == "added":
        if not same(d["path"], d):
            return f"{Path(d['path']).name} was changed since, so it stays."
        with open(d["path"], "r+b") as f:
            f.truncate(d["length"])
    return ""


def undo(key=""):
    """Takes back what was done last, or one batch. Returns (what was taken back, what was not and why)."""
    with _lock:
        row = db().execute("select batch from acts where undone is null and (?='' or batch=?) order by id desc limit 1", (key, key)).fetchone()
        if not row:
            raise Problem("There is nothing I could take back.")
        done, stays = [], []
        for id, kind, data, words, at in db().execute("select id,kind,data,words,at from acts where batch=? and undone is null order by id desc", row).fetchall():
            try:
                trouble = back(kind, dict(json.loads(data), at=at))
            except OSError as problem:
                trouble = f"{words}: {problem.strerror or 'Windows does not allow it'}."
            if trouble:
                stays.append(trouble)
                if kind in ("moved", "deleted", "made"):       # the older ones rest on this one
                    break
            else:
                done.append(words)
                with db() as c:
                    c.execute("update acts set undone=? where id=?", (time.time(), id))
        return done, stays
