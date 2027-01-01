"""What Jarvis understands about the person over time: what they work on, what they decided, what is unfinished, what they like, how they
want to be spoken to.

Nothing here knows any program, project or phrase. The disk, the clock and their own words are the evidence. The model is asked small
questions about it, and every answer is held against the evidence before it is kept: a quote has to stand in what they said, a project has
to be a folder that is there or a name they used. Each entry carries where it comes from, how sure it is and until when it holds. Nothing is
overwritten unseen: what was replaced stays readable as what was true before.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from difflib import SequenceMatcher
import json
import re
import threading
import time
import conversation
from rpc import Problem

DAY = 86400
KINDS = dict(fact="learned", event="learned", taste="like", decision="decision", unfinished="open", aim="goal", manner="manner", correction="learned")
SURE = dict(told=1., talk=.8, seen=.55)

PICK = """A person talks with their assistant Jarvis. said holds their messages, answers what Jarvis replied. What is each message? One mark for every number.
order: something Jarvis shall do or show now. question: they want to know something. chatter: a greeting, thanks, a mood, a remark about right now.
fact: it tells something about them that stays: their life, age, class, school, work, people, pets, things they own, what they make.
taste: what they like, dislike or prefer.
decision: what they settle on for something they make or plan: “we go with blue”, “let's make the door green”, “I'll take the second one”.
unfinished: what they still have to do or want to come back to: “I still have to fix the door”, “I'll do the sound tomorrow”.
finished: what is done now: “the door works now, finally”.
event: something ahead with a time: an exam, a trip, a visit.
aim: what they want to reach: “I want to open a shop one day”.
manner: how Jarvis shall speak or behave, also a complaint about it: “shorter please”, “don't ask me every time”.
correction: Jarvis understood something wrong, and they say what is right: “no, by Ben I mean my brother”.
private: health, money, passwords, addresses."""
WRITE = dict(
    about="""message is what a person said to Jarvis. Write what message alone tells about the person, so that it is understood on its own in a month. context came before and only explains what
its words stand for. What stands only there is written down already.
body: one short sentence about them that begins with “They”, such as “They have a dog called Rex”. It states the thing itself, never that they say, tell or want Jarvis to know it. Names instead of it, that and
this one. Nothing that was not said.""",
    unfinished="""In message a person says what they still have to do. context came before and only explains what its words stand for. body: the task itself in three to twelve words, as on a list: “Fix the door of
the shed”. Names instead of it, that and there. Nothing that was not said.""",
    finished="""In message a person says that something is done now. context came before and only explains what its words stand for. body: what is done, in three to twelve words: “The door of the shed is
fixed”. Nothing that was not said.""",
    decision="""In message a person settles something about a thing they make or plan. context came before and only explains what its words stand for. body: what holds from now on, in three to sixteen words, with
