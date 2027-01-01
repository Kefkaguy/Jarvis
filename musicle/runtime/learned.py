"""What he learns from the person: habits ("when I say this, do that") and lasting facts.

The rules follow the memory guides of Anthropic and OpenAI: look into memory before acting, keep it current and tidy, change an entry instead of
adding a second one, and let the person see, correct and delete everything. Habits are stored in their own words. Nothing here knows any
particular habit: what is meant, and what differs from one time to the next, is worked out when it is taught.
"""
from datetime import datetime
from difflib import get_close_matches
import json
import re
import threading
import time
import conversation
from assets import HOME
from rpc import Problem

FILE = HOME / "habits.json"
MOST = 40
_lock = threading.RLock()
TEXT = lambda most, least=0: dict(type="string", maxLength=most, minLength=least)

TEACH = """A person teaches their PC assistant what to do from now on when they say or do something. request is that, often heard by speech recognition with stops in odd
places. conversation came before it and only tells what "it" or "that" means.
when: the situation, short, as something about them, with every word that narrows it: "they want to cook", "they want to cook pasta", "they say good night". Only what they
really say or do, not what he does.
opens: every program they want opened in request, not one he shall only mute, close, stop or turn off. Called as in programs when it stands there, otherwise in their own words. programs are installed on the PC. Each is a program of its own, and a small word that stands between two
of them, such as in, is a misheard and.
besides: everything else he shall then do, as an order to him, also opening anything that is not in programs, such as “open the calculator”. Empty only when opens says it all.
ask: what they want him to ask first, only when request speaks of asking, otherwise empty. never: when they say that he shall not ask."""

MATCH = """An assistant has habits, each for a situation. new is a situation he was just told about. For every habit say how new relates to it.
same: the same situation, in whatever words. kind: new is one kind of it, with a word more that narrows it: cooking pasta is a kind of cooking, a letter to the bank a kind of writing
letters. other: everything else. Saying good night and wanting to cook have nothing to do with each other."""

CHANGE = """before is what an assistant does. message is what the person says now. still_wanted: does what he does before still hold?
yes: message only names more to do, or does not speak of before. “when I cook open the recipes”, “also dim the light when I cook”.
no: message takes it back. “no, open the recipes when I cook”, “when I cook only open the recipes”, “I meant the recipes”, “don't dim the light when I cook”."""

VARIES = """A person says when to their assistant again and again, on different days. always_same: whether it means the very same every time, such as saying good night, leaving, being
back or wanting it dark. Work, sport, cooking, games, films and reading are not: it is another thing each time. varies: empty when always_same, otherwise what will be another thing each time, and good to know before he begins, in three to eight
words that begin with what or which. They want to cook: "what they cook today". They want to train: "which muscles they train today". They want to work on something: "which project
it is today". They want to play: "which game it is". It is about when and nothing else."""

REPLY = """An assistant asked question to know what it is this time. heard is what the person said next. What does heard do?
names it: a thing, a project, a kind or a name that fits question, however short.
order: something else is to be opened, played, shown or done.
question: they ask something themselves.
mood or need: how they are or what they need.
never mind: they do not want it now."""

NOW = """A person's assistant has a habit: when a certain thing is said, he opens these programs and does besides. Now they said what it is about today.
belongs: for every program, whether a person would use it for today's thing. What helps with nearly everything, such as an assistant, a browser or notes, always belongs. A program made for
one kind of work does not belong to another kind: a mixing desk not to a letter. When you are not sure it belongs.
cases: for every special case, whether today's thing is of that kind.
besides: what else is to be done today, fitting it, empty when nothing is."""
def load():
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return []


def store(rows):
    HOME.mkdir(parents=True, exist_ok=True)
    fresh = FILE.with_suffix(".part")
    fresh.write_text(json.dumps(rows[-MOST:], ensure_ascii=False, indent=1), encoding="utf8")
    fresh.replace(FILE)


def shown():
    """For the prompts: every habit under its id, with what he has to ask first."""
    return {h["id"]: f"when {situations(h)}: {order(h)}" + (f" First he has to know: {h['varies']}." if h["varies"] else "")
            + (f" Last time it was: {h['uses'][-1]['said']}." if h.get("uses") else "") for h in load()}


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


def situations(h):
    """Every way they put it when they taught him."""
    return h["when"] + "".join(", or " + w.removeprefix("they ") for w in h.get("also", []))


def listed(names):
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def order(h, cases=True):
    """What he does, in words."""
    one = lambda o: ". ".join(filter(None, ["Open " + listed(o["opens"]) if o["opens"] else "", o["besides"][:1].upper() + o["besides"][1:]]))
    return one(h) + "." + "".join(f" When {c['only_for']}, also {one(c)[:1].lower() + one(c)[1:]}." for c in h.get("cases", []) if cases)


