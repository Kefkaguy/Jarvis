"""The conversation beside the galaxy. Jarvis knows what stands there, what is chosen at this moment and where they stand, and he changes what they ask for.

The model answers small questions: what kind of wish it is, which thing is meant, what exactly changes. The things are looked up by their names, sizes and
places are reckoned here, and every change can be taken back like one made by hand.
"""
import json
import re
import conversation
import galaxy
from rpc import Problem, method

TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)
ONE = lambda *names: dict(type="string", enum=list(names))
MANY = lambda what, most, least=0: dict(type="array", items=what, maxItems=most, minItems=least)

MEANT = """A person has a galaxy in Jarvis, also called workspace or board: there they keep ideas, goals, thoughts and things they collected, each with a name. in_the_galaxy are those names. message is what they say to Jarvis. What is it about?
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

WHICH = """message is what a person says about a board. things are the names of what stands there and the first words under them, selected is the one they have clicked on. Which one is message about?
about: the words in message that name it, or “it” when message only says it, this or that, or gives no name at all.
which: the thing with that meaning, also when message names it in other words, in short or in another language: “the trip” is “Summer in Norway”, “the dog one” is “Buy food for Rex”, something they did is the list that holds it. selected: for “it” and “this”. not there: when message names something and no thing is about that."""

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
search: for model, image, website, chart and widget what to look for or to build, in a few words, otherwise empty. points: for tasks and timeline the entries, each with the time if there is one. Otherwise empty.
says_belongs: the words of message that say it belongs to something that is there, such as “for the shop” or “connect it with this”, copied. Nearly always empty. belongs_to: then the one of things it is. Otherwise nothing."""

PAIR = """message speaks of two things on a board that are to be joined or separated. things are their names and what stands under them, “the selected one” is the one in selected. one and other: the two that are meant, two different ones. why: in one to four words what joins them, when message says it, otherwise empty."""

ORDER = """message says how things on a board shall stand. how: circle: around a middle. row: side by side. grid: in rows and columns. together: they become a group, belong together and move as one: “group these”. apart: a group is taken apart.
which: selected, when message says these, them or this. everything, when it is about all of it. a kind, when it names one sort, such as “all my goals”, and then kind is that sort."""

SAY = """You are Jarvis, a composed British butler. did is what you just did on the person's board of ideas for message. Tell them in one short natural sentence in language, calling them sir, or сэр in Russian.
it_was: brought, when you showed them something: say in a few words what it is, from thing, and ask whether they would like to change something about it. done, when you changed, added or took something out: say that and ask nothing. not possible: say so and why, and what they can do. Only what stands
in did and thing."""

