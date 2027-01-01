"""Jarvis outside his window: the orb that floats over the desktop, the clear panel with what matters now, the small window, and the keys that work from
any program. What is shown is measured or comes from his own lists. The panel lets every click through and both leave full-screen programs alone.
"""
from ctypes import wintypes as wt
from datetime import datetime, timedelta
import ctypes as ct
import json
import math
import time
import psutil
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QMenu, QWidget
import hardware
import screen
from overlay import letters
from rpc import Problem

CLEAR = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
PARTS = ("clock", "next", "task", "pc", "music", "words")       # what the clear panel can hold
# What can be done with keys from any program. The page has its own list, see ui/src/keys.ts
GLOBAL = dict(talk=("Ctrl+Alt+J", 721), show=("Ctrl+Alt+O", 722), hud=("Ctrl+Alt+H", 723), compact=("Ctrl+Alt+K", 724), screen=("Ctrl+Alt+N", 725))
MODS = dict(alt=1, ctrl=2, shift=4, win=8)
NAMED = dict(space=0x20, enter=0x0D, tab=9, escape=0x1B, left=0x25, up=0x26, right=0x27, down=0x28, home=0x24, end=0x23, insert=0x2D, delete=0x2E, pageup=0x21, pagedown=0x22)


def keys_of(text):
    """(modifiers, key) as Windows wants them, or nothing when it is no shortcut. At least Ctrl, Alt or Win has to be in it, or typing would set it off."""
    parts = [p.strip().lower() for p in str(text or "").split("+") if p.strip()]
    mods = sum({MODS[p] for p in parts if p in MODS})
    rest = [p for p in parts if p not in MODS]
    if len(rest) != 1 or not mods & 11:
        return None
    k = rest[0]
    code = ord(k.upper()) if len(k) == 1 and k.isascii() and k.isalnum() else 0x6F + int(k[1:]) if k[0] == "f" and k[1:].isdigit() and 1 <= int(k[1:]) <= 24 else NAMED.get(k)
    return (mods | 0x4000, code) if code else None


def filled():
    """Whether a game, a film or a presentation has the whole screen."""
    state = ct.c_int()
    return not ct.windll.shell32.SHQueryUserNotificationState(ct.byref(state)) and state.value in (2, 3, 4)


