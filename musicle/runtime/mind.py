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
ENDS = dict(finished="done", paused="paused", waiting="waiting", dropped="dropped", resumed="back")       # what somebody says about a task, and the state it gets
KINDS = dict(fact="learned", event="learned", taste="like", decision="decision", unfinished="open", aim="goal", manner="manner", correction="learned")
SURE = dict(told=1., talk=.8, seen=.55)
# The states of a task. Rest is no end: only the owner gives something up, and only then it leaves the list.
LIVING = {"": "active", "paused": "paused", "waiting": "waiting"}
ENDED = {"done": "completed", "dropped": "abandoned", "archived": "archived"}
RESTS = 45 * DAY        # nobody came back to it, so it is paused, and active again as soon as somebody does
AWAY = 180 * DAY        # completed and abandoned things go to the archive
QUIET = 600             # seconds without any sign of a project, then it is no longer the one in front
SAME = 1800             # the same window of a program that said before what it belongs to

PICK = """A person talks with their assistant Jarvis. said holds their messages, answers what Jarvis replied. What is each message? One mark for every number.
order: something Jarvis shall do or show now. question: they want to know something. chatter: a greeting, thanks, a mood, a remark about right now.
fact: it tells something about them that stays: their life, age, class, school, work, people, pets, things they own, what they make.
taste: what they like, dislike or prefer.
decision: what they settle on for something they make or plan: “we go with blue”, “let's make the door green”, “I'll take the second one”.
unfinished: what they still have to do or want to come back to: “I still have to fix the door”, “I'll do the sound tomorrow”.
finished: what is done now: “the door works now, finally”.
waiting: a task of theirs that cannot go on until somebody or something else is ready: “I can't go on with the door until the paint arrives”.
paused: they put a task aside for a while: “I leave the door for now”, “the door can wait”.
resumed: they go on with a task they had put aside: “I'm back on the door”, “now I go on with the door”.
dropped: they give a task up for good: “forget the door, I won't do it”, “we don't need a door after all”.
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
the shed”. Names instead of it, that and there, and without words such as still or yet. Nothing that was not said.""",
    finished="""In message a person says that something is done now. context came before and only explains what its words stand for. body: what is done, in three to twelve words: “The door of the shed is
fixed”. Nothing that was not said.""",
    waiting="""In message a person says what one of their tasks has to wait for. context came before and only explains what its words stand for. body: the task and what it waits for, in three to sixteen words, as
on a list: “Paint the door, when the paint is there”. Nothing that was not said.""",
    rests="""In message a person says that they put a task aside, give it up or go on with it. context came before and only explains what its words stand for. body: the task itself, as it would stand on a list, in
three to twelve words, and nothing about what becomes of it: “Fix the door of the shed”, also for “forget the door of the shed”.""",
    decision="""In message a person settles something about a thing they make or plan. context came before and only explains what its words stand for. body: what holds from now on, in three to sixteen words, with
the thing it is about: “The door of the shed will be green”. Nothing that was not said.""",
    manner="""message is what a person said about how their assistant Jarvis speaks or behaves. body: the rule for Jarvis that follows from it, one short instruction. Nothing that was not said.""",
    correction="""Jarvis understood something wrong, and in message the person says what is right. context shows what it was about. body: one short sentence with what is right, such as “By Ben they mean their brother”.""")
