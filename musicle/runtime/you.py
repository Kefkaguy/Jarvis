"""Getting to know each other. The answers from the first questions become notes, interests and calendar entries.

The setup asks before anything is installed, so it can only keep the answers in a file. Jarvis puts them into his memory when he starts. Later the
same questions can be opened again, and then what came from the old answers is replaced, nothing else.
"""
from datetime import date, timedelta
from pathlib import Path
import base64
import json
import re
import zipfile
from assets import HOME
from rpc import Problem, method

FILE = HOME / "about-you.json"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
PLACES = dict(school=("go to school", "School"), university=("study at university", "University"), work=("work", "Work"), both=("study and work", "Studies and work"),
              own=("work for themselves", "Work"), free=("have no school, university or work at the moment", ""))
STYLES = dict(short="short and dry", warm="warm and chatty", thorough="thorough, with the reasons")


def load():
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def store(data):
    HOME.mkdir(parents=True, exist_ok=True)
    fresh = FILE.with_suffix(".part")
    fresh.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")
    fresh.replace(FILE)


def words(value, most=300):
    return " ".join(str(value or "").split())[:most].rstrip(" .")


def several(items):
    items = [words(i, 60) for i in items if words(i, 60)][:14]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def time_of(value):
    m = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", str(value or ""))
    return int(m[1]) * 60 + int(m[2]) if m else None


def about(answers):
    """[{id, text, event}] in the order of the questions. Only what was really answered."""
    a, out = answers, []
    add = lambda id, text, event=None: out.append(dict(id=id, text=text, event=event))
    birth = a.get("birthday") or {}
    day, month = int(birth.get("day") or 0), int(birth.get("month") or 0)
    if day and month:
        try:
            date(2024, month, day)
            add("birthday", f"Their birthday is on {day} {MONTHS[month - 1]}.", dict(title="Birthday", month=month, day=day, repeat="yearly"))
        except ValueError:
            pass
    doing, title = PLACES.get(a.get("days"), ("", ""))
    if doing:
        what = words(a.get("what"), 120)
        add("days", f"They {doing}{': ' + what if what else ''}.")
        when = a.get("when") or {}
        days = sorted({int(d) for d in when.get("days") or [] if 0 <= int(d) <= 6})
        start, end = time_of(when.get("start")), time_of(when.get("end"))
        if title and days and start is not None and end is not None and start != end:
            names = "Monday to Friday" if days == [0, 1, 2, 3, 4] else "every day" if len(days) == 7 else several([DAYS[d] for d in days])
            way = int(a["way"]) if str(a.get("way", "")).isdigit() else 0
            add("when", f"They are at {title.lower()} {names}, {when['start']} to {when['end']}." if title != "Studies and work" else f"They study and work {names}, {when['start']} to {when['end']}.",
                dict(title=title, days=days, start=start, minutes=(end - start) % 1440, repeat="weekdays" if days == [0, 1, 2, 3, 4] else "weekly", remind=way + 5 if way else 0))
            if way:
                add("way", f"They need about {way} minutes to get there.")
    wake, sleep = time_of(a.get("wake")), time_of(a.get("sleep"))
    if wake is not None or sleep is not None:
        add("sleep", "They " + " and ".join(f"{does} around {a[key]}" for does, key, there in (("get up", "wake", wake), ("go to bed", "sleep", sleep)) if there is not None) + ".")
    if a.get("meals"):
        n = max(1, min(6, int(a["meals"])))
        times = [t for t in a.get("mealtimes") or [] if time_of(t) is not None][:n]
        add("meals", f"They eat {n} time{'s' * (n > 1)} a day{', around ' + several(times) if times else ''}.")
    for id, text in (("food", "They like to eat {}."), ("likes", "They like {}."), ("music", "They like listening to {}.")):
        if liked := several([*map(str.lower, a.get(id) or []), *re.split(r"[,;\n]+", words(a.get(id + "_more"), 300))]):
            add(id, text.format(liked))
    for id, text in (("avoid", "They do not eat {}."), ("games", "On the PC they mostly do this: {}."), ("people", "People and pets that matter to them: {}."), ("goal", "What they want to achieve: {}.")):
        if said := words(a.get(id)):
            add(id, text.format(said))
    if a.get("style") in STYLES:
        add("style", f"They want answers to be {STYLES[a['style']]}.")
    return out


