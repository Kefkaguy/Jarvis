"""Shows on the screen how something is done. Three ways, and the owner chooses or says which:

explain  he tells it, and marks the things he speaks of
guide    he shows one step, waits until it is done, looks again and shows the next
do       he does it himself (that is agent.py)

No program is known beforehand. Every step comes from what stands on the screen at that moment, so a guide also holds when something unexpected
opens. Things are marked only where they were really found.
"""
from difflib import SequenceMatcher
import json
import re
import threading
import time
import conversation
import monitors
import reading
import screen
import sight

WAYS = ("auto", "explain", "guide", "do")
MOST = 25
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))
NEXT = """A person wants to learn how to do goal on their PC. You sit beside them and say the one next step. The picture is the window in front of them now, items are the things in it from top to bottom, each with its
number. done are the steps so far. about says what the program is.
action: what they do next. click, double click, right click: on one thing. type: words into a field. press: keys on the keyboard, such as Ctrl+S. choose: something only they can decide, such as a name or a
  file. wait: the program is still busy. finished: goal is reached, and it can be seen or the last step was the last one. other program: this window cannot do it, they have to open another program first.
n: the number of the thing the step is about. 0 when it is not among items. Then thing says how it looks and where in the window it is. Empty when there is none.
say: the step as you would say it aloud, in language, one short sentence of at most eighteen words. It names the thing of n with the very words on it, and nothing that cannot be seen yet: a menu is opened
  first, what is in it comes with the next step. For finished what is done now.
One step at a time, and only what can be done in this window now. What stands in did_not_work is not said again: take another way, or say with finished that it cannot be done here. Passwords and payments they do themselves, say so."""
TELL = """A person asks about what is on their screen. The picture is the window in front of them, items are the things in it from top to bottom, each with its number. selected is what they have marked there: when it
is given, “this” and “that” mean it. screens says what is on their other screens. about says what the program is.
say: the answer, direct and short, one to three sentences, in the language of question, with the exact words from the screen where they matter. For an error what it means and what to do. What cannot be seen you
do not know.
points: up to four things in items that the answer speaks of, in the order of speaking, none when it speaks of nothing that can be shown. n: its number. words: what stands on it, copied. note: what it does for them, in two to eight words of your own, never its kind."""
ANSWERED = """Jarvis shows a person step by step how something is done on their PC. step is what he said last. heard is what the person says now. What is it?
goes on: they did it, or want the next step. cannot find it: they do not see the thing or it did not work. do it: Jarvis shall do it himself. stop: they want no more of it. something else: an order or a
question that has nothing to do with the step."""


def about(name):
    return sight.about(name)


def box_of(items, x, y, corner):
    """The frame of the thing at this place, in pixels of the desk."""
    at = [i for i in items if abs(i.x - x) <= i.w / 2 + 2 and abs(i.y - y) <= i.h / 2 + 2]
    i = min(at, key=lambda i: i.w * i.h, default=None)
    if i and i.w < 900 and i.h < 400:
        return corner[0] + i.x - i.w // 2, corner[1] + i.y - i.h // 2, i.w, i.h
    return corner[0] + x - 20, corner[1] + y - 20, 40, 40


def see(task, data, image, most, side=1280, **fields):
    return json.loads(conversation.chat([dict(role="system", content=task), dict(role="user", content=[screen.as_message(image, side), dict(type="text", text=json.dumps(data, ensure_ascii=False))])],
                                        dict(type="object", additionalProperties=False, required=list(fields), properties=fields), max_tokens=most, temperature=0, slot=2))


def explain(question, handle, name, take, selected="", project=""):
    """(what he says, marks)."""
    items, image, corner, _ = take(handle)
    got = see(TELL, dict(question=question, program=name, about=about(name), **(dict(selected=selected[:2500]) if selected else {}), **(dict(they_work_on=project) if project else {}), **monitors.context(), items=reading.listed(items)), image, 380,
              say=TEXT(520, 2), points=dict(type="array", maxItems=4, items=dict(type="object", additionalProperties=False, required=["n", "words", "note"], properties=dict(
                  n=dict(type="integer", minimum=1, maximum=max(1, len(items))), words=TEXT(60), note=TEXT(60)))))
    marks, seen = [], set()
    for p in got["points"]:
        # The number and the words have to agree. When they do not, the words are right more often.
        like = lambda i: SequenceMatcher(None, i.text.lower(), p["words"].lower()).ratio()
        n = p["n"] if p["n"] <= len(items) and like(items[p["n"] - 1]) > .6 else 1 + max(range(len(items)), key=lambda k: like(items[k]), default=0)
        if items and like(items[n - 1]) > .6 and n not in seen:
            seen.add(n)
            i = items[n - 1]
            marks.append(dict(box=box_of(items, i.x, i.y, corner), text=p["note"], n=len(marks) + 1))
    if not marks:       # he names a thing and forgets to point at it
        named = [i for i in items if len(i.text) > 3 and re.search(rf"(?<!\w){re.escape(i.text.lower())}(?!\w)", got["say"].lower())]
        for i in sorted(named, key=lambda i: (i.kind == "text", -len(i.text)))[:1]:
            marks.append(dict(box=box_of(items, i.x, i.y, corner), text="", n=1))
    if len(marks) == 1:
        marks[0].pop("n")
    return got["say"], marks


