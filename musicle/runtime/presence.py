"""Short-lived Windows context. No titles, screenshots, input contents or persistent log."""
from collections import Counter, deque
import ctypes as ct
from ctypes import wintypes as wt
import random
import time

import apps


class LastInput(ct.Structure):
    _fields_ = [("size", wt.UINT), ("tick", wt.DWORD)]


def idle_seconds():
    last = LastInput(ct.sizeof(LastInput), 0)
    if not ct.windll.user32.GetLastInputInfo(ct.byref(last)):
        return float("inf")
    return ((ct.windll.kernel32.GetTickCount() - last.tick) & 0xffffffff) / 1000


def available():
    # Windows suppresses notifications on the lock screen, during presentations and full-screen games.
    state = ct.c_int()
    return (idle_seconds() < 90 and ct.windll.shell32.SHQueryUserNotificationState(ct.byref(state)) == 0
            and state.value == 5)


def windows():
    user = ct.WinDLL("user32")
    user.GetForegroundWindow.restype = wt.HWND
    foreground = user.GetForegroundWindow()
    opened, visible = [], []
    focus = ""
    for handle, app in apps.windows():
        name = app["name"][:80]
        if name not in opened:
            opened.append(name)
        if not user.IsIconic(wt.HWND(handle)):
            visible.append(name)
            if handle == foreground:
                focus = name
    # While typing into Jarvis, the previous program can still be a target for controls.
    return dict(focused_app=focus, front_window=focus or next(iter(visible), ""),
                open_apps=list(dict.fromkeys(visible + opened))[:32])


class Presence:
    """All mutable state belongs to the UI thread. Idle gaps never count as work."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.samples = deque(maxlen=40)
        self.last = self.quiet_since = time.monotonic()
        self.minutes = 0
        self.next_at = random.uniform(30, 60)
        self.last_offer = None
        self.pending_break = False
        self.generating = False
        self.previous = ""

    def tick(self, focus, away, reminders, due, now=None):
        now = time.monotonic() if now is None else now
        elapsed, self.last = now - self.last, now
        if away >= 180 or elapsed > 45:
            self.reset()
            self.last = self.quiet_since = now
            return
        self.minutes += max(0, elapsed) / 60
        self.pending_break = reminders and (self.pending_break or due)
        if focus:
            self.samples.append((now, focus))

    def context(self):
        cutoff = time.monotonic() - 600
        recent = [name for when, name in self.samples if when >= cutoff]
        return dict(active_minutes=int(self.minutes),
                    recent_focus=list(dict.fromkeys(reversed(recent)))[:6],
                    focus_samples_10min=dict(Counter(recent).most_common(6)))

    def due(self, occasional, now=None):
        now = time.monotonic() if now is None else now
        if self.generating or now - self.quiet_since < 180 or (
                self.last_offer is not None and now - self.last_offer < 600):
            return False
        return self.pending_break or (occasional and self.minutes >= self.next_at)

    def postpone(self, spoken=""):
        self.generating = False
        self.quiet_since = time.monotonic()
        if spoken:
            self.last_offer = self.quiet_since
            self.previous = spoken
            self.next_at = self.minutes + random.uniform(35, 70)
            self.pending_break = False
