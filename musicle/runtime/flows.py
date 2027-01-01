"""Automations: when something happens, and only if the time is right, he does something. Made from a sentence or in the editor, kept in a file that can be
read, and carried out as ordinary tasks (jobs.py), so they can be watched, paused and taken back like any other.
"""
from datetime import datetime, timedelta
from pathlib import Path
import json
import re
import threading
import time
import uuid
import psutil
import apps
import components
import conversation
import pc
import presence
from assets import HOME
from rpc import Problem

FILE = HOME / "flows.json"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# What can start one. field: what it needs beside its kind.
WHEN = dict(time=("At a time", "at"), every=("Every so often", "minutes"), opened=("A program opens", "program"), closed=("A program closes", "program"), downloaded=("A download is finished", ""),
            installed=("A program was installed", ""), file=("A new file in a folder", "folder"), start=("Jarvis starts", ""), back=("You come back to the PC", "minutes"), away=("You have left the PC", "minutes"),
            crashed=("A program crashes", "anyprogram"), project=("You begin to work on a project", "project"), battery=("The battery runs low", "percent"), task=("Another task is done", "like"))
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))
START = """A person wants Jarvis to do something by himself. upon: only the words of request that say when or upon what, as they said it. kind: what upon is.
the clock: it names a time of the day or a weekday. “every Friday at six”, “each morning”, “on weekdays at 7”. a span that repeats: every so many minutes or hours, also when that is only for a part of the day. “every 3 hours
between 10 and 20”. a program opens, a program closes, a program crashes: it breaks off by itself. a download is finished. a program was installed. a new file in a folder. the PC is switched on. they come back: after a break from the PC. they have left: nobody is at the
PC. they begin to work on a project: their own work of that name comes in front. the battery runs low. another task is done: one of Jarvis's own tasks."""
KINDS = {"the clock": "time", "a span that repeats": "every", "a program opens": "opened", "a program closes": "closed", "a download is finished": "downloaded", "a program was installed": "installed", "a new file in a folder": "file",
         "the PC is switched on": "start", "they come back": "back", "they have left": "away", "they begin to work on a project": "project", "the battery runs low": "battery", "another task is done": "task", "a program crashes": "crashed"}
# What is asked for each field, and only when the kind has it.
FIELD = dict(at="the clock time as HH:MM. In the evening means 19:00 and in the morning 08:00 when they give no time", minutes="how many minutes, one hour is 60", percent="below how many percent",
             program="the name of the program that opens or closes, as they said it", folder="the folder, as they said it", project="the name of the project, as they said it",
             like="a part of the file name or its ending, such as .pdf, when only such are meant, otherwise empty")
MAKE = """A person wants Jarvis to do something by himself whenever upon happens. Write the rest down from request alone.
on_days: the weekdays they name. every day when they name none.
only_from, only_until: only when they limit it to a part of the day, such as between 10 and 20, as HH:MM. only_with: a program that has to be open for it. All empty when nothing was said about it.
do: what Jarvis shall do then, as a complete order without the when. “the file” is the one that arrived.
name: what it is called, two to four words."""

def load():
    try:
        return [f for f in json.loads(FILE.read_text(encoding="utf8")) if f.get("id") and f.get("when") in WHEN]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def clock_time(text):
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(text or ""))
    return int(m[1]) * 60 + int(m[2]) if m and int(m[1]) < 24 and int(m[2]) < 60 else None


def sound(f):
    """An automation as it is kept, or what is wrong with it."""
    when = f.get("when")
    if when not in WHEN:
        raise Problem("What shall start it?")
    out = dict(id=f.get("id") or uuid.uuid4().hex[:8], name=" ".join(str(f.get("name") or "").split())[:50] or WHEN[when][0], on=bool(f.get("on", True)), when=when, do=" ".join(str(f.get("do") or "").split())[:600],
               at="", days=sorted({int(d) for d in f.get("days") or [] if 0 <= int(d) <= 6}), minutes=max(0, min(10080, int(f.get("minutes") or 0))), percent=max(5, min(90, int(f.get("percent") or 20))),
               program=str(f.get("program") or "").strip()[:60], folder=str(f.get("folder") or "").strip()[:200], project=str(f.get("project") or "").strip()[:60], like=str(f.get("like") or "").strip()[:60],
               only_from="", only_until="", only_with=str(f.get("only_with") or "").strip()[:60], last=float(f.get("last") or 0), count=int(f.get("count") or 0), made=float(f.get("made") or time.time()))
    if len(out["do"]) < 4:
        raise Problem("What shall he do then?")
    for key in ("at", "only_from", "only_until"):
        if (m := clock_time(f.get(key))) is not None:
            out[key] = f"{m // 60:02d}:{m % 60:02d}"
    need = WHEN[when][1]
    if need in ("at", "program", "folder", "project") and not out[need]:
        raise Problem({"at": "At what time?", "program": "Which program?", "folder": "Which folder?", "project": "Which project?"}[need])
    if when == "every":
        out["minutes"] = max(5, out["minutes"] or 60)
    if when in ("back", "away"):
        out["minutes"] = max(2, out["minutes"] or 15)
    if when == "file":
        folder = pc.place(out["folder"])
        if not folder.is_dir():
            raise Problem(f"There is no folder {out['folder']}.")
        out["folder"] = str(folder)
    return out


