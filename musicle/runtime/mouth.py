"""Voice and hearing in a process of their own, which lives only while somebody talks.

The voices and the small listening models take one and a half gigabytes, with the Russian voice two and a half. Python never gives such memory back
to Windows, a process that ends does. So the speech service stays small, starts this worker with the first word, and closes it after a quiet while.
    python mouth.py      is the worker itself. Orders come in and answers go out as frames: length, JSON, sound.
"""
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
import itertools
import json
import struct
import subprocess
import sys
import threading
import time

HEAD = struct.Struct("<II")


def send(pipe, lock, note, body=b""):
    raw = json.dumps(note, ensure_ascii=False).encode()
    with lock:
        pipe.write(HEAD.pack(len(raw), len(body)) + raw + body)
        pipe.flush()


def receive(pipe):
    head = pipe.read(HEAD.size)
    if len(head) < HEAD.size:
        return None, b""
    a, b = HEAD.unpack(head)
    return json.loads(pipe.read(a)), pipe.read(b)


class Mouth:
    """The side of the speech service."""

    def __init__(self, command=None):
        self.command = command or [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve())]
        self.lock, self.writing = threading.RLock(), threading.Lock()
        self.proc, self.open, self.number, self.used = None, {}, itertools.count(1), time.monotonic()

    def start(self):
        with self.lock:
            if self.proc and self.proc.poll() is None:
                return self.proc
            self.proc = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=self.listen, args=(self.proc,), daemon=True).start()
            threading.Thread(target=self.watch, args=(self.proc,), daemon=True).start()
            return self.proc

    def listen(self, proc):
        while True:
            try:
                note, body = receive(proc.stdout)
            except (OSError, ValueError):
                note = None
            if note is None:
                break
            waiting = self.open.pop(note["id"], None)
            if waiting:
                waiting.set_exception(ValueError(note["wrong"]) if note.get("known") else RuntimeError(note["wrong"])) if "wrong" in note else waiting.set_result((note.get("value"), body))
        with self.lock:
            lost, self.open = (self.open, {}) if self.proc is proc or self.proc is None else ({}, self.open)
        for waiting in lost.values():
            waiting.set_exception(ConnectionError("The voice worker stopped"))

    def watch(self, proc):
        import memory
        while proc.poll() is None:
            time.sleep(5)
            with self.lock:
                if not self.open and time.monotonic() - self.used > max(60, memory.seconds()):
                    self.proc = None
                    proc.stdin.close()      # it ends by itself when nothing can come any more
                    try:
                        proc.wait(4)
                    except subprocess.TimeoutExpired:
                        proc.kill()

    def ask(self, op, body=b"", wait=100, **more):
        """(value, sound). A worker that died in between is started again once."""
        for attempt in range(2):
            answer = Future()
            with self.lock:
                self.used = time.monotonic()
                proc, number = self.start(), next(self.number)
                self.open[number] = answer
            try:
                send(proc.stdin, self.writing, dict(id=number, op=op, **more), body)
                return answer.result(wait)
            except (ConnectionError, OSError, BrokenPipeError):
                self.open.pop(number, None)
                if attempt:
                    raise
            finally:
                self.used = time.monotonic()

    # What the speech service needs, under the names it always had.

    def spoken(self, text):
        return self.ask("spoken", text=text)[1]

    def say(self, text):
        return self.ask("say", text=text)[1]

    def transcribe(self, raw, names=""):
        return tuple(self.ask("transcribe", raw, names=names)[0])

    def awake(self):
        self.ask("awake")

    def trial(self, name):
        """How well a new name can be heard."""
        return self.ask("trial", text=name, wait=90)[0]

    def warm(self):
        self.ask("warm", wait=200)


def apart():
    """Own copies of the two pipes. Libraries look at the usual ones while they load, and Windows lets them wait as long as somebody reads there."""
    import ctypes
    import msvcrt
    import os
    into, out = os.fdopen(os.dup(0), "rb"), os.fdopen(os.dup(1), "wb")
    nothing = os.open(os.devnull, os.O_RDWR)
    os.dup2(nothing, 0)
    os.dup2(2, 1)       # what a library prints belongs to the log, not between the frames
    kernel = ctypes.WinDLL("kernel32")
    kernel.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    kernel.SetStdHandle(0xFFFFFFF6, msvcrt.get_osfhandle(0))
    kernel.SetStdHandle(0xFFFFFFF5, msvcrt.get_osfhandle(1))
    return into, out


def work():
    """The worker."""
    into, out, lock = *apart(), threading.Lock()
    import voice
    talking, hearing_, other = ThreadPoolExecutor(1), ThreadPoolExecutor(2), ThreadPoolExecutor(2)

    def awake():
        import hearing
        talking.submit(voice.studio)
        if hearing.available():
            hearing.awake()

    def warm():
        talking.submit(voice.studio)
        voice.warm_asr()

    def one(note, body):
        try:
            value = sound = None
            if note["op"] in ("spoken", "say"):
                sound = getattr(voice, note["op"])(note["text"])
            elif note["op"] == "transcribe":
                value = voice.transcribe(body, note["names"])
            elif note["op"] == "trial":
                import called
                value = called.trial(note["text"])
            else:
                dict(awake=awake, warm=warm)[note["op"]]()
            send(out, lock, dict(id=note["id"], value=value), sound or b"")
        except Exception as problem:
            send(out, lock, dict(id=note["id"], wrong=str(problem)[:300] or type(problem).__name__, known=isinstance(problem, ValueError)))
    while True:
        note, body = receive(into)
        if note is None:
            break
        dict(spoken=talking, say=talking, transcribe=hearing_).get(note["op"], other).submit(one, note, body)
    import os
    os._exit(0)         # the libraries would take seconds to clean up what Windows takes back at once


mouth = Mouth()
if __name__ == "__main__":
    work()
