"""The one door between the interface and Python.

The interface calls a named method with an object and gets a result or a structured problem back. Slow methods run on
a worker, so neither the window nor the page ever waits. Everything else reaches the page as an event.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
from PySide6.QtCore import QObject, Signal, Slot

log = logging.getLogger("jarvis.rpc")


class Problem(Exception):
    """Something the owner should read. hint says what to do about it."""
    def __init__(self, message, hint="", code="failed"):
        super().__init__(message)
        self.message, self.hint, self.code = message, hint, code


def explain(error):
    if hasattr(error, "message") and hasattr(error, "hint"):
        return dict(code=getattr(error, "code", "failed"), message=error.message, hint=error.hint)
    if isinstance(error, ValueError) and " " in str(error):
        return dict(code="invalid", message=str(error), hint="")
    kind = type(error).__name__
    if re.search("Connection|Timeout|URLError", kind):
        return dict(code="offline", message="There was no answer.", hint="Check the internet connection and try again.")
    return dict(code="internal", message="That did not work.", hint=f"{kind}: {str(error)[:160]}")


class Bridge(QObject):
    event = Signal(str)
    _run = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.methods = {}
        self.closed = False     # answers nobody waits for any more are dropped
        self.pool = ThreadPoolExecutor(6, thread_name_prefix="rpc")
        self._run.connect(lambda work: work())      # from a worker back to the window's thread

    def add(self, name, fn, window=False):
        """window: must run on the window's thread, for anything that touches Qt."""
        self.methods[name] = (fn, window)

    def service(self, prefix, target, window=False):
        """Every public method of an object that is marked with a `rpc` name."""
        for key in dir(type(target)):
            fn = getattr(target, key)
            if callable(fn) and getattr(fn, "rpc", False):
                self.add(f"{prefix}.{key}", fn, window or getattr(fn, "window", False))

    def emit(self, kind, data):
        """Safe from any thread."""
        self.event.emit(json.dumps(dict(type=kind, data=data), ensure_ascii=False, default=str))

    def later(self, work):
        self._run.emit(work)

    def answer(self, number, result=None, problem=None):
        self.event.emit(json.dumps(dict(type="answer", id=number, ok=problem is None, result=result, problem=problem),
                                   ensure_ascii=False, default=str))

    @Slot(int, str, str)
    def call(self, number, name, params):
        fn, window = self.methods.get(name, (None, False))

        def work():
            try:
                if fn is None:
                    raise Problem(f"Unknown request {name}", code="unknown")
                self.answer(number, fn(**json.loads(params or "{}")))
            except Exception as error:
                if self.closed:
                    return
                problem = explain(error)
                if problem["code"] in ("internal", "unknown"):
                    log.exception("%s", name)
                self.answer(number, problem=problem)

        work() if window else self.pool.submit(work)


def method(fn=None, *, window=False):
    """Marks a method as callable from the interface."""
    def mark(f):
        f.rpc, f.window = True, window
        return f
    return mark(fn) if fn else mark