class Orb(QWidget):
    """His core in small. A click talks to him, dragging moves him, a double click opens the window."""
    SIZE = 108

    def __init__(self, owner):
        super().__init__(None, CLEAR)
        self.owner, self.turn, self.calm, self.pressed, self.moved, self.past = owner, 0., 0., None, False, [0.] * 12
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to talk, double click to open, drag to move")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.beat)
        self.click = QTimer(self, singleShot=True, interval=230)
        self.click.timeout.connect(owner.app.record)

    def showEvent(self, _):
        self.timer.start(70)

    def hideEvent(self, _):
        self.timer.stop()

    def beat(self):
        s = self.owner.state()
        live = s.get("phase") in ("listening", "speaking", "thinking", "acting", "loading")
        self.timer.setInterval(33 if live else 90)
        self.turn += (.055 if s.get("phase") in ("thinking", "acting") else .016) * (1 if live else 1.6)
        bands = (list(s.get("bands") or []) + [0.] * 12)[:12]
        self.past = [max(b, p * .78) for b, p in zip(bands, self.past)]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.draw(p, QRectF(self.rect()), self.owner.state(), self.owner.accent(), self.owner.busy())
        p.end()

    def draw(self, p, room, s, ion, progress=None):
        c, r, phase = room.center(), room.width() * .335, s.get("phase", "idle")
        glow = QRadialGradient(c, room.width() / 2)
        dark = 200 if phase != "asleep" else 130
        glow.setColorAt(0, QColor(7, 10, 14, dark)); glow.setColorAt(.74, QColor(7, 10, 14, dark - 20)); glow.setColorAt(.8, QColor(7, 10, 14, 0))
        p.setPen(Qt.NoPen); p.setBrush(glow); p.drawEllipse(c, room.width() * .41, room.width() * .41)
        opened, tube, pitch = dict(listening=(.62, .34, 1.15), thinking=(.42, .55, .6), speaking=(.55, .42, .75), acting=(.6, .42, .86), asleep=(.62, .26, .1)).get(phase, (.54, .46, .45))
        cos, sin, warm = math.cos(pitch), math.sin(pitch), phase == "error"
        lit = QColor("#ff7d6b") if warm else ion
        for shell, strands in ((1., 30), (.72, 16)):
            for i in range(strands):
                a = i / strands * math.tau
                loud = self.past[min(11, int(abs((a / math.tau + .25) % 1 * 2 - 1) * 11))]
                path, near = QPainterPath(), 0.
                for j in range(19):
                    b = j / 18 * math.tau
                    t = tube * shell * (1 + loud * .5)
                    x0, y0 = opened + t * math.cos(b), t * math.sin(b)
                    th = a + self.turn * (1 if shell == 1. else -.7) + .55 * math.sin(b)
                    x, y, z = x0 * math.cos(th), y0, x0 * math.sin(th)
                    y, z = y * cos - z * sin, y * sin + z * cos
                    lens = 3.4 / (3.4 - z)
                    q = QPointF(c.x() + x * lens * r, c.y() - y * lens * r)
                    path.moveTo(q) if not j else path.lineTo(q)
                    near += z
                near = max(0., min(1., .5 + near / 19))
                col = QColor(lit if loud > .25 or i % 5 == 0 else QColor("#a9bccb"))
                col.setAlphaF(min(1., (.14 + .5 * near) * (.35 if phase == "asleep" else 1) + loud * .4))
                p.setPen(QPen(col, .9)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        if progress is not None:        # how far the task is that he works on
            ring = QRectF(0, 0, room.width() * .9, room.width() * .9)
            ring.moveCenter(c)
            p.setPen(QPen(QColor(255, 255, 255, 34), 2.4)); p.drawEllipse(ring)
            p.setPen(QPen(ion, 2.6, Qt.SolidLine, Qt.RoundCap)); p.drawArc(ring, 90 * 16, -int(360 * 16 * max(.02, progress)))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pressed, self.moved = e.globalPosition().toPoint() - self.pos(), False

    def mouseMoveEvent(self, e):
        if self.pressed is not None:
            to = e.globalPosition().toPoint() - self.pressed
            if self.moved or (to - self.pos()).manhattanLength() > 5:
                self.moved = True
                self.move(to)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.moved:
                self.owner.remember(self)
            elif self.pressed is not None:
                self.click.start()
            self.pressed = None

    def mouseDoubleClickEvent(self, _):
        self.click.stop()
        self.pressed = None
        self.owner.app.bring_up()

    def contextMenuEvent(self, e):
        menu, a = QMenu(self), self.owner
        for name, do in (("Talk", a.app.record), ("Open Jarvis", a.app.bring_up), ("Small window", lambda: a.compact(True)), ("Desktop panel", a.flip_hud)):
            menu.addAction(QAction(name, menu, triggered=lambda _=False, do=do: do()))
        menu.addSeparator()
        menu.addAction(QAction("Hide the orb", menu, triggered=lambda: a.choose("orb", "never")))
        menu.exec(e.globalPos())


class Hud(QWidget):
    """One clear sheet over one screen. It takes no click and no key."""
    def __init__(self, owner):
        super().__init__(None, CLEAR | Qt.WindowTransparentForInput)
        self.owner, self.facts, self.measured = owner, {}, 0.
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.beat)

    def showEvent(self, _):
        self.timer.start(200)

    def hideEvent(self, _):
        self.timer.stop()

    def beat(self):
        now = time.monotonic()
        if now - self.measured > 1:
            self.measured, self.facts = now, self.owner.facts()
            self.update()
        elif self.owner.state().get("phase") in ("listening", "thinking", "speaking"):
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        paint(p, QRectF(self.rect()), self.facts, self.owner.parts(), self.owner.state(), self.owner.accent(), self.owner.said())
        p.end()


def font(size, weight=400):
    f = letters()
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight))
    return f