the thing it is about: “The door of the shed will be green”. Nothing that was not said.""",
    manner="""message is what a person said about how their assistant Jarvis speaks or behaves. body: the rule for Jarvis that follows from it, one short instruction. Nothing that was not said.""",
    correction="""Jarvis understood something wrong, and in message the person says what is right. context shows what it was about. body: one short sentence with what is right, such as “By Ben they mean their brother”.""")
LASTS = """A note about a person. How long will it be true?
for good: who and what they are, have, like, make and know, and how they want things. Nearly everything is this, “I'm in class 9 now” and “I moved to Lyon last month” too.
some weeks: it ends by itself soon, such as an exam, a trip, a visit, an illness of a pet.
today: tomorrow it is no longer true: “I'm at my aunt's today”."""
BELONGS = """People make things: a game, a program, a shop, a video, a school project. message is what a person said, before what they said just before, note what was noted from it.
name: what this is about, by the name they gave it, one to four words copied from message or before, nothing around it. projects are known already, by name and what they are: when it is one of them, use that
spelling. Empty when it has no name.
it_is: their work: the person makes, plans or builds it themselves. a being: a person, a pet, a figure. used: a program, game, place or thing they only use, play or visit. nothing: none of these."""
RELATE = """known is what Jarvis has written down about a person, by number. fresh is new. Compare fresh with the one of known that is nearest to it.
number: that one. different: what fresh says otherwise or beyond it, in a few words, such as “blue instead of red”. Empty when it says nothing otherwise.
relation: unrelated: two different things, both are true side by side, also when they are about the same subject. same: it says nothing otherwise. newer: they cannot both be true, and fresh is how it is now:
“They are in class 8” and then “They are in class 9”, or “the door will be red” and then “the door will be blue”. finishes: fresh says that what was still to do there is done or dropped."""
FOLDER = """A folder on a person's PC in which files change. kinds counts them, recent are files they changed last, about is the beginning of a text in it. What is it?
project: something the person makes, plans or works on, also with few files: a program, a game, a school subject, a book, a video, a business, a design, a celebration, a journey, a move.
place: things only lie there: downloads, photos, backups, settings, saves, or a program somebody else made.
name: what the person would call it, from the folder and about, without version numbers. about: in at most twelve words what it is, from what stands here. Empty when that is unclear."""
SUMMARY = """Write what a person did on one day, for their own diary, from evidence alone. worked: what they worked on and for how long. files: what they changed. asked: what they said to their assistant
Jarvis. kept: what was decided and done that day, and what is still to do. seen: what was on their screen.
Two to four short sentences that begin with You and say what the day was about: the work first with its name, then what was decided or finished, and last what was left open. asked only helps to understand
the day: that they talked to Jarvis or told him something is not worth a word. Leave out what is trivial and lists of files. Nothing that is not in the evidence, no praise and no guesses about feelings. Write in language."""
STYLE = """messages are what a person wrote to their assistant lately. How do they write, so that the assistant can fit in? lines: one or two instructions to the assistant that follow from it, each under
fourteen words, such as “Keep it to one sentence, they write briefly” or “Be exact with technical terms, they know programming”. Only what the messages clearly show, nothing about single topics or wishes."""
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


def ask(task, data, most=200, **fields):
    """One small question in the background. It gives way to everything somebody waits for."""
    return json.loads(conversation.turn(task, data, obj(**fields), max_tokens=most, temperature=0, passive=True, slot=3))


def same_name(name, project):
    """“Snap an Egg”, “SnapEgg” and a folder whose text begins with that name are one thing."""
    a, b = "".join(words(name)), "".join(words(project["name"]))
    return bool(a) and (a == b or len(a) > 4 and (SequenceMatcher(None, a, b).ratio() >= .84 or len(words(name)) > 1 and stands_in(name, project["about"])))


def borrowed(body, task, *evidence):
    """Words that only stand in the examples of the question. A small model likes to take them along, and then a stranger's shed stands in the memory."""
    examples = {w for part in re.findall("“(.+?)”", task, re.S) for w in words(part) if len(w) > 3}
    return bool({w for w in words(body) if w in examples} - set(words(json.dumps(evidence, ensure_ascii=False))) - COMMON)


COMMON = set("they have that this with will from about work works keep make made last month answer answers sentence like what when want must need more less than always never only".split())


def words(text):
    return re.findall(r"\w+", text.lower())


def stands_in(quote, text):
    """Whether these words really were said, in this order, give or take one."""
    want, have = words(quote), iter(words(text))
    return bool(want) and sum(any(w == h for h in have) for w in want) >= len(want) - (len(want) > 5)