LASTS = """A note about a person. How long will it be true?
for good: who and what they are, have, like, make and know, and how they want things. Nearly everything is this, “I'm in class 9 now” and “I moved to Lyon last month” too.
some weeks: it ends by itself soon, such as an exam, a trip, a visit, an illness of a pet.
today: tomorrow it is no longer true: “I'm at my aunt's today”."""
BELONGS = """message is what a person said, before what they said just before, note what was noted from it. projects are things they make, by name and what they are.
name: the thing with a name of its own that this is about, one to four words copied from message or before, nothing around it. When it is one of projects, that spelling. Empty when nothing with a name is meant."""
MADE = """A person spoke of name in message. What is it to them?
they make it: they build, write, plan or run it themselves: their game, program, shop, video, event or school project, or they decide how it will be.
living: a person, an animal or a figure. they use it: a program, game, site, place or thing made by others, which they use, play or visit. nothing of it."""
MATTER = """fresh is something new about a person, known what is written down already. The name in brackets is the project it belongs to.
matter: what fresh tells about, in one to five words and without the answer itself, such as “the job”, “where they live”, “the colour of the door”.
which: the one of known that tells about this very matter, so that fresh says it again or changes it. none of them: no entry is about it. Two entries about the same person, the same project or the same
subject are not enough: where somebody works and what they build are two matters, and so are two different pets, people or things."""
RELATE = """Two entries tell about the same matter of a person. old was written down earlier, fresh is new.
relation: the same: they say the same in other words. changed: they cannot both be true, and fresh is how it is now: “The door will be red” and then “The door will be blue”. both true: one adds to the other.
People have several things, people and pets: “They have a bike” and then “They have a car” are both true."""
TASK = """tasks is a list of what a person has to do. fresh is what they said about something to do: a task, or that one is done, rests or is given up.
thing: what fresh is about, in one to four words, such as “the door of the shed”.
which: the one of tasks that is about this very thing. none of them: it is about another thing, also when it is the same kind of work or belongs to the same project: painting the door is not painting the fence."""
NEWS = """In message a person says what became of one of their tasks: it is done, rests, waits, goes on or is given up. thing: what it is about, in one to four words copied from message, without what becomes of it and
without the name of the project."""
FOLDER = """A folder on a person's PC in which files change. kinds counts them, recent are files they changed last, about is the beginning of a text in it. What is it?
project: something the person makes, plans or works on, also with few files: a program, a game, a school subject, a book, a video, a business, a design, a celebration, a journey, a move.
place: things only lie there: downloads, photos, backups, settings, saves, or a program somebody else made.
name: what the person would call it, from the folder and about, without version numbers. about: in at most twelve words what it is, from what stands here. Empty when that is unclear."""
SUMMARY = """Write what a person did on one day, for their own diary, from evidence alone. worked: what they worked on and for how long. files: what they changed. asked: what they said to their assistant
Jarvis. kept: what was decided and done that day, and what is still to do. seen: what was on their screen.
Two to four short sentences that begin with You and say what the day was about: the work first with its name, then what was decided or finished, and last what was left open. asked only helps to understand
the day: that they talked to Jarvis or told him something is not worth a word. Leave out what is trivial and lists of files. Nothing that is not in the evidence, no praise and no guesses about feelings. Write in language."""
STYLE = """messages are what a person wrote or said to their assistant Jarvis, by number. after shows what Jarvis had said just before some of them. Look at one side of how they talk: aspect. What does it show,
so that Jarvis can fit in?
shows: the numbers of the two to five messages that show it best. Empty when fewer than two do.
they: what these messages say about the person on this side, in at most twelve words: what they like, know, do or cannot stand.
rule: what follows from it for Jarvis, one instruction of at most sixteen words, about this side alone. It is about his manner and never about a single topic, wish or project. The rule tells him what to do and never to
write the way they write.
how_clear: clearly, when several messages show it. a little, when it may be chance. not at all, when they say nothing about it, and that is often so."""
PAIR = """one and other are instructions to an assistant about his manner. Take them apart.
one_wants: what one asks for, in two to five words. other_wants: what other asks for, in two to five words.
they_are: opposite: whoever does what one wants breaks other, such as “short answers” and “long explanations”, or “ask first” and “do it at once”. alike: they want the same. separate: they are about different
things, such as “no lists” and “be warm”."""
# The sides of a manner. Each is looked at by itself, so that one does not hide the others.
ASPECTS = dict(
    length="how much they want to read or hear at once",
    language="which human languages they write in, such as English or Russian, and whether they switch between them",
    tone="how formal or casual, warm or dry they are",
    humour="whether they joke, and whether they like it when he does",
    depth="which subjects they know so well that technical words need no explanation, and where they need plain words",
    initiative="whether they want things done at once or to be asked first",
    reasons="whether they want to know why, or only the result",
    form="whether they like lists, steps and numbers, or plain sentences",
    spelling="short forms, slang and slips of the keys they use, which he has to understand without remarking on them",
    criticism="what bothered them in what he said or did, as their reactions show",
    pressure="how they sound when they are in a hurry, tired or annoyed, and what helps then",
    praise="what they liked in what he said or did")
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


