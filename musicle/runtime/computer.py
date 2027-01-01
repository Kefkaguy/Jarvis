"""The PC itself: one place for the window, the voice and the quiet watch that notices crashes, drives and backups that are due."""
import json
import threading
import time
import access
import backups
import conversation
import display
import health
import permissions
import pc
import sounds
import storage
import undo
from rpc import Problem, method

CHECKS = ["performance", "crashes", "network", "devices", "storage", "duplicates", "updates", "hardware", "backups"]
CARE = ["back_up_now", "update_program", "eject_drive", "empty_recycle_bin", "clear_temporary_files"]


def much(n):
    return f"{n / 2**30:.1f} GB" if n >= 2**30 else f"{n / 2**20:.0f} MB"


def report(what):
    """One look at the PC, in facts a sentence can be made of."""
    if what == "performance":
        p = health.performance()
        return " ".join(f"{f['title']}. {f['text']}" for f in p["found"]) + " Most processor: " + ", ".join(f"{r['name']} {r['cpu']} %" for r in p["by_cpu"][:3]) + ". Most memory: " + ", ".join(f"{r['name']} {much(r['memory'])}" for r in p["by_memory"][:3]) + "."
    if what == "crashes":
        rows = health.crashes()
        import atlas
        return "; ".join(f"{r['name']} {atlas.when(r['at'])}: {r['why']}" for r in rows[:6]) + (f" And {len(rows) - 6} more in two weeks." if len(rows) > 6 else "") if rows else "Nothing crashed in the last two weeks."
    if what == "network":
        n = health.network()
        return n["verdict"] + " " + "; ".join(f"{s['title']}: {s['text']}" for s in n["steps"])
    if what == "devices":
        d = health.devices()
        return "; ".join(f"{r['kind']}: {r['name']}" + ("" if r["ok"] else f" (has a problem: {r['problem']})") for r in d["rows"][:24]) + (". Can be pulled out: " + ", ".join(x["letter"] for x in d["drives"]) if d["drives"] else "")
    if what == "storage":
        s = storage.space()
        return f"{much(s['free'])} of {much(s['total'])} are free on {s['drive']}. Largest folders: " + "; ".join(f"{pc.shown(storage.Path(f['path']))} {much(f['size'])}" for f in s["folders"] if f["level"] > 1)[:500] + ". Could go: " + (
            "; ".join(f"{c['title']} {much(c['size'])}" for c in s["cleanup"]) or "nothing worth it") + ". The list is on the System page under Storage."
    if what == "duplicates":
        t = storage.twins()
        return f"{len(t['groups'])} files exist more than once, {much(t['spare'])} could be freed. " + "; ".join(f"{storage.Path(g['files'][0]['path']).name} {len(g['files'])} times" for g in t["groups"][:5]) + ". The list is on the System page under Storage."
    if what == "updates":
        rows = health.updates()
        return f"{len(rows)} programs have an update: " + ", ".join(f"{r['name']} {r['new']}" for r in rows[:12]) if rows else "All programs are up to date."
    if what == "hardware":
        i = health.inside()
        return f"{i['processor']} with {i['cores']} cores, {i['ram']} GB memory, {i['graphics']} with {i['vram']} GB, Windows {i['windows']}, free: " + ", ".join(f"{d} {n} GB" for d, n in i["free"].items())
    rows = backups.listed()
    import atlas
    return "; ".join(f"{b['name']}: {'last ' + atlas.when(b['last']) if b['last'] else 'never made'}, {b['result'] or 'waiting'}" for b in rows) if rows else "No backup is set up. It can be done on the System page under Backups."


