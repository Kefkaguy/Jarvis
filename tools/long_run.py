"""Lives through weeks in a minute, to see whether his memory holds: the real Rust programs, a clock that is set forward, and no model.

    python tools/long_run.py FOLDER_WITH_EXES [OLD_BRAIN_EXE]

1. A working day with known truth: how well does he know which project was in front, and when none was?
2. Sixty days: tasks, decisions, projects with the same parts, pauses, a damaged file. Nothing may get lost, mixed up or grow without end.
3. With the program of an older version: a memory written by it is taken over by this one, and every entry has to be there.
"""
from datetime import datetime
from pathlib import Path
import json
import random
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "musicle/runtime"))
import atlas as finder      # noqa: E402
import mind as thinking     # noqa: E402

BUILT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "target/release"
OLD = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
real = time.time
failed = []


def check(name, good, seen=""):
    print(("ok   " if good else "FAIL ") + name, seen)
    if not good:
        failed.append(name)


class Brain:
    def __init__(self, file, exe=None):
        self.file = file
        self.proc = subprocess.Popen([exe or BUILT / "brain.exe", file], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf8")

    def __call__(self, op, **more):
        self.proc.stdin.write(json.dumps(dict(op=op, **more)) + "\n")
        self.proc.stdin.flush()
        answer = json.loads(self.proc.stdout.readline() or "{\"error\":\"gone\"}")
        if "error" in answer:
            raise ValueError(answer["error"])
        return answer

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(10)


class Clock:
    """Time as the thinking part sees it. What the Rust side stamps by itself is moved into the past afterwards."""
    def __init__(self, start):
        self.at = start

    def time(self):
        return self.at


class Disk:
    """Stands in for the index: which files changed when, and whose window this is."""
    def __init__(self):
        self.changes, self.files = [], {}

    def ask(self, op, **more):
        if op == "touched":
            return dict(files=[dict(folder=f, name="x", at=at) for at, f in self.changes if at >= more["since"] and at < more.get("until", 1e18)])
        if op == "whose":
            return next((dict(folder=f) for name, f in self.files.items() if name in more["title"].lower()), {})
        return dict(near=[], keys=[], found=[])

    def search(self, *a, **k):
        return []

    def folders(self):
        return []


def a_day(folder):
    """Eight hours at the PC, a sign every 15 seconds. The truth is written beside it."""
    brain, disk = Brain(folder / "day.sqlite"), Disk()
    ids = {n: brain("project", name=n, folder=f"c:\\work\\{n.lower()}", about="", source="disk")["id"] for n in ("Vokino", "SnapEgg")}
    clock = Clock(datetime(2027, 1, 12, 9, 0).timestamp())
    thinking.time.time = clock.time
    mind = thinking.Mind(brain, disk)
    disk.files = {"player.ts": "c:\\work\\vokino\\src", "hatch.lua": "c:\\work\\snapegg\\src"}
    random.seed(7)
    # (minutes, truth, program, title, saves files of)
    plan = [(70, "Vokino", "code", "player.ts - Visual Studio Code", "vokino"), (4, "Vokino", "chrome", "typescript generics - Google Chrome", ""), (40, "Vokino", "code", "player.ts - Visual Studio Code", "vokino"),
            (60, "", "chrome", "Top 10 goals of the year - YouTube", ""), (45, "SnapEgg", "robloxstudiobeta", "Roblox Studio", "snapegg"), (25, "", "", "", ""), (50, "SnapEgg", "code", "hatch.lua - Visual Studio Code", "snapegg"),
            (30, "", "discord", "Anna - Discord", ""), (55, "Vokino", "code", "player.ts - Visual Studio Code", "vokino"), (80, "", "dota2", "Dota 2", "")]
    right = seen = 0
    since, truth_time = 0, {"Vokino": 0, "SnapEgg": 0}
    late = []
    for minutes, truth, app, title, saves in plan:
        began = clock.at
        switched = None
        for tick in range(minutes * 4):
            clock.at += 15
            if saves and random.random() < .12:
                disk.changes.append((clock.at, f"c:\\work\\{saves}\\src"))
            mind.observe(dict(app=app, title=title))
            brain_says = next((n for n, i in ids.items() if i == mind.now), "")
            seen += 1
            right += brain_says == truth
            if switched is None and brain_says == truth:
                switched = (clock.at - began) / 60
            truth_time[truth] = truth_time.get(truth, 0) + (15 if truth else 0)
        late.append((truth or "nothing", round(switched, 1) if switched is not None else None))
    check("the project in front is known", right / seen > .85, f"{right / seen:.0%} of the day, minutes until noticed: {late}")
    check("an hour of films is no work on Vokino", late[3][1] is not None and late[3][1] <= 10.5)
    check("after the last game nothing is in front", mind.now == 0)
    check("what was worked on lately is still known", [p["name"] for p in mind.recent()] == ["Vokino", "SnapEgg"] or [p["name"] for p in mind.recent()] == ["SnapEgg", "Vokino"])
    spans, got = brain("spans", since=0)["spans"], {}
    for s in spans:
        got[s["project"]] = got.get(s["project"], 0) + s["till"] - s["since"]
    for name, i in ids.items():
        off = abs(got.get(i, 0) - truth_time[name]) / truth_time[name]
        check(f"working time of {name}", off < .15, f"{got.get(i, 0) / 60:.0f} of {truth_time[name] / 60:.0f} minutes")
    brain.close()


def weeks(folder):
    """Sixty days of entries. The clock of the thinking part runs ahead, and the entries are older each day."""
    file = folder / "weeks.sqlite"
    brain = Brain(file)
    start = real()
    clock = Clock(start)
    thinking.time.time = clock.time
    mind = thinking.Mind(brain, Disk())
    a, b = (brain("project", name=n, folder="", about="", source="told")["id"] for n in ("Vokino", "SnapEgg"))
    long_one = brain("save", kind="open", body="Translate the whole app", source="talk", sure=.8, project=a)["id"]
    waits = brain("save", kind="open", body="Publish when the lawyer answers", source="talk", sure=.8, project=a)["id"]
    brain("mend", id=waits, how="waiting", proof="the lawyer has to answer")
    dropped = brain("save", kind="open", body="Make a forum", source="talk", sure=.8, project=b)["id"]
    brain("mend", id=dropped, how="dropped")
    sizes = []
    for day in range(60):
        for n in range(6):
            made = brain("save", kind=random.choice(["learned", "decision", "open"]), body=f"Entry {day}-{n}", source="talk", sure=.8, project=random.choice([0, a, b]))["id"]
            if n % 3 == 0:
                brain("mend", id=made, how="again")
        brain("save", kind="day", body=f"Day {day}", at=int(start + day * 86400), source="seen")
        clock.at += 86400
        mind.rest()
        if day % 10 == 0:
            brain("safe")
            sizes.append(file.stat().st_size)
    rows = {r["id"]: r for r in mind.memories(all=True)}
    check("nothing got lost in sixty days", len(rows) == 363, len(rows))
    check("a long task rests and is not gone", rows[long_one]["state"] == "paused" and any(r["id"] == long_one for r in mind.memories()))
    check("who waits goes on waiting", rows[waits]["state"] == "waiting" and rows[waits]["proof"] == "the lawyer has to answer")
    check("only what was given up is abandoned", [r["id"] for r in rows.values() if r["state"] == "dropped"] == [dropped])
    brain("mend", id=long_one, how="again")
    check("a task that rests wakes when it is spoken of", next(r for r in mind.memories() if r["id"] == long_one)["state"] == "")
    clock.at += 200 * 86400
    mind.rest()
    check("half a year later the abandoned one is in the archive", next(r for r in mind.memories(all=True) if r["id"] == dropped)["state"] == "archived")
    check("the file stays small", file.stat().st_size < 600_000, f"{file.stat().st_size // 1000} KB")
    check("sixty days of diary", len(brain("days", most=400)["days"]) == 60)
    # a file that gets damaged
    brain("safe")
    count = len(mind.memories(all=True))
    brain.close()
    raw = bytearray(file.read_bytes())
    raw[4096:4096 * 6] = bytes(4096 * 5)
    file.write_bytes(raw)
    brain = Brain(file)
    check("a damaged memory goes on from its copy", len(brain("memories", all=True)["memories"]) == count)
    check("and the damaged one is kept aside", bool(list(folder.glob("weeks.damaged-*"))))
    brain("safe")
    one = brain("memories", all=True)["memories"][0]
    brain("forget", id=one["id"])
    check("what is forgotten does not live on in the copy", not file.with_suffix(".safe").exists())
    brain.close()


def older(folder):
    """A memory written by the program of an older version."""
    file = folder / "old.sqlite"
    old = Brain(file, OLD)
    wrote = []
    for n in range(300):
        kind = ("note", "learned", "seen", "chat", "alarm")[n % 5]
        body = f"{kind} {n} – Ünïcode и кириллица “quoted” {'x' * (1 + n % 90)}"
        old("save", kind=kind, body=body, minutes=5000)
        wrote.append((kind, body))
    old("save", kind="name", body="Somebody")
    old("plan", intent=dict(action="talk", activity="drawing"), learn=True)
    old.close()
    size = file.stat().st_size
    new = Brain(file)
    have = new("memories", all=True)["memories"]
    want = [b for k, b in wrote if k in ("note", "learned")]
    check("every note and fact of the older version is there", sorted(r["body"] for r in have) == sorted(want), f"{len(have)} of {len(want)}")
    check("told and picked up are told apart", all((r["source"], r["sure"]) == (("told", 1) if r["kind"] == "note" else ("talk", .8)) for r in have))
    import sqlite3
    db = sqlite3.connect(file)      # the page shows only the newest, so the file itself is asked
    kinds = dict(db.execute("select kind,count(*) from journal group by kind"))
    same = sorted(b for b, in db.execute("select body from journal where kind in ('note','learned','seen','chat','alarm')")) == sorted(b for _, b in wrote)
    db.close()
    check("so is every other entry, letter by letter", same and all(kinds.get(k) == 60 for k in ("note", "learned", "seen", "chat", "alarm")), kinds)
    check("the name stayed", new("context", learn=False)["name"] == "Somebody")
    new.close()
    before = file.with_name("old.before-4.4")
    check("the file as it was is kept beside it", before.exists(), f"{before.stat().st_size if before.exists() else 0} of {size} bytes")
    again = Brain(file)
    check("a second start changes nothing", len(again("memories", all=True)["memories"]) == len(want))
    again.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        place = Path(place)
        a_day(place)
        weeks(place)
        if OLD:
            older(place)
    print("all good" if not failed else f"{len(failed)} failed")
    sys.exit(bool(failed))