def second_person(text):
    """The same sentence, said to them."""
    for one, two in ((r"\bThey\b", "You"), (r"\bthey\b", "you"), (r"\bTheir\b", "Your"), (r"\btheir\b", "your"), (r"\bthemselves\b", "yourself"), (r"\bthem\b", "you")):
        text = re.sub(one, two, text)
    return text


def first_day(weekdays, today):
    return next(today + timedelta(n) for n in range(7) if (today + timedelta(n)).weekday() in weekdays)


def apply(brain, agenda, today=None):
    """Puts the answers into memory and calendar, in place of what an earlier round put there. True when there was something to do."""
    data, today = load(), today or date.today()
    if not data.get("done") or data.get("applied"):
        return False
    a, dropped = data.get("answers", {}), set(data.get("dropped", []))
    facts = [f for f in about(a) if f["id"] not in dropped]
    old = data.get("made", {})
    for r in brain("library")["records"]:
        if r["kind"] in ("note", "learned") and r["body"] in old.get("notes", []):
            brain("forget", id=r["id"])
    for id in old.get("events", []):
        agenda.remove(id)
    now = brain("context", learn=False)
    interests = "; ".join(filter(None, [several([*map(str.lower, a.get("likes") or []), *re.split(r"[,;\n]+", words(a.get("likes_more")))]), words(a.get("games"))]))
    brain("profile", name=words(a.get("name"), 50) or now["name"], interests=interests or now["interests"] or "", apps=now["apps"])
    for f in reversed(facts):       # the newest note stands first, so the most basic ones are written last
        brain("save", kind="note", body=f["text"], source="told")
    made = []
    for f in facts:
        e = f["event"]
        if not e:
            continue
        if e["repeat"] == "yearly":
            soon = next(d for y in range(today.year, today.year + 9) if (d := real(y, e["month"], e["day"])) and d >= today)
            made.append(agenda.save(e["title"], soon.isoformat(), repeat="yearly", remind=0))
        else:
            for group in [e["days"]] if e["repeat"] == "weekdays" else [[d] for d in e["days"]]:
                made.append(agenda.save(e["title"], first_day(group, today).isoformat(), e["start"], e["minutes"], repeat=e["repeat"], remind=e["remind"]))
    store(dict(data, applied=True, made=dict(notes=[f["text"] for f in facts], events=made)))
    return True


def real(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def open_up():
    """The places and the right to change things, as answered. Once, so that a later choice under Settings is never undone."""
    import access
    data = load()
    if data.get("done") and not data.get("opened") and data.get("answers", {}).get("access") and access.chosen(data["answers"]):
        store(dict(load(), opened=True))


class Meeting:
    """What the questions and their particles need, in the setup as well as in the app. self.w is the window."""

    @method
    def shape(self, id):
        """The cloud of points that the particles take for one thing."""
        with zipfile.ZipFile(Path(__file__).with_name("shapes.zip")) as z:
            if id not in z.namelist():
                raise Problem("There is no such shape.")
            return base64.b64encode(z.read(id)).decode()

    @method
    def you(self):
        data = load()
        return dict(answers=data.get("answers", {}), done=bool(data.get("done")), dropped=data.get("dropped", []))

    @method(window=True)
    def folder_pick(self):
        """One more folder he may look into, chosen by the owner."""
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getExistingDirectory(self.w, "A folder Jarvis may look into", "").replace("/", "\\")

    @method
    def you_read(self, answers):
        """How he understood it, before it is kept."""
        return [dict(id=f["id"], text=second_person(f["text"]), more=("It goes into your calendar" + (f", and he reminds you {f['event']['remind']} minutes before" if f["event"].get("remind") else ""))
                     if f["event"] else "") for f in about(answers)]

    @method
    def you_keep(self, answers, done=False, dropped=()):
        data = load()
        if len(json.dumps(answers)) > 20_000:
            return False
        store(dict(data, answers=answers, done=bool(done) or bool(data.get("done")), dropped=list(dropped), applied=bool(data.get("applied")) and not done, opened=bool(data.get("opened")) and not done))
        if done:
            self.met()
        return True

    @method
    def you_later(self):
        """Not now. He does not ask by himself again."""
        store(dict(load(), later=True))
        return True

    def met(self):
        """The app puts the answers into his memory at once, the setup leaves that to his first start."""