LOOK = """A person asks about their own PC. Where is the answer to be found?
performance: it is slow, hot, loud or stutters, or what uses it most. crashes: what broke off, froze, or why the PC went off. network: internet and Wi-Fi. devices: what is connected. storage: room on the disk, what takes it up, what
may be deleted. duplicates: files that exist twice. updates: which programs are old. hardware: what is in the PC, when they name no game or program. backups: when the last one was made. would it run: whether a game or program runs on this PC.
name: the game or program they ask about, in its full official name, otherwise empty."""
SET = """A person wants something set on their PC. now is how it is at this moment. Write down each thing they ask for and nothing else, usually one.
what: volume of one program, mute one program, unmute one program, volume of everything: only when they speak of the PC or the sound as a whole. speakers: where the sound comes from, microphone: what it listens to. brightness: how bright
the screen is. windows: where windows stand.
names: the programs or the device it is about, as written in now where they are there, otherwise as they said it. For windows in the order from left to right. Empty for everything and for brightness.
level: the new number from 0 to 100, for volume and brightness. Without a number a bit means 15 more or less than now, otherwise 30.
how: only for windows, otherwise none. left, right, top, bottom: one window on that half. side_by_side: two beside each other, also when one is to go left and another right. grid: several. back: as they stood before."""
TELL = """You are Jarvis, a composed British butler. Answer question from found, which was measured on their PC just now. One to three short sentences said aloud in language, calling them address once, with the numbers and names that matter, without a greeting. The
likely cause first when something is wrong, and what they can do about it. Only what found says, no lists, no symbols. When it says that nothing certain was found, say just that and guess nothing."""


def answer(question, progress=lambda text: None, stop=lambda: False):
    """Looks in the one right place and says what is there."""
    ru, text = conversation.script(question) == "Russian", lambda most: dict(type="string", maxLength=most)
    ask = lambda task, data, most, **fields: json.loads(conversation.turn(task, data, dict(type="object", additionalProperties=False, required=list(fields), properties=fields), max_tokens=most, temperature=0, slot=2))
    got = ask(LOOK, dict(question=question[:400]), 50, name=text(60), look_at=dict(type="string", enum=[*CHECKS, "would it run"]))
    what = "would it run" if got["look_at"] == "hardware" and got["name"].strip() else got["look_at"]
    try:
        if what == "would it run":
            progress("Checking what it needs")
            r = health.can_run(got["name"] or question, progress, stop)
            found = r["verdict"] + " " + "; ".join(f"{level}: " + ", ".join(f"{x['title']} {x['text']}" for x in r[level]) for level in ("minimum", "recommended") if level in r)
        else:
            progress("Checking: " + what)
            found = report(what)
    except Problem as problem:
        found = f"{problem.message} {problem.hint}"
    if stop():
        return None
    said = ask(TELL, dict(question=question[:400], found=found[:3000], language=conversation.script(question), address="сэр" if ru else "sir"), 200, reply=text(500))["reply"]
    return dict(reply=said.strip(), follow=False, music=None, did=f"looked at the PC ({what}): {found[:160]}")


def put(wish, progress=lambda text: None):
    """Sets exactly what was asked for. The model writes it down, and the code does it."""
    ru = conversation.script(wish) == "Russian"
    try:
        now = dict(everything=sounds.whole()["level"], programs={p["name"]: p["level"] for p in sounds.programs()}, speakers=[d["name"] for d in sounds.devices()], microphones=[d["name"] for d in sounds.devices(True)])
    except OSError:
        now = {}
    screens = display.brightness()
    now.update(brightness=screens[0]["level"] if screens else "cannot be set", open_programs=list(dict.fromkeys(a["name"] for _, a in display.apps.windows()))[:14])
    text, kinds = dict(type="string", maxLength=60), ["volume of one program", "mute one program", "unmute one program", "volume of everything", "speakers", "microphone", "brightness", "windows"]
    rows = json.loads(conversation.turn(SET, dict(now=now, request=wish[:400]), dict(type="object", additionalProperties=False, required=["settings"], properties=dict(settings=dict(type="array", minItems=1, maxItems=4, items=dict(
        type="object", additionalProperties=False, required=["what", "names", "level", "how"], properties=dict(what=dict(type="string", enum=kinds), names=dict(type="array", maxItems=4, items=text), level=dict(type="integer", minimum=0, maximum=100),
                                                                                                                    how=dict(type="string", enum=["none", *display.HOW])))))), max_tokens=260, temperature=0, slot=2))["settings"]
    did, lost = [], []
    for r in rows:
        name, what = (r["names"] or [""])[0], r["what"]
        try:
            if what == "windows":
                progress("Arranging windows")
                did.append(display.arrange(r["how"] if r["how"] != "none" else "side_by_side", r["names"]))
            elif what == "brightness":
                progress("Setting the brightness")
                if not display.brightness(r["level"]):
                    raise Problem("This screen cannot be set from the PC, only with its own buttons.")
                did.append(f"brightness {r['level']} percent")
            elif what == "volume of everything":
                did.append(f"volume {sounds.whole(r['level'])['level']} percent")
            elif what in ("speakers", "microphone"):
                did.append(sound(what, name, 0))
            else:
                progress("Sound: " + name)
                did.append(sound({"volume of one program": "program_volume", "mute one program": "program_mute", "unmute one program": "program_unmute"}[what], name, r["level"]))
        except Problem as problem:
            lost.append(f"{problem.message} {problem.hint}".strip())
    return dict(reply=" ".join([("Готово, сэр." if ru else "Done, sir.") if did else ("Не получилось, сэр." if ru else "That did not work, sir."), *lost]), follow=False, music=None, did="; ".join([*did, *lost]))