def teach(request, conversation_before=(), programs=()):
    """Writes the habit down, or changes the one it belongs to. Returns it with fresh=True when it is new."""
    programs = list(programs)[:6]
    with _lock:
        rows = load()
        def ask(task, data, **fields):
            for attempt in range(2):
                try:
                    return json.loads(conversation.turn(task, data, obj(**fields), max_tokens=260, temperature=.4 * attempt, slot=1))
                except ValueError:
                    if attempt:
                        raise Problem("I did not catch that, sir.", "Could you say once more what I shall do, and when?") from None
        got = ask(TEACH, dict(conversation=list(conversation_before)[-3:], programs=programs, request=request), when=dict(type="string", pattern="^they [^\n\"\\\\]{3,110}$"),
                  opens=dict(type="array", maxItems=6, items=TEXT(40, 2)), besides=TEXT(300), ask=TEXT(120), never=dict(type="boolean"))
        tidy = lambda text: " ".join(text.split()).rstrip(".")
        known, other = {p.lower(): p for p in programs}, []
        opens = []
        for name in map(tidy, got["opens"]):
            real = known.get(name.lower()) or next((known[n] for n in get_close_matches(name.lower(), known, 1, .84)), None)
            if real:
                opens.append(real)
            elif name.lower() not in got["besides"].lower():        # the worker finds it on the PC when the time comes
                other.append("open " + name)
        when, does = tidy(got["when"]), dict(opens=list(dict.fromkeys(opens)), besides=". ".join(filter(None, [*other, tidy(got["besides"])])))
        something = bool(does["opens"] or does["besides"])
        near = ask(MATCH, dict(new=when, habits={h["id"]: situations(h) for h in rows}), **{h["id"]: dict(type="string", enum=["other", "same", "kind"]) for h in rows}) if rows else {}
        h = next((h for how in ("same", "kind") for h in rows if near[h["id"]] == how), None)
        fresh = not h
        if not something and not (h and (got["never"] or tidy(got["ask"]))):        # nothing came of it, so he does not say that it did
            raise Problem("What shall I do then, sir?")
        if fresh:
            h = dict(id=f"h{1 + max([int(r['id'][1:]) for r in rows], default=0)}", when=when, cases=[], uses=[], **does)
            h["varies"] = "" if got["never"] else tidy(got["ask"]) or open_question(ask(VARIES, dict(when=when, he_does=order(h)), always_same=dict(type="boolean"), varies=TEXT(90)))
            rows.append(h)
        elif near[h["id"]] == "kind" and something:       # the usual order stays, what this kind needs stands beside it
            h["cases"] = [c for c in h.get("cases", []) if c["only_for"].lower() != when.lower()][-5:] + [dict(only_for=when, **does)]
            h["varies"] = h["varies"] or f"whether {when}"
        elif something:
            if ask(CHANGE, dict(before=order(h), message=request), still_wanted=dict(type="string", enum=["yes", "no"]))["still_wanted"] == "yes":       # what they taught is never dropped unasked
                does = dict(opens=list(dict.fromkeys(h["opens"] + does["opens"])), besides=". ".join(filter(None, [h["besides"], does["besides"]])))
            h.update(does)
        if not fresh and near[h["id"]] == "same" and when.lower() not in (h["when"].lower(), *[w.lower() for w in h.get("also", [])]):
            h["also"] = [*h.get("also", []), when][-5:]     # another way to say it counts from now on as well
        if not fresh and (got["never"] or tidy(got["ask"])):
            h["varies"] = "" if got["never"] else tidy(got["ask"])
        h["at"] = time.time()
        store(rows)
        return dict(h, does=order(h), fresh=fresh)


def open_question(found):
    return "" if found["always_same"] else " ".join(found["varies"].split()).rstrip(".?")


def today(key, detail):
    """What to do this time, in words for the task."""
    h = next((h for h in load() if h["id"] == key), None)
    if not h:
        return ""
    if not h["varies"] or not detail.strip():
        return order(h, cases=False)
    cases = {f"c{n}": c for n, c in enumerate(h.get("cases", []), 1)}
    yes = dict(type="boolean")
    fields = dict(**(dict(belongs=obj(**{p: yes for p in h["opens"]})) if len(h["opens"]) > 1 else {}), **(dict(cases=obj(**{k: yes for k in cases})) if cases else {}),
                  **(dict(besides=TEXT(300)) if h["besides"] else {}))
    got = json.loads(conversation.turn(NOW, dict(when=h["when"], opens=h["opens"], **(dict(besides=h["besides"]) if h["besides"] else {}), **(dict(cases={k: c["only_for"] for k, c in cases.items()}) if cases else {}),
                                                 today=detail), obj(**fields), max_tokens=60 + 12 * len(h["opens"]) + 120 * bool(h["besides"]), temperature=0, slot=1)) if fields else {}
    opens = [p for p in h["opens"] if got.get("belongs", {}).get(p, True)] or h["opens"]
    besides = [got.get("besides", "").strip().rstrip(".")]
    for k, c in cases.items():
        if got["cases"][k]:
            opens, besides = opens + c["opens"], besides + [c["besides"]]
    return order(dict(opens=list(dict.fromkeys(opens)), besides=". ".join(filter(None, besides))))


