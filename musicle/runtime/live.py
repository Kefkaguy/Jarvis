"""What Jarvis is doing on the screen, shown in the conversation while he does it: the window he works in, his mouse and his steps.

The pictures go to Jarvis' own window and nowhere else. Private windows are not shown, and nothing is kept but the names of the steps.
"""
import threading
import time
from PySide6.QtCore import QBuffer, QIODevice, Qt
import base64
import screen
import sight

WIDE = 760
PAUSE = .45         # seconds between two pictures


def small(image):
    if image.width() > WIDE:
        image = image.scaledToWidth(WIDE, Qt.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPEG", 62)
    return "data:image/jpeg;base64," + base64.b64encode(bytes(buffer.data())).decode()


class Live:
    def __init__(self, emit, seen=lambda: True):
        """seen() says whether anybody can see the picture. Otherwise only the steps are told."""
        self.emit, self.seen = emit, seen
        self.lock, self.job = threading.Lock(), None

    def begin(self, chat, title):
        self.end()
        with self.lock:
            self.job = dict(chat=chat, steps=[], stop=threading.Event())
        self.emit("live", dict(chat=chat, kind="begin", title=title[:120]))
        threading.Thread(target=self.film, args=(self.job,), daemon=True).start()

    def film(self, job):
        """Pictures as long as the task runs, but only when something moved."""
        last = None
        while not job["stop"].wait(PAUSE):
            if not self.seen():
                continue
            try:
                handle, name = screen.front()
                if not handle:
                    continue
                if sight.private(handle, name):
                    if last != "private":
                        last = "private"
                        self.emit("live", dict(chat=job["chat"], kind="view", program=name, image="", private=True))
                    continue
                image = sight.picture(handle)
                now = screen.fingerprint(image)
                if last not in (None, "private") and screen.same(now, last):
                    continue
                last = now
                self.emit("live", dict(chat=job["chat"], kind="view", program=name, title=sight.title(handle)[:90], image=small(image), private=False))
            except Exception:       # a window that closes meanwhile
                time.sleep(.3)

    def step(self, text):
        if self.job:
            self.job["steps"].append(text[:90])
            self.emit("live", dict(chat=self.job["chat"], kind="step", text=text[:90]))

    def point(self, x, y, label, press=True):
        """Where his mouse goes, as shares of the window's width and height."""
        if self.job:
            self.emit("live", dict(chat=self.job["chat"], kind="mouse", x=round(x, 4), y=round(y, 4), label=label[:60], press=press))

    def end(self):
        with self.lock:
            job, self.job = self.job, None
        if job:
            job["stop"].set()
            self.emit("live", dict(chat=job["chat"], kind="end"))
        return job["steps"] if job else []
