"""What he learns from the person: habits ("when I say this, do that") and lasting facts.

The rules follow the memory guides of Anthropic and OpenAI: look into memory before acting, keep it current and tidy, change an entry instead of
adding a second one, and let the person see, correct and delete everything. Habits are stored in their own words. Nothing here knows any
particular habit: what is meant, and what differs from one time to the next, is worked out when it is taught.
"""
from datetime import datetime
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
opens: which of programs he shall open then, every one they named for opening in request, not one he shall only mute, close or stop. programs are installed on the PC. Each is a program of its own, and a small word that stands between two
of them, such as in, is a misheard and.
besides: everything else he shall then do, as an order to him, also opening anything that is not in programs, such as “open the calculator”. Empty only when opens says it all.
added: whether that comes on top of what he does already, because they say too, also or as well.
ask: what they want him to ask first, only when request speaks of asking, otherwise empty. never: when they say that he shall not ask."""

MATCH = """An assistant has habits, each for a situation. new is a situation he was just told about. For every habit say how new relates to it.
same: the same situation, in whatever words. kind: new is one kind of it, with a word more that narrows it: cooking pasta is a kind of cooking, a letter to the bank a kind of writing
letters. other: everything else. Saying good night and wanting to cook have nothing to do with each other."""

VARIES = """A person says when to their assistant again and again, on different days. always_same: whether it means the very same every time, such as saying good night, leaving, being
back or wanting it dark. Work, sport, cooking, games, films and reading are not: it is another thing each time. varies: empty when always_same, otherwise what will be another thing each time, and good to know before he begins, in three to eight
words that begin with what or which. They want to cook: "what they cook today". They want to train: "which muscles they train today". They want to work on something: "which project
it is today". They want to play: "which game it is". It is about when and nothing else."""

REPLY = """An assistant asked question, and heard is what the person said next, often only a word or two. answer: it names what it is this time, however short, such as a thing, a project, a kind
or a name. never mind: they do not want it now. other: only when it is clearly a new order or a question of its own that has nothing to do with question."""

NOW = """A person's assistant has a habit: when a certain thing is said, he opens these programs and does besides. Now they said what it is about today.
belongs: for every program, whether a person would use it for today's thing. What helps with nearly everything, such as an assistant, a browser or notes, always belongs. A program made for
one kind of work does not belong to another kind: a mixing desk not to a letter. When you are not sure it belongs.
cases: for every special case, whether today's thing is of that kind.
besides: what else is to be done today, fitting it, empty when nothing is."""

SETTLE = """An assistant noticed fact about the person he works for and wants to write it into his memory, where it stays for months. known is what stands there, by number.
lasting: whether it will still be true and useful in a month. A wish, order, plan or mood of the moment is not, neither is anything about today, tomorrow or this evening,
neither is that they want to do something now that people do
again and again, such as playing, coding, eating or sleeping. What they are building, what is theirs, whom they know, what they like, hate or aim for is lasting.
relation: known when an entry already says it, also in other words or as part of a longer one. replaces when an entry is about the same matter and fact is the newer truth or
says it better. new for everything else. number: that entry, 0 for new."""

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
    return {h["id"]: f"when {h['when']}: {order(h)}" + (f" First he has to know: {h['varies']}." if h["varies"] else "")
            + (f" Last time it was: {h['uses'][-1]['said']}." if h.get("uses") else "") for h in load()}


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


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
        ask = lambda task, data, **fields: json.loads(conversation.turn(task, data, obj(**fields), max_tokens=220, temperature=0, slot=1))
        got = ask(TEACH, dict(conversation=list(conversation_before)[-3:], programs=programs, request=request), when=dict(type="string", pattern="^they [^\n]{3,110}$"),
                  opens=dict(type="array", maxItems=len(programs), items=dict(type="string", enum=programs or ["none"])), besides=TEXT(300), added=dict(type="boolean"), ask=TEXT(120), never=dict(type="boolean"))
        tidy = lambda text: " ".join(text.split()).rstrip(".")
        when, does = tidy(got["when"]), dict(opens=list(dict.fromkeys(got["opens"])), besides=tidy(got["besides"]))
        something = bool(does["opens"] or does["besides"])
        near = ask(MATCH, dict(new=when, habits={h["id"]: h["when"] for h in rows}), **{h["id"]: dict(type="string", enum=["other", "same", "kind"]) for h in rows}) if rows else {}
        h = next((h for how in ("same", "kind") for h in rows if near[h["id"]] == how), None)
        fresh = not h
        if fresh:
            if not something:
                raise Problem("What shall I do then, sir?")
            h = dict(id=f"h{1 + max([int(r['id'][1:]) for r in rows], default=0)}", when=when, cases=[], uses=[], **does)
            h["varies"] = "" if got["never"] else tidy(got["ask"]) or open_question(ask(VARIES, dict(when=when, he_does=order(h)), always_same=dict(type="boolean"), varies=TEXT(90)))
            rows.append(h)
        elif near[h["id"]] == "kind" and something:       # the usual order stays, what this kind needs stands beside it
            h["cases"] = [c for c in h.get("cases", []) if c["only_for"].lower() != when.lower()][-5:] + [dict(only_for=when, **does)]
            h["varies"] = h["varies"] or f"whether {when}"
        elif something:
            if got["added"]:
                does = dict(opens=list(dict.fromkeys(h["opens"] + does["opens"])), besides=". ".join(filter(None, [h["besides"], does["besides"]])))
            h.update(does)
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