TOLD = """open_point is what an assistant has to know about today. message is what the person said.
words: the words of message that settle open_point, copied exactly. Empty when message leaves it open. For the open point “what they cook”, “I want to cook pasta” has pasta, “let's cook” has nothing."""


def told(varies, message):
    """The words that say already what he would have to ask, if there are any."""
    try:
        return json.loads(conversation.turn(TOLD, dict(open_point=varies, message=message[:300]), obj(words=TEXT(50)), max_tokens=30, temperature=0, slot=3))["words"]
    except (ValueError, KeyError):
        return ""


def answered(question, heard):
    try:
        found = json.loads(conversation.turn(REPLY, dict(question=question, heard=heard), obj(heard_does=dict(type="string", enum=["names it", "order", "question", "mood or need", "never mind"])), max_tokens=30, temperature=0,
                                            slot=1))["heard_does"]
    except (ValueError, KeyError):
        return "other"
    return {"names it": "answer", "never mind": found}.get(found, "other")


def used(key, detail, task):
    with _lock:
        rows = load()
        for h in rows:
            if h["id"] == key:
                h["uses"] = [*h.get("uses", []), dict(at=time.time(), said=detail.strip()[:160], task=task[:300])][-6:]
        store(rows)


def change(key, when, does, varies=""):
    with _lock:
        rows = load()
        for h in rows:
            if h["id"] == key and when.strip() and does.strip():
                h.update(when=when.strip()[:120], varies=varies.strip()[:120], at=time.time())
                if does.strip() != order(h):        # written by hand, so it counts as it stands
                    h.update(opens=[], besides=does.strip().rstrip(".")[:300], cases=[])
        store(rows)


def drop(key):
    with _lock:
        store([h for h in load() if h["id"] != key])


PURPOSE = """message is what a person says to their PC assistant, often without punctuation. What is it?
rule: they lay down what he does from now on, every time they say or do a certain thing, or correct such a rule. “when I write open Word”, “I meant, you should open Word”, “no, use Word when I write”.
question about a rule: they ask what he, the assistant, does when they say or do a certain thing. “when I write what do you do”, “what happens if I say I'm leaving”, “hey when I say let's read what should you do”.
about a workspace: a workspace is how all the windows stand together, kept under a name. They want it kept, or want it back. “save my workspace as school”, “open my school workspace”, “bring my drawing setup back”.
order: one thing to do now or once, also a reminder for later, also with what they do meanwhile. “play jazz while I read”, “remind me when I'm home at 5”, “show me a bird”, “show me my photos”, “where is plan.docx”.
how to: they want to learn or be shown how something is done in a program or on the PC, or where in it something is. “how do I crop this”, “show me how to add a page number”, “where is the button for the grid”. Not how they allow or set something for him, the assistant himself: that is another question.
about the screen: a question about what they have before them on the screen right now: this error, this window, what they have selected, their other screen. “what does this mean”, “why is this red”.
set the PC: make one program louder, quieter or mute, choose the speakers or the microphone, make the screen brighter or darker, or put windows on a side or beside each other. “turn Chrome down”, “the screen is too bright, 30”, “Word on
the left, browser on the right”, “sound to the headphones”. Music and how loud it plays is an order.
about the state of the PC: how the computer itself is doing or what is in it: that it is slow, what crashed or went wrong lately, the internet connection, room on the disk, devices, updates, backups, or whether a game would run on it. “why is
the computer so slow today”, “is my internet all right”, “would it run Cyberpunk”. Not “this” or “here” on the screen, and not where a file is.
automation: he shall do something by himself whenever a certain thing happens or a time comes, and they do not say it themselves each time. “every Friday at six make a copy of my folder”, “when a download is
finished move it to my documents”, “whenever I open the game mute the chat”.
background task: a piece of work with several parts, or one he shall do meanwhile or on his own. “look up three phones, compare them and write it into a file”, “tidy my downloads in the background”.
about his tasks: what becomes of work he, the assistant, is doing or did. Never what the person did or decided. “pause the task”, “how far are you”, “take back what you just did”, “stop that task”.
tell me when: he shall watch the screen and say when something happens there. “tell me when the copy is done”, “let me know if somebody answers here”. With a clock time it is an order.
other question: about the world, themselves or what they should do. “what should I do when I'm tired”, “when does it get dark”, “how do bees fly”, “where did we stop yesterday”.
remark: a greeting, a mood, what they do or like, or what they want to do now. “good morning”, “I want to write”, “I always read when it rains”."""
BY_ITSELF = """A person tells their PC assistant what he shall do from now on. What sets it off?
their words: they say or write something to him, or tell him what they are about to do. “when I say good evening”, “whenever I tell you I'm off”.
an event: a time, a day, a program, a file, a download, the PC itself. “every evening at eight”, “whenever a game opens”."""
WHICH = """situations is a list. message is what a person just said. Compare.
message_is_about: what the person wants or does, in two to five words of your own. When they ask what happens when they say something, it is that something: “hey when I say
let's eat what do you do” is eating.
same_as: the situation that is the same activity as that. none when it is another activity, and that is the usual answer."""


