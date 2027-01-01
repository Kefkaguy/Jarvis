"""All screens of this PC and what lies on them, and the programs nobody looks into."""
from ctypes import wintypes as wt
import ctypes as ct
import json
import threading
import apps
import components
import screen
from assets import HOME

FILE = HOME / "private.json"
_lock = threading.Lock()


class Info(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("all", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def listed():
    """Every screen, from left to right, with a name somebody would use for it."""
    found = []
    kind = ct.WINFUNCTYPE(wt.BOOL, ct.c_void_p, ct.c_void_p, ct.POINTER(wt.RECT), wt.LPARAM)

    def one(handle, dc, rect, _):
        info = Info(ct.sizeof(Info))
        screen.user.GetMonitorInfoW(ct.c_void_p(handle), ct.byref(info))
        r = info.all
        found.append(dict(left=r.left, top=r.top, right=r.right, bottom=r.bottom, main=bool(info.flags & 1)))
        return True
    screen.user.EnumDisplayMonitors(None, None, kind(one), 0)
    return named(found)


def named(found):
    found = sorted(found, key=lambda m: (m["left"], m["top"]))
    if len(found) > 1:
        side = len({m["left"] for m in found}) > 1
        places = ("left", "right") if side else ("upper", "lower")
        for n, m in enumerate(found):
            where = places[0] if n == 0 else places[1] if n == len(found) - 1 else "middle" if len(found) == 3 else f"{n + 1}."
            m["name"] = f"{where} screen" + (" (main)" if m["main"] else "")
    elif found:
        found[0]["name"] = "the screen"
    for n, m in enumerate(found, 1):
        m["n"] = n
    return found


def of(rect, screens):
    """The screen that holds most of a window."""
    def shared(m):
        return max(0, min(rect[2], m["right"]) - max(rect[0], m["left"])) * max(0, min(rect[3], m["bottom"]) - max(rect[1], m["top"]))
    best = max(screens, key=shared, default=None)
    return best if best and shared(best) else None


def overview(longest=90):
    """What can be seen on each screen, the window on top first. Private ones are only said to be there."""
    import sight
    screens = listed()
    on = {m["n"]: [] for m in screens}
    for handle, app in apps.windows():
        if screen.user.IsIconic(wt.HWND(handle)):
            continue
        try:
            m = of(screen.bounds(handle), screens)
        except (OSError, ValueError):
            continue
        if m:
            on[m["n"]].append((handle, app["name"]))
    return [dict(name=m["name"], n=m["n"], handle=on[m["n"]][0][0] if on[m["n"]] else None, windows=[
        "a private window" if sight.private(h, name) else f"{name}: {sight.title(h)[:longest]}" for h, name in on[m["n"]][:4]]) for m in screens]


def context():
    """For a prompt, only when there is more than one screen."""
    screens = overview()
    return dict(their_screens={m["name"]: m["windows"] for m in screens}) if len(screens) > 1 else {}


# --- programs he never looks into

def hidden():
    try:
        rows = json.loads(FILE.read_text(encoding="utf8"))
        return [r for r in rows if isinstance(r, dict) and r.get("name")]
    except (OSError, ValueError):
        return []


def hide(name, exe="", on=True):
    """The owner's own list. It holds for looking, reading, noting and pressing."""
    with _lock:
        rows = [r for r in hidden() if r["name"].lower() != name.strip().lower()]
        if on and name.strip():
            rows.append(dict(name=name.strip()[:80], exe=exe.lower()[:80]))
        components.write(FILE, rows)
        return rows


def excluded(handle, name=""):
    """Whether this window belongs to a program on that list."""
    rows = hidden()
    if not rows:
        return False
    if not name and handle:
        name = next((app["name"] for h, app in apps.windows() if h == handle), "")
    exe = ""
    if handle and any(r["exe"] for r in rows):
        pid = wt.DWORD()
        screen.user.GetWindowThreadProcessId(wt.HWND(handle), ct.byref(pid))
        exe = (apps.process_path(pid.value) or "").replace("/", "\\").rsplit("\\", 1)[-1].lower().removesuffix(".exe")
    return any(r["name"].lower() == name.lower() or exe and r["exe"].removesuffix(".exe") == exe for r in rows)