def words(p, at, text, size, colour, weight=400, room=300, right=True):
    """A line with a soft shadow, readable over any desktop. Returns its height."""
    f = font(size, weight)
    m = QFontMetricsF(f)
    text = m.elidedText(text, Qt.ElideRight, room)
    wide = m.horizontalAdvance(text)
    x = at.x() - wide if right else at.x()
    path = QPainterPath()
    path.addText(QPointF(x, at.y() + m.ascent()), f, text)
    p.setPen(QPen(QColor(0, 0, 0, 46), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush); p.drawPath(path)
    p.fillPath(path, colour)
    return m.height()


def paint(p, room, facts, parts, state, ion, said=""):
    """All of the panel, apart from its window so that it can be looked at in a test."""
    bone, soft = QColor(236, 238, 240, 235), QColor(206, 212, 218, 205)
    x, y = room.right() - 34, room.top() + 30
    if set(parts) - {"words"}:       # a breath of shade, so that the words can be read over a bright picture
        shade = QLinearGradient(room.right() - 430, 0, room.right(), 0)
        for at, dark in ((0, 0), (.45, 78), (1, 150)):
            shade.setColorAt(at, QColor(6, 9, 13, dark))
        p.fillRect(QRectF(room.right() - 430, room.top(), 430, room.height()), shade)
    line = lambda at, share, colour=ion: (p.fillRect(QRectF(x - 190, at, 190, 2.5), QColor(255, 255, 255, 46)), p.fillRect(QRectF(x - 190, at, 190 * max(0., min(1., share)), 2.5), colour))
    if "clock" in parts and facts.get("clock"):
        y += words(p, QPointF(x, y), facts["clock"], 46, bone, 300) - 6
        y += words(p, QPointF(x, y), facts["date"], 15, soft) + 16
    if "next" in parts and facts.get("next"):
        y += words(p, QPointF(x, y), facts["next"][0], 16, bone, 500)
        y += words(p, QPointF(x, y), facts["next"][1], 13, soft) + 16
    if "task" in parts:
        for title, share, step in facts.get("tasks", [])[:3]:
            y += words(p, QPointF(x, y), title, 15, bone, 500) + 5
            line(y, share)
            y += 8
            y += words(p, QPointF(x, y), step, 12, soft) + 12
    if "music" in parts and facts.get("music"):
        y += words(p, QPointF(x, y), facts["music"][0], 15, bone, 500)
        y += words(p, QPointF(x, y), facts["music"][1], 13, soft) + 5
        line(y, facts["music"][2], QColor(236, 238, 240, 200))
        y += 20
    if "pc" in parts:
        for name, share, text in facts.get("pc", []):
            words(p, QPointF(x - 190, y), name, 12, soft, right=False)
            y += words(p, QPointF(x, y), text, 12, bone) + 3
            line(y, share, QColor("#ff7d6b") if share > .92 else ion)
            y += 11
    if "words" in parts and said:
        f = font(23, 420)
        m = QFontMetricsF(f)
        most = min(room.width() * .62, 980)
        rows, row = [], ""
        for w in said.split():
            if m.horizontalAdvance(row + " " + w) > most and row:
                rows.append(row)
                row = w
            else:
                row = (row + " " + w).strip()
        rows = [*rows, row][-3:]
        tall, wide = m.height() * len(rows), max(m.horizontalAdvance(r) for r in rows)
        box = QRectF(room.center().x() - wide / 2 - 26, room.bottom() - 110 - tall, wide + 52, tall + 26)
        p.setPen(Qt.NoPen); p.setBrush(QColor(8, 11, 15, 205)); p.drawRoundedRect(box, 15, 15)
        p.setPen(bone); p.setFont(f)
        for i, r in enumerate(rows):
            p.drawText(QPointF(room.center().x() - m.horizontalAdvance(r) / 2, box.top() + 13 + m.ascent() + i * m.height()), r)


class Companion:
    def __init__(self, app):
        self.app, self.orb, self.hud, self.wide, self.caught, self.spoken_at = app, None, None, None, {}, 0.
        self.timer = QTimer(app)
        self.timer.timeout.connect(self.settle)
        self.timer.start(700)
        QGuiApplication.instance().screenRemoved.connect(lambda _: QTimer.singleShot(400, self.back_on_screen))

    # --- what they ask for

    def value(self, key, default, kind=str):
        return self.app.prefs.value("ui/" + key, default, type=kind)

    def choose(self, key, value):
        """From a menu or a key: the same as on the page, which then shows it as well."""
        self.app.desk.set(key, value)
        self.app.view.bridge.emit("prefs", self.app.desk.prefs())

    def state(self):
        return self.app.surface.previous or {}

    def accent(self):
        c = QColor(self.value("accent", "") or "#58c0ff")
        return c if c.isValid() else QColor("#58c0ff")

    def parts(self):
        chosen = [x for x in self.value("hud_parts", ",".join(PARTS)).split(",") if x in PARTS]
        return chosen

    def busy(self):
        """How far the task is that he works on, or nothing."""
        job = next((j for j in self.app.chores.jobs.listed() if j["state"] == "running"), None) if hasattr(self.app, "chores") else None
        return job["progress"] if job else None

    def said(self):
        """What is being said right now: their words while they come, then his."""
        a, s = self.app, self.state()
        if a.partial and (a.capturing or a.transcribing):
            return a.partial
        if s.get("phase") == "speaking" and a.answer:
            return a.answer
        return ""

    def facts(self):
        """Everything the panel can show. Each part is left out when there is nothing to say."""
        a, s, now = self.app, self.state(), datetime.now()
        out = dict(clock=f"{now:%H:%M}", date=f"{now:%A, %d %B}")
        try:
            e = next((e for e in a.agenda.between(now.date(), now.date() + timedelta(1)) if e["start"] is not None and not e.get("planned") and datetime.fromisoformat(e["on"]) + timedelta(minutes=e["start"]) > now), None)
            if e:
                out["next"] = (e["title"], f"{e['start'] // 60:02d}:{e['start'] % 60:02d}" + ("" if e["on"] == now.date().isoformat() else " tomorrow"))
        except Exception:       # the calendar is not worth a broken panel
            pass
        out["tasks"] = [(j["title"], j["progress"], next((x["do"] for x in j["steps"] if x["state"] == "running"), "Planning")) for j in a.chores.jobs.listed() if j["state"] in ("running", "asks")]
        if s.get("track"):
            out["music"] = (s["track"], s.get("artist", ""), (s.get("position") or 0) / max(1, s.get("duration") or 1))
        memory, cards = psutil.virtual_memory(), hardware.graphics()
        out["pc"] = [("Processor", (c := psutil.cpu_percent()) / 100, f"{c:.0f} %"), ("Memory", memory.percent / 100, f"{memory.percent:.0f} %")]
        if cards and cards[0].get("busy") is not None:
            out["pc"].append(("Graphics", cards[0]["busy"] / 100, f"{cards[0]['busy']} %"))
        return out

    # --- the two windows

    def settle(self):
        """Shows and hides what belongs to this moment."""
        a = self.app
        if not a.running or a.onboarding:
            return
        full, want = filled(), self.value("orb", "closed")
        away = not a.isVisible() or a.isMinimized()
        self.keep("orb", Orb, not full and (want == "always" or want == "closed" and away) and not self.small())
        self.keep("hud", Hud, not full and self.value("hud", False, bool))

    def keep(self, name, make, wanted):
        one = getattr(self, name)
        if wanted and not one:
            one = make(self)
            setattr(self, name, one)
            self.place(name, one)
            one.show()
            screen.user.SetWindowLongPtrW(wt.HWND(int(one.winId())), -20, screen.user.GetWindowLongPtrW(wt.HWND(int(one.winId())), -20) | 0x80 | 0x08000000)     # no entry in the task bar, no focus
        elif one and not wanted:
            setattr(self, name, None)
            one.close()
            one.deleteLater()

    def screen_of(self, key):
        rows = QGuiApplication.screens()
        return rows[min(len(rows) - 1, max(0, self.value(key, 0, int)))]

    def place(self, name, one):
        if name == "hud":
            return one.setGeometry(self.screen_of("hud_screen").geometry())
        spot = self.value("orb_at", "")
        try:
            x, y = map(int, spot.split(","))
        except ValueError:
            room = QGuiApplication.primaryScreen().availableGeometry()
            x, y = room.right() - Orb.SIZE - 26, room.bottom() - Orb.SIZE - 26
        one.move(x, y)
        self.inside(one)

    @staticmethod
    def inside(one):
        """A screen that was pulled out must not take a window with it."""
        if not any(s.availableGeometry().contains(one.frameGeometry().center()) for s in QGuiApplication.screens()):
            room = QGuiApplication.primaryScreen().availableGeometry()
            one.move(room.right() - one.width() - 26, room.bottom() - one.height() - 26)

    def remember(self, orb):
        self.inside(orb)
        self.app.prefs.setValue("ui/orb_at", f"{orb.x()},{orb.y()}")

    def back_on_screen(self):
        self.inside(self.app)
        if self.orb:
            self.inside(self.orb)
        if self.hud:
            self.place("hud", self.hud)

    def flip_hud(self):
        self.choose("hud", not self.value("hud", False, bool))

    def screens(self):
        main = QGuiApplication.primaryScreen()
        return [dict(number=i, name=(s.model() or s.name()).strip() or f"Screen {i + 1}", wide=round(s.geometry().width() * s.devicePixelRatio()), tall=round(s.geometry().height() * s.devicePixelRatio()), main=s is main,
                     here=s is self.app.screen()) for i, s in enumerate(QGuiApplication.screens())]

    def next_screen(self, number=None):
        """The window on another screen, at the same place and as large as there is room."""
        rows, a = QGuiApplication.screens(), self.app
        if len(rows) < 2:
            raise Problem("There is only one screen.")
        here = rows.index(a.screen())
        there = rows[(here + 1) % len(rows) if number is None else max(0, min(len(rows) - 1, int(number)))]
        big, old, new = a.isMaximized(), rows[here].availableGeometry(), there.availableGeometry()
        if big:
            a.showNormal()
        a.resize(min(a.width(), new.width() - 40), min(a.height(), new.height() - 40))
        x = new.x() + round((a.x() - old.x()) / max(1, old.width()) * new.width())
        y = new.y() + round((a.y() - old.y()) / max(1, old.height()) * new.height())
        a.move(max(new.x(), min(new.right() - a.width(), x)), max(new.y(), min(new.bottom() - a.height(), y)))
        if big:
            a.showMaximized()

    # --- the small window

    def small(self):
        return self.wide is not None

    def compact(self, on=None):
        """A narrow strip with the core, what is said and a line to write in. It stays above other windows."""
        a, on = self.app, not self.small() if on is None else on
        if on == self.small():
            return on and a.bring_up()
        if on:
            a.showNormal()
            self.wide = (a.saveGeometry(), a.minimumSize())
            room = a.screen().availableGeometry()
            a.setMinimumSize(380, 150)
            a.resize(440, 190)
            a.move(room.right() - a.width() - 24, room.bottom() - a.height() - 24)
        else:
            shape, least = self.wide
            self.wide = None
            a.setMinimumSize(least)
            a.restoreGeometry(shape)
        screen.user.SetWindowPos(wt.HWND(int(a.winId())), wt.HWND(-1 if on else -2), 0, 0, 0, 0, 0x13)
        a.grip.setVisible(not on)
        a.view.bridge.emit("compact", on)
        a.raise_()

    # --- keys

    def chosen_keys(self):
        try:
            mine = json.loads(self.value("keys", "{}"))
        except ValueError:
            mine = {}
        return {k: str(mine.get(k, first)) for k, (first, _) in GLOBAL.items()}, mine

    def take_keys(self):
        """Asks Windows for them. Returns the ones another program has."""
        hwnd, lost = ct.c_void_p(int(self.app.winId())), []
        own, _ = self.chosen_keys()
        for name, (_, number) in GLOBAL.items():
            screen.user.UnregisterHotKey(hwnd, number)
            if own[name] and (name != "talk" or self.app.enabled("hotkey")):
                keys = keys_of(own[name])
                if not keys or not screen.user.RegisterHotKey(hwnd, number, *keys):
                    lost.append(own[name])
        self.caught = {number: name for name, (_, number) in GLOBAL.items()}
        return lost

    def pressed(self, number):
        name = self.caught.get(number)
        a = self.app
        if name == "talk":
            a.record()
        elif name == "show":
            a.hide() if a.isVisible() and a.isActiveWindow() and not self.small() else a.bring_up()
        elif name == "hud":
            self.flip_hud()
        elif name == "compact":
            if not a.isVisible():
                a.bring_up()
            self.compact()
        elif name == "screen":
            try:
                self.next_screen()
            except Problem:
                pass
        return bool(name)

    def close(self):
        self.timer.stop()
        for one in (self.orb, self.hud):
            if one:
                one.close()