def ask(task, data, most=200, **fields):
    """One small question in the background. It gives way to everything somebody waits for."""
    return json.loads(conversation.turn(task, data, obj(**fields), max_tokens=most, temperature=0, passive=True, slot=3))


def told_state(r):
    """Behind a task that rests, why it does."""
    return "" if r["kind"] != "open" or not r["state"] else f" ({LIVING.get(r['state'], r['state'])}" + (f", they said: “{r['proof'][:80]}”" if r["state"] == "waiting" and r["proof"] else "") + ")"


def in_words(r, project=""):
    """An entry for the model. A task that rests stands apart with its own reason, or the reason of one is told of all."""
    if r["kind"] == "open" and r["state"]:
        return dict(task=r["body"], **(dict(project=project) if project else {}), state=LIVING[r["state"]], **(dict(this_one_waits_because_they_said=r["proof"][:90]) if r["state"] == "waiting" and r["proof"] else {}))
    return r["body"] + (f" (in {project})" if project else "")


def same_name(name, project):
    """“Snap an Egg”, “SnapEgg” and a folder whose text begins with that name are one thing."""
    a, b = "".join(words(name)), "".join(words(project["name"]))
    return bool(a) and (a == b or len(a) > 4 and (SequenceMatcher(None, a, b).ratio() >= .84 or len(words(name)) > 1 and stands_in(name, project["about"])))


def borrowed(body, task, *evidence):
    """Words that only stand in the examples of the question. A small model likes to take them along, and then a stranger's shed stands in the memory."""
    examples = {w for part in re.findall("“(.+?)”", task, re.S) for w in words(part) if len(w) > 3}
    return bool({w for w in words(body) if w in examples} - set(words(json.dumps(evidence, ensure_ascii=False))) - COMMON)


SMALL = set("the a an my our this that it is for of in on with and to now".split())
COMMON = set("they have that this with will from about work works keep make made last month answer answers sentence like what when want must need more less than always never only".split())


def words(text):
    return re.findall(r"\w+", text.lower())


def stands_in(quote, text):
    """Whether these words really were said, in this order, give or take one."""
    want, have = words(quote), iter(words(text))
    return bool(want) and sum(any(w == h for h in have) for w in want) >= len(want) - (len(want) > 5)


