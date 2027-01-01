"""What he draws over other programs: a frame around a thing, an arrow to it, numbers and short notes, and the small panel of a guide.

The drawing lets every click through, takes no focus and does not appear in screenshots, his own included. Places are given in pixels of
the real screen. Everything here belongs to the window's thread.
"""
from ctypes import wintypes as wt
import ctypes as ct
import math
import time
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget
import screen

ION, BONE, NIGHT = QColor("#58c0ff"), QColor("#eceef0"), QColor(12, 15, 19, 242)
UNSEEN = 0x11       # left out of every picture of the screen


def letters():
    font = QFont()
    font.setFamilies(["Onest", "Segoe UI Variable Text", "Segoe UI"])
    return font


def share(mark, rect, shift=(0, 0), ratio=1.):
    """A mark's box on one screen: from pixels of the desk to points of that screen."""
    x, y, w, h = mark["box"]
    return QRectF((x + shift[0] - rect.x()) / ratio, (y + shift[1] - rect.y()) / ratio, w / ratio, h / ratio)


def beside(box, size, room, gap=26, avoid=()):
    """Where a note of this size stands: near the thing, on the screen, and neither on it nor on another note."""
    w, h = size
    spots = [(box.right() + gap, box.center().y() - h / 2), (box.left() - gap - w, box.center().y() - h / 2),
             (box.center().x() - w / 2, box.bottom() + gap), (box.center().x() - w / 2, box.top() - gap - h)]
    fits = lambda r: room.contains(r) and not r.intersects(box.adjusted(-6, -6, 6, 6)) and not any(r.intersects(a) for a in avoid)
    for x, y in spots:
        y = max(room.top() + 8, min(room.bottom() - h - 8, y)) if x > box.right() or x < box.left() - w else y
        x = max(room.left() + 8, min(room.right() - w - 8, x)) if not (x > box.right() or x < box.left() - w) else x
        if fits(r := QRectF(x, y, w, h)):
            return r
    # A thing as large as the screen: then the note lies at its lower edge.
    return QRectF(max(room.left() + 8, min(room.right() - w - 8, box.center().x() - w / 2)), room.bottom() - h - 48, w, h)


class Sheet(QWidget):
    """One clear sheet over one screen."""

    def __init__(self, owner, place):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.owner, self.place = owner, place
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setGeometry(place.geometry())
        screen.user.SetWindowDisplayAffinity(wt.HWND(int(self.winId())), UNSEEN)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        draw(painter, self.owner.marks, QRectF(self.rect()), self.place.geometry().topLeft(), self.place.devicePixelRatio(), self.owner.age(), self.owner.shift, self.owner.dim)
        painter.end()


def draw(painter, marks, room, origin, ratio=1., age=9., shift=(0, 0), dim=False):
    """All marks that lie in this room. Kept apart from the window so that it can be looked at in a test."""
    boxes = [(m, share(m, origin_rect(origin), shift, ratio)) for m in marks]
    boxes = [(m, b.adjusted(-7, -6, 7, 6)) for m, b in boxes if b.intersects(room)]
    if not boxes:
        return
    come = min(1., age / .32)
    come = 1 - (1 - come) ** 3
    if dim:
        veil = QPainterPath()
        veil.addRect(room)
        for _, b in boxes:
            hole = QPainterPath()
            hole.addRoundedRect(b, 9, 9)
            veil = veil.subtracted(hole)
        painter.fillPath(veil, QColor(4, 6, 9, int(112 * come)))
    beat = .5 + .5 * math.sin(age * 3.4)
    taken = []
    for m, b in boxes:
        grown = b.adjusted(-14 * (1 - come), -14 * (1 - come), 14 * (1 - come), 14 * (1 - come))
        for width, alpha in ((9 + 4 * beat, 26), (5, 50)):        # a soft light around the line
            painter.setPen(QPen(QColor(88, 192, 255, int(alpha * come)), width))
            painter.setBrush(Qt.NoBrush)
            outline(painter, m, grown)
        painter.setPen(QPen(QColor(ION.red(), ION.green(), ION.blue(), int(255 * come)), 2.2))
        outline(painter, m, grown)
        taken.append(b)
    font = letters()
    font.setPixelSize(14)
    for m, b in boxes:
        text = m.get("text", "")
        if m.get("n"):
            badge(painter, QPointF(b.left(), b.top()), str(m["n"]), come)
        if not text:
            continue
        painter.setFont(font)
        lines = QFontMetricsF(font).boundingRect(QRectF(0, 0, 250, 400), int(Qt.TextWordWrap), text)
        note = beside(b, (lines.width() + 26, lines.height() + 18), room, 34, [t for t in taken if t is not b])
        taken.append(note)
        arrow(painter, note, b, come)
        painter.setPen(QPen(QColor(88, 192, 255, int(90 * come)), 1))
        painter.setBrush(QColor(NIGHT.red(), NIGHT.green(), NIGHT.blue(), int(NIGHT.alpha() * come)))
        painter.drawRoundedRect(note, 9, 9)
        painter.setPen(QColor(BONE.red(), BONE.green(), BONE.blue(), int(255 * come)))
        painter.drawText(note.adjusted(13, 9, -13, -9), int(Qt.TextWordWrap | Qt.AlignVCenter), text)