def put(f):
    f = sound(f)
    old = next((x for x in load() if x["id"] == f["id"]), None)
    if old:
        f.update(last=old["last"], count=old["count"], made=old["made"])
    components.write(FILE, [*[x for x in load() if x["id"] != f["id"]], f])
    return f


def drop(id):
    components.write(FILE, [x for x in load() if x["id"] != id])


def told(f):
    """In words, built from what is kept and not by the model."""
    days = f["days"]
    on = "" if not days or len(days) == 7 else " on weekdays" if days == [0, 1, 2, 3, 4] else " at the weekend" if days == [5, 6] else " on " + ", ".join(DAYS[d] for d in days)
    like = f" like {f['like']}" if f["like"] else ""
    span = lambda m: f"{m} minutes" if m % 60 or not m else f"{m // 60} hours" if m > 60 else "hour"
    text = dict(time=f"at {f['at']}" + (on or " every day"), every=f"every {span(f['minutes'])}", opened=f"when {f['program']} opens", closed=f"when {f['program']} closes", downloaded=f"when a download{like} is finished",
                installed="when a program was installed", file=f"when a file{like} arrives in {Path(f['folder']).name if f['folder'] else ''}", start="when I start", back=f"when you come back after {f['minutes']} minutes",
                away=f"when you have been away for {f['minutes']} minutes", project=f"when you begin to work on {f['project']}", battery=f"when the battery is below {f['percent']} percent",
                task=f"when a task{like} is done", crashed=f"when {f['program'] or 'a program'} crashes")[f["when"]] + (on if f["when"] != "time" else "")
    if f["only_from"] or f["only_until"]:
        text += f", only between {f['only_from'] or '00:00'} and {f['only_until'] or '24:00'}"
    if f["only_with"]:
        text += f", only while {f['only_with']} is open"
    return text[0].upper() + text[1:]


def make(request):
    """From a sentence. The model takes it apart, sound() decides whether it can be kept."""
    form = lambda **fields: dict(type="object", additionalProperties=False, required=list(fields), properties=fields)
    first = json.loads(conversation.turn(START, dict(request=request[:700]), form(upon=TEXT(160, 2), kind=ONE(*KINDS)), max_tokens=90, temperature=0, slot=3))
    when = KINDS[first["kind"]]
    needs = [f for f in (WHEN[when][1].removeprefix("any"), "like" if when in ("downloaded", "file", "installed", "task") else "") if f]
    number = dict(type="integer", minimum=0, maximum=10080)
    fields = {f: number if f in ("minutes", "percent") else TEXT(120) for f in needs}
    fields.update(on_days=dict(type="array", minItems=1, maxItems=7, items=ONE("every day", "weekdays", "weekend", *DAYS)), only_from=TEXT(5), only_until=TEXT(5), only_with=TEXT(60), do=TEXT(400, 4), name=TEXT(40, 2))
    got = json.loads(conversation.turn(MAKE + "".join(f"\n{f}: {FIELD[f]}." for f in needs), dict(request=request[:700], upon=first["upon"]), form(**fields), max_tokens=330, temperature=0, slot=3))
    days = set()
    for d in got.pop("on_days"):
        days |= {"every day": set(range(7)), "weekdays": set(range(5)), "weekend": {5, 6}}.get(d) or {DAYS.index(d)}
    return put(dict(got, when=when, days=[] if len(days) == 7 else sorted(days)))


def upcoming(f, now=None):
    """When a timed one comes next, or nothing."""
    now = now or datetime.now()
    if f["when"] == "every":
        return max(f["last"] or f["made"], f["made"]) + f["minutes"] * 60
    if f["when"] != "time" or not f["at"]:
        return None
    m = clock_time(f["at"])
    for ahead in range(8):
        day = (now + timedelta(days=ahead)).replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)
        if (not f["days"] or day.weekday() in f["days"]) and day > now:
            return day.timestamp()
    return None


