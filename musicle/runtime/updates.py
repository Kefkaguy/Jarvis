"""Versions, backups, updates and the way back.

An update is a Jarvis setup file with its .sha256 beside it, from a folder or from an address the owner entered.
There is no built-in update address, because no release server exists yet. Before anything is replaced the app's own
files and all personal data are copied, and any copy can be put back.
"""
from pathlib import Path
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import time
import requests
import components
from assets import HOME, PACKAGED
from rpc import Problem, method

VERSION = "4.10.0"
APP = Path(__file__).resolve().parents[1]
BACKUPS = HOME.parent / "backups"
SOURCE = HOME / "update-source.json"
KEEP = 5
PERSONAL = ("*.sqlite", "model.json", "model-folders.json", "storage.json", "voices/russian.txt", "permissions.json", "components.json", "programs.json", "about-you.json", "habits.json", "names.json", "private.json", "flows.json", "workspaces.json", "backups.json", "rooms.json", "*.sqlite.folders")
NOTES = [
    dict(version="4.10.0", title="Mindspace", items=[
        "3D models are real objects now, out of about 800,000 free ones, and no account is needed. What stood there as a flat window turns into the real thing by itself",
        "A golden galaxy of glass orbs, where each kind of thing has its own form and colour, in five looks",
        "Three spaces: the galaxy, Focus around one thing with all that belongs to it, and a Workspace with a floor to build on",
        "Flying is easier: slow near things and fast far out, Space and Ctrl for up and down, Shift to hurry, the wheel goes where the mouse points, and a map to click on",
        "Jarvis finds your projects, tasks and memories there as well, says so when something is not there, and is on his way in about two seconds",
        "Notes have a type of their own and can have headings, lists and [[names]] that lead to other things",
        "New things gather out of the dust, models arrive as holograms, a reached goal sends a ring through the space. Sound can be switched on under View"]),
    dict(version="4.9.0", title="A galaxy of your own", items=[
        "Galaxy is a space you walk through. Your ideas, goals and thoughts are stars, and so is what Jarvis remembers. Come near and a thing unfolds",
        "Shift A adds ideas, goals, 3D models, pictures, documents, folders, websites, videos, sound, charts, whiteboards, code, timelines, tasks and widgets, right where you look",
        "Move, turn, size, group, duplicate, connect and arrange them. Ctrl Z takes any of it back",
        "Jarvis is at your side there and knows what you have chosen: “make this bigger”, “connect it with my shop”, “show me my idea about…”. That last one works from everywhere",
        "What you put there he knows in every conversation, with its connections",
        "Websites: he reads the page itself instead of a picture of it, goes through several things one after the other, and every number he tells really stood there",
        "He changes nothing on a website that you did not ask for, and hands signing in over to you"]),
    dict(version="4.8.0", title="A place for everything", items=[
        "What he makes for you to use moves to the right side and stays there, with tabs, until you close it",
        "“What is in this folder” looks into the folder. “Find another one” goes on with what he showed you last",
        "An orb on the desktop, a clear panel over it, and a small window, each under Settings, Desktop. Your words appear while you speak",
        "Six themes and your own colour, your own shortcuts, and a start with the core building itself",
        "The command page shows what matters now, or the panels you choose",
        "Memory has a board for your projects and a web of everything he knows",
        "Workspace is a room for 3D things. Charts have nine forms, can be made from a CSV file, and never with invented numbers"]),
    dict(version="4.7.2", title="Cleaner while he works", items=[
        "The live picture no longer hangs over the whole window when a task ends",
        "Work on a file shows one slim line. A window is only shown when he really works in one",
        "“Write…” adds to a file and never replaces what stands in it, unless you say so. “Again” repeats the last thing in the same file",
        "Undo brings back the version that was replaced"]),
    dict(version="4.7.1", title="Inside means inside", items=[
        "“Inside can you write…”, “put it in there” and “rename it” go to the note or file you were just speaking of, and polite questions count as orders",
        "He looks up where that file really is instead of guessing, and never needs its program for it"]),
    dict(version="4.7.0", title="He knows your PC", items=[
        "You choose what he may see: the whole PC or only some folders. For anything else he asks, with Allow once, Always allow and Don't allow",
        "He finds files, folders and archives by any part of their name, also with a typing mistake or the wrong keyboard language, and says so when there is none",
        "“Inside, write…” goes into the file you mean, and things he looks up can go in as well",
        "System has new parts: health, storage, sound and screen, devices and backups",
        "He finds out what slows the PC down, what crashed, what is wrong with the internet, and whether a game would run",
        "Set the sound of each program, the speakers, the brightness and where windows stand, by voice or by hand",
        "Files that exist twice, what may go, loose files put in order, updates of programs, and backups that keep earlier versions"]),
    dict(version="4.6.0", title="He works on his own", items=[
        "Give him something with several parts. He plans the steps, does what can be done at the same time, checks each one and tries another way when it fails",
        "The new Tasks page shows every step. Pause, go on, cancel, or ask how far he is. After a restart he carries on where he stopped",
        "Automations: at a time, when a program opens, a download is finished, a file arrives, you come back, and more, each with conditions. Say it, or build it yourself",
        "Undo takes back what he did with files and folders, a whole task at once, and never anything newer",
        "Workspaces keep which programs are open and where they stand, and bring them back",
        "He notices downloads and installations"]),
    dict(version="4.5.1", title="A memory you can rely on", items=[
        "What he learns shows on the Memory page at once",
        "The project you are on now and the ones you were on lately are kept apart. Ten minutes of something else, and it is no longer the current one",
        "Two projects with the same parts are never mixed up. When it is unclear which one you mean, he asks",
        "Tasks are active, paused, waiting, completed, abandoned or archived. Nothing is hidden because you did not speak of it, and only you give something up",
        "He looks at twelve sides of how you talk, with your own words as proof. It grows over weeks, and what you tell him stands above it",
        "A daily copy of the memory, which takes over if the file is ever damaged"]),
    dict(version="4.5.0", title="He sits beside you", items=[
        "Your own names for him, such as Hey Alfred. He tries each one out with eight voices before it counts",
        "Ask how something is done in any program: he marks the place with a frame and an arrow, waits until you did it and shows the next step",
        "Explain, Guide me or Do it, chosen once under Settings, Screen, or simply by how you ask",
        "Ask about what is on the screen, what you have selected, or your other screen. He marks what he speaks of",
        "Tell me when the download is finished: he keeps an eye on that window, also when another one is in front",
        "Watch along, if you switch it on: he notices when something goes wrong and offers help that fits. Nothing is stored",
        "Programs he keeps out of, chosen by you"]),
    dict(version="4.4.0", title="He knows what you work on", items=[
        "Memory with source and certainty: what you said, what he noticed, until when it holds. Newer things replace older ones, and the older ones stay readable",
        "Projects: found in the folders you allow or named by you, with what was decided, what is unfinished and the files you changed last",
        "Ask where you left off, in any conversation. He remembers earlier talks by meaning",
        "Find files by what they are about, in English and Russian. Your folders appear as particles and light up where something lies",
        "A few sentences about each day, and a manner that fits how you write. All of it can be corrected and deleted under Memory",
        "3D models without the sign of their website, with the name of who made them"]),
    dict(version="4.3.0", title="Real pictures, short answers", items=[
        "Show me a cat brings real pictures into the conversation, from Wikipedia and Openverse, with their source",
        "3D models come from Sketchfab and can be turned, enlarged and flipped through right in the conversation",
        "Short, direct answers. He no longer describes pictures that are not there",
        "Habits: another way to say it counts too, what you taught stays unless you take it back, and when you ask what he does he tells you what is written down or that you have not taught him",
        "Much less memory: speaking and hearing end when they are not needed, models that sleep are closed"]),
    dict(version="4.2.0", title="He learns your habits", items=[
        "Say what he shall do when you say something. He keeps it, asks what differs that day, and fits what he opens to your answer",
        "Habits stand under Memory, where you can change and delete them. What was only true for a day is no longer remembered",
        "Two things in one sentence are both done, also a project inside a program",
        "No school tomorrow takes out just that day, and its time can be filled with something else. Whole months are understood",
        "Drawings, 3D models and small tools also when you speak to him",
        "Particles that turn from one object into the next ask the first questions with him",
        "Much less work for the PC while the window is open"]),
    dict(version="4.1.0", title="He gets to know you", items=[
        "Sixteen questions before he moves in, with 3D models that follow your answers. School or work times go into the calendar",
        "Pictures in two seconds instead of thirty, put together from pieces that people drew, also as schemes with arrows",
        "The live view of his work runs smoothly",
        "He knows his 3D collection, shows it when you ask, and a table can be furniture",
        "The listening, voice and pointing models are standard now. The model he thinks with follows your graphics card"]),
    dict(version="4.0.0", title="Things to use, half the memory", items=[
        "He builds small working tools in the conversation: calculators, quizzes, flash cards, timers, lists to tick, charts and tables",
        "311 things in 3D to turn around, fetched when you look at them and deleted an hour later",
        "Your calendar, music choices and questions appear as cards with buttons",
        "The models rest when nobody needs them and give the graphics card and the memory back. Settings, Performance, Memory",
        "Watch him work: his window, his mouse and his steps, live in the conversation",
        "Tasks with several parts are finished, and delete all the plans for today does just that",
        "A better model for finding buttons, and music can start from scratch"]),
    dict(version="3.2.0", title="Hears your accent", items=["Cohere Transcribe 2.0 listens along and is believed for English with an accent", "Russian, names and clear English stay with Qwen3-ASR"]),
    dict(version="3.1.0", title="Better ears, a calendar and Gmail", items=[
        "A much better listening model that knows the names of your programs, songs and appointments",
        "Misheard orders are repaired before he acts, and yes does what he offered",
        "A real sense of time, a calendar with reminders, a to-do list and day plans, by voice or on the new page",
        "Gmail: ask what is new, let him draft an answer, and send it with a yes"]),
    dict(version="3.0.2", title="No needless searches", items=["Small talk and questions about him or about you are no longer searched on the web", "He knows your music taste right after starting"]),
    dict(version="3.0.1", title="Names and notes when typing", items=["What to call you and things to remember are understood when typed on the command page", "A mood or a question is no longer taken for what you are working on"]),
    dict(version="3.0.0", title="He understands", items=[
        "One conversation everywhere: the command page, the voice and Conversations share it, so yes, do it and the second one are understood",
        "He searches the web, reads the best pages and answers with numbered sources you can open",
        "Pictures are described from what can be seen. A name he cannot read or prove stays open instead of being guessed",
        "He looks at the window in front when you call him, looks up programs he does not know, and notes every few hours what you were doing",
        "He knows genre, mood and energy of the songs in your library and plays from it first",
        "The data export of Spotify or Google can be imported as it comes",
        "He keeps lasting facts you mention. All of it can be seen and removed under Memory, or switched off under Privacy"]),
    dict(version="2.0.3", title="Long conversations", items=["The message box stays in place however long a conversation gets", "Erasing starts on Cancel, so Enter alone cannot erase anything"]),
    dict(version="2.0.2", title="Better conversations", items=["Short, natural replies to small talk", "Typed orders work even while the voice is still starting", "Side panels can be closed, also with Ctrl B"]),
    dict(version="2.0.1", title="Reliable first start", items=["Voice also starts when the PC is slow right after an installation", "Quicker start of installed copies"]),
    dict(version="2.0.0", title="A new Jarvis", items=[
        "A launcher that checks this PC, recommends a model and installs everything with real progress",
        "A new interface with a command centre, conversations, memory, models, music and system pages",
        "Conversations with long written answers, code, files, pictures and search",
        "He starts speaking after the first sentence instead of the last",
        "Models can be found, added, measured, updated and removed in the app",
        "Backups, repair and a way back to an earlier version"]),
    dict(version="0.3.1", title="Musicle with Jarvis", items=["Clearer English pronunciation", "Local model switches", "One setup file for Windows"]),
]