class Mind:
    def __init__(self, call, atlas, chats=lambda: None, *, notify=lambda: None):
        """call(op, ...) is the Rust memory. atlas finds by meaning. chats() gives the conversations. notify() tells the interface that something changed."""
        self.call, self.atlas, self.chats, self.notify = call, atlas, chats, notify
        self.space = None                       # the galaxy of their own, see galaxy.py
        self._now, self.maybe = 0, (0, 0.)      # the project in front, and one that may be it
        self.signs = 0.                         # when something last spoke for the project in front
        self.front = ("", "", 0.)               # program, title, and since when they are in front
        self.carried = ("", "", 0, 0.)          # program and title that were seen to belong to a project, which one, and when
        self.lock, self.round = threading.Lock(), threading.Lock()

    # --- the project in front

    @property
    def now(self):
        """The project somebody works on at this moment, 0 when nothing has spoken for it for a while: another activity, a break, or the PC asleep."""
        if self._now and time.time() - self.signs > QUIET:
            self._now, self.maybe = 0, (0, 0.)
        return self._now

    @now.setter
    def now(self, id):
        self._now, self.signs = id, time.time()

    def recent(self, projects=None, days=3):
        """What was worked on lately and is not now, the latest first."""
        rows = [p for p in (projects if projects is not None else self.projects()) if p["id"] != self.now and p["last"] > time.time() - days * DAY]
        return sorted(rows, key=lambda p: -p["last"])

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

    def can_mean(self, text, rows, most=5):
        """The entries a sentence can speak of, the likeliest first."""
        try:
            near = self.atlas.ask("alike", texts=[r["body"] for r in rows], to=[text])["near"] if rows else []
        except (Problem, ValueError, OSError):
            near = []
        have = {w for w in words(text) if w not in SMALL}
        near = near or [len(have & set(words(r["body"]))) / max(1, len(have)) for r in rows]
        return [r for x, r in sorted(zip(near, rows), key=lambda p: -p[0]) if x >= .2][:most]

    def recall(self, text="", chat=""):
        """What matters for this message: a few entries, the project it is about, and what was said about it before."""
        rows = [r for r in self.memories() if r["state"] in LIVING]
        facts = [r for r in rows if r["kind"] in ("note", "learned", "like", "goal")]
        try:
            chosen = facts if len(facts) <= 16 else list({r["id"]: r for r in [*self.near(text, facts, 12), *sorted(facts, key=lambda r: (-r["sure"], -r["last"]))[:6]]}.values())
        except (Problem, ValueError, OSError):
            chosen = facts[:16]
        out = dict(chosen=len(facts) > 16, notes=[r["body"] + ("" if r["sure"] >= .6 else " (not certain)") for r in chosen], manner=[r["body"] for r in rows if r["kind"] == "manner" and r["source"] != "seen"][:10],
                   noticed=[r["body"] for r in sorted((r for r in rows if r["kind"] == "manner" and r["source"] == "seen"), key=lambda r: -r["sure"]) if r["sure"] >= .45][:10])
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
            out["project"]["right_now"] = "they are working on it" if p["id"] == self.now else "they are not working on it at the moment"
        elif projects and (last := max(projects.values(), key=lambda p: p["last"]))["last"] > time.time() - 14 * DAY:
            out["last_project"] = self.about(last, rows)
        others = [f"{q['name']}, {self.ago(q['last'])}" for q in self.recent(list(projects.values())) if q["name"] not in (out.get("project", {}).get("name"), out.get("last_project", {}).get("name"))][:3]
        if others:
            out["other_recent_projects"] = others
        shown = {out[k]["name"] for k in ("project", "last_project") if k in out}
        rest = [r for r in rows if not (r["project"] in projects and projects[r["project"]]["name"] in shown)]       # these stand with their project already
        for kind, name in (("open", "unfinished"), ("decision", "decided")):
            loose = [r for r in rest if r["kind"] == kind]
            try:
                loose = loose if len(loose) <= 4 else self.near(text, loose, 5)
            except (Problem, ValueError, OSError):
                loose = loose[:4]
            if loose:       # with the name of their project, so that one is never taken for the other
                out[name] = [in_words(r, projects.get(r["project"], {}).get("name", "")) for r in loose]
        said = [f for f in found.get("talk", []) if not chat or f["folder"] != chat][:3]
        if said:
            out["said_before"] = [dict(when=f"{datetime.fromtimestamp(f['at']):%d %B %Y}", text=f["text"]) for f in said]
        if self.space:
            try:
                out.update(self.space.recall(text))
            except Exception as problem:
                print("Galaxy not recalled:", type(problem).__name__, str(problem)[:100])
        days = found.get("day", [])[:2]
        if days:
            out["those_days"] = [dict(day=f["name"], text=f["text"]) for f in days]
        return out

    def about(self, p, rows=None):
        """One project, as somebody who was there would put it."""
        rows = [r for r in (rows if rows is not None else self.memories()) if r["project"] == p["id"] and r["state"] in LIVING]
        out = dict(name=p["name"], about=p["about"], last_worked_on=self.ago(p["last"]))
        if p["week"] >= 600:
            out["this_week"] = f"{p['week'] / 3600:.1f} hours"
        for kind, name in (("decision", "decided"), ("open", "unfinished"), ("goal", "aims")):
            if (some := [in_words(r) for r in sorted(rows, key=lambda r: (r["state"] != "", -r["last"])) if r["kind"] == kind][:6]):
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
        ends = ENDS.get(kind, "")       # finished, paused, waiting, dropped: news about a task that is there
        alike = {"open"} if kind == "open" or ends else {"note", "learned", "like"} if kind in ("note", "learned", "like") else {kind}        # an aim does not replace a fact
        names = {p["id"]: p["name"] for p in self.projects(all=True)}
        rows = [r for r in self.memories() if r["state"] in LIVING and r["kind"] in alike and not (kind == "manner" and r["source"] == "seen")]
        label = lambda id, text: f"[{names[id]}] {text}" if id in names else text
        near, how = [], dict(relation="unrelated", number=0)
        for some in self.fields(rows, project):
            near = self.near(body, some, 6, .2) or (some[:6] if len(some) <= 6 else [])
            if not near:
                continue
            if alike == {"open"}:
                how = self.spoken_of(proof or body, some) if ends else self.same_task(label(project, body), [label(r["project"], r["body"]) for r in near], "same")
                near = some if ends else near
                if how["number"] or how.get("unclear"):
                    break
                continue
            how = self.related(label(project, body), [label(r["project"], r["body"]) for r in near])
            if how["number"] and how["relation"] != "unrelated" or how.get("unclear"):
                break
        if how.get("unclear"):       # “The login works now”, and two projects have one: then he does not guess
            made = self.call("save", kind="open", body=body, source=source, sure=SURE[source], proof=proof[:300], chat=chat)["id"]
            self.call("mend", id=made, how="doubt", next=0)
            self.notify()
            return "unclear"
        old = near[how["number"] - 1] if how["number"] and how["relation"] != "unrelated" else None
        if old and how["relation"] == "finishes" and kind != "open" and not ends:
            how["relation"] = "newer"
        if ends or old and how["relation"] == "finishes":
            ends = ends or "done"
            if not old and ends == "dropped":       # nothing was there that could be given up
                return ""
            # What was never on the list is noted all the same, so that the day knows about it.
            id = old["id"] if old else self.call("save", kind="open", body=body, source=source, sure=SURE[source], project=project, proof=proof[:300], chat=chat)["id"]
            self.call("mend", id=id, how=ends, proof=proof[:300] if ends in ("waiting", "paused", "dropped") else "")
            self.notify()
            return kind
        if old and how["relation"] == "same":
            self.call("mend", id=old["id"], how="right" if source == "told" and not old["state"] else "again", until=until)
            self.notify()
            return "known"
        made = self.call("save", kind="note" if source == "told" and kind == "learned" else kind, body=body, source=source, sure=SURE[source], until=until, project=project, proof=proof[:300], chat=chat)["id"]
        if old and how["relation"] == "newer":
            # Something only seen does not overrule what they said. Then both stand, and the owner can say which is right.
            if SURE[source] >= old["sure"] - .25:
                self.call("mend", id=old["id"], how="replaced", next=made)
            else:
                self.call("mend", id=made, how="doubt", next=old["id"])
        if kind == "manner" and source != "seen":       # their own word ends whatever he had noticed against it
            for r in self.memories():
                if r["kind"] == "manner" and r["source"] == "seen" and self.against(body, r["body"]):
                    self.call("forget", id=r["id"])        # it may be noticed again, if it then goes with what they said
        self.notify()
        return "kept"

    @staticmethod
    def same_task(fresh, tasks, relation):
        """The task somebody speaks of. The choices are the tasks in their own words, because a small model picks a bare number too easily."""
        tasks = list(dict.fromkeys(tasks))
        try:
            got = ask(TASK, dict(tasks=tasks, fresh=fresh), 130, thing=TEXT(50), which=ONE("none of them", *tasks))
            # What it is about has to stand in the task it chose. “The login” is not the icon, also when both are in the same game.
            plain = lambda text: [w for w in words(re.sub(r"^\[.*?\]", "", text)) if w not in SMALL]
            project = set(words((re.match(r"^\[(.*?)\]", fresh) or [""])[0]))
            thing = [w for w in plain(got["thing"]) if w not in project]
            which = got["which"] if got["which"] in tasks and (not thing or any(w == x or len(w) > 4 and x.startswith(w[:5]) for w in thing for x in plain(got["which"]))) else ""
        except (ValueError, KeyError):
            which = ""
        return dict(relation=relation, number=tasks.index(which) + 1) if which in tasks else dict(relation="unrelated", number=0)

    @staticmethod
    def related(fresh, known):
        """First which entry is about the same matter, and only then whether it is the same or newer. In one question the small model let a new class replace a pet."""
        known = list(dict.fromkeys(known))
        try:
            which = ask(MATTER, dict(known=known, fresh=fresh), 150, matter=TEXT(50), which=ONE("none of them", *known))["which"]
            if which not in known:
                return dict(relation="unrelated", number=0)
            how = ask(RELATE, dict(old=which, fresh=fresh), 20, relation=ONE("the same", "changed", "both true"))["relation"]
        except (ValueError, KeyError):
            return dict(relation="unrelated", number=0)
        return dict(number=known.index(which) + 1, relation={"the same": "same", "changed": "newer"}.get(how, "unrelated"))

    def spoken_of(self, message, rows):
        """The task a message is about. The model only says which thing is meant, in their own words. Which task holds that thing can be read, and so can it that several do."""
        try:
            thing = ask(NEWS, dict(message=message[:400]), 40, thing=TEXT(50))["thing"]
        except ValueError:
            return dict(relation="unrelated", number=0)
        want = [w for w in words(thing) if w not in SMALL]
        holds = lambda w, r: any(w == x or len(w) > 4 and x.startswith(w[:5]) for x in words(r["body"]))
        fits = [n for n, r in enumerate(rows, 1) if want and all(holds(w, r) for w in want)]
        if not fits and rows:       # other words for the same thing
            near = self.atlas.ask("alike", texts=[r["body"] for r in rows], to=[thing])["near"]
            best = max(near, default=0)
            fits = [n for n, x in enumerate(near, 1) if x >= .42 and x > best - .06]
        # An active one before one that rests already, and within one project the one spoken of last.
        places = {rows[n - 1]["project"] for n in fits}
        if len(places) > 1:
            return dict(relation="unrelated", number=0, unclear=True)
        best = min(fits, key=lambda n: (len(words(rows[n - 1]["body"])), -rows[n - 1]["last"]), default=0)
        return dict(relation="finishes" if best else "unrelated", number=best)

    @staticmethod
    def fields(rows, project):
        """Where something like it may stand, one place after the other. What belongs to another project is never among them, two projects may well have the same parts.
        Without a project all of them are looked at together, and keep() sees to it that nothing is mixed up."""
        if not project:
            return [rows]
        return [f for f in ([r for r in rows if r["project"] == project], [r for r in rows if not r["project"]]) if f]

    def reflect(self, said, answers=(), chat=""):
        """Goes through what they said and keeps what is worth it. Returns how much that was."""
        said, answers = [s[:700] for s in said if s.strip()][:8], [a[:300] for a in answers][-8:]
        if not said:
            return 0
        mark = ONE("order", "question", "chatter", "fact", "taste", "decision", "unfinished", "finished", "waiting", "paused", "resumed", "dropped", "event", "aim", "manner", "correction", "private")
        marks = ask(PICK, dict(said={f"m{n}": s for n, s in enumerate(said, 1)}, answers=answers), 20 + 14 * len(said), **{f"m{n}": mark for n in range(1, len(said) + 1)})
        marks = [marks[f"m{n}"] for n in range(1, len(said) + 1)]
        kept = 0
        about = {p["name"]: p["about"] for p in self.projects()[:12]}
        for n, (message, mark) in enumerate(zip(said, marks)):
            if mark not in KINDS and mark not in ENDS:
                continue
            context = dict(before=said[max(0, n - 2):n], jarvis=answers[-2:], their_projects=about)
            task = WRITE.get(dict(paused="rests", resumed="rests", dropped="rests").get(mark, mark), WRITE["about"])
            body = ask(task, dict(context=context, message=message), 90, body=TEXT(180, 6))["body"]
            if borrowed(body, task, context, message):
                body = message[:180]        # then their own words are the best note
            if set(re.findall(r"\d+", body)) - set(re.findall(r"\d+", " ".join([*said, *answers]))):      # a number nobody said
                continue
            project = self.belongs(message, body, said[:n], loose=mark in ("decision", "unfinished", "aim", *ENDS)) if mark not in ("manner", "taste", "correction", "event") else 0
            holds = dict(event="some weeks", fact="").get(mark, "for good") or ask(LASTS, dict(note=body, message=message), 16, holds=ONE("for good", "some weeks", "today"))["holds"]
            kept += bool(self.keep(body, mark if mark in ENDS else KINDS[mark], "talk", holds, project, message, chat))
        return kept

    def belongs(self, message, body, before, loose):
        """The project this is about. One he has not heard of yet is noted, if they really called something by that name. loose: it may go without the name, as in “the door works now”."""
        rows = self.projects(all=True)
        got = ask(BELONGS, dict(projects={p["name"]: p["about"] for p in rows if p["state"] != "no"}, before=before[-2:], message=message, note=body), 30, name=TEXT(50))
        name = " ".join(got["name"].split())
        named = stands_in(name, message) or stands_in(name, body)
        known = next((p["id"] for p in rows if same_name(name, p)), 0)
        if len(name) < 3 or len(words(name)) > 5 or not (named or loose and known and (known == self.now or stands_in(name, " ".join(before[-2:])))):
            return 0
        if known or not stands_in(name, " ".join([*before[-2:], message])):
            return known
        if ask(MADE, dict(name=name, message=" ".join([*before[-1:], message])), 16, it_is=ONE("they make it", "living", "they use it", "nothing of it"))["it_is"] != "they make it":
            return 0
        made = self.call("project", name=name, source="talk")["id"]
        self.gather(made)
        return made

    def gather(self, id):
        """What was said about a project before he knew it as one belongs to it from now on."""
        p = next(p for p in self.projects(all=True) if p["id"] == id)
        loose = [r for r in self.memories() if not r["project"] and r["kind"] in ("decision", "open", "goal")]
        others = [q for q in self.projects() if q["id"] != id]
        for r in self.near(f"{p['name']} {p['about']}", loose, 12, .4):
            # It has to be nearer to this one than to any other. What fits two stays with none.
            near = self.atlas.ask("alike", texts=[r["body"]], to=[f"{p['name']} {p['about']}"])["near"]
            rival = self.atlas.ask("alike", texts=[r["body"]], to=[f"{q['name']} {q['about']}" for q in others])["near"] if others else []
            if not near or not rival or near[0] > rival[0] + .05:
                self.call("mend", id=r["id"], how="project", project=id)

    # --- what they work on

    def observe(self, tick, active=True):
        """Every few seconds: which project is in front. Known from a file named in the window, from files that just changed, or because the same program was on it a moment ago."""
        now, app, title = time.time(), tick.get("app", ""), tick.get("title", "")
        before = self._now
        if app and (app, title) != self.front[:2]:
            self.front = app, title, now
        projects = self.projects()
        found = 0
        if app and projects:
            if title:
                seen = self.atlas.ask("whose", title=title[:300])
                found = self.owner(seen.get("folder", ""), projects) or next((p["id"] for p in projects if len(p["name"]) > 3 and re.search(rf"(?<!\w){re.escape(p['name'].lower())}(?!\w)", title.lower())), 0)
            if not found:
                # Only what changed while this very window was in front speaks for it. A file saved before somebody went over to a film does not.
                fresh = Counter(self.owner(f["folder"], projects) for f in self.atlas.ask("touched", since=int(max(now - 150, self.front[2])))["files"])
                fresh.pop(0, None)
                found = fresh.most_common(1)[0][0] if fresh else 0
            if found:
                self.carried = app, title, found, now
            elif self.carried[0] == app and now - self.carried[3] < (SAME if self.carried[1] == title else 120):
                found = self.carried[2]      # the same window as before, or a dialog of it for a moment
        if app and active:
            self.call("span", project=found, app=app, at=int(now))
        if found and found == self._now:
            self.signs, self.maybe = now, (0, 0.)
        elif found:
            if self.maybe[0] != found:
                self.maybe = found, now
            elif now - self.maybe[1] >= 90:      # a look into another window is no change of work
                self.now = found
        if self.now != before:      # another one, or none any more
            self.notify()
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
                   asked=self.said_on(since, until), kept=dict(decided=[r["body"] for r in kept if r["kind"] == "decision" and r["state"] in LIVING], done_and_over=[r["body"] for r in kept if r["state"] == "done"],
                                                               still_to_do=[r["body"] for r in kept if r["kind"] == "open" and r["state"] == ""], resting=[r["body"] + told_state(r) for r in kept if r["kind"] == "open" and r["state"] in ("paused", "waiting")]))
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

    def likeness(self, a, b):
        """How much two short texts mean the same, from 0 to 1."""
        try:
            if (near := self.atlas.ask("alike", texts=[a], to=[b])["near"]):
                return near[0]
        except (Problem, ValueError, OSError):
            pass
        x, y = set(words(a)), set(words(b))
        return len(x & y) / max(1, len(x | y))

    def fit_in(self, aspects=None):
        """Once in a while: how they talk, one side after the other, so that he fits in. A picture that grows: what shows again gets surer, what no longer shows fades, and one odd
        evening changes nothing. What they told him themselves stands above all of it. Returns how many sides became known or surer."""
        chats = self.chats()
        rows = chats.rows("select role,body,chat from messages order by rowid desc limit 160")[::-1] if chats else []
        said, after = {}, {}
        for n, (role, body, chat) in enumerate(rows):
            if role == "user" and body.strip():
                key = str(len(said) + 1)
                said[key] = body[:220]
                if n and rows[n - 1][0] == "assistant" and rows[n - 1][2] == chat:
                    after[key] = rows[n - 1][1][:140]
        for key in list(said)[:-50]:
            said.pop(key), after.pop(key, None)
        if len(said) < 15:
            return 0
        entries = [r for r in self.memories(all=True) if r["kind"] == "manner"]
        told = [r["body"] for r in entries if r["source"] != "seen" and r["state"] == ""]
        grown = 0
        for aspect in aspects or ASPECTS:
            got = ask(STYLE, dict(messages=said, after={k: after[k] for k in list(after)[-15:]}, aspect=ASPECTS[aspect]), 150, shows=dict(type="array", maxItems=5, items=dict(type="integer", minimum=1, maximum=400)),
                      they=TEXT(100), rule=TEXT(130), how_clear=ONE("not at all", "a little", "clearly"))
            rule, proof = " ".join(got["rule"].split()), [said[str(n)] for n in dict.fromkeys(got["shows"]) if str(n) in said]
            own = [r for r in entries if r["source"] == "seen" and r["chat"] == "aspect " + aspect]
            now = next((r for r in own if r["state"] == ""), None)
            if got["how_clear"] == "not at all" or len(proof) < 2 or len(rule) < 8:
                if now:
                    self.fade(now)
                continue
            if any(self.likeness(rule, x) >= .55 or self.against(x, rule) for x in told) or any(r["state"] != "" and self.likeness(rule, r["body"]) >= .6 for r in own):
                continue        # they said how they want it, or threw this very thing out before
            twin = next((r for r in self.memories() if r["kind"] == "manner" and r["source"] == "seen" and r["chat"] != "aspect " + aspect and self.likeness(rule, r["body"]) >= .74), None)
            if twin:        # the same again, seen from another side
                self.call("mend", id=twin["id"], how="again")
                continue
            if now and self.likeness(rule, now["body"]) >= .5:
                self.call("mend", id=now["id"], how="again")
            else:
                if now and not self.fade(now):
                    continue        # so far the older picture has more behind it
                self.call("save", kind="manner", body=rule, source="seen", sure=SURE["seen"] if got["how_clear"] == "clearly" else .4, proof="” “".join(p[:70] for p in proof[:3]), chat="aspect " + aspect)
            grown += 1
        # The two lines of earlier versions belong to no side and are replaced by what stands now.
        if grown:
            for r in entries:
                if r["source"] == "seen" and r["state"] == "" and not r["chat"]:
                    self.call("forget", id=r["id"])
        self.notify()
        return grown

    @staticmethod
    def against(one, other):
        """Whether one instruction forbids what the other asks for."""
        def opposite(a, b):
            return ask(PAIR, dict(one=a, other=b), 70, one_wants=TEXT(50), other_wants=TEXT(50), they_are=ONE("separate", "alike", "opposite"))["they_are"] == "opposite"
        try:        # asked both ways round, because once is not enough to throw something out
            return opposite(one, other) and opposite(other, one)
        except ValueError:
            return False

    def fade(self, entry):
        """Less sure than before. True when so little is left that it goes."""
        sure = entry["sure"] * .72
        self.call("mend", id=entry["id"], how="weaker", sure=sure)
        if sure >= .38:
            return False
        self.call("forget", id=entry["id"])
        return True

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

    def rest(self):
        """Tasks nobody came back to are paused, not ended. They stay on the list and wake up when they are spoken of. What was ended long ago goes to the archive."""
        now = time.time()
        for r in self.memories(all=True):
            if r["kind"] != "open":
                continue
            quiet = now - max(r["last"], r["at"])
            if r["state"] == "" and quiet > RESTS:
                self.call("mend", id=r["id"], how="paused", quietly=True)
            elif r["state"] in ("done", "dropped") and quiet > AWAY:
                self.call("mend", id=r["id"], how="archived", quietly=True)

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
        self.rest()
        if done("safe") != str(today):      # once a day a second copy of the memory
            done("safe", str(today))
            self.call("safe")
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