def care(what, name="", progress=lambda text: None, active=lambda: True):
    if what == "back_up_now":
        rows = backups.load()
        if not rows:
            raise Problem("No backup is set up yet.", "It can be done on the System page under Backups.")
        real = pc.match(name, {b["name"] for b in rows})[0] if name.strip() else None
        return "; ".join(f"{b['name']}: {backups.run(b['id'], progress, active)}" for b in rows if not real or b["name"] == real)
    if what == "update_program":
        return health.update(name)
    if what == "eject_drive":
        drives = health.removable()
        return health.eject(name if any(d["letter"][0] == name.strip().upper()[:1] for d in drives) and len(name.strip()) < 4 else drives[0]["letter"] if len(drives) == 1 else name)
    got = storage.clean("bin" if what == "empty_recycle_bin" else "temp")
    return f"Freed {much(got['freed'])}." + (f" {got['stayed']} files are in use and stayed." if got["stayed"] else "")


def sound(what, name, level):
    if what == "program_volume":
        return f"{sounds.set_program(name, level=level)} is at {level} percent."
    if what in ("program_mute", "program_unmute"):
        return f"{sounds.set_program(name, mute=what == 'program_mute')} is {'muted' if what == 'program_mute' else 'to be heard again'}."
    return f"{'The microphone is' if what == 'microphone' else 'Sound comes from'} {sounds.switch(name, what == 'microphone')} now."


