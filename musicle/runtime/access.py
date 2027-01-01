"""Where he may look and change things: the places the owner gave him, and the question with its three answers for every other one. The places are the same
ones the file search reads, so there is one truth and not two."""
from pathlib import Path
import ctypes as ct
import json
import os
import permissions
import pc
from rpc import Problem

# These belong to Windows and to installed programs. Even “everything” does not mean them.
SYSTEM = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information", "recovery", "perflogs", "boot", "efi", "windows.old"}
ANSWERS = dict(en=("Allow once", "Always allow", "Don't allow"), ru=("Разрешить один раз", "Разрешать всегда", "Не разрешать"))


def drives():
    """The disks that are built in or plugged in. No network."""
    bits = ct.windll.kernel32.GetLogicalDrives()
    return [f"{chr(65 + i)}:\\" for i in range(26) if bits >> i & 1 and ct.windll.kernel32.GetDriveTypeW(f"{chr(65 + i)}:\\") in (2, 3)]


def everything():
    from atlas import usual
    return list(dict.fromkeys([u["path"] for u in usual()] + [d for d in drives() if ct.windll.kernel32.GetDriveTypeW(d) == 3]))


def given():
    from atlas import atlas
    return [Path(os.path.realpath(p)) for p in atlas.kept()]


def inside(path, places=None):
    return any(path == p or path.is_relative_to(p) for p in (given() if places is None else places))


def whole():
    return str(Path.home().anchor).lower() in {str(p).lower() for p in given()}


def system(path):
    return len(path.parts) > 1 and path.parts[1].lower() in SYSTEM


def around(path):
    """The place a question is about: Desktop rather than the seventh folder on it, so that one answer is enough."""
    for name in pc.FOLDERS:
        base = Path(os.path.realpath(pc.known_folder(name)))
        if path == base or path.is_relative_to(base):
            return base
    home = Path(os.path.realpath(Path.home()))
    parts = path.relative_to(home).parts if path.is_relative_to(home) else path.parts[1:]
    base = home if path.is_relative_to(home) else Path(path.anchor)
    return base / parts[0] if len(parts) > 1 or parts and path.is_dir() else base


def wanting(step, once=()):
    """The places a step needs and does not have."""
    found = []
    for key in ("path", "source", "target"):
        if not step.get(key):
            continue
        try:
            path = pc.place(step[key], browse=True)
        except ValueError:
            continue        # the tool says itself what is wrong with it
        if not inside(path) and not inside(path, once) and (place := around(path)) not in found:
            found.append(place)
    return found


def allow(places):
    from atlas import atlas
    return atlas.allow(list(dict.fromkeys([*atlas.kept(), *map(str, places)])))


def card(russian=False):
    words = ANSWERS["ru" if russian else "en"]
    return dict(type="questions", title="Можно, сэр?" if russian else "May I, sir?", questions=[dict(ask="", options=list(words), several=False)])


def pressed(text):
    """once, always or no when it is the answer on a button, so that no model has to guess."""
    for words in ANSWERS.values():
        if text.strip() in words:
            return ("once", "always", "no")[words.index(text.strip())]
    return ""


def chosen(answers):
    """What was answered in the first meeting. Nothing there means it was not asked."""
    how = answers.get("access")
    if how == "none":
        from atlas import atlas
        if atlas.kept():
            atlas.allow([])
    if how in ("all", "some"):
        places = everything() if how == "all" else []
        if how == "some":
            for f in answers.get("places") or []:
                try:
                    places.append(str(pc.known_folder(f) if f in pc.FOLDERS else pc.place(f, browse=True)))
                except (ValueError, OSError):
                    continue
        if places:
            from atlas import atlas
            atlas.allow(places)
        permissions.choose("files", "ask" if answers.get("changes") == "ask" else "on")
        permissions.choose("read", "on")
    return bool(how)