TALK = """You are Jarvis, a composed British butler with dry wit, beside a person in front of a board on which their own ideas, goals and things stand and are connected. Answer message in its language, calling them sir now and then, or сэр in Russian. The answer comes first, in one to four sentences.
chosen is what they have selected: “this” and “it” mean that. connected_with shows what hangs together with it. there is what else stands on the board and speaks of the same. about_them is what you remember of them. When they ask what you think, have an opinion and give a reason, and one concrete next step.
Use only what stands here about them and their things. Say nothing about the board itself, no compliments on it, and never claim to have changed something: when they want that, they just have to say it."""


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

    def names(self, text, chosen):
        """{name: id} of what can be meant: what is chosen, what was spoken of, what sounds like it, then the newest."""
        rows = self.space.rows()
        by = {r["id"]: r for r in rows}
        order = [*chosen, *self.last, *(r["id"] for r in self.space.near(text, 10, .22)), *(r["id"] for r in rows[::-1])]
        out = {}
        for i in dict.fromkeys(order):
            if i in by and len(out) < 24:
                name = by[i]["title"][:70] or by[i]["kind"]
                while name in out:
                    name += " (another)"
                out[name] = i
        return out

    def seen(self, names):
        """The names with the first words of what stands under them, because people often mean it by those."""
        by = {r["id"]: r for r in self.space.rows()}
        return {n: f"{by[i]['kind']}. {' '.join(by[i]['body'].split())[:70]}".strip() for n, i in names.items()}

    def which(self, message, chosen):
        """The one thing that is meant, or None."""
        names = self.names(message, chosen)
        if not names:
            return None
        mine = chosen or self.last[:1]
        got = ask(WHICH, dict(things=self.seen(names), selected=[n for n, i in names.items() if i in mine], before=self.before()[-2:], message=message), 110, about=TEXT(60), which=ONE(*names, *(["selected"] if mine else []), "not there"))
        if got["which"] == "selected":
            return mine[0]
        if got["which"] == "not there":
            return None
        found = names[got["which"]]
        # Only words they really said can mean something else than what is chosen. “Remove this” is never another one.
        spoken = {w for w in re.findall(r"\w{3,}", got["about"].lower())} & set(re.findall(r"\w{3,}", message.lower()))
        if mine and not spoken - LITTLE:
            return mine[0]
        return found if found in mine or self.fits(got["about"], found) else None

    def fits(self, about, id):
        """Whether the words really can mean it. He rather takes a wrong thing than none."""
        r, known = self.space.rows([id])[0], self.space.mind
        have, want = set(re.findall(r"\w{3,}", galaxy.words(r).lower())), {w for w in re.findall(r"\w{3,}", about.lower())}
        return not want or not known or bool(want & have) or known.likeness(about, galaxy.words(r)[:300]) >= .22

    # --- one thing they say

    @method
    def stand(self, at):
        self.here = [float(x) for x in at][:3]

    @method
    def say(self, message, chosen=(), here=None):
        """Returns dict(say, focus, did) and has changed what was to be changed. here: where something new has room in front of them."""
        here = self.here = [float(x) for x in here or self.here][:3]
        message, chosen = message.strip()[:1500], [r["id"] for r in self.space.rows(chosen)]
        rows = self.space.rows(chosen)
        try:
            there = self.names(message, chosen)
            wish = ask(WISH, dict(on_the_board=list(there), selected=[r["title"] for r in rows], before=self.before()[-2:] if len(message.split()) < 4 and not chosen else [], message=message), 130, they_want=TEXT(80), wish=ONE("show", "change", "add", "connect", "separate", "remove", "arrange", "undo", "talk"))["wish"]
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
        thing = next(iter(self.space.rows(out.get("focus", [])[:1])), None)
        try:
            was = "not possible" if out["did"].startswith("nothing") else "brought" if out["did"].startswith("brought") else "done"
            return ask(SAY, dict(message=message, it_was=was, did=out["did"].removeprefix("nothing: "), **(dict(thing=brief(thing)) if thing else {}), language=language), 130, say=TEXT(300, 2))["say"].strip()
        except (ValueError, KeyError):
            return "Готово, сэр." if language == "Russian" else "Done, sir."

    def lost(self, message):
        """It is not there, and he says so instead of taking another one."""
        return dict(did="nothing: what they mean is not on the board. It can be added, they only have to say so")

    def to_show(self, message, chosen, here):
        id = self.which(message, chosen)
        if not id:
            return self.lost(message)
        return dict(did=f"brought them to “{self.space.rows([id])[0]['title']}”, it is in front of them now", focus=[id])

    def to_change(self, message, chosen, here, id=None):
        id = id or self.which(message, chosen)
        ids = chosen if id in chosen and len(chosen) > 1 else [id] if id else []
        if not ids:
            return self.lost(message)
        r = self.space.rows(ids[:1])[0]
        what = set(ask(ASPECTS, dict(thing=brief(r), message=message), 70, changes=MANY(ONE("name", "words", "progress", "date", "colour", "size", "place", "turn", "new points", "done points", "points out", "kind"), 5, 1))["changes"])
        if "kind" in what and len(what) > 2:
            what = {"kind"}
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
        names = self.names(message, chosen)
        mine = chosen or self.last[:1]
        if names:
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
        item, note = dict(kind=kind, title=got["title"], body=got["words"], data={}), ""
        if kind == "goal":
            item["data"]["progress"] = 0
        elif kind in ("tasks", "timeline"):
            item["data"]["items"] = [dict(text=p["text"], **(dict(when=p["when"]) if p["when"].strip() else {})) for p in got["points"]]
        elif kind == "code":
            item["data"]["code"], item["body"] = got["words"], ""
        elif kind == "model":
            found = self.space.models(wish)
            exact = next((m for m in found["own"] if m["name"].lower() == wish.lower()), None)
            if exact or not found["net"] and found["own"]:
                m = exact or found["own"][0]
                item.update(title=m["name"], data=dict(model=m["id"]))
            elif found["net"]:
                m = found["net"][0]
                item.update(title=m["name"], data=dict(sketch=m["uid"], by=m["by"], url=m["url"], picture=m.get("picture", "")))
            else:
                return dict(did=f"nothing: there was no 3D model of {wish} to be found")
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
        other = names.get(got["belongs_to"]) if says and says in message.lower() and (names.get(got["belongs_to"]) in chosen or set(re.findall(r"\w{4,}", says)) & set(re.findall(r"\w{4,}", got["belongs_to"].lower()))) else None
        if other:
            self.space.link(made["id"], other)
            note = f" and connected it with “{got['belongs_to']}”"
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
            b = rest[ask(WHICH, dict(things=self.seen(rest), selected=[], before=[], message=f"{message} (besides “{first}”)"), 110, about=TEXT(60), which=ONE(*rest))["which"]]
        return (a, b, got["why"].strip()) if a != b else None

    def to_connect(self, message, chosen, here, off=False):
        two = self.pair(message, chosen)
        if not two:
            return self.lost(message)
        a, b, why = two
        self.space.link(a, b, why, off)
        one, other = (self.space.rows([i])[0]["title"] for i in (a, b))
        return dict(did=f"{'took away the connection between' if off else 'connected'} “{one}” and “{other}”" + (f", because: {why}" if why and not off else ""), focus=[a, b])

    def to_separate(self, message, chosen, here):
        return self.to_connect(message, chosen, here, off=True)

    def to_remove(self, message, chosen, here):
        id = self.which(message, chosen)
        ids = chosen if id in chosen else [id] if id else []
        if not ids:
            return self.lost(message)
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
        rows = self.space.rows(chosen or self.last[:1])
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
