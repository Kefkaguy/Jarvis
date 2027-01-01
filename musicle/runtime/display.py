"""How bright the screens are, and where the windows stand on them."""
from ctypes import wintypes as wt
import ctypes as ct
import apps
import monitors
import pc
import screen
import shellrun
import sight
import workspaces
from rpc import Problem


class Panel(ct.Structure):
    _fields_ = [("handle", wt.HANDLE), ("name", ct.c_wchar * 128)]


def _outside():
    """[(number, handle)] of the screens that can be spoken to over their cable."""
    found = []
    for n, m in enumerate(monitors.listed()):
        spot = wt.POINT((m["left"] + m["right"]) // 2, (m["top"] + m["bottom"]) // 2)
        ct.windll.user32.MonitorFromPoint.restype = wt.HMONITOR
        where, count = wt.HMONITOR(ct.windll.user32.MonitorFromPoint(spot, 2)), wt.DWORD()
        if ct.windll.dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(where, ct.byref(count)) and count.value:
            panels = (Panel * count.value)()
            if ct.windll.dxva2.GetPhysicalMonitorsFromHMONITOR(where, count, panels):
                found += [(n + 1, wt.HANDLE(p.handle)) for p in panels]
    return found


def _ask(handle):
    low, now, high = wt.DWORD(), wt.DWORD(), wt.DWORD()
    for _ in range(3):      # screens answer slowly and not always the first time
        if ct.windll.dxva2.GetMonitorBrightness(handle, ct.byref(low), ct.byref(now), ct.byref(high)) and high.value > low.value:
            return low.value, now.value, high.value
    return None


def brightness(level=None, number=0):
    """[{number, level}] of every screen that can be set. number 0 means all."""
    rows = []
    for n, handle in _outside():
        try:
            if at := _ask(handle):
                low, now, high = at
                if level is not None and number in (0, n):
                    now = round(low + (high - low) * max(0, min(100, int(level))) / 100)
                    ct.windll.dxva2.SetMonitorBrightness(handle, wt.DWORD(now))
                rows.append(dict(number=n, level=round(100 * (now - low) / (high - low))))
        finally:
            ct.windll.dxva2.DestroyPhysicalMonitor(handle)
    if not rows:        # the screen of a laptop goes another way
        now = shellrun.ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1).CurrentBrightness")
        if now.strip().isdigit():
            if level is not None:
                level = max(0, min(100, int(level)))
                shellrun.ps("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=0;Brightness=[byte]$env:JARVIS_A}", JARVIS_A=str(level))
                now = str(level)
            rows.append(dict(number=1, level=int(now)))
    return rows


HOW = ["left", "right", "top", "bottom", "whole_screen", "middle", "side_by_side", "grid", "minimize", "other_screen", "back"]
_before = []


def _bounds(handle):
    """A window has a rim nobody sees. Without it two windows would stand apart."""
    outer, seen = wt.RECT(), wt.RECT()
    screen.user.GetWindowRect(wt.HWND(handle), ct.byref(outer))
    if ct.windll.dwmapi.DwmGetWindowAttribute(wt.HWND(handle), 9, ct.byref(seen), ct.sizeof(seen)):
        return 0, 0, 0, 0
    return seen.left - outer.left, seen.top - outer.top, outer.right - seen.right, outer.bottom - seen.bottom


def _place(handle, left, top, right, bottom):
    screen.user.ShowWindow(wt.HWND(handle), 9)
    a, b, c, d = _bounds(handle)
    screen.user.SetWindowPos(wt.HWND(handle), None, int(left - a), int(top - b), int(right - left + a + c), int(bottom - top + b + d), 0x0014)


def _room(handle):
    class Info(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("all", wt.RECT), ("free", wt.RECT), ("flags", wt.DWORD)]
    screen.user.MonitorFromWindow.restype = wt.HMONITOR
    info = Info(ct.sizeof(Info))
    ct.windll.user32.GetMonitorInfoW(wt.HMONITOR(screen.user.MonitorFromWindow(wt.HWND(handle), 2)), ct.byref(info))
    return info.free.left, info.free.top, info.free.right, info.free.bottom