def origin_rect(point):
    return QRectF(point.x(), point.y(), 0, 0)


def outline(painter, mark, box):
    if mark.get("shape") == "circle":
        side = max(box.width(), box.height())
        painter.drawEllipse(box.center(), side / 2, side / 2)
    else:
        painter.drawRoundedRect(box, 9, 9)


def badge(painter, at, text, come):
    glow = QRadialGradient(at, 17)
    glow.setColorAt(.6, QColor(88, 192, 255, int(90 * come)))
    glow.setColorAt(1, QColor(88, 192, 255, 0))
    painter.setPen(Qt.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(at, 17, 17)
    painter.setBrush(QColor(88, 192, 255, int(255 * come)))
    painter.drawEllipse(at, 11, 11)
    font = letters()
    font.setPixelSize(13)
    font.setWeight(QFont.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor(6, 18, 28, int(255 * come)))
    painter.drawText(QRectF(at.x() - 11, at.y() - 11, 22, 22), Qt.AlignCenter, text)


def arrow(painter, note, box, come):
    """A bent line from the note to the nearest edge of the thing."""
    end = QPointF(max(box.left(), min(box.right(), note.center().x())), max(box.top(), min(box.bottom(), note.center().y())))
    start = QPointF(max(note.left(), min(note.right(), end.x())), max(note.top(), min(note.bottom(), end.y())))
    dx, dy = end.x() - start.x(), end.y() - start.y()
    length = math.hypot(dx, dy)
    if length < 16:
        return
    ux, uy = dx / length, dy / length
    end = QPointF(end.x() - ux * 5, end.y() - uy * 5)
    bend = QPointF((start.x() + end.x()) / 2 - uy * length * .16, (start.y() + end.y()) / 2 + ux * length * .16)
    path = QPainterPath(start)
    path.quadTo(bend, end)
    painter.setBrush(Qt.NoBrush)
    for width, color in ((6, QColor(88, 192, 255, int(40 * come))), (2.2, QColor(88, 192, 255, int(255 * come)))):
        painter.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap))
        painter.drawPath(path)
    turn = math.atan2(end.y() - bend.y(), end.x() - bend.x())
    head = QPainterPath(end)
    for side in (2.62, -2.62):
        head.lineTo(end.x() + 12 * math.cos(turn + side), end.y() + 12 * math.sin(turn + side))
    head.closeSubpath()
    painter.fillPath(head, QColor(88, 192, 255, int(255 * come)))


class Panel(QWidget):
    """The step of a guide in words, with what can be done about it. It can be dragged, and it never takes the keyboard away."""
    chosen = Signal(str)
    BUTTONS = (("next", "Done"), ("do", "Do it for me"), ("stop", "Stop"))

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.text, self.count, self.busy, self.hot, self.held, self.moved = "", 0, False, "", None, False
        screen.user.SetWindowDisplayAffinity(wt.HWND(int(self.winId())), UNSEEN)

    def tell(self, text, count, busy=False):
        self.text, self.count, self.busy = text, count, busy
        font = self.letter(15)
        box = QFontMetricsF(font).boundingRect(QRectF(0, 0, 320, 600), int(Qt.TextWordWrap), text)
        self.resize(364, int(box.height()) + 88)
        self.update()

    @staticmethod
    def letter(size, bold=False):
        font = letters()
        font.setPixelSize(size)
        font.setWeight(QFont.Medium if bold else QFont.Normal)
        return font

    def spots(self):
        """(key, words, box) of the buttons."""
        out, x = [], 18
        for key, words in self.BUTTONS:
            w = QFontMetricsF(self.letter(13)).horizontalAdvance(words) + 24
            out.append((key, words, QRectF(x, self.height() - 44, w, 28)))
            x += w + 6
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(88, 192, 255, 70), 1))
        p.setBrush(NIGHT)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 13, 13)
        p.setFont(self.letter(15))
        p.setPen(BONE)
        p.drawText(QRectF(20, 16, self.width() - 40, self.height() - 72), int(Qt.TextWordWrap), self.text)
        p.setFont(self.letter(13))
        for key, words, box in self.spots():
            first = key == "next"
            if first or self.hot == key:
                p.setPen(Qt.NoPen)
                p.setBrush(ION if first and not self.busy else QColor(255, 255, 255, 26))
                p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor(6, 18, 28) if first and not self.busy else QColor("#a8aeb6") if self.hot != key else BONE)
            p.drawText(box, Qt.AlignCenter, "One moment" if first and self.busy else words)
        if self.count:
            p.setPen(QColor("#747b84"))
            p.drawText(QRectF(self.width() - 80, self.height() - 44, 62, 28), Qt.AlignVCenter | Qt.AlignRight, f"Step {self.count}")

    def under(self, at):
        return next((key for key, _, box in self.spots() if box.contains(at)), "")

    def mouseMoveEvent(self, e):
        if self.held is not None:
            self.move(self.pos() + (e.position() - self.held).toPoint())
            self.moved = True
        elif (hot := self.under(e.position())) != self.hot:
            self.hot = hot
            self.update()

    def mousePressEvent(self, e):
        key = self.under(e.position())
        if key:
            if not (self.busy and key == "next"):
                self.chosen.emit(key)
        else:
            self.held = e.position()

    def mouseReleaseEvent(self, _):
        self.held = None

    def leaveEvent(self, _):
        self.hot = ""
        self.update()