class Computer:
    def __init__(self, emit, notice, happened=lambda kind, **what: None, free=lambda: True):
        """notice(title, text): he says something by himself. free(): nobody is in the middle of something heavy."""
        self.emit, self.notice, self.happened, self.free = emit, notice, happened, free
        self.stop, self.seen, self.drives, self.running, self.looked = threading.Event(), time.time(), None, "", {}

    def start(self):
        threading.Thread(target=self.watch, daemon=True, name="computer").start()

    def close(self):
        self.stop.set()

    def watch(self):
        """Once a minute, and nothing of it is heavy."""
        full = 0.
        while not self.stop.wait(60 if self.drives is not None else 25):
            try:
                now, since = time.time(), self.seen
                self.seen = now
                for c in health.crashes(max(.002, (now - since + 30) / 86400)):
                    if since <= c["at"] and c["kind"] != "pc":
                        self.notice(f"{c['name']} {'crashed' if c['kind'] == 'crash' else 'stopped answering'}", c["why"])
                        self.happened("crashed", program=c["name"])
                drives = {d["letter"] for d in health.removable()}
                if self.drives is not None and drives - self.drives:
                    self.notice("A drive was plugged in", ", ".join(sorted(drives - self.drives)))
                self.drives = drives
                free = storage.shutil.disk_usage("C:\\").free
                if free < 8 << 30 and now - full > 2 * 86400:
                    full = now
                    self.notice("The disk is almost full", f"{much(free)} are left. Under System, Storage you see what may go.")
                for b in backups.load():
                    if backups.due(b) and self.free() and storage.Path(b["target"]).is_dir():
                        self.back_up(b["id"])
            except Exception as problem:
                print("Watch over the PC:", type(problem).__name__, str(problem)[:140])

    def back_up(self, id, by_hand=False):
        row = next((b for b in backups.load() if b["id"] == id), None)
        if not row or self.running:
            return
        self.running = id
        said = [0.]

        def progress(text):
            if time.monotonic() - said[0] > .4:
                said[0] = time.monotonic()
                self.emit("backup", dict(id=id, text=text))
        try:
            text = backups.run(id, progress, lambda: not self.stop.is_set())
            if by_hand or "could not" in text:
                self.notice(f"Backup of {row['name']}", text)
        except Problem as problem:
            self.notice(f"Backup of {row['name']}", problem.message)
        finally:
            self.running = ""
            self.emit("backup", dict(id="", text=""))

    # --- what the page asks

    @method
    def performance(self):
        return health.performance()

    @method
    def crashes(self):
        return health.crashes()

    @method
    def network(self):
        return health.network()

    @method
    def devices(self):
        return dict(health.devices(), inside=health.inside())

    @method
    def eject(self, letter):
        return health.eject(letter)

    @method
    def settings(self, page):
        """A page of Windows' own settings."""
        if page not in ("bluetooth", "connecteddevices", "sound", "display", "network-status", "startupapps", "powersleep", "windowsupdate", "printers"):
            raise Problem("Unknown page")
        import os
        os.startfile("ms-settings:" + page)

    @method
    def updates(self):
        return health.updates()

    @method
    def update(self, id):
        return health.update(id)

    @method
    def can_run(self, name):
        return health.can_run(name)

    @method
    def space(self, drive="C:\\"):
        return storage.space(drive)

    @method
    def twins(self):
        """The list is kept, so that only what was really found twice can be removed from it."""
        self.looked["twins"] = storage.twins()
        return self.looked["twins"]

    @method
    def twins_clean(self, ids):
        """Removes the chosen copies. One of each always stays, whatever was chosen."""
        ids, paths = {int(i) for i in ids}, []
        for g in self.looked.get("twins", {}).get("groups", []):
            chosen = [f for f in g["files"] if f["id"] in ids]
            rest = [f for f in g["files"] if f["id"] not in ids and storage.Path(f["path"]).exists()]
            paths += [f["path"] for f in (chosen if rest else chosen[1:])]
        return storage.clean("twins", paths)

    @method
    def clean(self, id, paths=()):
        if id not in ("bin", "temp", "chosen"):
            raise Problem("Unknown choice")
        return storage.clean(id, paths)

    @method
    def tidy(self, folder, do=False):
        """First what would happen, then it happens."""
        if do:
            return storage.tidy(folder)
        path, found = storage.plan(folder)
        return dict(folder=str(path), groups=[dict(name=n, files=f[:60], count=len(f)) for n, f in found.items()])

    @method
    def sound(self):
        return dict(out=sounds.devices(), into=sounds.devices(True), programs=sounds.programs(), whole=sounds.whole(), screens=display.brightness(), how=[h for h in display.HOW])

    @method
    def sound_set(self, what, id="", level=None, mute=None):
        if what == "program":
            sounds.set_program(id, level, mute)
        elif what == "whole":
            sounds.whole(level, mute)
        else:
            sounds.switch(id, what == "into")
        return dict(out=sounds.devices(), into=sounds.devices(True)) if what in ("out", "into") else True

    @method
    def brightness(self, level, number=0):
        return display.brightness(level, number)

    @method
    def arrange(self, how, names=()):
        return display.arrange(how, names)

    @method
    def backups(self):
        return dict(rows=backups.listed(), running=self.running, drives=access.drives())

    @method
    def backup(self, data=None, id="", how="put"):
        if how == "put":
            backups.put(data)
        elif how == "drop":
            backups.drop(id)
        elif how == "restore":
            return dict(self.backups(), made=backups.restore(id))
        elif how == "run":
            if self.running:
                raise Problem("A backup is running already.")
            threading.Thread(target=self.back_up, args=(id, True), daemon=True).start()
            time.sleep(.15)
        return self.backups()