class Flows:
    def __init__(self, start, project=lambda: "", wanted=lambda: True):
        """start(flow, request): hands it to the tasks. project(): the name of the project in front."""
        self.start, self.project, self.wanted = start, project, wanted
        self.open, self.files, self.away, self.was, self.low = None, {}, 0., "", False
        self.checked = time.time()
        self.stop = threading.Event()
        self.late, self.fired = {}, []

    def begin(self):
        threading.Thread(target=self.run, daemon=True, name="flows").start()

    def run(self):
        self.stop.wait(20)      # the PC and he himself have to be up first
        self.happened("start")
        self.caught_up()
        while not self.stop.wait(5):
            try:
                if self.wanted():
                    self.round()
            except Exception as problem:
                print("Automations:", type(problem).__name__, str(problem)[:140])

    def caught_up(self):
        """What should have run while the PC was off runs once, if it is not too long ago."""
        now = datetime.now()
        for f in load():
            if f["on"] and f["when"] == "time" and (m := clock_time(f["at"])) is not None:
                for back in range(2):
                    day = (now - timedelta(days=back)).replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)
                    if day < now and (not f["days"] or day.weekday() in f["days"]) and max(f["last"], f["made"]) < day.timestamp() > time.time() - 12 * 3600:
                        self.fire(f)
                        break

    def round(self):
        now, before, self.checked = time.time(), self.checked, time.time()
        rows = [f for f in load() if f["on"]]
        for f in rows:
            if f["when"] == "time":
                due = upcoming(f, datetime.fromtimestamp(before))
                if due and before < due <= now:
                    self.fire(f)
            elif f["when"] == "every" and now >= upcoming(f):
                self.fire(f)
        kinds = {f["when"] for f in rows}
        if kinds & {"opened", "closed"}:
            open_now = {app["name"] for _, app in apps.windows()}
            if self.open is not None:
                for name in open_now - self.open:
                    self.happened("opened", program=name)
                for name in self.open - open_now:
                    self.happened("closed", program=name)
            self.open = open_now
        else:
            self.open = None
        for f in rows:
            if f["when"] == "file":
                self.folder(f)
        idle = presence.idle_seconds()
        for f in rows:
            if f["when"] == "away" and idle >= f["minutes"] * 60 > self.away:
                self.fire(f)
            if f["when"] == "back" and idle < 10 and self.away >= f["minutes"] * 60:
                self.fire(f)
        self.away = idle
        if "project" in kinds and (name := self.project()) != self.was:
            self.was = name
            if name:
                self.happened("project", project=name)
        if "battery" in kinds and (b := psutil.sensors_battery()):
            for f in rows:
                if f["when"] == "battery" and not b.power_plugged and b.percent <= f["percent"] and not self.low:
                    self.fire(f)
            self.low = not b.power_plugged and b.percent <= max(f["percent"] for f in rows if f["when"] == "battery")

    def folder(self, f):
        try:
            seen = {p.name: p.stat().st_size for p in Path(f["folder"]).iterdir() if p.is_file() and not p.name.lower().endswith((".crdownload", ".part", ".tmp", ".partial")) and not p.name.startswith("~$")}
        except OSError:
            return
        old = self.files.get(f["id"])
        self.files[f["id"]] = seen
        if old is None:
            return
        for name, size in seen.items():
            key = (f["id"], name)
            if name not in old:
                self.late[key] = size
            elif key in self.late and old[name] == size:       # it is there completely
                self.late.pop(key)
                if fits(f["like"], name):
                    self.fire(f, str(Path(f["folder"], name)))

    def happened(self, kind, file="", **what):
        """Something that others notice: a download, an installation, a task, a program."""
        for f in load():
            if not f["on"] or f["when"] != kind:
                continue
            if kind in ("opened", "closed", "crashed") and not fits(f["program"], what["program"]) or kind == "project" and not fits(f["project"], what["project"]):
                continue
            if kind in ("downloaded", "installed", "task") and f["like"] and not fits(f["like"], Path(file).name or what.get("name", "")):
                continue
            self.fire(f, file)

    def allowed(self, f, now=None):
        """The conditions beside the trigger."""
        now = now or datetime.now()
        if f["when"] != "time" and f["days"] and now.weekday() not in f["days"]:
            return False
        a, b, m = clock_time(f["only_from"]), clock_time(f["only_until"]), now.hour * 60 + now.minute
        a, b = 0 if a is None else a, 1440 if b is None else b
        if not (a <= m < b if a <= b else m >= a or m < b):       # from 22:00 until 06:00 goes over midnight
            return False
        return not f["only_with"] or any(fits(f["only_with"], app["name"]) for _, app in apps.windows())

    def fire(self, f, file="", by_hand=False):
        if not by_hand and (not self.allowed(f) or time.time() - f["last"] < 4 and not file):
            return False
        # One that sets itself off again and again, such as by writing into its own folder, is switched off.
        self.fired = [(i, at) for i, at in self.fired if at > time.time() - 600] + [(f["id"], time.time())]
        wild = not by_hand and sum(i == f["id"] for i, _ in self.fired) > 15
        rows = load()
        for x in rows:
            if x["id"] == f["id"]:
                x.update(last=time.time(), count=x["count"] + 1, on=x["on"] and not wild)
        components.write(FILE, rows)
        if wild:
            return False
        self.start(f, f["do"] + (f"\nThe file is {file}" if file else ""))
        return True


def fits(wanted, name):
    """Whether this is the one that was meant. “.pdf” is an ending, everything else a part of the name."""
    wanted, name = wanted.strip().lower(), name.lower()
    return not wanted or (name.endswith(wanted) if wanted.startswith(".") else wanted in name or name in wanted and len(name) > 3)