def number(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def copy_database(source, target):
    """SQLite's own copy, which is right even while Jarvis is writing."""
    old, new = sqlite3.connect(source), sqlite3.connect(target)
    try:
        old.backup(new)
    finally:
        old.close()
        new.close()


def back_up(why, app=True):
    name = time.strftime("%Y-%m-%d %H-%M-%S")
    folder, n = BACKUPS / name, 1
    while folder.exists():
        n += 1
        folder = BACKUPS / f"{name} {n}"
    data = folder / "data"
    data.mkdir(parents=True)
    count = 0
    for pattern in PERSONAL:
        for path in HOME.glob(pattern):
            target = data / path.relative_to(HOME)
            target.parent.mkdir(parents=True, exist_ok=True)
            copy_database(path, target) if path.suffix == ".sqlite" else shutil.copy2(path, target)
            count += 1
    if app:
        shutil.copytree(APP, folder / "app", ignore=shutil.ignore_patterns("__pycache__", "node_modules", "tests"))
    components.write(folder / "about.json", dict(version=VERSION, why=why, at=time.time(), files=count, app=app))
    for old in sorted(p for p in BACKUPS.iterdir() if (p / "about.json").exists())[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)
    return folder.name


class Updates:
    def __init__(self, emit, closing=lambda: None):
        """closing() asks a running Jarvis to leave before files are replaced."""
        self.emit, self.closing = emit, closing

    @method
    def about(self):
        rows = []
        for folder in sorted(BACKUPS.iterdir(), reverse=True) if BACKUPS.is_dir() else []:
            try:
                about = json.loads((folder / "about.json").read_text(encoding="utf8"))
            except (OSError, ValueError):
                continue
            rows.append(dict(about, name=folder.name, size=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())))
        try:
            source = json.loads(SOURCE.read_text(encoding="utf8"))["address"]
        except (OSError, ValueError, KeyError):
            source = ""
        return dict(version=VERSION, packaged=PACKAGED, notes=NOTES, backups=rows, source=source)

    @method
    def source(self, address=""):
        address = address.strip()
        if address and not address.startswith("https://"):
            raise Problem("Use an address that starts with https://")
        components.write(SOURCE, dict(address=address)) if address else SOURCE.unlink(missing_ok=True)
        return True

    @method
    def check(self):
        """The address answers with {version, url, sha256, notes}."""
        address = self.about()["source"]
        if not address:
            return dict(state="none")
        r = requests.get(address, timeout=12)
        r.raise_for_status()
        try:
            found = r.json()
            fresh = number(found["version"]) > number(VERSION)
            if not re.fullmatch(r"[0-9a-fA-F]{64}", found["sha256"]) or not found["url"].startswith("https://"):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise Problem("That address does not describe a Jarvis release.")
        return dict(state="new" if fresh else "latest", version=found["version"], url=found["url"], sha256=found["sha256"], notes=str(found.get("notes", ""))[:2000])

    @method
    def back_up(self):
        return back_up("Made by you")

    @method
    def install_file(self, path, sha256=""):
        """Checks a setup file, makes a backup and starts it. Only the owner picks the file."""
        file = Path(path)
        if not file.is_file() or file.suffix.lower() != ".exe":
            raise Problem("Choose a Jarvis setup file.")
        beside = file.with_name(file.name + ".sha256")
        if not sha256:
            if not beside.exists():
                raise Problem("The checksum file is missing.", f"Put {beside.name} next to the setup file.")
            sha256 = beside.read_text(encoding="utf8", errors="replace").split()[0]
        with file.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest().lower() != sha256.lower():
                raise Problem("This setup file is damaged or was changed.", "Get it again from where it came from.")
        name = back_up("Before an update")
        self.closing()
        subprocess.Popen([str(file)], creationflags=subprocess.DETACHED_PROCESS)
        return dict(backup=name)

    @method
    def restore(self, name, app=False):
        """Puts personal data back, and with app=True the program files as well. The present state is saved first."""
        folder = (BACKUPS / name).resolve()
        if folder.parent != BACKUPS.resolve() or not (folder / "about.json").exists():
            raise Problem("That backup is gone.")
        self.closing()
        saved = back_up("Before going back")
        data = folder / "data"
        for path in data.rglob("*"):
            if path.is_file():
                target = HOME / path.relative_to(data)
                target.parent.mkdir(parents=True, exist_ok=True)
                copy_database(path, target) if path.suffix == ".sqlite" else shutil.copy2(path, target)
        if app and (folder / "app").is_dir():
            if not PACKAGED:
                raise Problem("Personal data is back. The program files were left alone.", "This is a developer copy, its files belong to Git.")
            shutil.copytree(folder / "app", APP, dirs_exist_ok=True)
        return dict(backup=saved)
