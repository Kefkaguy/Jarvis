"""A workspace: which programs are open, with which folder or file, and where their windows stand. Saved under a name and put back with one word."""
from ctypes import wintypes as wt
from difflib import SequenceMatcher
from pathlib import Path
import ctypes as ct
import json
import os
import subprocess
import time
import psutil
import apps
import components
import monitors
import pc
import screen
import sight
from assets import HOME
from rpc import Problem

FILE = HOME / "workspaces.json"


class Placement(ct.Structure):
    _fields_ = [("length", wt.UINT), ("flags", wt.UINT), ("show", wt.UINT), ("least", wt.POINT), ("most", wt.POINT), ("normal", wt.RECT)]


def load():
    try:
        return [w for w in json.loads(FILE.read_text(encoding="utf8")) if w.get("name")]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def folders():
    """{window: folder} of the open Explorer windows."""
    found = {}
    try:
        import comtypes
        import comtypes.client
        from urllib.parse import unquote, urlparse
        comtypes.CoInitialize()
        for w in comtypes.client.CreateObject("Shell.Application").Windows():
            try:
                url = urlparse(w.LocationURL)
                if url.scheme == "file":
                    found[int(w.HWND)] = unquote(url.path).lstrip("/").replace("/", "\\")
            except Exception:
                continue
    except Exception:
        pass
    return found


def opened(pid):
    """Files and folders a program was started with. Only what is really there, so nothing secret from a command line is kept."""
    try:
        return [str(Path(a)) for a in psutil.Process(pid).cmdline()[1:] if len(a) > 3 and a[1:3] in (":\\", ":/") and Path(a).exists()][:6]
    except (psutil.Error, OSError):
        return []


def standing(handle):
    """Where one window stands and how."""
    p = Placement(ct.sizeof(Placement))
    if not screen.user.GetWindowPlacement(wt.HWND(handle), ct.byref(p)):
        return None
    return dict(box=[p.normal.left, p.normal.top, p.normal.right, p.normal.bottom], show=p.show)


def now():
    """The windows as they stand."""
    out, places = [], folders()
    for handle, app in apps.windows():
        if sight.private(handle, app["name"]):
            continue
        pid, p = wt.DWORD(), Placement(ct.sizeof(Placement))
        screen.user.GetWindowThreadProcessId(wt.HWND(handle), ct.byref(pid))
        if not screen.user.GetWindowPlacement(wt.HWND(handle), ct.byref(p)):
            continue
        exe = apps.process_path(pid.value) or ""
        if not exe:
            continue
        r = p.normal
        out.append(dict(name=app["name"], exe=exe, title=sight.title(handle)[:120], open=[places[handle]] if handle in places else opened(pid.value), box=[r.left, r.top, r.right, r.bottom], show=p.show))
    return out


def save(name, windows=None):
    windows = now() if windows is None else windows
    if not windows:
        raise Problem("There is no window I could remember.")
    name = " ".join(name.split())[:40] or "Workspace"
    rows = [w for w in load() if w["name"].lower() != name.lower()]
    components.write(FILE, [dict(name=name, at=time.time(), windows=windows), *rows][:30])
    return dict(name=name, windows=windows)


def drop(name):
    components.write(FILE, [w for w in load() if w["name"] != name])


def find(name):
    rows = load()
    best = max(rows, key=lambda w: SequenceMatcher(None, w["name"].lower(), name.lower()).ratio() + (name.lower() in w["name"].lower()), default=None)
    if not best or name.strip() and SequenceMatcher(None, best["name"].lower(), name.lower()).ratio() < .5 and name.lower() not in best["name"].lower():
        raise Problem("There is no workspace of that name.", "Saved are: " + ", ".join(w["name"] for w in rows) if rows else "Say “save my workspace as coding” first.")
    return best if name.strip() else rows[0]


def put(handle, w):
    """A window back to its place, on a screen that is there."""
    box, screens = list(w["box"]), monitors.listed()
    if screens and not monitors.of(box, screens):       # the second screen is gone
        main = next((m for m in screens if m["main"]), screens[0])
        wide, tall = box[2] - box[0], box[3] - box[1]
        box = [main["left"] + 40, main["top"] + 40, main["left"] + 40 + min(wide, main["right"] - main["left"] - 80), main["top"] + 40 + min(tall, main["bottom"] - main["top"] - 120)]
    p = Placement(ct.sizeof(Placement), 0, w["show"] if w["show"] in (1, 2, 3) else 1, wt.POINT(-1, -1), wt.POINT(-1, -1), wt.RECT(*box))
    screen.user.SetWindowPlacement(wt.HWND(handle), ct.byref(p))


def here(taken=()):
    """[(window, program file, title)] now."""
    out = []
    for handle, _ in apps.windows():
        pid = wt.DWORD()
        screen.user.GetWindowThreadProcessId(wt.HWND(handle), ct.byref(pid))
        if handle not in taken:
            out.append((handle, (apps.process_path(pid.value) or "").lower(), sight.title(handle)))
    return out


def match(w, windows):
    """The open window that is this one: the same program, and the title most like it."""
    same = [x for x in windows if x[1] == w["exe"].lower()]
    return max(same, key=lambda x: SequenceMatcher(None, x[2], w["title"]).ratio(), default=None)


def restore(name, progress=lambda text: None, active=lambda: True):
    """Opens what is missing and puts every window where it stood. Returns (name, how many stand, what did not come)."""
    space = find(name)
    taken, missing, came = set(), [], 0
    for w in space["windows"]:      # what is open already first, so nothing is opened twice
        found = match(w, here(taken))
        if found and (not w["open"] or SequenceMatcher(None, found[2], w["title"]).ratio() > .5):
            taken.add(found[0])
            put(found[0], w)
            came += 1
        else:
            missing.append(w)
    lost = []
    for w in missing:
        if not active():
            break
        progress("Opening " + w["name"])
        before = {h for h, _, _ in here()}
        try:
            if w["exe"].lower().endswith("\\explorer.exe") and w["open"] and Path(w["open"][0]).is_dir():
                os.startfile(w["open"][0])
            elif Path(w["exe"]).exists() and "\\windowsapps\\" not in w["exe"].lower():
                subprocess.Popen([w["exe"], *[o for o in w["open"] if Path(o).exists()]], cwd=str(Path(w["exe"]).parent), creationflags=subprocess.DETACHED_PROCESS)
            else:
                pc.open_app(w["name"])
        except (OSError, ValueError):
            lost.append(w["name"])
            continue
        until = time.monotonic() + 12
        while time.monotonic() < until and active():
            time.sleep(.4)
            fresh = [x for x in here(taken) if x[0] not in before]
            found = match(w, fresh) or next(iter(fresh), None)
            if found:
                taken.add(found[0])
                time.sleep(.5)      # many programs move their window once more when they start
                put(found[0], w)
                came += 1
                break
        else:
            lost.append(w["name"])
    return space["name"], came, lost