class Mind:
    def __init__(self, call, atlas, chats=lambda: None, known=lambda: {}, notify=lambda: None):
        """call(op, ...) is the Rust memory. atlas finds by meaning. chats() gives the conversations. notify() tells the interface that something changed."""
        self.call, self.atlas, self.chats, self.notify = call, atlas, chats, notify
        self.now, self.maybe, self.carried = 0, (0, 0.), ("", 0, 0.)     # the project in front, one that may be it, and what the last program belonged to
        self.lock, self.round = threading.Lock(), threading.Lock()

    # --- reading

    def memories(self, all=False, project=0):
        return self.call("memories", all=all, project=project)["memories"]

    def projects(self, all=False):
        return [p for p in self.call("projects")["projects"] if all or p["state"] != "no"]

    def near(self, text, rows, most=8, least=.26):
        """Entries that speak of the same, best first."""
        if not rows or not text.strip():
            return []
        by = {str(r["id"]): r for r in rows}
        self.sync("memory", {k: (r["body"], "", r["at"]) for k, r in {str(r["id"]): r for r in self.memories(all=True)}.items()})
        return [by[f["key"]] for f in self.atlas.search([text], ["memory"], most=most * 3, least=least) if f["key"] in by][:most]

    def recall(self, text="", chat=""):
        """What matters for this message: a few entries, the project it is about, and what was said about it before."""
        rows = [r for r in self.memories() if r["state"] == ""]
        facts = [r for r in rows if r["kind"] in ("note", "learned", "like", "goal")]
        try:
            chosen = facts if len(facts) <= 16 else list({r["id"]: r for r in [*self.near(text, facts, 12), *sorted(facts, key=lambda r: (-r["sure"], -r["last"]))[:6]]}.values())
        except (Problem, ValueError, OSError):
            chosen = facts[:16]
        out = dict(chosen=len(facts) > 16, notes=[r["body"] + ("" if r["sure"] >= .6 else " (not certain)") for r in chosen], manner=[r["body"] for r in rows if r["kind"] == "manner"][:6])
        found = {}
        try:
            if text.strip():
                found = defaultdict(list)
                for f in self.atlas.search([text], ["talk", "day", "project"], most=12, least=.33):
                    found[f["source"]].append(f)
        except (Problem, ValueError, OSError):
            pass
        projects = {p["id"]: p for p in self.projects()}
        named = next((int(f["key"].split(":")[0]) for f in found.get("project", []) if f["score"] >= .4), 0)
        if (p := projects.get(named) or projects.get(self.now)):
            out["project"] = self.about(p, rows)
        elif projects and (last := max(projects.values(), key=lambda p: p["last"]))["last"] > time.time() - 14 * DAY:
            out["last_project"] = self.about(last, rows)
        shown = {out[k]["name"] for k in ("project", "last_project") if k in out}
        rest = [r for r in rows if not (r["project"] in projects and projects[r["project"]]["name"] in shown)]       # these stand with their project already
        for kind, name in (("open", "unfinished"), ("decision", "decided")):
            loose = [r for r in rest if r["kind"] == kind]
            try:
                loose = loose if len(loose) <= 4 else self.near(text, loose, 5)
            except (Problem, ValueError, OSError):
                loose = loose[:4]
            if loose:
                out[name] = [r["body"] for r in loose]
        said = [f for f in found.get("talk", []) if not chat or f["folder"] != chat][:3]
        if said:
            out["said_before"] = [dict(when=f"{datetime.fromtimestamp(f['at']):%d %B %Y}", text=f["text"]) for f in said]
        days = found.get("day", [])[:2]
        if days:
            out["those_days"] = [dict(day=f["name"], text=f["text"]) for f in days]
        return out

    def about(self, p, rows=None):
        """One project, as somebody who was there would put it."""
        rows = [r for r in (rows if rows is not None else self.memories()) if r["project"] == p["id"] and r["state"] == ""]
        out = dict(name=p["name"], about=p["about"], last_worked_on=self.ago(p["last"]))
        if p["week"] >= 600:
            out["this_week"] = f"{p['week'] / 3600:.1f} hours"
        for kind, name in (("decision", "decided"), ("open", "unfinished"), ("goal", "aims")):
            if (some := [r["body"] for r in rows if r["kind"] == kind][:6]):
                out[name] = some
        if p["folder"] and p["last"] > time.time() - 60 * DAY:
            try:
                files = [f["name"] for f in self.atlas.ask("touched", since=p["last"] - DAY)["files"] if inside(f["folder"], p["folder"])][:5]
                if files:
                    out["files_changed_last"] = files
            except (Problem, ValueError, OSError):
                pass
        return {k: v for k, v in out.items() if v}

    @staticmethod
    def ago(at):
        gone = time.time() - at
        return "just now" if gone < 900 else f"{gone / 3600:.0f} hours ago" if gone < 20 * 3600 and gone > 5400 else "within the last hour or two" if gone < 5400 else f"{datetime.fromtimestamp(at):%A %d %B}"

    # --- keeping

    def keep(self, body, kind="learned", source="talk", holds="for good", project=0, proof="", chat=""):
        """Writes something down, or sees that it is known, newer than what was known, or the end of something open. Returns what came of it."""
        body = " ".join(body.split())[:300]
        if len(body) < 6:
            return ""
        now = time.time()
        midnight = (datetime.now() + timedelta(days=1)).replace(hour=4, minute=0).timestamp()
        until = int(midnight if holds == "today" else now + 30 * DAY if holds == "some weeks" and kind not in ("open", "decision") else 0)
        alike = {"open"} if kind in ("open", "finished") else {"note", "learned", "like"} if kind in ("note", "learned", "like") else {kind}        # an aim does not replace a fact
        rows = [r for r in self.memories() if r["state"] == "" and r["kind"] in alike]
        near = self.near(body, rows, 6, .2) or (rows[:6] if len(rows) <= 6 else [])
        how = dict(relation="unrelated", number=0)
        if near:
            try:
                how = ask(RELATE, dict(known={str(n): r["body"] for n, r in enumerate(near, 1)}, fresh=body), 80, number=dict(type="integer", minimum=1, maximum=len(near)), different=TEXT(70),
                          relation=ONE("unrelated", "same", "newer", "finishes"))
            except ValueError:
                pass
        old = near[how["number"] - 1] if how["number"] and how["relation"] != "unrelated" else None
        if old and how["relation"] == "finishes" and kind not in ("open", "finished"):
            how["relation"] = "newer"
        if kind == "finished" or old and how["relation"] == "finishes":
            # What was never on the list is noted as done, so that the day knows about it.
            done = old["id"] if old else self.call("save", kind="open", body=body, source=source, sure=SURE[source], project=project, proof=proof[:300], chat=chat)["id"]
            self.call("mend", id=done, how="done")
            return "finished"
        if old and how["relation"] == "same":
            self.call("mend", id=old["id"], how="right" if source == "told" else "again", until=until)
            return "known"
        made = self.call("save", kind="note" if source == "told" and kind == "learned" else kind, body=body, source=source, sure=SURE[source], until=until, project=project, proof=proof[:300], chat=chat)["id"]
        if old and how["relation"] == "newer":
            # Something only seen does not overrule what they said. Then both stand, and the owner can say which is right.
            if SURE[source] >= old["sure"] - .25:
                self.call("mend", id=old["id"], how="replaced", next=made)
            else:
                self.call("mend", id=made, how="doubt", next=old["id"])
        return "kept"

    def reflect(self, said, answers=(), chat=""):
        """Goes through what they said and keeps what is worth it. Returns how much that was."""
        said, answers = [s[:700] for s in said if s.strip()][:8], [a[:300] for a in answers][-8:]
        if not said:
            return 0
        mark = ONE("order", "question", "chatter", "fact", "taste", "decision", "unfinished", "finished", "event", "aim", "manner", "correction", "private")
        marks = ask(PICK, dict(said={f"m{n}": s for n, s in enumerate(said, 1)}, answers=answers), 20 + 14 * len(said), **{f"m{n}": mark for n in range(1, len(said) + 1)})
        marks = [marks[f"m{n}"] for n in range(1, len(said) + 1)]
        kept = 0
        about = {p["name"]: p["about"] for p in self.projects()[:12]}
        for n, (message, mark) in enumerate(zip(said, marks)):
            if mark not in KINDS and mark != "finished":
                continue
            context = dict(before=said[max(0, n - 2):n], jarvis=answers[-2:], their_projects=about)
            task = WRITE.get(mark, WRITE["about"])
            body = ask(task, dict(context=context, message=message), 90, body=TEXT(180, 6))["body"]
            if borrowed(body, task, context, message):
                body = message[:180]        # then their own words are the best note
            if set(re.findall(r"\d+", body)) - set(re.findall(r"\d+", " ".join([*said, *answers]))):      # a number nobody said
                continue
            project = self.belongs(message, body, said[:n], loose=mark in ("decision", "unfinished", "finished", "aim")) if mark not in ("manner", "taste", "correction", "event") else 0
            holds = dict(event="some weeks", fact="").get(mark, "for good") or ask(LASTS, dict(note=body, message=message), 16, holds=ONE("for good", "some weeks", "today"))["holds"]
            kept += bool(self.keep(body, "finished" if mark == "finished" else KINDS[mark], "talk", holds, project, message, chat))
        if kept:
            self.notify()
        return kept

    def belongs(self, message, body, before, loose):
        """The project this is about. One he has not heard of yet is noted, if they really called something by that name. loose: it may go without the name, as in “the door works now”."""
        rows = self.projects(all=True)
        got = ask(BELONGS, dict(projects={p["name"]: p["about"] for p in rows if p["state"] != "no"}, before=before[-2:], message=message, note=body), 44, name=TEXT(50),
                  it_is=ONE("their work", "a being", "used", "nothing"))
        name = " ".join(got["name"].split())
        named = stands_in(name, message) or stands_in(name, body)
        known = next((p["id"] for p in rows if same_name(name, p)), 0)
        if len(name) < 3 or len(words(name)) > 5 or not (named or loose and known and (known == self.now or stands_in(name, " ".join(before[-2:])))):
            return 0
        if known or got["it_is"] != "their work" or not stands_in(name, " ".join([*before[-2:], message])):
            return known
        made = self.call("project", name=name, source="talk")["id"]
        self.gather(made)
        return made

    def gather(self, id):
        """What was said about a project before he knew it as one belongs to it from now on."""
        p = next(p for p in self.projects(all=True) if p["id"] == id)
        loose = [r for r in self.memories() if not r["project"] and r["kind"] in ("decision", "open", "goal")]
        for r in self.near(f"{p['name']} {p['about']}", loose, 12, .4):
            self.call("mend", id=r["id"], how="project", project=id)

    # --- what they work on

    def observe(self, tick, active=True):
        """Every few seconds: which project is in front. Known from a file named in the window, from files that just changed, or because the same program was on it a moment ago."""
        now, app, title = time.time(), tick.get("app", ""), tick.get("title", "")
        projects = self.projects()
        found = 0
        if app and projects:
            if title:
                seen = self.atlas.ask("whose", title=title[:300])
                found = self.owner(seen.get("folder", ""), projects) or next((p["id"] for p in projects if len(p["name"]) > 3 and re.search(rf"(?<!\w){re.escape(p['name'].lower())}(?!\w)", title.lower())), 0)
            if not found:
                fresh = Counter(self.owner(f["folder"], projects) for f in self.atlas.ask("touched", since=int(now - 150))["files"])
                fresh.pop(0, None)
                found = fresh.most_common(1)[0][0] if fresh else 0
            if not found and self.carried[0] == app and now - self.carried[2] < 600:
                found = self.carried[1]
            if found:
                self.carried = app, found, now if title or self.carried[1] != found else self.carried[2]
        if app and active:
            self.call("span", project=found, app=app)
        if found and found != self.now:
            if self.maybe[0] != found:
                self.maybe = found, now
            elif now - self.maybe[1] >= 90:      # a look into another window is no change of work
                self.now = found
                self.notify()
        elif found:
            self.maybe = 0, 0.
        return found

    @staticmethod
    def owner(folder, projects):
        return max(((len(p["folder"]), p["id"]) for p in projects if p["folder"] and folder and inside(folder, p["folder"])), default=(0, 0))[1]

    def discover(self, most=3):
        """Folders in which something grows. The model says whether it is a project and what it is called, the owner can say otherwise."""
        have = self.call("projects")["projects"]
        places = {p["folder"].lower(): p for p in have if p["folder"]}
        new = 0
        for f in self.atlas.ask("projects", since=int(time.time() - 45 * DAY))["found"]:
            if (old := places.get(f["folder"].lower())):
                if f["last"] > old["last"]:
                    self.call("project", id=old["id"], last=f["last"])
                continue
            if new >= most:
                break
            new += 1
            got = ask(FOLDER, dict(folder="\\".join(f["folder"].split("\\")[-3:]), files=f["files"], kinds=f["kinds"], recent=f["recent"], about=f["about"][:400]), 90,
                      about=TEXT(110), name=TEXT(50, 2), it_is=ONE("project", "place"))
            name = got["name"].strip()
            named = next((p for p in have if not p["folder"] and (same_name(name, p) or same_name(p["name"], dict(name=name, about=got["about"] + " " + f["about"][:300])))), None)        # they spoke of it before he found it
            if named and got["it_is"] == "project":
                self.call("project", id=named["id"], folder=f["folder"], about=named["about"] or got["about"], last=f["last"])
            else:
                made = self.call("project", name=name, folder=f["folder"], about=got["about"], state="" if got["it_is"] == "project" else "no", source="disk", last=f["last"])["id"]
                if got["it_is"] == "project":
                    self.gather(made)
        if new:
            self.notify()
        return new

    # --- days

    def evidence(self, day):
        """What is known about one day."""
        since = int(datetime.combine(day, datetime.min.time()).timestamp())
        until = since + DAY
        projects = {p["id"]: p for p in self.projects(all=True)}
        spent, apps = Counter(), Counter()
        for s in self.call("spans", since=since, until=until)["spans"]:
            length = min(s["till"], until) - max(s["since"], since)
            (spent if s["project"] else apps)[projects[s["project"]]["name"] if s["project"] in projects else s["app"]] += length
        files = defaultdict(list)
        for f in self.atlas.ask("touched", since=since, until=until)["files"]:
            owner = self.owner(f["folder"], [p for p in projects.values() if p["state"] != "no"])
            if owner and len(files[projects[owner]["name"]]) < 8:
                files[projects[owner]["name"]].append(f["name"])
        time_of = lambda s: f"{s / 3600:.1f} hours" if s >= 5400 else f"{max(1, round(s / 60))} minutes"
        kept = [r for r in self.memories(all=True) if since <= (r["last"] if r["state"] == "done" else r["at"]) < until and r["kind"] in ("decision", "open", "goal")]
        out = dict(worked={k: time_of(v) for k, v in [*spent.most_common(5), *apps.most_common(4)] if v >= 240}, files=dict(files),
                   asked=self.said_on(since, until), kept=dict(decided=[r["body"] for r in kept if r["kind"] == "decision"], done=[r["body"] for r in kept if r["state"] == "done"],
                                                               still_to_do=[r["body"] for r in kept if r["kind"] == "open" and r["state"] == ""]))
        seen = [r["body"] for r in self.call("library")["records"] if r["kind"] == "seen" and r["date"][:10] == str(day)]
        out["seen"] = seen[:8]
        out["kept"] = {k: v for k, v in out["kept"].items() if v}
        return {k: v for k, v in out.items() if v}

    def said_on(self, since, until):
        chats = self.chats()
        return [b[:160] for b, in chats.rows("select body from messages where role='user' and at>=? and at<? order by rowid limit 60", since, until)][-24:] if chats else []

    def summarise(self, day):
        """The diary of one day, or nothing when too little is known."""
        found = self.evidence(day)
        if not (found.get("worked") or found.get("files") or len(found.get("asked", [])) >= 3):
            return ""
        script = conversation.script(" ".join(found.get("asked", [])) or "a")
        if found.get("worked") or found.get("kept"):
            found.pop("asked", None) if found.get("kept") else None      # what came of the talk says more than the talk
        text = ask(SUMMARY, dict(day=f"{day:%A %d %B}", **found, language=script), 220, text=TEXT(600, 10))["text"].strip()
        self.call("save", kind="day", body=text, at=int(datetime.combine(day, datetime.min.time()).timestamp()) + 43200, source="seen")
        self.notify()
        return text

    def fit_in(self):
        """Once in a while: how they write, so that he fits. Replaces what he thought before, never what they said themselves."""
        chats = self.chats()
        said = [b[:200] for b, in chats.rows("select body from messages where role='user' order by rowid desc limit 40")] if chats else []
        if len(said) < 15:
            return 0
        lines = [" ".join(x.split()) for x in ask(STYLE, dict(messages=said), 90, lines=dict(type="array", maxItems=2, items=TEXT(110, 8)))["lines"]]
        for r in self.memories():
            if r["kind"] == "manner" and r["source"] == "seen":
                self.call("forget", id=r["id"])
        for line in lines:
            self.call("save", kind="manner", body=line, source="seen", sure=SURE["seen"])
        self.notify()
        return len(lines)

    # --- the rounds in the background

    def sync(self, source, wanted):
        """Lays down for the search by meaning what is new and takes away what is gone. wanted: {key: (text, name, at[, folder])}"""
        with self.lock:
            have = set(self.atlas.ask("keys", source=source)["keys"])
            gone = have - set(wanted)
            if gone:
                self.atlas.ask("drop", source=source, keys=list(gone))
            for key in [k for k in wanted if k not in have]:
                text, name, at, *folder = wanted[key]
                self.atlas.ask("put", source=source, key=key, text=text, name=name, at=int(at), folder=folder[0] if folder else "")
            return len(wanted) - len(have)

    def sync_all(self):
        self.sync("memory", {str(r["id"]): (r["body"], "", r["at"]) for r in self.memories(all=True)})
        self.sync("day", {f"{d['id']}": (d["body"], d["day"], d["at"]) for d in self.call("days", most=400)["days"]})
        self.sync("project", {f"{p['id']}:{abs(hash_of(p['name'] + p['about']))}": (p["about"], p["name"], p["last"]) for p in self.projects()})
        if (chats := self.chats()):
            talk, asked = {}, None
            for key, chat, role, body, at in chats.rows("select m.id,m.chat,m.role,m.body,m.at from messages m order by m.rowid desc limit 6000")[::-1]:
                if role == "user":
                    asked = (key, body)
                elif asked and body:
                    talk[str(asked[0])] = (f"They: {asked[1][:600]} Jarvis: {body[:900]}", "", at, chat)
                    asked = None
            self.sync("talk", talk)

    def work(self, done, idle=True):
        """One round while nobody waits. done(name, value=None) remembers when something was last done."""
        self.sync_all()
        today = datetime.now().date()
        if self.atlas.folders():
            self.discover()
        written = {d["day"] for d in self.call("days", most=40)["days"]}
        for back in range(1, 4):
            day = today - timedelta(days=back)
            if str(day) not in written and done(f"day {day}") is None:
                done(f"day {day}", 1)
                self.summarise(day)
                break
        for r in self.memories():       # what nobody came back to for weeks is no task any more
            if r["kind"] == "open" and max(r["last"], r["at"]) < time.time() - 45 * DAY:
                self.call("mend", id=r["id"], how="over")
        count = self.chats().rows("select count(*) from messages where role='user'")[0][0] if self.chats() else 0
        if count - int(done("style") or 0) >= 25:
            done("style", count)
            self.fit_in()
        self.sync_all()


def inside(folder, top):
    a, b = folder.lower().rstrip("\\"), top.lower().rstrip("\\")
    return a == b or a.startswith(b + "\\")


def hash_of(text):
    import hashlib
    return int(hashlib.sha1(text.encode()).hexdigest()[:8], 16)
