"""Connects what runs by itself with the window, the voice and the conversation: tasks, automations, downloads, workspaces and taking things back."""
import json
import re
import threading
import time
import conversation
import flows
import jobs
import localai
import undo
import workspaces
from arrivals import Arrivals
from pathlib import Path
from jobs import ONE, TEXT
from rpc import Problem

# The places in the reports of his own file tools.
PLACE = re.compile(r"(?:Wrote|Added it to|Created folder|Opened| to|read_file:|Found, the likeliest first:) ((?:desktop|documents|downloads|pictures|music|videos|home|[A-Za-z]:)/[^;\n]*?)(?=\.(?:\s|;|$)|/? \(changed| says:|;|$)")
MANAGE = """A person speaks of the work of their assistant Jarvis. tasks are what he is doing or did last. What do they want?
how far: they ask how it goes or what he is doing. pause, go on, cancel: for a task. take back: what he changed last shall be as it was before. save workspace: he shall remember which windows are open and where. open
workspace: such a saved arrangement shall come back. automation off: something he does by himself shall no longer happen. something else: none of that, such as a question about a program, or what they themselves did.
name: the name of the workspace or what the task or automation is about, as they said it, otherwise empty."""
WHOLE = """before is what a person and their assistant Jarvis said and did, the newest last. order is what the person says now. Somebody who has not read before shall carry it out.
refers_to: the name of the file, folder, program or thing from before that order goes on with when it says inside, in it, it, there, that or names no place at all. Empty when order says everything itself.
whole: order as one complete sentence with refers_to written out by its name. Nothing else changed or added, in the language of order."""
CALLED = """before is what a person and their assistant Jarvis said and did, the newest last. order is what the person says now, about a file, note or folder. Which one do they mean?
name: what it is called and nothing more, such as Plans or letter.docx, without the folders above it. The name in order, when it has one. Otherwise, when order says inside, in it, in there, it, that, or names no place at all, the one that
was made, written, named, opened or found last in before. Words like new note or file are no name. Empty when there is none.
it_is: there already, or to be made now, when order itself asks for a new one.
means: order written out as one full sentence. When it says again, once more, the same, or yes, it is the last order of the person from before that is repeated, with the exact words that are to be written. Otherwise it is order itself, unchanged."""
ABOUT_HIM = """before is what a person and their assistant Jarvis said, question is what the person asks now. about: Jarvis: how they allow, permit, set up or change something for Jarvis himself, such as what he may see or do, also when they only say “it” and he
spoke of having no access, asked for leave or refused something before. a program: how something is done in a program, on a page or in Windows."""
SIZE = """A person gives their assistant an order. said_later: their own words that it shall happen in the background, meanwhile, or while they do something else, copied from order. Empty when they say nothing of that, which is usual.
pieces: what has to be got done, each in two to five words. Things to be looked up count one each, comparing is one, a file or message as the result is one. Adding something to a file, with what has to be looked up for it, is one piece."""
ANSWER = """One of Jarvis's tasks asked a person question. heard is what they say next. it_is: an answer: it says yes or no to question or tells what was asked for. something else: a new order, a question or a remark of its own."""