def answered(question, heard):
    try:
        return json.loads(conversation.turn(REPLY, dict(question=question, heard=heard), obj(it_is=dict(type="string", enum=["answer", "never mind", "other"])), max_tokens=30, temperature=0, slot=1))["it_is"]
    except ValueError:
        return "other"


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


def confirm(habit, russian=False):
    """What he says about it. Built from what was written, so he cannot claim more."""
    does = habit["does"][:1].lower() + re.sub(r"\. (?!When )(\w)", lambda m: " and " + m[1].lower(), habit["does"][1:].rstrip("."))
    if russian:
        return ("Запомнил, сэр: " if habit["fresh"] else "Поправил, сэр: ") + does + "." + (f" И каждый раз спрошу: {to_you(habit['varies'])}." if habit["varies"] else "")
    return ("Noted, sir. " if habit["fresh"] else "Changed, sir. ") + f"When {to_you(habit['when'])}, I {to_you(does)}." + (f" I shall ask each time {to_you(habit['varies'])}." if habit["varies"] else "")


def to_you(text):
    for one, two in ((r"\bthey\b", "you"), (r"\btheir\b", "your"), (r"\bthem\b", "you")):
        text = re.sub(one, two, text)
    return text


# --- facts

def settle(fact, records, asked=False):
    """(write it, id of the entry it replaces). asked: they told him to remember it, so it always counts as lasting."""
    known = {str(n): r["body"] for n, r in enumerate(records[:60], 1)}
    if not known and asked:
        return True, None
    got = json.loads(conversation.turn(SETTLE, dict(known=known, today=f"{datetime.now():%A %d %B %Y}", fact=fact), obj(
        lasting=dict(type="boolean"), relation=dict(type="string", enum=["known", "replaces", "new"]), number=dict(type="integer", minimum=0, maximum=len(known))),
        max_tokens=40, temperature=0, passive=not asked, slot=1 if asked else 3))
    if got["relation"] == "known" or not (asked or got["lasting"]):
        return False, None
    if got["relation"] == "new" or not got["number"]:
        return True, None
    old = records[got["number"] - 1]
    alike = lambda text: set(re.findall(r"[^\W\d]{4,}", text.lower())) - {"they", "their", "them", "want"}
    figures = lambda text: set(re.findall(r"\d+", text))
    if alike(fact) and figures(fact) <= figures(old["body"]) and len(alike(fact) & alike(old["body"])) / len(alike(fact)) > .74:      # the same words again are no news
        return False, None
    return True, old["id"]


def tidy(records, most=12):
    """Ids of what he picked up himself and should not have kept. Every entry has to stand the same question it would be asked today."""
    kept, gone = [r for r in records if r["kind"] == "note"], []
    for r in [r for r in reversed(records) if r["kind"] == "learned"][:most]:
        write, old = settle(r["body"], kept)
        if not write:
            gone.append(r["id"])
            continue
        if old is not None and any(k["id"] == old and k["kind"] == "learned" for k in kept):
            gone.append(old)
            kept = [k for k in kept if k["id"] != old]
        kept.append(r)
    return gone
