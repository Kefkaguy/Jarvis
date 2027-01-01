"""Jarvis' own calendar: events, things to do, day plans and reminders in one small database on this PC.

The model only says what is meant (add, move, plan). Dates are looked up in a list it is given, and everything it returns is checked here
before it is written: no impossible dates, no plan on top of an appointment.
"""
from datetime import date, datetime, timedelta
import json
import re
import sqlite3
import threading
import time
import clock
import conversation
from assets import HOME
from rpc import Problem, method

DB = HOME / "calendar.sqlite"
REPEATS = ["none", "daily", "weekdays", "weekly", "monthly", "yearly"]
KINDS = ["event", "focus", "break", "meal", "errand", "rest"]
TEXT = lambda n, least=0: dict(type="string", maxLength=n, minLength=least)


def day_of(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        raise Problem("That date does not exist.")


def minutes_of(text):
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(text).strip())
    return int(m[1]) * 60 + int(m[2]) if m else None


def hhmm(minutes):
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


class Agenda:
    def __init__(self, changed=lambda: None, known=lambda: {}):
        self.changed, self.known = changed, known
        self.freed = None       # the time of what was cancelled last
        self.lock = threading.RLock()
        self.db = sqlite3.connect(DB, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.taken = [], [], []
        self.db.executescript("""
            pragma journal_mode=wal;
            create table if not exists events(id integer primary key autoincrement, title text not null, day text not null, start integer, minutes integer not null default 60,
                place text not null default '', notes text not null default '', kind text not null default 'event', repeat text not null default 'none', until text,
                remind integer not null default 15, planned integer not null default 0, task integer, made real not null);
            create table if not exists tasks(id integer primary key autoincrement, title text not null, due text, minutes integer not null default 30,
                done real, made real not null);
            create table if not exists skipped(event integer, day text, primary key(event, day));
            create table if not exists told(event integer, day text, primary key(event, day));
            create index if not exists by_day on events(day);""")

    def write(self, sql, *values):
        with self.lock, self.db:
            return self.db.execute(sql, values)

    def rows(self, sql, *values):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, values)]

    def close(self):
        with self.lock:
            self.db.close()

    # --- reading

    @staticmethod
    def falls(e, day):
        first = date.fromisoformat(e["day"])
        if day < first or e["until"] and day > date.fromisoformat(e["until"]):
            return False
        return {"none": day == first, "daily": True, "weekdays": day.weekday() < 5, "weekly": day.weekday() == first.weekday(),
                "monthly": day.day == first.day, "yearly": (day.month, day.day) == (first.month, first.day)}[e["repeat"]]

    def between(self, first, last):
        """Every occurrence from first to last, in order. Events of a whole day come first."""
        found = self.rows("select * from events where day<=? and (repeat<>'none' or day>=?)", last.isoformat(), first.isoformat())
        gone = {(r["event"], r["day"]) for r in self.rows("select * from skipped where day between ? and ?", first.isoformat(), last.isoformat())}
        out = []
        for n in range((last - first).days + 1):
            day = first + timedelta(n)
            out += sorted((dict(e, on=day.isoformat()) for e in found if self.falls(e, day) and (e["id"], day.isoformat()) not in gone),
                          key=lambda e: (e["start"] is not None, e["start"] or 0, e["id"]))
        return out

    def open_tasks(self):
        return self.rows("select * from tasks where done is null order by due is null, due, id")

    @method
    def view(self, first, last):
        """What the page shows."""
        a, b = day_of(first), day_of(last)
        if not 0 <= (b - a).days <= 62:
            raise Problem("That is too long a time to show.")
        done = self.rows("select * from tasks where done>? order by done desc limit 12", time.time() - 86400)
        return dict(events=self.between(a, b), tasks=self.open_tasks(), done=done, now=f"{datetime.now():%Y-%m-%dT%H:%M}")

    def coming(self, hours=24 * 14, limit=8):
        """The next things, in words."""
        now = datetime.now()
        out = []
        seen = set()
        for e in self.between(now.date(), (now + timedelta(hours=hours)).date()):
            if e["id"] in seen or e["planned"] and e["on"] != now.date().isoformat():      # a repeating thing once
                continue
            starts = datetime.combine(date.fromisoformat(e["on"]), datetime.min.time()) + timedelta(minutes=e["start"] or 0)
            if e["start"] is not None and starts + timedelta(minutes=e["minutes"]) < now or starts > now + timedelta(hours=hours):
                continue
            seen.add(e["id"])
            out.append(self.line(e, now))
        return out[:limit]

    def line(self, e, now=None):
        now = now or datetime.now()
        day = date.fromisoformat(e["on"])
        when = clock.named(day, now.date()) or f"{day:%A} {day.day} {day:%B}"
        if e["start"] is not None:
            when += f" {hhmm(e['start'])} to {hhmm(e['start'] + e['minutes'])}"
            gap = (datetime.combine(day, datetime.min.time()) + timedelta(minutes=e["start"]) - now).total_seconds()
            if 0 < gap < 12 * 3600:
                when += f" (in {clock.span(gap)})"
            elif -e["minutes"] * 60 < gap <= 0:
                when += " (going on now)"
        return f"{e['title']}: {when}" + (f", {e['place']}" if e["place"] else "")

    def short(self):
        """For prompts: what lies ahead. Empty when nothing does."""
        out = {}
        if coming := self.coming():
            out["calendar_next"] = coming
        if tasks := self.open_tasks():
            out["to_do"] = [t["title"] + (f" (due {t['due']})" if t["due"] else "") for t in tasks[:8]]
        return out

    # --- writing

    @method
    def save(self, title, day, start=None, minutes=60, id=None, place="", notes="", kind="event", repeat="none", remind=15, planned=False, task=None):
        title = " ".join(str(title).split())[:120]
        if not title:
            raise Problem("It needs a name.")
        day = day_of(day).isoformat()
        start = minutes_of(start) if isinstance(start, str) else start
        minutes = max(5, min(1440, int(minutes or 60)))
        kind, repeat = kind if kind in KINDS else "event", repeat if repeat in REPEATS else "none"
        values = (title, day, start, minutes, str(place)[:120], str(notes)[:2000], kind, repeat, max(0, min(10080, int(remind))), int(bool(planned)), task)
        if id:
            self.write("update events set title=?,day=?,start=?,minutes=?,place=?,notes=?,kind=?,repeat=?,remind=?,planned=?,task=? where id=?", *values, id)
            self.write("delete from told where event=?", id)
        else:
            id = self.write("insert into events(title,day,start,minutes,place,notes,kind,repeat,remind,planned,task,made) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                            *values, time.time()).lastrowid
        self.changed()
        return id

    @method
    def remove(self, id, day=None):
        """One day of a repeating event, or the whole of it."""
        if day:
            self.write("insert or ignore into skipped values(?,?)", id, day_of(day).isoformat())
        else:
            self.write("delete from events where id=?", id)
        self.changed()
        return True

    @method
    def task(self, title="", due=None, minutes=30, id=None):
        title = " ".join(title.split())[:160]
        if not title:
            raise Problem("What is to be done?")
        due = day_of(due).isoformat() if due else None
        minutes = max(5, min(600, int(minutes or 30)))
        if id:
            self.write("update tasks set title=?,due=?,minutes=? where id=?", title, due, minutes, id)
        else:
            id = self.write("insert into tasks(title,due,minutes,made) values(?,?,?,?)", title, due, minutes, time.time()).lastrowid
        self.changed()
        return id

    @method
    def tick(self, id, done=True):
        self.write("update tasks set done=? where id=?", time.time() if done else None, id)
        self.changed()
        return True

    @method
    def drop_task(self, id):
        self.write("delete from tasks where id=?", id)
        self.write("delete from events where task=? and planned=1", id)
        self.changed()
        return True

    def clear(self, what="everything", first=None, last=None):
        """Empties a day, a stretch of days or all of it. Everything taken away is kept in mind once, so it can be brought back."""
        events, gone, tasks = [], [], []
        if what != "to-do list":
            if first is None:
                events = [e for e in self.rows("select * from events") if what != "the plan Jarvis made" or e["planned"]]
            else:
                for e in self.between(first, last or first):
                    if what == "the plan Jarvis made" and not e["planned"] or what == "real appointments" and e["planned"]:
                        continue
                    if e["repeat"] == "none":
                        events.append({k: v for k, v in e.items() if k != "on"})
                    else:
                        gone.append((e["id"], e["on"]))
        if what in ("to-do list", "everything") and (first is None or what == "to-do list"):
            tasks = self.open_tasks()
        if not (events or gone or tasks):
            return 0
        for e in events:
            self.write("delete from events where id=?", e["id"])
        for one in gone:
            self.write("insert or ignore into skipped values(?,?)", *one)
        for t in tasks:
            self.write("delete from tasks where id=?", t["id"])
        self.taken = events, gone, tasks
        self.changed()
        return len(events) + len(gone) + len(tasks)

    @method
    def undo(self):
        """Brings back what was cleared last."""
        events, gone, tasks = self.taken
        self.taken = [], [], []
        for table, rows in (("events", events), ("tasks", tasks)):
            for r in rows:
                self.write(f"insert or ignore into {table}({','.join(r)}) values({','.join('?' * len(r))})", *r.values())
        for one in gone:
            self.write("delete from skipped where event=? and day=?", *one)
        self.changed()
        return len(events) + len(gone) + len(tasks)

    @method
    def clear_plan(self, day):
        self.write("delete from events where planned=1 and day=?", day_of(day).isoformat())
        self.changed()
        return True

    # --- reminding

    def due(self):
        """The one thing to say now, once. What was missed while Jarvis was closed is only told if it still helps."""
        now = datetime.now()
        for e in self.between(now.date(), now.date() + timedelta(1)):
            if e["start"] is None or not e["remind"]:
                continue
            starts = datetime.combine(date.fromisoformat(e["on"]), datetime.min.time()) + timedelta(minutes=e["start"])
            if starts - timedelta(minutes=e["remind"]) <= now < starts + timedelta(minutes=5):
                if self.write("insert or ignore into told values(?,?)", e["id"], e["on"]).rowcount:
                    return dict(e, left=max(0, round((starts - now).total_seconds() / 60)))
        return None

    # --- planning a day

    def busy(self, day, plans=False):
        return [(e["start"], e["start"] + e["minutes"], e) for e in self.between(day, day) if e["start"] is not None and (plans or not e["planned"])]

    def free(self, day, begin=9 * 60, end=22 * 60, least=30, plans=True):
        now = datetime.now()
        if day == now.date():
            begin = max(begin, (now.hour * 60 + now.minute + 14) // 15 * 15)
        out = []
        for a, b, _ in sorted(((a, b, 0) for a, b, _ in self.busy(day, plans))) + [(end, end, 0)]:
            if min(a, end) - begin >= least:
                out.append((begin, min(a, end)))
            begin = max(begin, b)
        return out

    @method
    def plan(self, day, wishes="", said=(), window=None):
        """Lays a realistic day around the appointments. A new plan replaces the old one of that day."""
        day = day_of(day)
        now, known = datetime.now(), self.known()
        fixed = self.between(day, day)
        appointments = [e for e in fixed if not e["planned"]]
        late = day == now.date() and now.hour >= 17
        begin, end = 9 * 60, 24 * 60 if late else 22 * 60 + 30
        if day == now.date():
            begin = max(7 * 60, (now.hour * 60 + now.minute + 14) // 15 * 15)
        if window:      # only these hours, everything else of the day stays as it is
            begin, end = max(window[0], begin if day == now.date() else 0), min(window[1], 1440)
        if end - begin < (20 if window else 45):
            raise Problem("There is no time left today.", "Shall I plan tomorrow instead?")
        tasks = self.open_tasks()[:14]
        data = dict(day=f"{day:%A} {day.day} {day:%B %Y}", time=clock.facts(now), plan_from=hhmm(begin), plan_until="24:00" if end == 1440 else hhmm(end),
                    appointments=[self.line(e, now) for e in appointments], free_time=[f"{hhmm(a)} to {hhmm(b)}" for a, b in self.free(day, begin, end, 15, bool(window))],
                    to_do={str(t["id"]): f"{t['title']}, about {t['minutes']} min" + (f", due {t['due']}" if t["due"] else "") for t in tasks},
                    about_them=known.get("notes", [])[:14], busy_with=known.get("activity", ""), wishes=wishes, conversation=list(said)[-3:],
                    old_plan=[] if window else [self.line(e, now) for e in fixed if e["planned"]], only_these_hours=bool(window), language=conversation.script(wishes) if wishes else "English")
        block = dict(type="object", additionalProperties=False, required=["start", "minutes", "title", "kind", "task"], properties=dict(
            start=dict(type="string", pattern="^([01][0-9]|2[0-3]):[0-5][05]$"), minutes=dict(type="integer", minimum=10, maximum=240), title=TEXT(60, 3),
            kind=dict(type="string", enum=KINDS[1:]), task=dict(type="integer", minimum=0)))
        got = json.loads(conversation.turn(PLAN, data, dict(type="object", additionalProperties=False, required=["begins", "blocks"], properties=dict(
            begins=dict(type="string", pattern="^([01][0-9]|2[0-3]):[0-5][05]$"), blocks=dict(type="array", minItems=1 if window else 2, maxItems=max(2, min(5, (end - begin) // 45)) if window else 11, items=block))), max_tokens=900, temperature=.2, slot=2))
        begin, got = max(begin, minutes_of(got["begins"])), got["blocks"]
        about = [set(re.findall(r"\w{3,}", e["title"].lower())) for e in appointments]
        ids, placed, taken = {t["id"] for t in tasks}, [], [(a, b) for a, b, _ in self.busy(day, bool(window))]
        for b in sorted(got, key=lambda b: b["start"]):
            said_twice = set(re.findall(r"\w{3,}", b["title"].lower()))
            if any(a and a <= said_twice for a in about):      # that is the appointment itself
                continue
            at = self.fits(max(begin, minutes_of(b["start"])), b["minutes"], taken, end)
            if at is None:
                continue
            taken.append((at, at + b["minutes"]))
            placed.append(dict(b, start=at, task=b["task"] if b["task"] in ids else None))
        if not placed:
            raise Problem("There is no room left on that day.")
        if not window:
            self.write("delete from events where planned=1 and day=?", day.isoformat())
        for b in placed:
            self.save(b["title"], day.isoformat(), b["start"], b["minutes"], kind=b["kind"], remind=0 if b["kind"] in ("break", "rest", "meal") else 5, planned=True, task=b["task"])
        return dict(day=day.isoformat(), blocks=[dict(title=b["title"], start=hhmm(b["start"]), minutes=b["minutes"], kind=b["kind"]) for b in sorted(placed, key=lambda b: b["start"])])

    @staticmethod
    def fits(at, minutes, taken, end):
        """The wished time, or the next moment after it that is really free."""
        for _ in range(len(taken) + 1):
            clash = next((b for a, b in sorted(taken) if a < at + minutes and at < b), None)
            if clash is None:
                return at if at + minutes <= end else None
            at = clash
        return None

    # --- in words

    def handle(self, request, said=(), language="English"):
        """Carries out a wish about time in plain words. The model says what is meant, days and answers are worked out here."""
        now = datetime.now()
        rows, seen = [], set()
        for e in self.between(now.date(), now.date() + timedelta(45)):
            if e["id"] not in seen and (not e["planned"] or e["on"] == now.date().isoformat()):
                seen.add(e["id"])
                rows.append(e)
        tasks = self.open_tasks()[:20]
        events, todo = {f"e{e['id']}": e for e in rows[:40]}, {f"t{t['id']}": t for t in tasks}
        data = dict(clock=f"{now:%H:%M}", events={k: self.line(e, now) + ("" if e["repeat"] == "none" else ", repeats " + e["repeat"]) for k, e in events.items()},
                    to_do={k: t["title"] for k, t in todo.items()}, conversation=list(said)[-3:], request=request)
        if self.freed and time.monotonic() - self.freed["at"] > 600:
            self.freed = None       # what fell free a while ago is no longer meant by "that time"
        if self.freed:
            data["fell_free_just_now"] = self.line(self.freed, now)
        steps = json.loads(conversation.turn(STEPS, data, step_schema(list(events), list(todo)), max_tokens=500, temperature=0, slot=1))["steps"]
        steps = [s for n, s in enumerate(steps) if s not in steps[:n]]      # the same thing twice is a slip
        words = Words(language == "Russian", now)
        told, did = [], []
        for s in steps:
            try:
                line, fact = self.step(s, events, todo, words, said, request)
            except Problem as p:
                line, fact = words.problem(p), p.message
            told.append(line)
            did.append(fact)
        return dict(reply=words.together(told), did="; ".join(did)[:700], steps=[s["op"] for s in steps], card=self.card(steps, now, words.ru), follow=len(steps) == 1 and steps[0]["op"] == "plan")

    @staticmethod
    def card(steps, now, russian):
        """The days that were talked about, to look at and to change by hand."""
        days, week, ops = [], False, {s["op"] for s in steps}
        for s in steps:
            if s["op"] in ("when", "undo", "done", "free") or "day" not in s:
                continue
            try:
                days.append(now.date() if s["day"]["day"] == "not_said" else which_day(s["day"], now, minutes_of(s.get("time") or "") if s.get("time") else None))
            except Problem:
                continue
            week = week or "week" in s["day"]["day"] or s["op"] == "show" and s["day"]["day"] == "not_said" and s["length"] != "day"
        if not days and not ops & {"undo"}:
            return None
        first = min(days, default=now.date())
        last = max(max(days, default=first), first + timedelta(6) if week else first)
        say = [] if "plan" not in ops else ["Сделай легче", "Начать на час позже", "Удали этот план"] if russian else ["Make it lighter", "Start an hour later", "Delete this plan"]
        return dict(type="calendar", first=first.isoformat(), last=min(last, first + timedelta(13)).isoformat(), title="", say=say)

    def occurrence(self, e, d, now):
        """The one that is meant of something that repeats: that of the day they named, otherwise the next."""
        if e["repeat"] != "none" and d["day"] != "not_said":
            first, last = stretch(d, now)
            return next((o for o in self.between(first, last) if o["id"] == e["id"]), None)
        return e

    def step(self, s, events, tasks, words, said, request):
        op, now = s["op"], words.now
        if op in ("change", "remove", "done") and s["id"] not in events and s["id"] not in tasks:
            raise Problem("I could not find that in the calendar.")
        if op == "event":
            start = minutes_of(s["time"])
            day = which_day(s["day"], now, start, s["time_of_day"])
            if start is not None and s["day"]["day"] == "not_said" and day == now.date() and start < 12 * 60 and start <= now.hour * 60 + now.minute:
                start += 12 * 60
            clash = [e["title"] for a, b, e in self.busy(day) if start is not None and a < start + (s["minutes"] or 60) and start < b]
            repeat = s["repeat"] if s["says_every"] else "none"
            key = self.save(s["title"], day.isoformat(), start, s["minutes"] or 60, place="" if s["place"] == "not_said" else s["place"], repeat=repeat, remind=15 if start is not None else 0)
            e = dict(self.rows("select * from events where id=?", key)[0], on=day.isoformat())
            return words.added(e, clash), "added to the calendar: " + self.line(e, now)
        if op == "todo":
            due = None if s["day"]["day"] == "not_said" else which_day(s["day"], now)
            self.task(s["title"], due and due.isoformat(), s["minutes"] or 30)
            return words.listed(s["title"], due), "added to the to-do list: " + s["title"]
        if op == "change":
            if s["id"] in tasks:
                t = tasks[s["id"]]
                due = date.fromisoformat(t["due"]) if t["due"] and s["day"]["day"] == "not_said" else None if s["day"]["day"] == "not_said" else which_day(s["day"], now)
                self.task(s["title"] or t["title"], due and due.isoformat(), s["minutes"] or t["minutes"], t["id"])
                return words.listed(s["title"] or t["title"], due), "changed on the to-do list: " + t["title"]
            e = self.occurrence(events[s["id"]], s["day"], now) or events[s["id"]]
            start = minutes_of(s["time"]) if s["time"] else e["start"]
            day = date.fromisoformat(e["on"]) if s["day"]["day"] == "not_said" else which_day(s["day"], now, start)
            if e["repeat"] != "none" and (s["only_once"] or s["day"]["day"] != "not_said"):      # this one time it is different, the series stays
                self.remove(e["id"], e["on"])
                key = self.save(s["title"] or e["title"], day.isoformat(), start, s["minutes"] or e["minutes"], place=e["place"], notes=e["notes"], kind=e["kind"], remind=e["remind"])
                after = dict(self.rows("select * from events where id=?", key)[0], on=day.isoformat())
                return words.moved(after, []), f"moved {self.line(e, now)} to {self.line(after, now)}, only this time"
            self.save(s["title"] or e["title"], day.isoformat(), start, s["minutes"] or e["minutes"], id=e["id"], place=e["place"], notes=e["notes"], kind=e["kind"],
                      repeat=e["repeat"], remind=e["remind"] or (15 if start is not None else 0), task=e["task"])
            after = dict(self.rows("select * from events where id=?", e["id"])[0], on=day.isoformat())
            clash = [o["title"] for a, b, o in self.busy(day) if o["id"] != e["id"] and start is not None and a < start + after["minutes"] and start < b]
            return words.moved(after, clash), f"moved {self.line(e, now)} to {self.line(after, now)}"
        if op == "remove":
            if s["id"] in tasks:
                self.drop_task(tasks[s["id"]]["id"])
                return words.gone(tasks[s["id"]]["title"]), "removed from the list: " + tasks[s["id"]]["title"]
            e = self.occurrence(events[s["id"]], s["day"], now)
            if not e:       # it does not take place that day anyway, and no other day may pay for it
                return words.gone(events[s["id"]]["title"], stretch(s["day"], now)[0]), "was not on that day"
            a_day = s["day"]["day"] not in ("not_said", "this_week", "next_week", "this_month", "next_month", "whole_month")
            once = e["repeat"] != "none" and (a_day or not s["for_good"])       # whoever names a day means that day, never the whole series
            self.remove(e["id"], e["on"] if once else None)
            self.freed = dict(title=e["title"], place="", on=e["on"], start=e["start"], minutes=e["minutes"], at=time.monotonic())
            return words.gone(e["title"], date.fromisoformat(e["on"]) if once or e["repeat"] == "none" else None), "removed: " + self.line(e, now)
        if op == "done":
            if s["id"] in events:
                self.remove(events[s["id"]]["id"], events[s["id"]]["on"])
                return words.finished(events[s["id"]]["title"], len(tasks)), "done: " + events[s["id"]]["title"]
            self.tick(tasks[s["id"]]["id"])
            return words.finished(tasks[s["id"]]["title"], len(tasks) - 1), "done: " + tasks[s["id"]]["title"]
        if op == "clear":
            day, whole = s["day"]["day"], s["day"]["day"] == "not_said"
            first, last = (None, None) if whole else stretch(s["day"], now)
            what = s["what"] if s["says_only"] or s["what"] == "to-do list" else "everything"
            n = self.clear(what, first, last)
            return words.cleared(n, what, first, "week" in day, last if first and (last - first).days > 6 else None), f"cleared {n} things: {what}, {first or 'all days'}. It can be brought back once"
        if op == "undo":
            n = self.undo()
            return words.back(n), f"brought back {n} things"
        if op == "when":
            return words.when(which_day(s["day"], now)), "told them the day"
        first = which_day(s["day"], now) if s["day"]["day"] != "not_said" else now.date()
        if op == "plan":
            if s["only_the_time_that_fell_free"] and self.freed and self.freed["on"] == first.isoformat() and self.freed["start"] is not None:
                out = self.plan(first.isoformat(), request, said, window=(self.freed["start"], self.freed["start"] + self.freed["minutes"]))
                return words.instead(out["blocks"]), "put there " + out["day"] + ": " + ", ".join(b["start"] + " " + b["title"] for b in out["blocks"])
            out = self.plan(first.isoformat(), request, said)
            return words.planned(first, out["blocks"]), "planned " + out["day"] + ": " + ", ".join(b["start"] + " " + b["title"] for b in out["blocks"])
        last = first + timedelta(dict(day=0, week=6 - first.weekday() if s["day"]["day"] in ("not_said", "today", "this_week") else 6, month=30)["week" if "week" in s["day"]["day"] else s["length"] if s["day"]["day"] == "not_said" else "day"])
        if s["day"]["day"] != "not_said" and (whole := stretch(s["day"], now))[1] - whole[0] > timedelta(6):
            first, last = whole
        if s["length"] == "week" and s["day"]["day"] == "not_said" and last <= first:
            last = first + timedelta(6)
        if op == "free":
            found = [(d, self.free(d, least=30)) for d in (first + timedelta(n) for n in range(min(7, (last - first).days + 1)))]
            return words.free(found), "free: " + "; ".join(f"{d} {[(hhmm(a), hhmm(b)) for a, b in f]}" for d, f in found)
        rows = self.between(first, last)
        return words.shown(first, last, rows, list(tasks.values())), "looked at the calendar: " + ("; ".join(self.line(e, now) for e in rows[:12]) or "nothing on")


WEEK = [d.lower() for d in clock.DAYS]


def which_day(d, now, start=None, part=""):
    """The day a person means. "Friday" is the coming one, "on the 5th" the next 5th there is."""
    today, word = now.date(), d["day"]
    if word == "not_said":
        passed = start is not None and start <= now.hour * 60 + now.minute and not (start < 720 and start + 720 > now.hour * 60 + now.minute and part != "morning")
        return today + timedelta(passed)
    if word in ("this_month", "next_month", "whole_month"):
        return stretch(d, now)[0]
    if word in ("today", "tomorrow", "this_week"):
        return today + timedelta(word == "tomorrow")
    if word == "day_after_tomorrow":
        return today + timedelta(2)
    if word == "next_week":
        return today + timedelta(7 - today.weekday())
    if word == "in_days":
        return today + timedelta(max(0, min(730, d["number"])))
    if word in WEEK:
        monday = today - timedelta(today.weekday())
        if d["of_next_week"]:
            return monday + timedelta(7 + WEEK.index(word))
        return today + timedelta((WEEK.index(word) - today.weekday()) % 7 or 7)
    for n in range(0, 14):        # a date: its next occurrence
        month = (today.month - 1 + n) % 12 + 1
        year = today.year + (today.month - 1 + n) // 12
        if d["month"] in (0, month):
            try:
                found = date(year, month, max(1, d["number"]))
            except ValueError:
                continue
            if found >= today:
                return found
    raise Problem("That date does not exist.")


def stretch(d, now):
    """(first, last) of the days that are meant: one day, the rest of a week or a whole month."""
    word, today = d["day"], now.date()
    if word == "date" and d["month"] and d["number"] < 2 and not re.search(r"\d", d["words"]) and len(d["words"].split()) < 3:       # only the month was named
        word = "whole_month"
    if word in ("this_month", "next_month", "whole_month"):
        ahead = {"this_month": 0, "next_month": 1}.get(word, ((d["month"] or today.month) - today.month) % 12)
        year, month = today.year + (today.month - 1 + ahead) // 12, (today.month - 1 + ahead) % 12 + 1
        first = date(year, month, 1)
        return max(first, today), date(year + month // 12, month % 12 + 1, 1) - timedelta(1)
    first = which_day(d, now)
    return first, first + timedelta(6 - first.weekday() if "week" in word else 0)


class Words:
    """What he says about the calendar. Built from what is really written there, so it cannot be wrong."""
    MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
    ON = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]

    def __init__(self, russian, now):
        self.ru, self.now = russian, now

    def day(self, day):
        off = (day - self.now.date()).days
        if self.ru:
            near = {0: "сегодня", 1: "завтра", 2: "послезавтра", -1: "вчера"}.get(off)
            return near or self.ON[day.weekday()] + ("" if 0 < off < 7 else f", {day.day} {self.MONTHS[day.month - 1]}")
        near = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(off)
        return near or f"on {day:%A}" + ("" if 0 < off < 7 else f", the {self.nth(day.day)} of {day:%B}" + (f" {day.year}" if off > 300 else ""))

    @staticmethod
    def nth(n):
        return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"

    def time(self, m):
        h, m = divmod(m % 1440, 60)
        if self.ru:
            return f"{h}:{m:02d}"
        return "midnight" if h == m == 0 else "noon" if h == 12 and m == 0 else f"{h % 12 or 12}" + (f":{m:02d}" if m else "") + (" am" if h < 12 else " pm")

    def at(self, e):
        return "" if e["start"] is None else (" в " if self.ru else " at ") + self.time(e["start"])

    def join(self, items):
        items = [i for i in items if i]
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + (" и " if self.ru else " and ") + items[-1] if items else ""

    def clash(self, names):
        return "" if not names else (f" Это пересекается с «{names[0]}»." if self.ru else f" Mind you, that overlaps with {names[0]}.")

    def every(self, e):
        return {"none": "", "daily": "каждый день" if self.ru else "every day", "weekdays": "по будням" if self.ru else "on weekdays",
                "weekly": "каждую неделю" if self.ru else "every week", "monthly": "каждый месяц" if self.ru else "every month",
                "yearly": "каждый год" if self.ru else "every year"}[e["repeat"]]

    def added(self, e, clash):
        day, every = date.fromisoformat(e["on"]), self.every(e)
        if self.ru:
            return f"Записал, сэр: {e['title']}, {self.day(day)}{self.at(e)}{', ' + every if every else ''}." + self.clash(clash)
        return f"{e['title'][:1].upper() + e['title'][1:]} is in the calendar, sir, {self.day(day)}{self.at(e)}{', ' + every if every else ''}." + self.clash(clash)

    def moved(self, e, clash):
        day = date.fromisoformat(e["on"])
        return (f"Готово, сэр. {e['title']} теперь {self.day(day)}{self.at(e)}." if self.ru else f"Done, sir. {e['title'][:1].upper() + e['title'][1:]} is now {self.day(day)}{self.at(e)}.") + self.clash(clash)

    def listed(self, title, due):
        if self.ru:
            return f"В списке дел, сэр: {title}" + (f", срок {self.day(due)}." if due else ".")
        return f"On your list, sir: {title}" + (f", due {self.day(due).removeprefix('on ')}." if due else ".")

    def gone(self, title, day=None):
        when = " " + self.day(day) if day else ""
        return f"Убрал, сэр: {title}{when}." if self.ru else f"{title[:1].upper() + title[1:]}{when} is off, sir."

    def cleared(self, n, what, day, week, until=None):
        when = (f" до {until.day} {self.MONTHS[until.month - 1]}" if self.ru else f" until the end of {until:%B}") if until else "" if day is None else (" на этой неделе" if self.ru else " this week") if week else " " + self.day(day)
        if not n:
            return f"Там и так пусто, сэр{when}." if self.ru else f"There was nothing to delete{when}, sir."
        name = {"to-do list": ("Список дел пуст", "The to-do list is empty")}.get(what, ("Календарь очищен", "All clear"))
        return f"{name[0]}{when}, сэр. Удалено: {n}. Скажите «верни», если это ошибка." if self.ru else f"{name[1]}{when}, sir. {n} {'thing' if n == 1 else 'things'} deleted. Say undo if that was a mistake."

    def back(self, n):
        return (f"Вернул, сэр: {n}." if n else "Возвращать нечего, сэр.") if self.ru else (f"Back again, sir, {'all ' + str(n) if n > 1 else 'it'}." if n else "There is nothing to bring back, sir.")

    def finished(self, title, left):
        if self.ru:
            return f"Отлично, сэр. {title}: вычеркнуто." + (f" Осталось дел: {left}." if left else " Список пуст.")
        return f"Very good, sir. {title[:1].upper() + title[1:]} is ticked off." + (f" {left} left on the list." if left else " The list is empty.")

    def problem(self, p):
        return ("Не вышло, сэр: такого в календаре нет." if "find" in p.message else "Не вышло, сэр. На этот день не осталось времени.") if self.ru else f"I'm afraid not, sir. {p.message} {p.hint or ''}".strip()

    def item(self, e):
        return e["title"] + self.at(e)

    def shown(self, first, last, rows, tasks):
        rows = [e for e in rows if not e["planned"]] or rows
        span = self.day(first) if first == last else ("на это время" if self.ru else f"from {self.day(first).removeprefix('on ')} until {self.day(last).removeprefix('on ')}")
        todo = [t["title"] for t in tasks[:4]] if first <= self.now.date() else []
        extra = "" if not todo else (f" В списке дел: {self.join(todo)}." if self.ru else f" On your list: {self.join(todo)}.")
        if not rows:
            return (f"{span[:1].upper() + span[1:]} ничего не записано, сэр." if self.ru else f"Nothing is in the calendar {span}, sir.") + extra
        if first == last:
            what = self.join([self.item(e) for e in rows[:8]])
            return (f"{span[:1].upper() + span[1:]}, сэр: {what}." if self.ru else f"{span[:1].upper() + span[1:]}, sir: {what}.") + extra
        if (last - first).days > 7:       # over a month nobody wants to hear the same thing twenty times
            often, seen = {"daily": ("каждый день", "every day"), "weekdays": ("по будням", "on weekdays"), "weekly": ("каждую неделю", "every week")}, set()
            again = [e for e in rows if e["repeat"] in often and not (e["id"] in seen or seen.add(e["id"]))]
            rows = [e for e in rows if e["repeat"] not in often]
            if again:
                extra = " " + self.join([f"{self.item(e)} {often[e['repeat']][not self.ru]}" for e in again[:5]])[:400] + "." + extra
        by = {}
        for e in rows[:14]:
            by.setdefault(e["on"], []).append(self.item(e))
        lines = [f"{(d := self.day(date.fromisoformat(k)))[:1].upper() + d[1:]}: {self.join(v)}." for k, v in by.items()]
        return ("Вот что записано, сэр. " if self.ru else "Here is what you have, sir. ") + " ".join(lines) + extra

    def planned(self, day, blocks):
        main = [b for b in blocks if b["kind"] in ("focus", "errand")] or blocks
        what = self.join([f"{self.time(minutes_of(b['start']))} {b['title']}" for b in main[:5]])
        if self.ru:
            return f"План на {dict(сегодня='сегодня', завтра='завтра').get(self.day(day), 'этот день')} готов, сэр: {what}. Перерывы и еда тоже учтены. Что-нибудь поменять?"
        return f"{self.day(day)[:1].upper() + self.day(day)[1:]} is planned, sir: {what}, with meals and breaks in between. Shall I change anything?"

    def instead(self, blocks):
        what = self.join([f"{self.time(minutes_of(b['start']))} {b['title']}" for b in blocks[:4]])
        if self.ru:
            return f"Вместо этого, сэр: {what}."
        return f"In its place, sir: {what}."

    def when(self, day):
        off, near = (day - self.now.date()).days, {0: "сегодня" if self.ru else "today", 1: "завтра" if self.ru else "tomorrow"}
        if self.ru:
            name = "понедельник вторник среда четверг пятница суббота воскресенье".split()[day.weekday()]
            many = "день" if off % 10 == 1 and off % 100 != 11 else "дня" if off % 10 in (2, 3, 4) and off % 100 not in (12, 13, 14) else "дней"
            return f"{name[:1].upper() + name[1:]}, {day.day} {self.MONTHS[day.month - 1]}, сэр. Это {near.get(off) or f'через {off} {many}'}."
        return f"{day:%A} the {self.nth(day.day)} of {day:%B}, sir. That is {near.get(off) or f'in {off} days'}."

    def free(self, found):
        lines = []
        for day, gaps in found[:4]:
            gaps = [f"{'с' if self.ru else 'from'} {self.time(a)} {'до' if self.ru else 'to'} {self.time(b)}" for a, b in gaps[:3]]
            name = self.day(day)
            lines.append(f"{name[:1].upper() + name[1:]} " + (("вы свободны " if self.ru else "you are free ") + self.join(gaps) if gaps else "времени нет" if self.ru else "is full"))
        return ". ".join(lines) + (", сэр." if self.ru else ", sir.")

    def together(self, told):
        sir = ", сэр" if self.ru else ", sir"
        return " ".join([told[0]] + [t.replace(sir, "", 1) for t in told[1:]]) if told else ""


STEPS = """You keep the calendar and the to-do list of a person. request is what they want now, often heard by speech recognition. Turn it into steps, usually one.
understood: first say in one sentence what they want now, with the thing, the day and the time in their own words. End with "an event" when it happens at a time or on a day, or "a task" when it is work to get done or for a list.
conversation is only for understanding what "it" or "that" means, never do its requests again.
day: words first, their own words for the day, copied from request, empty when they named none. Then day, which is exactly what words say, never computed: a weekday they name
  stays that weekday, today, tomorrow, day_after_tomorrow, in_days with number, this_week, next_week, or date with number for the
  day of the month and month 1 to 12, 0 when they named no month. A whole month without a day is this_month, next_month, or whole_month with month as its number: “January” alone is whole_month and 1, “the 5th of January” is date. not_said when they named no day. of_next_week only when they said next week. "Every Friday" is friday.
time: 24 hours. Without morning or evening take the likely one: dentist at 3 is 15:00, gym at 7 in the evening 19:00, call at six 18:00. "" when no time was said.
event: something that happens at a time or on a day, also "remind me at six to…". title: short, what it is, such as "Dentist" or "Call Artyom", in the language of request, without day and time.
  says_every: whether they say that it repeats, such as every, each or daily. Only then repeat counts. minutes: as said, or what is usual for it. place: only if said.
todo: work to be done, not something that happens: always when they say list, to-do, task or due, need to finish or get something done by a day, or name no time. day is then when it is due.
change: move, rename or lengthen something that is in events or to_do and still takes place. Leave what stays the same empty, 0 or not_said. only_once: for something that
  repeats, whether only this one time is different.
clear: delete, cancel or forget all of it, such as all plans for today, everything this week, my whole calendar, the to-do list. says_only: whether they use a word like only
  or just to spare the rest. what: everything, also for "my plans", the to-do list when they name it, the others only with such a word. day: when they do not name one, the day that conversation is about, such as today after a plan for today.
  not_said only when they really mean the whole calendar with all its days. Never plan when they want things gone.
undo: bring back what was just cleared or deleted.
remove: cancel one particular thing, also when they say that it does not take place or that they do not have it, such as no school tomorrow. day: the day they mean, tomorrow then.
  for_good: true only when something that repeats is over for ever or shall never come again, false when it falls away on a day.
done: something in events or to_do is finished.
show: they ask what is on. length: day, week or month.   free: they ask when they have time.
when: they ask which date or weekday a day is, or how long it is until it, not what is on.
plan: they want a day planned, organised or replanned. day is that day, not_said means today. only_the_time_that_fell_free: true when something falls away and they want other things
  just in its place, in that time, or instead of it. First comes its remove, then this. When fell_free_just_now is given it is removed already, and only this step is needed, with its day. false when they want the whole day planned.
Several things in one sentence are several steps, planning comes last."""


def step_schema(events, tasks):
    say = lambda *names: dict(type="string", enum=list(names))
    day = dict(type="object", additionalProperties=False, required=["words", "day", "number", "month", "of_next_week"], properties=dict(
        words=TEXT(40),
        day=say("not_said", "today", "tomorrow", "day_after_tomorrow", *WEEK, "in_days", "date", "this_week", "next_week", "this_month", "next_month", "whole_month"), number=dict(type="integer", minimum=0, maximum=400),
        month=dict(type="integer", minimum=0, maximum=12), of_next_week=dict(type="boolean")))
    at, minutes = dict(type="string", pattern=r"^(([01][0-9]|2[0-3]):[0-5][0-9])?$"), dict(type="integer", minimum=0, maximum=1440)

    def one(op, **fields):
        props = dict(op=dict(const=op), **fields)
        return dict(type="object", additionalProperties=False, required=list(props), properties=props)
    kinds = [one("event", title=TEXT(80, 2), day=day, time=at, time_of_day=say("not_said", "morning", "afternoon", "evening"), minutes=minutes, says_every=dict(type="boolean"),
                 repeat=say(*REPEATS), place=TEXT(60)),
             one("todo", title=TEXT(100, 2), day=day, minutes=minutes), one("show", day=day, length=say("day", "week", "month")),
             one("free", day=day, length=say("day", "week")), one("plan", day=day, only_the_time_that_fell_free=dict(type="boolean")), one("when", day=day),
             one("clear", says_only=dict(type="boolean"), what=say("everything", "the plan Jarvis made", "real appointments", "to-do list"), day=day), one("undo")]
    if ids := events + tasks:       # only what is really there can be meant
        kinds += [one("change", id=say(*ids), title=TEXT(80), day=day, time=at, minutes=minutes, only_once=dict(type="boolean")), one("remove", id=say(*ids), day=day, for_good=dict(type="boolean")), one("done", id=say(*ids))]
    return dict(type="object", additionalProperties=False, required=["understood", "steps"], properties=dict(understood=TEXT(160, 4), steps=dict(type="array", minItems=1, maxItems=5, items=dict(anyOf=kinds))))


PLAN = """Plan one day for a person, the way a thoughtful assistant would. With only_these_hours fill just free_time, with one to four things that suit about_them, and no word about the rest. begins: when they are up and
the day begins. If wishes say that they sleep or are busy until some hour, it is that hour, otherwise plan_from. Work only inside free_time and never over appointments, which are already in the calendar and
are not repeated in your blocks. Give each thing in to_do that fits its own block with its number as task, the due and hard ones when people are
fresh. Follow wishes above all. busy_with and about_them say what matters to them: give their main work one or two long blocks of 60 to 120 minutes with
a title that names the work. Lunch belongs between 12:00 and 14:00, dinner between 18:00 and 20:00, breakfast only soon after getting up. Sleep is no block. Put short breaks between long blocks. Do not fill every minute, and do not invent
appointments, people or places. task is 0 when a block is not from to_do. In the evening plan lightly and end before a reasonable bedtime. Titles in language, at most six words."""