class Chores:
    def __init__(self, app):
        self.app, self.told, self.coming, self.heard = app, 0., [], ("", None)
        self.jobs = jobs.Jobs(self.changed, self.free, self.context)
        self.flows = flows.Flows(self.start, self.project, lambda: self.on("flows"))
        self.arrivals = Arrivals(self.arrived, lambda: self.on("arrivals"))
        self.flows.begin()
        self.arrivals.start()

    def on(self, key):
        return self.app.prefs.value("brain/" + key, True, type=bool)

    def free(self):
        a = self.app
        return a.running and localai.enabled() and not a.model_busy and not a.onboarding and not (a.capturing or a.transcribing or a.waiting or a.chats.running)       # who speaks comes first

    def context(self):
        known = self.app.brain.call("context", learn=False)
        return dict(name=known["name"], notes=known["notes"][:12], activity=known["activity"])

    def project(self):
        m = self.app.mind
        return next((p["name"] for p in m.projects() if p["id"] == m.now), "") if m.now else ""

    def close(self):
        self.jobs.close()
        self.flows.stop.set()
        self.arrivals.stop.set()

    def forget(self):
        """What was done goes. What they set up themselves, automations and workspaces, stays: it is not memory."""
        self.jobs.clear()
        undo.clear()

    def page(self):
        rows = flows.load()
        return dict(jobs=self.jobs.listed(), flows=[dict(f, told=flows.told(f), next=flows.upcoming(f) if f["on"] else None) for f in rows], kinds={k: dict(name=n, needs=field) for k, (n, field) in flows.WHEN.items()},
                    spaces=[dict(name=w["name"], at=w["at"], windows=[dict(name=x["name"], open=x["open"]) for x in w["windows"]]) for w in workspaces.load()], acts=undo.listed(30), coming=self.coming,
                    projects=[p["name"] for p in self.app.mind.projects()][:30])

    # --- news

    def changed(self, kind, job):
        """Called by the tasks from their own threads."""
        if kind == "changed" and time.monotonic() - self.told < .25:
            threading.Timer(.3, self.send).start()
        else:
            self.send()
        if kind == "asks":
            self.app.signal.emit(lambda: self.speak(job["question"], f"the task “{job['title'][:60]}” asked"))
        if kind == "over":
            if job["state"] != "cancelled":
                self.app.signal.emit(lambda: self.speak(job["result"], f"finished the task: {job['title'][:90]}"))
            if job["state"] == "done":
                row = next((f for f in flows.load() if f["id"] == job["source"]), None)
                if not row or row["when"] != "task":        # one task may start another, but never itself
                    self.flows.happened("task", name=job["title"])

    def send(self):
        self.told = time.monotonic()
        if self.app.running:
            self.app.view.bridge.emit("jobs", self.jobs.listed())

    def speak(self, text, did):
        if not text:
            return
        self.app.told_later(text, did)
        self.app.beside.aloud(text)
        if not self.app.isVisible() and self.app.tray:
            self.app.tray.showMessage("Jarvis", text[:200])

    def arrived(self, kind, data):
        """What the download monitor saw."""
        if kind == "progress":
            self.coming = data
            return self.app.running and self.app.view.bridge.emit("coming", data)
        words = dict(downloaded=("Download finished", data["name"]), installing=("Being installed", data["name"]), installed=("Installed", data["name"]))[kind]
        if self.app.running:
            self.app.view.bridge.emit("say", dict(title=words[0], text=words[1], bad=False))
            if kind != "installing" and not self.app.isVisible() and self.app.tray:
                self.app.signal.emit(lambda: self.app.tray.showMessage(words[0], words[1]))
        if kind in ("downloaded", "installed") and self.on("flows"):
            self.flows.happened(kind, file=data.get("path", ""), name=data["name"])

    def start(self, flow, request):
        self.jobs.add(request, title=flow["name"], source=flow["id"], chat=self.app.thread, own=True)

    # --- what was said

    def small(self, task, data, most=60, **fields):
        return json.loads(conversation.turn(task, data, dict(type="object", additionalProperties=False, required=list(fields), properties=fields), max_tokens=most, temperature=0, slot=3))

    def before(self, text):
        """What was said and done until now, without these very words."""
        said = [dict(who="they" if m["role"] == "user" else "Jarvis", said=m["body"][:300], **({"did": m["facts"]["did"][:200]} if m["facts"].get("did") else {})) for m in self.app.chats.messages(self.app.thread)[-8:]] if self.app.thread else []       # the newest last
        if said and said[-1]["said"][:60] == text[:60]:
            said.pop()
        return said

    def touched(self):
        """The file or folder he had to do with last in this conversation, from what the tools reported. Nothing when the last thing he did was something else."""
        import access
        for m in reversed(self.app.chats.messages(self.app.thread)[-14:] if self.app.thread else []):
            if m["role"] == "user":
                continue
            card = m["facts"].get("card") or {}
            if card.get("type") == "files" and len(card.get("items", [])) == 1:
                return access.pc.shown(Path(card["items"][0]["folder"], card["items"][0]["name"]))
            if did := m["facts"].get("did"):
                found = PLACE.findall(did)
                for place in reversed(found):
                    try:
                        if access.pc.place(place).exists():
                            return place
                    except ValueError:
                        continue
                return ""
        return ""

    def file_meant(self, text):
        """(the order with the real place of the file it is about, that place, the order in full words). The model says what it is called, and where it lies is looked up. Of several the one they had to do with last is meant."""
        import access
        import atlas
        import finder
        said = self.before(text)
        try:
            got = self.small(CALLED, dict(before=said, order=text[:600]), 240, name=TEXT(70), it_is=ONE("there already", "to be made now"), means=TEXT(600, 2))
        except (ValueError, KeyError):
            return text, "", text
        # Only an order that leaves everything open is written out. Any other stays as they said it.
        if len(text.split()) < 6 and got["means"].strip():
            text = got["means"].strip()
        name = got["name"].strip().strip("“”\"'").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        # They name none, so it is the one from just now. That is known and need not be guessed.
        if name.rpartition(".")[0].lower() not in text.lower() or name.lower() not in text.lower() and not name.rpartition(".")[0]:
            if got["it_is"] == "there already" and (place := self.touched()):
                return f"{text}\n(What they mean is {place}, and it is there. Use this path as it stands.)", place, text
        if not name:
            return text, "", text
        rows = [f for f in (finder.called(name) if access.given() else []) if name.lower() in (f["name"].lower(), f["name"].rpartition(".")[0].lower())]
        if not rows:
            return (text if got["it_is"] == "to be made now" else f"{text}\n(They mean the one called {name}. Look for it with find_files.)"), "", text
        if got["it_is"] == "to be made now":
            return f"{text}\n(One of that name is there already: {access.pc.shown(atlas.Path(rows[0]['folder'], rows[0]['name']))}.)", "", text
        talked = json.dumps(said, ensure_ascii=False).replace("\\\\", "/").lower()
        files = [f for f in rows if f["kind"] != "folder"] or rows       # Kefka.md in the folder Kefka: nobody writes into a folder
        best = max(files, key=lambda f: (access.pc.shown(atlas.Path(f["folder"], f["name"])).lower() in talked, f["at"]))
        place = access.pc.shown(atlas.Path(best["folder"], best["name"]))
        return f"{text}\n(What they mean is {place}, and it is there. Use this path as it stands.)", place, text

    def whole(self, text):
        """He works on it later and apart from the conversation, so the order has to stand alone."""
        try:
            said = self.before(text)
            if not said:
                return text
            got = self.small(WHOLE, dict(before=said, order=text[:700]), 300, refers_to=TEXT(90), whole=TEXT(900, 4))
            name = got["refers_to"].strip()
            return got["whole"] + (f" (It is about {name}.)" if name and name.rsplit("/", 1)[-1].lower() not in got["whole"].lower() else "")
        except (ValueError, KeyError, Problem):
            return text

    def about_him(self, text):
        """“How do I allow it” is answered in words. There is nothing on the screen to point at."""
        try:
            return self.small(ABOUT_HIM, dict(before=self.before(text)[-4:], question=text[:300]), 16, about=ONE("Jarvis", "a program"))["about"] == "Jarvis"
        except (ValueError, KeyError):
            return False

    def worth_it(self, text):
        """A single thing is done at once. Only what takes several pieces, or shall not be waited for, becomes a task of its own."""
        try:
            got = self.small(SIZE, dict(order=text[:700]), 120, said_later=TEXT(60), pieces=dict(type="array", minItems=1, maxItems=8, items=TEXT(50, 2)))
            return len(got["said_later"]) > 3 and got["said_later"].lower() in text.lower() or len(got["pieces"]) > 2
        except (ValueError, KeyError):
            return False

    def answers(self, text, take=False):
        """Whether this answers a task that asked. take: then it goes there."""
        job = self.jobs.asking()
        if not job or time.time() - job["changed"] > 1800:
            return False
        try:
            if self.small(ANSWER, dict(question=job["more"].get("question", ""), heard=text[:300]), 14, it_is=ONE("an answer", "something else"))["it_is"] != "an answer":
                return False
        except (ValueError, KeyError):
            return False
        if take:
            self.jobs.answer(job["id"], text)
        return True

    def fresh(self):
        """Whether the last thing he changed is so recent that “undo that” means it."""
        last = undo.listed(1)
        return bool(last) and not last[0]["undone"] and time.time() - last[0]["at"] < 900

    def take_back(self, russian=False):
        done, stays = undo.undo()
        self.send()
        text = ("Вернул, сэр. " if russian else "Taken back, sir. ") if done else ""
        return dict(reply=(text + " ".join(stays)).strip(), follow=False, music=None, did="took back: " + "; ".join(done))

    def meant(self, text):
        """What they want of his own work, or nothing when it is about something else. Asked once for each sentence."""
        if self.heard[0] != text:
            try:
                got = self.small(MANAGE, dict(said=text[:400], tasks=[dict(title=j["title"], state=j["state"]) for j in self.jobs.listed()[:8]], automations=[f["name"] for f in flows.load()][:20], workspaces=[
                    w["name"] for w in workspaces.load()][:20]), name=TEXT(50), they_want=ONE("how far", "pause", "go on", "cancel", "take back", "save workspace", "open workspace", "automation off", "something else"))
            except (ValueError, KeyError):
                return None
            self.heard = (text, got)
        return None if self.heard[1]["they_want"] == "something else" else self.heard[1]

    def handle(self, kind, text, show):
        ru = conversation.script(text) == "Russian"
        say = lambda reply, did="": dict(reply=reply, follow=False, music=None, did=did)
        if kind == "background":
            id = self.jobs.add(self.whole(text), chat=self.app.thread)
            return dict(say("Займусь этим, сэр." if ru else "I am on it, sir.", f"started a task in the background: {text[:120]}"), card=dict(type="job", id=id, title=text[:80]))
        if kind == "automate":
            show("Setting that up")
            f = flows.make(self.whole(text))
            self.send()
            return say(f"Запомнил, сэр: {f['name']}. Найдёте под Tasks." if ru else f"{flows.told(f)}: {f['do'].rstrip('.')}. It is set, sir.", f"set up the automation {f['name']}")
        rows, got = self.jobs.listed()[:8], self.meant(text) or dict(they_want="how far", name="")
        want, name = got["they_want"], got["name"].strip()
        if want == "take back":
            return self.take_back(ru)
        if want == "save workspace":
            space = workspaces.save(name or "Workspace")
            self.send()
            return say(f"Сохранил, сэр: {space['name']}." if ru else f"Saved as {space['name']}, sir: {', '.join(dict.fromkeys(w['name'] for w in space['windows']))}.", f"saved the workspace {space['name']}")
        if want == "open workspace":
            space, came, lost = workspaces.restore(name, show)
            return say((f"{space} снова на месте, сэр." if ru else f"{space} is back, sir.") + ((" Не открылось: " if ru else " These did not open: ") + ", ".join(lost) + "." if lost else ""), f"opened the workspace {space}")
        if want == "automation off":
            found = next((f for f in flows.load() if flows.fits(name, f["name"]) or flows.fits(name, f["do"])), None)
            if not found:
                return say("Такого правила у меня нет, сэр." if ru else "I have no such automation, sir.")
            flows.put(dict(found, on=False))
            self.send()
            return say(f"Выключено, сэр: {found['name']}." if ru else f"{found['name']} is off, sir.", f"switched off {found['name']}")
        job = next((self.jobs.jobs[j["id"]] for j in rows if name and flows.fits(name, j["title"])), None) or self.jobs.latest()
        if not job:
            return say("Сейчас у меня нет задач, сэр." if ru else "I have no task at the moment, sir.")
        if want == "how far":
            steps = job["steps"]
            now = next((s for s in steps if s["state"] == "running"), None)
            if job["state"] in jobs.OVER:
                return say(job["result"] or ("Готово, сэр." if ru else "It is over, sir."))
            ready = sum(s["state"] == "done" for s in steps)
            return say((f"{ready} из {len(steps)} шагов готово, сэр." if ru else f"{ready} of {len(steps)} steps are done, sir.") + (f" {'Сейчас' if ru else 'Now'}: {now['do'][:90]}." if now else "") if steps else "Я ещё планирую, сэр." if ru else "I am still planning it, sir.")
        dict(pause=self.jobs.pause, cancel=self.jobs.cancel).get(want, self.jobs.resume)(job["id"])
        words = dict(pause=("Paused, sir.", "Пауза, сэр."), cancel=("Cancelled, sir.", "Отменил, сэр.")).get(want, ("Going on, sir.", "Продолжаю, сэр."))
        return say(words[ru], f"{want}: {job['title'][:80]}")
