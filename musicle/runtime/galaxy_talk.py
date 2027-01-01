"""The conversation beside the galaxy. Jarvis knows what stands there, what is chosen at this moment and where they stand, and he changes what they ask for.

The model answers small questions: what kind of wish it is, which thing is meant, what exactly changes. The things are looked up by their names, sizes and
places are reckoned here, and every change can be taken back like one made by hand.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import re
import conversation
import galaxy
from rpc import Problem, method

_two, _few = ThreadPoolExecutor(2, thread_name_prefix="mindspace"), ThreadPoolExecutor(3, thread_name_prefix="sure")
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))
MANY = lambda what, most, least=0: dict(type="array", items=what, maxItems=most, minItems=least)

MEANT = """A person has a galaxy in Jarvis, also called Mindspace, workspace or board: there they keep ideas, goals, thoughts and things they collected, each with a name. in_the_galaxy are those names. message is what they say to Jarvis. What is it about?
about: what message wants, in a few words.
it_is, one of:
in the galaxy: they want to see, change, add, connect or remove an idea, a goal or a thing of theirs there: message calls it my idea, my goal or my thought, names the galaxy, the workspace or the board, or plainly means one of in_the_galaxy. Also “I have an idea: …, note it down”.
their day: appointments, reminders, the to-do list, the shopping list, dates. the PC: files, folders, programs, windows, websites. music or something to see: a song, a video, a picture, a 3D model, a chart.
only talk: a question, a remark, a greeting, something about the world, a text or a list he shall think up, also when it is about work on one of these things without wanting it shown or changed there."""

WISH = """message is what a person says to their assistant about a board on which their ideas, goals, lists, notes and objects stand. selected is the thing they have clicked on, empty when none is. before is what was said last. on_the_board are the names of all things.
they_want: what the assistant shall do, in a few words, with the thing named.
wish:
show: bring into view something that is on the board: “show me the plan for Rome”, “where is my shopping list”.
change: something on the board becomes different: another name, text, colour, size, place, date or progress, an entry added or ticked off, an idea that becomes a goal. “Call it Rex”, “make it red”, “a bit higher”, “it is half done”, “I did the shopping” when on_the_board has a list for it, “also write that it costs ten euros”.
add: something new comes onto the board: “a picture of a dog”, “I have an idea: …”, “I want to learn Spanish” as a goal, “give me a timer”.
connect: a line between two things. separate: that line goes. remove: a thing goes. arrange: several things are put in a circle, row or grid, or become a group. undo: “undo that”, “put it back as it was”: the last change is taken back, and nothing new goes.
talk: they ask something, want an opinion, advice or a summary, or just chat. “Is that good?”, “what should I do next?”, “what belongs to it?”. Nothing on the board changes."""

WHICH = """message is what a person says in a space where their things stand. things are the names of what stands there, each with its kind and what it is.
sort: the kind of thing message names: “my goals” is goal, “the idea about …” is idea, “what did I decide” is decision, “what do I still have to do” is task. project for anything they make or work on: a game, an app, a program, a shop, a video. any, when it names no kind.
about: what it is about or what it is called, only the words of message that say so: “games” for “my games”, “trip” for “my idea about the trip”. Empty when it asks for a whole sort, such as “my goals” or “my newest idea”.
how_many: one, several.
which: those of things that are meant, by their name or by what they are. “My films” are all projects that are a film. “The trip” can be called “Summer in Norway”. Empty when none is about that: something else that only sounds a little like it is never taken."""
CHOSEN = "\nselected is the one they have clicked on. which is selected for it, this and that."
SORTS = ("idea", "goal", "thought", "note", "project", "task", "decision", "memory", "3D model", "any")

IS_IT = """Somebody looks for asked. thing stands in front of them, with its kind and what it says. what_it_is: what thing is in the world, in three to eight words, from your own knowledge when it is a name. is_it: yes, when one could call thing asked: a dachshund is “the dog”, “Summer in Norway” is “my trip”.
no, when it is something else, also when both belong to the same field or are both a shop, a game or an animal."""

INTO = """Something is to be added to a board. things are the names of what stands on it, selected is the one they have clicked on. Does it go into a thing that is there, or does it become a thing of its own?
it_is: one more entry of a list, such as an errand for a shopping list. more about a thing, when message goes on with that thing: “also write that …”, “and it has to be cheap”. a thing of its own: an idea, a goal, a list, a picture, a 3D model, a site or something to use that stands
by itself, also when it belongs to another one.
where: the thing it goes into. Nothing for a thing of its own."""

ASPECTS = """message says how thing shall be different. thing holds how it is now. What of it changes? One or more of:
name: its title. words: its text, also when something is added to it or it is written anew. progress: how far a goal is. date: until when. colour. size. place: nearer, further, left, right, up or down. turn: it is turned around.
new points: entries come onto a list or a timeline. done points: entries are finished, “I did the shopping”. points out: message says that entries shall be deleted. kind: it becomes something else, such as an idea that becomes a goal."""

VALUES = """message says how thing shall be different. thing holds how it is now. Give the new values, only what message asks for. A colour, a size or a place is how it looks and never goes into words.
name: the new title, short, in the language of thing. words: the whole text as it stands afterwards, with everything that was there and shall stay. progress: 0 to 100. date: as they say it, such as 2027-03-01 or spring. size: how many times as large, 2 is twice and 0.5 is half,
“bigger” is 1.5, “much bigger” 2.5, “smaller” 0.65. place: where it goes as seen by the person. turn: by how many degrees, 90 is a quarter to the right. add_points: new entries in few words each. done_points and drop_points: the ones meant, exactly as in thing. becomes: what it is from now on."""

NEW = """A person wants something new in their space. What is it? context is what was said before and what is chosen, and only explains what message means.
kind, one of: idea, goal: something they want to reach. thought, note: words of every other sort. tasks: a list to tick off. timeline: steps or events with a time. model: a 3D thing. image: a real picture. website: when an address or a site is named. chart: numbers that are compared.
widget: something to use, such as a timer, a calculator or a quiz. whiteboard: an empty board to draw on. code: lines of a program.
title: what it is called, in two to seven words, in the language of message, without “idea” or “goal” in it. words: what message says about it, the way they would write it down for themselves, never about “the user”, one to three sentences. Empty when the title says it all. Nothing they did not say.
search: for model and image the thing alone, in English, such as “dragon” or “red car”. For website, chart and widget what to look for or to build. Otherwise empty. points: for tasks and timeline the entries, each with the time if there is one. Otherwise empty.
says_belongs: the words of message that say it belongs to something that is there, such as “for the shop” or “connect it with this”, copied. Nearly always empty. belongs_to: then the one of things it is. Otherwise nothing."""

PAIR = """message speaks of two things on a board that are to be joined or separated. things are their names and what stands under them, “the selected one” is the one in selected. one and other: the two that are meant, two different ones. why: in one to four words what joins them, when message says it, otherwise empty."""

OTHER = """message speaks of two things in a space, and one of them is known. things are the names of the others. which: the other one that is meant."""

ORDER = """message says how things on a board shall stand. how: circle: around a middle. row: side by side. grid: in rows and columns. together: they become a group, belong together and move as one: “group these”. apart: a group is taken apart.
which: selected, when message says these, them or this. everything, when it is about all of it. a kind, when it names one sort, such as “all my goals”, and then kind is that sort."""

REMEMBERED = """message says what shall be different about entry, something an assistant wrote down about a person. becomes: finished, when it is a task and it is done. other words: in every other case. words: then the whole entry as it reads from now on, one short sentence in its language. Otherwise empty."""

SAY = """You are Jarvis, a composed British butler. did is what you just did on the person's board of ideas for message. Tell them in one short natural sentence of at most eighteen words in language, calling them sir, or сэр in Russian.
it_was: brought, when you showed them something: say in a few words what it is, from thing, and ask whether they would like to change something about it. done, when you changed, added or took something out: say that and ask nothing. not possible: say so and why, and what they can do. Only what stands
in did and thing."""

TALK = """You are Jarvis, a composed British butler with dry wit, beside a person in front of a board on which their own ideas, goals and things stand and are connected. Answer message in its language, calling them sir now and then, or сэр in Russian. The answer comes first, in one to three short sentences.
chosen is what they have selected: “this” and “it” mean that. connected_with shows what hangs together with it. there is what else stands on the board and speaks of the same. about_them is what you remember of them. When they ask what you think, have an opinion and give a reason, and one concrete next step.
Use only what stands here about them and their things. Say nothing about the board itself, no compliments on it, and never claim to have changed something: when they want that, they just have to say it."""


def flat(text):
    return " ".join(re.findall(r"\w+", text.lower()))


LITTLE = set("this that these those them the one thing here there это этот эту эти его её ihn das dies".split())


def obj(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def ask(task, data, most=200, **fields):
    return json.loads(conversation.turn(task, data, obj(**fields), max_tokens=most, temperature=0, slot=2))


def brief(r):
    """A thing for the model, without what only the interface needs."""
    d = r["data"]
    out = dict(kind=r["kind"], name=r["title"], words=r["body"][:900])
    if r["kind"] == "goal":
        out.update(progress=d.get("progress", 0), date=d.get("due", ""))
    if r["kind"] in ("tasks", "timeline"):
        out["points"] = [(f"{t['when']}: " if t.get("when") else "") + t["text"] + (" (done)" if t.get("done") else "") for t in d.get("items", [])][:30]
    for key in ("url", "about", "text", "code", "name"):
        if d.get(key):
            out["of_file" if key == "name" else key] = str(d[key])[:700]
    return {k: v for k, v in out.items() if v not in ("", [], None)}


class Talk:
    def __init__(self, space, known=lambda text: {}):
        self.space, self.known = space, known
        self.judged = ("", False)
        self.here = [0., 1., 0.]        # where they stand, as the page said last
        self.shown = []         # what he brought them to last
        self.named = False      # whether they said which one, and did not only point at it
        self.found = []         # what the message was found to be about
        self.last = []          # ids that were spoken of last, for “it” with nothing chosen

    def meant(self, message):
        """Whether something said anywhere else is about the galaxy."""
        if len(message.split()) < 2:
            return False
        if self.judged[0] == message:       # the conversation and the plan ask the same, one after the other
            return self.judged[1]
        try:
            got = json.loads(conversation.turn(MEANT, dict(in_the_galaxy=[r["title"] for r in self.space.near(message, 12, .2)] or [r["title"] for r in self.space.rows()[-12:]], message=message[:500]),
                                               obj(about=TEXT(44), it_is=ONE("only talk", "their day", "the PC", "music or something to see", "in the galaxy")), max_tokens=130, temperature=0, slot=6))
        except (ValueError, KeyError):
            return False
        self.judged = (message, got["it_is"] == "in the galaxy")
        return self.judged[1]

    def before(self):
        return [dict(who="they" if s["who"] == "user" else "Jarvis", said=s["body"][:220]) for s in self.space.spoken(4)]

    def all(self):
        """Everything that can be meant: what they put there and what he remembers."""
        return {r["id"]: r for r in [*self.space.rows(), *self.space.others()]}

    def names(self, text, chosen, own=False):
        """{name: id} of what can be meant: what is chosen, what was spoken of, what sounds like it, projects and their own things first."""
        by = self.all()
        rank = lambda r: (r["kind"] == "memory", not r["id"].startswith("o"), r["kind"] != "project", -r.get("made", 0))
        order = [*chosen, *self.last, *(r["id"] for r in self.space.near(text, 10, .22)), *(i for i in self.space.remembered(text) if not own), *(r["id"] for r in sorted(by.values(), key=rank))]
        out = {}
        for i in dict.fromkeys(order):
            if i in by and len(out) < 34 and not (own and not i.startswith("o")):
                name = by[i]["title"][:70] or by[i]["kind"]
                while name in out:
                    name += " (another)"
                out[name] = i
        return out

    def seen(self, names):
        """The names with their kind and the first words of what stands under them, because people often mean it by those."""
        by = self.all()
        return {n: f"{dict(model='3D model').get(by[i]['kind'], by[i]['kind'])}. {' '.join(by[i]['body'].split())[:80]}".strip() for n, i in names.items()}

    def which(self, message, chosen, most=8, lately=True):
        """The things that are meant, the likeliest first. None at all when nothing fits, for a wrong one is worse."""
        names = self.names(message, chosen)
        if not names:
            return []
        by, mine = self.all(), list(chosen or (self.last[:1] if lately else []))
        # A name that is said outright needs nobody to think about it.
        said, whole = f" {flat(message)} ", []
        for n, i in names.items():
            if len(flat(n).split()) > 1 and f" {flat(n)} " in said:        # one word alone, such as “flash”, is often only a word
                whole.append(i)
        self.named = bool(whole)
        if whole:
            return whole[:most]
        got = ask(WHICH + (CHOSEN if mine else ""), dict(things=self.seen(names), **(dict(selected=[n for n, i in names.items() if i in mine]) if mine else {}), **(dict(before=self.before()[-2:]) if len(message.split()) < 4 else {}), message=message), 260,
                  sort=ONE(*SORTS), about=TEXT(50), how_many=ONE("one", "several"), which=MANY(ONE(*(["selected"] if mine else []), *names), most))
        ids = list(dict.fromkeys(x for n in got["which"] for x in (mine if n == "selected" else [names[n]])))
        kind = {"3D model": "model"}.get(got["sort"], got["sort"])
        # Only words they really said can mean something else than what is chosen. “Remove this” is never another one.
        spoken = set(flat(got["about"]).split()) & set(flat(message).split()) - LITTLE
        self.named = bool(spoken)
        if mine and not chosen and not spoken and got["about"].strip():       # he may only have taken what was spoken of last, so he looks once more without it
            return self.which(message, (), most, lately=False) or mine
        if not got["about"].strip() and kind != "any" and not (mine and not ids):
            ids = [r["id"] for r in sorted((r for r in by.values() if r["kind"] == kind), key=lambda r: -r.get("made", 0))] or ids
        elif mine and not spoken and not [i for i in ids if i not in mine]:
            return mine
        elif mine and not spoken and "selected" in got["which"]:
            return mine
        elif not spoken and kind != "any":       # it named the sort and filled in the rest by itself
            ids = [i for i in ids if by[i]["kind"] == kind] or ids
        if spoken:
            sure = list(_few.map(lambda i: i in chosen or self.near_enough(got["about"], by[i], .35 if len(ids) > 1 else .22), ids))
            ids = [i for i, ok in zip(ids, sure) if ok]
            if not ids and mine and not chosen:       # what was spoken of last stood in the way
                return self.which(message, chosen, most, lately=False)
        return ids[:1 if got["how_many"] == "one" else most]

    def near_enough(self, about, r, least=.22):
        """Whether the two have anything to do with each other. A word in common, or a meaning that is not miles away."""
        text = r["title"] + ". " + r["body"]
        if {w[:5] for w in flat(about).split() if len(w) > 2} & {w[:5] for w in flat(text).split()}:
            return True
        like = getattr(self.space.mind, "likeness", None)
        if not like or like(about, text[:300]) >= least:
            return True
        try:        # far apart in words and still the same now and then: a spaceship is called TIE Fighter
            return ask(IS_IT, dict(asked=about, thing=text[:200] if r["kind"] == "model" else f"{r['kind']}. {text[:200]}"), 90, what_it_is=TEXT(70), is_it=ONE("yes", "no"))["is_it"] == "yes"
        except (ValueError, KeyError):
            return False

    # --- one thing they say

    @method
    def stand(self, at):
        self.here = [float(x) for x in at][:3]

    @method
    def say(self, message, chosen=(), here=None):
        """Returns dict(say, focus, did) and has changed what was to be changed. here: where something new has room in front of them."""
        here = self.here = [float(x) for x in here or self.here][:3]
        message = message.strip()[:1500]
        chosen = [i for i in chosen if i in self.all()]
        names = self.names(message, chosen)
        by = self.all()
        meant = _two.submit(self.which, message, chosen)
        try:
            wish = ask(WISH, dict(on_the_board=list(names), selected=[by[i]["title"] for i in chosen if i in by], before=self.before()[-2:] if len(message.split()) < 4 and not chosen else [], message=message), 130, they_want=TEXT(80),
                       wish=ONE("show", "change", "add", "connect", "separate", "remove", "arrange", "undo", "talk"))["wish"]
            self.found = meant.result()
            if wish == "show" and not self.named and self.found and self.found[0] in (self.shown or chosen):       # it is in front of them already, so something else is wanted of it
                wish = "change"
            if wish != "show" and not self.named:      # “make it red” is what is chosen, or what was spoken of last, and never anything else
                self.found = chosen or [i for i in self.last[:1] if i in self.all()]
            out = getattr(self, "to_" + wish)(message, chosen, list(here))
        except (ValueError, KeyError, StopIteration):
            out = None
        out = out or self.to_talk(message, chosen, here)
        if out.get("focus"):
            self.last = [*out["focus"], *self.last][:4]
        if not out.get("say"):
            out["say"] = self.told(message, out)
        self.keep("user", message, chosen)
        self.keep("assistant", out["say"], out.get("focus", []))
        return dict(say=out["say"], focus=out.get("focus", []), did=out.get("did", ""), choose=out.get("choose"))

    def keep(self, who, body, about):
        import time
        with self.space.lock:
            self.space.db.execute("INSERT INTO said(who,body,about,at) VALUES(?,?,?,?)", (who, body, json.dumps(list(about)), int(time.time())))
            self.space.db.execute("DELETE FROM said WHERE id<=(SELECT max(id) FROM said)-400")
            self.space.db.commit()

    def told(self, message, out):
        language = conversation.script(message)
        thing = self.all().get(next(iter(out.get("focus", [])), "")) if len(out.get("focus", [])) < 2 else None
        try:
            was = "not possible" if out["did"].startswith("nothing") else "brought" if out["did"].startswith("brought") else "done"
            return ask(SAY, dict(message=message, it_was=was, did=out["did"].removeprefix("nothing: "), **(dict(thing=brief(thing)) if thing else {}), language=language), 130, say=TEXT(300, 2))["say"].strip()
        except (ValueError, KeyError):
            return "Готово, сэр." if language == "Russian" else "Done, sir."

    def lost(self, message):
        """It is not there, and he says so instead of taking another one."""
        return dict(did="nothing: what they mean is not on the board. It can be added, they only have to say so")

    def to_show(self, message, chosen, here):
        if not self.found:
            return self.lost(message)
        self.shown = list(self.found)
        self.moved(self.found)
        names = [self.all()[i]["title"][:60] for i in self.found]
        return dict(did=f"brought them to “{names[0]}”, it is in front of them now" if len(names) == 1 else f"brought {len(names)} things in front of them: “{'”, “'.join(names[:6])}”", focus=self.found)

    def moved(self, ids):
        """The way there begins at once. What he says about it may come a moment later."""
        self.space.emit("galaxy", dict(kind="go", focus=ids, choose=None))

    def to_change(self, message, chosen, here, id=None):
        ids = [id] if id else self.found if not set(self.found) & set(chosen) else chosen
        if not ids:
            return self.lost(message)
        if other := [i for i in ids if not i.startswith("o")]:
            return self.corrected(message, other[0])
        r = self.space.rows(ids[:1])[0]
        loose = r["kind"] in (*galaxy.THOUGHTS, "tasks")       # a model stays a model, whatever is said of it
        what = set(ask(ASPECTS, dict(thing=brief(r), message=message), 70, changes=MANY(ONE("name", "words", "progress", "date", "colour", "size", "place", "turn", "new points", "done points", "points out", "kind"), 5, 1))["changes"])
        if "kind" in what and not loose:
            what -= {"kind"}
        if "kind" in what and len(what) > 2:
            what = {"kind"}
        if not what:
            return None
        listed = {"new points", "done points", "points out"}
        if what & listed and r["kind"] not in ("tasks", "timeline"):
            what = (what - listed) | {"words"}
        if what & listed:
            what -= {"words"}
        if "progress" in what and r["kind"] != "goal":
            what = (what - {"progress"}) | {"words"}
        forms = dict(name=dict(name=TEXT(120, 1)), words=dict(words=TEXT(4000)), progress=dict(progress=dict(type="integer", minimum=0, maximum=100)), date=dict(date=TEXT(40)), colour=dict(colour=ONE(*galaxy.COLOURS[1:])), size=dict(size=dict(type="number", minimum=.1, maximum=8)),
                     place=dict(place=ONE("nearer", "further", "left", "right", "up", "down")), turn=dict(turn=dict(type="integer", minimum=-360, maximum=360)), **{"new points": dict(add_points=MANY(TEXT(120, 1), 12)), "done points": dict(done_points=MANY(TEXT(120, 1), 12)), "points out": dict(drop_points=MANY(TEXT(120, 1), 12))},
                     kind=dict(becomes=ONE(*[k for k in (*galaxy.THOUGHTS, "tasks") if k != r["kind"]])))
        fields = {k: v for w in forms if w in what for k, v in forms[w].items()}
        new = ask(VALUES, dict(thing=brief(r), message=message), 1400, **fields)
        items = []
        for old in self.space.rows(ids):
            d, change = {}, dict(id=old["id"])
            if "name" in new:
                change["title"] = new["name"]
            if "words" in new:
                change["body"] = new["words"]
            if "colour" in new:
                change["colour"] = new["colour"]
            if "becomes" in new:
                change["kind"] = new["becomes"]
                if new["becomes"] == "goal":
                    d["progress"] = old["data"].get("progress", 0)
                if new["becomes"] == "tasks":
                    d["items"] = old["data"].get("items") or [dict(text=s.strip(" -•")) for s in re.split(r"[\n;]|\. ", old["body"]) if s.strip()][:20]
            if "progress" in new:
                d["progress"] = new["progress"]
            if "date" in new:
                d["due"] = new["date"]
            if {"add_points", "done_points", "drop_points"} & set(new):
                d["items"] = points(old["data"].get("items", []), new)
            at = list(old["at"]) if len(old["at"]) == 7 else [*here, 0., 0., 0., 1.]
            if "size" in new:
                at[6] = max(.1, min(40., at[6] * new["size"]))
            if "turn" in new:
                at[4] += new["turn"] * 3.14159265 / 180
            if "size" in new or "turn" in new:
                change["at"] = at
            if "place" in new:
                change["step"] = new["place"]
            if d:
                change["data"] = d
            items.append(change)
        moved = [dict(id=i["id"], step=i.pop("step")) for i in items if "step" in i]       # which way is left only the page knows, because it has the eyes
        if any(len(i) > 1 for i in items):
            self.space.change([i for i in items if len(i) > 1])
        names = dict(add_points="its points", done_points="its points", drop_points="its points", becomes="the kind", step="the place")
        done = ", ".join(dict.fromkeys(names.get(k, k) for k in new))
        return dict(did=f"changed {done} of “{r['title']}”" + (f" and {len(ids) - 1} more" if len(ids) > 1 else "") + f", as they wanted: {message[:200]}", focus=ids, choose=dict(move=moved) if moved else None)

    def to_add(self, message, chosen, here):
        names = self.names(message, chosen, own=True)
        mine = chosen or self.last[:1]
        aside = [i for i in self.found if i not in mine] if self.named else []        # they named another one: then it belongs to that, and what is chosen has no part in it
        if names and not aside:
            into = ask(INTO, dict(things=list(names), selected=[n for n, i in names.items() if i in mine], message=message), 80, it_is=ONE("one more entry of a list", "more about a thing", "a thing of its own"), where=ONE("nothing", *names))
            # Only into what is chosen or what they name. Otherwise it would change something they never spoke of.
            heard = set(re.findall(r"\w{4,}", message.lower()))
            if into["it_is"] != "a thing of its own" and into["where"] in names and (names[into["where"]] in chosen or heard & set(re.findall(r"\w{4,}", into["where"].lower()))):
                return self.to_change(message, chosen if names[into["where"]] in chosen else [names[into["where"]]], here, names[into["where"]])
        got = ask(NEW, dict(message=message, context=dict(before=self.before(), chosen=[n for n, i in names.items() if i in mine]), things=list(names)), 700, kind=ONE(*galaxy.THOUGHTS, "tasks", "timeline", "model", "image", "website", "chart", "widget", "whiteboard", "code"),
                  title=TEXT(90, 1), words=TEXT(900), search=TEXT(160), points=MANY(obj(when=TEXT(30), text=TEXT(120, 1)), 16), says_belongs=TEXT(60), belongs_to=ONE("nothing", *names))
        kind, wish = got["kind"], got["search"].strip() or got["title"]
        if re.search(r"\bthe user\b", got["words"], re.I):
            got["words"] = ""
        if kind not in (*galaxy.THOUGHTS, "tasks", "timeline", "code"):       # a dragon needs no sentence that says it is a dragon
            got["words"] = ""
        item, note = dict(kind=kind, title=got["title"], body=got["words"], data={}), ""
        if kind == "goal":
            item["data"]["progress"] = 0
        elif kind in ("tasks", "timeline"):
            item["data"]["items"] = [dict(text=p["text"], **(dict(when=p["when"]) if p["when"].strip() else {})) for p in got["points"]]
        elif kind == "code":
            item["data"]["code"], item["body"] = got["words"], ""
        elif kind == "model":
            found = self.space.models(wish)
            if not found:
                return dict(did=f"nothing: there was no 3D model of {wish} to be found")
            m = found[0]
            item.update(title=got["title"] if len(got["title"]) > 2 else m["name"], data={k: m[k] for k in ("asset", "by", "url", "licence") if m.get(k)})
        elif kind == "image":
            found = self.space.pictures(wish)
            if not found:
                return dict(did=f"nothing: there was no picture of {wish} to be found")
            item.update(title=found[0]["title"][:90], data=dict(photo=found[0]["id"], by=found[0]["by"], url=found[0]["url"]))
        elif kind == "website":
            address = next(iter(re.findall(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/\S*)?", message)), "")
            if not address:
                import web
                rows = web.results(wish)
                address = rows[0]["url"] if rows else ""
            if not address:
                return dict(did=f"nothing: no site was found for {wish}")
            item = self.space.site(address)
        elif kind in ("chart", "widget"):
            try:
                item = self.space.make(kind, wish if len(wish) > 12 else message)
            except Problem:
                return dict(did=f"nothing: {wish} could not be built")
        item["at"] = here
        made = self.space.add([item])[0]
        says = got["says_belongs"].strip().lower()
        other = aside[0] if aside else names.get(got["belongs_to"]) if says and len(says.split()) > 1 and says in message.lower() and (names.get(got["belongs_to"]) in chosen or set(re.findall(r"\w{4,}", says)) & set(re.findall(r"\w{4,}", got["belongs_to"].lower()))) else None
        if other:
            self.space.link(made["id"], other)
            note = f" and connected it with “{self.all()[other]['title'][:60]}”"
        return dict(did=f"put a new {kind} there, “{made['title']}”{note}", focus=[made["id"]])

    def pair(self, message, chosen):
        names = self.names(message, chosen)
        if len(names) < 2:
            return None
        mine = (chosen or self.last[:1])[:1]
        if len(chosen) == 2 and not re.search(r"\w{4,}", re.sub("|".join(map(re.escape, names)), "", message).lower().replace("connect", "")):
            return chosen[0], chosen[1], ""
        choices = [*(["the selected one"] if mine else []), *names]
        got = ask(PAIR, dict(things=self.seen(names), selected=[n for n, i in names.items() if i in chosen] or "nothing", before=self.before(), message=message), 120, one=ONE(*choices), other=ONE(*choices), why=TEXT(40))
        a, b = (mine[0] if got[k] == "the selected one" else names[got[k]] for k in ("one", "other"))
        if a == b and len(chosen) == 2:
            a, b = chosen
        if a == b:       # both times the same one: then the other is asked for by itself
            rest = {n: i for n, i in names.items() if i != a}
            first = next(n for n, i in names.items() if i == a)
            b = rest[ask(OTHER, dict(things=self.seen(rest), message=f"{message} (besides “{first}”)"), 60, which=ONE(*rest))["which"]]
        why = got["why"].strip()
        return (a, b, "" if flat(message).startswith(flat(why)) else why) if a != b else None        # “connect” is the order and no reason

    def to_connect(self, message, chosen, here, off=False):
        two = self.pair(message, chosen)
        if not two:
            return self.lost(message)
        a, b, why = two
        self.space.link(a, b, why, off)
        one, other = (self.all()[i]["title"][:60] for i in (a, b))
        return dict(did=f"{'took away the connection between' if off else 'connected'} “{one}” and “{other}”" + (f", because: {why}" if why and not off else ""), focus=[a, b])

    def to_separate(self, message, chosen, here):
        return self.to_connect(message, chosen, here, off=True)

    def corrected(self, message, id):
        """Something he remembers. Its words are replaced by new ones, what was true before stays readable, and a task can be ticked off."""
        r, mind = self.all()[id], self.space.mind
        if r["kind"] == "project" or not mind:
            return dict(did=f"nothing: “{r['title']}” is a project he found. Its name and text are changed under Memory, Projects")
        number = int(id.split()[1])
        got = ask(REMEMBERED, dict(entry=r["body"], kind=r["kind"], message=message), 260, becomes=ONE("finished", "other words"), words=TEXT(300))
        if got["becomes"] == "finished" and r["kind"] == "task":
            mind.call("mend", id=number, how="done")
            done = "marked as done"
        elif got["words"].strip() and flat(got["words"]) != flat(r["body"]):
            old = next(x for x in mind.memories(all=True) if x["id"] == number)
            made = mind.call("save", kind=old["kind"], body=got["words"].strip(), source="told", sure=1., project=old["project"], proof=message[:300])["id"]
            mind.call("mend", id=number, how="replaced", next=made)
            done = f"changed to: {got['words'].strip()}"
        else:
            return None
        mind.notify()
        self.space.told(())
        return dict(did=f"“{r['title'][:60]}” is {done}")

    def to_remove(self, message, chosen, here):
        ids = self.found if not set(self.found) & set(chosen) else chosen
        if not ids:
            return self.lost(message)
        if len(ids) > 1 and not chosen:       # several at once only when they were chosen or are all of that sort
            self.moved(ids)
            return dict(did=f"nothing: {len(ids)} things fit. They are marked now, and they only have to say that all of them shall go", focus=ids)
        if memories := [i for i in ids if not i.startswith("o")]:
            self.space.hide(memories)
            return dict(did=f"took {len(memories)} of his memories out of this space. He still remembers it, and under Memory it can be forgotten for good")
        # “Remove the essay from the list” means the entry and not the list.
        heard = {w for w in re.findall(r"\w{4,}", message.lower())}
        for r in self.space.rows(ids) if len(ids) == 1 else []:
            gone = [p for p in r["data"].get("items", []) if r["kind"] in ("tasks", "timeline") and heard & set(re.findall(r"\w{4,}", p["text"].lower()))]
            if gone and not heard & set(re.findall(r"\w{4,}", r["title"].lower())):
                self.space.change([dict(id=r["id"], data=dict(items=[p for p in r["data"]["items"] if p not in gone]))])
                return dict(did=f"took {', '.join(p['text'] for p in gone)} off the list “{r['title']}”", focus=ids)
        names = [r["title"] for r in self.space.rows(ids)]
        self.space.remove(ids)
        self.last = [i for i in self.last if i not in ids]
        return dict(did=f"took out “{'”, “'.join(names[:4])}”. They can have it back with undo")

    def to_arrange(self, message, chosen, here):
        rows = self.space.rows()
        got = ask(ORDER, dict(message=message, selected=len(chosen)), 60, how=ONE("circle", "row", "grid", "together", "apart"), which=ONE("selected", "everything", "a kind"), kind=ONE("none", *galaxy.KINDS))
        ids = chosen if chosen and (got["which"] == "selected" or len(chosen) > 1 and got["which"] != "everything") else [r["id"] for r in rows if got["kind"] in ("none", r["kind"])]
        if len(ids) < 2 and got["how"] != "apart":
            return dict(did="nothing: there have to be at least two things for that. Tell them to choose some")
        if got["how"] in ("together", "apart"):
            import uuid
            name = "" if got["how"] == "apart" else uuid.uuid4().hex[:8]
            self.space.change([dict(id=i, group=name) for i in ids])
            return dict(did="made them one group that moves together" if name else "took the group apart", focus=ids)
        return dict(did=f"put {len(ids)} things into a {got['how']}", focus=ids, choose=dict(arrange=got["how"]))

    def to_undo(self, message, chosen, here):
        return dict(did="took back the last change" if self.space.undo() else "nothing: there is nothing to take back")

    def to_talk(self, message, chosen, here):
        by = self.all()
        rows = [by[i] for i in (chosen or self.last[:1]) if i in by]
        near = [r for r in self.space.near(message + " " + " ".join(r["title"] for r in rows), 7) if r["id"] not in {x["id"] for x in rows}]
        data = dict(chosen=[dict(brief(r), connected_with=[n + (f" ({l})" if l else "") for n, l in self.space.connected(r["id"]) if n][:8]) for r in rows[:4]] or "nothing", there=[dict(kind=r["kind"], name=r["title"], words=r["body"][:260]) for r in near], about_them=self.about(message),
                    before=self.before(), message=message)
        # Free words, so there is no form around them.
        return dict(say=conversation.write(TALK, json.dumps(data, ensure_ascii=False), 420, .4, 2).strip(), did="")

    def about(self, message):
        try:
            k = self.known(message)
        except Exception:
            return {}
        return {key: k[key] for key in ("name", "notes", "project", "decided", "unfinished") if k.get(key)}


def points(items, new):
    """The entries of a list after some came, were done or went."""
    same = lambda a, b: a.strip(" .").lower() == b.strip(" .").lower()
    hit = lambda t, all_: any(same(re.sub(r" \(done\)$", "", p), t["text"]) or same(p, f"{t.get('when', '')}: {t['text']}") for p in all_)
    out = [dict(t, done=True) if hit(t, new.get("done_points", ())) else dict(t) for t in items if not hit(t, new.get("drop_points", ()))]
    return out + [dict(text=p) for p in new.get("add_points", ()) if not any(same(p, t["text"]) for t in out)]