class Overlay:
    """Holds the sheets and takes them away again: after a while, when the thing was clicked, with Escape, or when its window is gone."""

    def __init__(self, gone=lambda why: None):
        self.gone = gone
        self.marks, self.sheets, self.dim, self.shift = [], [], False, (0, 0)
        self.window, self.corner, self.since, self.until, self.pressed = None, None, 0., 0., False
        self.panel = None
        self.timer = QTimer()
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)

    def age(self):
        return time.monotonic() - self.since

    def show(self, marks, window=None, seconds=12., dim=False):
        """marks: [{box: (x, y, w, h), text, n, shape}]. window: they move along with it and hide while it is not in front."""
        self.clear("new")
        if not marks:
            return
        self.marks, self.dim, self.window, self.shift = list(marks), dim, window, (0, 0)
        self.corner = screen.bounds(window)[:2] if window else None
        self.since = time.monotonic()
        self.until = self.since + seconds if seconds else 0.
        for place in QGuiApplication.screens():
            area = QRectF(place.geometry().x(), place.geometry().y(), place.geometry().width() * place.devicePixelRatio(), place.geometry().height() * place.devicePixelRatio())
            if any(area.intersects(QRectF(*m["box"])) for m in self.marks):
                sheet = Sheet(self, place)
                sheet.show()
                self.sheets.append(sheet)
        self.timer.start()

    def tick(self):
        if self.until and time.monotonic() > self.until:
            return self.clear("time")
        if screen.user.GetAsyncKeyState(0x1B) & 0x8000:
            return self.clear("escape")
        visible = True
        if self.window:
            if not screen.user.IsWindow(wt.HWND(self.window)):
                return self.clear("closed")
            front = screen.user.GetForegroundWindow()
            ours = {int(s.winId()) for s in self.sheets} | ({int(self.panel.winId())} if self.panel else set())
            visible = not screen.user.IsIconic(wt.HWND(self.window)) and (front == self.window or front in ours or self.related(front))
            if visible:
                x, y = screen.bounds(self.window)[:2]
                self.shift = x - self.corner[0], y - self.corner[1]
        down = bool(screen.user.GetAsyncKeyState(1) & 0x8000)
        if down and not self.pressed and visible:
            at = wt.POINT()
            screen.user.GetCursorPos(ct.byref(at))
            for m in self.marks:
                x, y, w, h = m["box"]
                if x + self.shift[0] - 8 <= at.x <= x + self.shift[0] + w + 8 and y + self.shift[1] - 8 <= at.y <= y + self.shift[1] + h + 8:
                    self.pressed = down
                    return self.clear("clicked")
        self.pressed = down
        for s in self.sheets:
            if s.isVisible() != visible:
                s.setVisible(visible)
            if visible:
                s.update()

    def related(self, front):
        """A menu or a dialog of the same program belongs to it."""
        a, b = wt.DWORD(), wt.DWORD()
        screen.user.GetWindowThreadProcessId(wt.HWND(front), ct.byref(a))
        screen.user.GetWindowThreadProcessId(wt.HWND(self.window), ct.byref(b))
        return a.value and a.value == b.value

    def clear(self, why="asked"):
        had, self.marks = bool(self.marks), []
        self.timer.stop()
        for s in self.sheets:
            s.hide()
            s.deleteLater()
        self.sheets = []
        if had and why != "new":
            self.gone(why)

    # --- the panel

    def tell(self, text, count, chosen, near=None, busy=False):
        """Shows the step in words, close to the thing it speaks of."""
        if not self.panel:
            self.panel = Panel()
            self.panel.chosen.connect(lambda key: self.choose(key))
        self.choose = chosen
        self.panel.tell(text, count, busy)
        if not self.panel.moved:        # where the owner put it, it stays
            x, y, w, h = near or (0, 0, 0, 0)
            places = QGuiApplication.screens()
            place = next((s for s in places if near and QRectF(s.geometry().x(), s.geometry().y(), s.geometry().width() * s.devicePixelRatio(), s.geometry().height() * s.devicePixelRatio()).contains(x + w / 2, y + h / 2)), places[0])
            r, o = place.devicePixelRatio(), place.availableGeometry()
            if near:
                box = QRectF(o.x() + (x - place.geometry().x()) / r, o.y() + (y - place.geometry().y()) / r, w / r, h / r)
                spot = beside(box, (self.panel.width(), self.panel.height()), QRectF(o), 40).topLeft()
            else:
                spot = QPointF(o.right() - self.panel.width() - 28, o.bottom() - self.panel.height() - 28)
            self.panel.move(spot.toPoint())
        self.panel.show()
        self.panel.raise_()

    def quiet(self):
        if self.panel:
            self.panel.hide()
            self.panel.moved = False