def purpose(message):
    """rule, question, how, screen, watch or other. Asked apart from the large decision, which mixed them up, and a question must never change a habit."""
    if len(message.split()) < 3:        # too short for both a situation and what to do in it
        return "other"
    try:
        found = json.loads(conversation.turn(PURPOSE, dict(message=message[:400]), obj(message_is=dict(type="string", enum=[
            "remark", "order", "rule", "question about a rule", "how to", "about the screen", "set the PC", "about the state of the PC", "tell me when", "automation", "background task", "about his tasks", "about a workspace", "other question"])), max_tokens=26, temperature=0, slot=4))["message_is"]
    except (ValueError, KeyError):
        return "other"
    if found == "question about a rule" and len(message.split()) < 5:       # “what do you do” names no situation
        return "other"
    if found in ("rule", "automation"):
        try:
            found = "rule" if json.loads(conversation.turn(BY_ITSELF, dict(message=message[:400]), obj(set_off_by=dict(type="string", enum=["their words", "an event"])), max_tokens=14, temperature=0, slot=4))["set_off_by"] == "their words" else found
        except (ValueError, KeyError):
            pass
    return {"set the PC": "set", "about the state of the PC": "pc", "rule": "rule", "question about a rule": "question", "how to": "how", "about the screen": "screen", "tell me when": "watch", "automation": "automation", "background task": "background", "about his tasks": "manage", "about a workspace": "manage"}.get(found, "other")


def meant(message):
    """The habit for what they say, if there is one. The choices are the situations in words, because a small model picks a bare number when there is only one."""
    rows = {to_you(situations(h)).removeprefix("you "): h["id"] for h in load()}
    if not rows:
        return ""
    try:
        return rows.get(json.loads(conversation.turn(WHICH, dict(situations=list(rows), message=message[:300]), obj(message_is_about=TEXT(50), same_as=dict(type="string", enum=["none", *rows])),
                                                     max_tokens=110, temperature=0, slot=5))["same_as"], "")
    except (ValueError, KeyError):
        return ""


def flowing(does):
    return does[:1].lower() + re.sub(r"\. (?!When )(\w)", lambda m: " and " + m[1].lower(), does[1:].rstrip("."))


def tell(key, russian=False):
    """What he does in such a case, when they ask."""
    h = next((h for h in load() if h["id"] == key), None)
    if not h:
        return "Этому вы меня ещё не научили, сэр." if russian else "You have not taught me that yet, sir."
    does = to_you(flowing(order(h)))
    if russian:
        return f"Вот что, сэр: {does}." + (f" Сначала спрошу: {to_you(h['varies'])}." if h["varies"] else "")
    return f"I {does}, sir." + (f" First I ask {to_you(h['varies'])}." if h["varies"] else "")


def confirm(habit, russian=False):
    """What he says about it. Built from what was written, so he cannot claim more."""
    does = flowing(habit["does"])
    if russian:
        return ("Запомнил, сэр: " if habit["fresh"] else "Поправил, сэр: ") + does + "." + (f" И каждый раз спрошу: {to_you(habit['varies'])}." if habit["varies"] else "")
    return ("Noted, sir. " if habit["fresh"] else "Changed, sir. ") + f"When {to_you(habit['when'])}, I {to_you(does)}." + (f" I shall ask each time {to_you(habit['varies'])}." if habit["varies"] else "")


def to_you(text):
    for one, two in ((r"\bthey\b", "you"), (r"\btheir\b", "your"), (r"\bthem\b", "you")):
        text = re.sub(one, two, text)
    return text