class Guide:
    """One guide at a time. It thinks in a thread of its own and shows through callbacks that go to the window's thread."""

    def __init__(self, take, locate, show, tell, end):
        """take(handle) and locate(items, image, program, what) are the worker's eyes. show(marks, handle, text, count, busy), tell(text) says it aloud, end(why, goal, done)."""
        self.take, self.locate, self.show, self.tell, self.end = take, locate, show, tell, end
        self.job = None

    def active(self):
        return bool(self.job and not self.job["stop"].is_set())

    def start(self, goal, handle, name):
        self.stop("new")
        self.job = job = dict(goal=goal, handle=handle, name=name, done=[], step=None, stop=threading.Event(), on=threading.Event(), why="", note="", failed=[])
        threading.Thread(target=self.run, args=(job,), daemon=True, name="guide").start()

    def stop(self, why="asked"):
        job, self.job = self.job, None
        if job and not job["stop"].is_set():
            job["why"] = why
            job["stop"].set()
            job["on"].set()
            if why != "new":
                self.end(why, job["goal"], job["done"])

    def went(self, how="next", note=""):
        """The step was done, or something hinders it."""
        if self.job:
            self.job["how"], self.job["note"] = how, note
            self.job["on"].set()

    def heard(self, words):
        """What somebody says while a guide runs: goes on, cannot find it, do it, stop or something else."""
        step = (self.job or {}).get("step") or {}
        try:
            return json.loads(conversation.turn(ANSWERED, dict(step=step.get("say", ""), heard=words[:200]), dict(type="object", additionalProperties=False, required=["it_is"], properties=dict(
                it_is=ONE("goes on", "cannot find it", "do it", "stop", "something else"))), max_tokens=14, temperature=0, slot=3))["it_is"]
        except (ValueError, KeyError):
            return "something else"

    def think(self, job, items, image):
        return see(NEXT, dict(goal=job["goal"], language=conversation.script(job["goal"]), program=job["name"], about=about(job["name"]), done=job["done"][-10:], **(dict(they_say=job["note"]) if job["note"] else {}), **(dict(did_not_work=job["failed"][-4:]) if job["failed"] else {}), items=reading.listed(items)), image, 150, 960,
                   action=ONE("click", "double click", "right click", "type", "press", "choose", "wait", "finished", "other program"), n=dict(type="integer", minimum=0, maximum=len(items)), thing=TEXT(80), say=TEXT(150, 4))

    def run(self, job):
        try:
            self.steps(job)
        except Exception as problem:
            print("Guide ended:", type(problem).__name__, str(problem)[:160])
            if not job["stop"].is_set():
                self.job = None
                job["stop"].set()
                self.end("failed", job["goal"], job["done"])

    def steps(self, job):
        said = ""
        for _ in range(MOST * 2):
            if job["stop"].is_set():
                return
            handle, name = screen.front()       # a dialog or another program may be in front by now
            if handle and not sight.private(handle, name):
                job["handle"], job["name"] = handle, name
            screen.settle(job["handle"])
            items, image, corner, _ = self.take(job["handle"])
            step = self.think(job, items, image)
            if job["stop"].is_set():
                return
            if step["action"] == "finished":
                self.job = None
                job["stop"].set()
                return self.end("finished", job["goal"], job["done"], step["say"])
            if step["action"] == "wait":
                self.show([], job["handle"], step["say"], len(job["done"]) + 1, True)
                self.until(job, None, 6)
                continue
            place = None
            if 0 < step["n"] <= len(items):
                place = items[step["n"] - 1].x, items[step["n"] - 1].y
            elif step["thing"].strip():
                found = self.locate(items, image, job["name"], step["thing"])
                place = found[:2] if found else None
            if job["stop"].is_set():
                return
            marks = [dict(box=box_of(items, *place, corner), text="", n=0)] if place else []
            job["step"], job["note"] = step, ""
            self.show(marks, job["handle"], step["say"], len(job["done"]) + 1, False)
            if step["say"] != said:
                said = step["say"]
                self.tell(said)
            how = self.until(job, marks, 180, clicks=step["action"] in ("click", "double click", "right click") and bool(place))
            if how == "stop":
                return
            if how == "hindered":
                job["note"] = job["note"] or "I do not see that, or it did not work."
                job["failed"].append(step["say"])
                if len(job["failed"]) > 4:
                    return self.stop("stuck")
                continue
            job["failed"] = []
            job["done"] = [*job["done"], step["say"] + ("" if how != "time" else " (unclear whether this was done)")]
            if len(job["done"]) >= MOST:
                break
        if not job["stop"].is_set():
            self.stop("long")

    def until(self, job, marks, longest, clicks=False):
        """Waits until the step was done: the marked thing was clicked, somebody says so, or the window became another one."""
        job["on"].clear()
        job["how"] = ""
        start, handle = time.monotonic(), job["handle"]
        try:
            before = screen.fingerprint(screen.picture(handle)[0])
        except ValueError:
            return "changed"
        while time.monotonic() - start < longest:
            if job["on"].wait(.25):
                job["on"].clear()
                if job["stop"].is_set():
                    return "stop"
                if job["how"] == "hindered":
                    return "hindered"
                time.sleep(.35)     # the click is still on its way to the program
                return "next"
            front = screen.front()[0]
            if front and front != handle and not sight.private(front):
                return "changed"
            try:
                now = screen.fingerprint(screen.picture(handle)[0])
            except ValueError:
                return "changed"
            much = sum(abs(a - b) > 9 for a, b in zip(now, before)) / len(before)
            # With a marked button only the click counts, unless the window looks altogether different. Everything else is seen by what changes and then rests.
            if much > (.3 if clicks else .5) and time.monotonic() - start > 1:
                return "changed"
        return "time"
