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
FAST, SLOW = 1 / 15, .22     # seconds between two pictures while something moves, and while nothing does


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

    def begin(self, chat, title, screen=False):
        """title: what they said. screen: he works in a window from the start. Otherwise a picture comes only with the first step that needs one, because whatever window is in front has nothing to do with a file."""
        self.end()
        with self.lock:
            self.job = dict(chat=chat, steps=[], stop=threading.Event(), filming=False)
        self.emit("live", dict(chat=chat, kind="begin", title=title[:120]))
        if screen:
            self.roll()

    def roll(self):
        with self.lock:
            job = self.job
            if not job or job["filming"]:
                return
            job["filming"] = True
        threading.Thread(target=self.film, args=(job,), daemon=True).start()

    def film(self, job):
        """Pictures as long as the task runs: fast while something moves, seldom while nothing does."""
        camera, last, still, looked, shown = None, None, 0, 0., None
        tell = lambda **what: self.emit("live", dict(chat=job["chat"], kind="view", **what))
        while not job["stop"].is_set():
            began = time.perf_counter()
            pause = SLOW
            try:
                if self.seen():
                    if time.monotonic() - looked > .3:      # which window is in front by now, and may it be shown
                        looked = time.monotonic()
                        handle, name = screen.front()
                        if camera and (camera.handle != handle or sight.private(handle, name)):
                            camera, last = camera.close(), None
                        if handle and sight.private(handle, name):
                            if shown != "private":
                                shown = "private"
                                tell(program=name, image="", private=True)
                        elif handle and not camera:
                            camera, still, shown = sight.Camera(handle, WIDE), 0, name
                    if camera:
                        data, image = camera.shoot()
                        still = still + 1 if data == last else 0
                        if not still:
                            tell(program=shown, title=sight.title(camera.handle)[:90], image=small(image), private=False)
                        last = data
                        pause = FAST if still < 12 else SLOW
            except Exception:       # a window that closes or changes its size meanwhile
                camera, last, looked = camera and camera.close(), None, 0.
            job["stop"].wait(max(.004, pause - (time.perf_counter() - began)))
        if camera:
            camera.close()

    def step(self, text, screen=False):
        if screen:
            self.roll()
        if self.job and self.job["steps"][-1:] != [text[:90]]:       # a second try at the same thing is no new step to read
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