def arrange(how, names=()):
    """Puts windows somewhere. Without names it is the one in front, or for a grid all that can be seen."""
    global _before
    if how not in HOW:
        raise Problem("I do not know that arrangement.")
    opened = [(h, a["name"]) for h, a in apps.windows() if not sight.private(h, a["name"])]
    if how == "back":
        if not _before:
            raise Problem("I have not moved any window yet.")
        for handle, w in _before:
            if screen.user.IsWindow(wt.HWND(handle)):
                workspaces.put(handle, w)
        n, _before = len(_before), []
        return f"Put {n} windows back."
    chosen, lost = [], []
    for name in [n for n in names if n.strip()]:
        real = pc.match(name, {n for _, n in opened})[0] or next((n for _, n in opened if name.lower() in n.lower() or n.lower() in name.lower()), None)
        handle = next((h for h, n in opened if n == real and h not in [c[0] for c in chosen]), None)
        chosen.append((handle, real)) if handle else lost.append(name)
    if lost:
        raise Problem(f"{', '.join(lost)} is not open.", "Open now: " + ", ".join(dict.fromkeys(n for _, n in opened)))
    if not chosen:
        front = screen.front()[0]
        seen = [(h, n) for h, n in opened if not screen.user.IsIconic(wt.HWND(h))]
        chosen = seen[:2] if how == "side_by_side" else seen[:9] if how == "grid" else [(h, n) for h, n in opened if h == front] or seen[:1]
    if not chosen:
        raise Problem("There is no window open.")
    _before = [(h, dict(box=w["box"], show=w["show"])) for h, _ in chosen if (w := workspaces.standing(h))]
    left, top, right, bottom = _room(chosen[0][0])
    wide, tall, n = right - left, bottom - top, len(chosen)
    if how == "side_by_side" or n > 1 and how in ("left", "right"):
        chosen = chosen[::-1] if how == "right" else chosen
        for i, (h, _) in enumerate(chosen):
            _place(h, left + wide * i / n, top, left + wide * (i + 1) / n, bottom)
    elif how == "grid":
        across = 1 if n < 2 else 2 if n < 5 else 3
        rows = -(-n // across)
        for i, (h, _) in enumerate(chosen):
            inrow = across if i // across < rows - 1 else n - across * (rows - 1)
            x, y = i % across, i // across
            _place(h, left + wide * x / inrow, top + tall * y / rows, left + wide * (x + 1) / inrow, top + tall * (y + 1) / rows)
    else:
        for h, _ in chosen:
            if how == "minimize":
                screen.user.ShowWindow(wt.HWND(h), 6)
            elif how == "whole_screen":
                screen.user.ShowWindow(wt.HWND(h), 3)
            elif how == "other_screen":
                all_ = monitors.listed()
                if len(all_) < 2:
                    raise Problem("There is only one screen.")
                here = next((i for i, m in enumerate(all_) if m["left"] <= left < m["right"] and m["top"] <= top < m["bottom"]), 0)
                m = all_[(here + 1) % len(all_)]
                full = screen.user.IsZoomed(wt.HWND(h))
                w, t = m["right"] - m["left"], m["bottom"] - m["top"]
                _place(h, m["left"] + w * .1, m["top"] + t * .08, m["left"] + w * .9, m["top"] + t * .88)
                if full:
                    screen.user.ShowWindow(wt.HWND(h), 3)
            else:
                box = dict(left=(0, 0, .5, 1), right=(.5, 0, 1, 1), top=(0, 0, 1, .5), bottom=(0, .5, 1, 1), middle=(.15, .1, .85, .9))[how]
                _place(h, left + wide * box[0], top + tall * box[1], left + wide * box[2], top + tall * box[3])
    return f"{', '.join(n for _, n in chosen)}: {how.replace('_', ' ')}."
