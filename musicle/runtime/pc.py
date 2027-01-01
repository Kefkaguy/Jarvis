"""What Jarvis can do on this PC: programs, files and a few system controls.

Each function returns one plain sentence of fact for the model. Files stay inside the listener's own
folders, deleted and replaced ones go to the Recycle Bin, and nothing here runs a command line.
Confirm is for the few steps agent.py asks about first.
"""
from difflib import SequenceMatcher, get_close_matches
from pathlib import Path
import ctypes as ct
from ctypes import wintypes as wt
import json
import undo
import os
import re
import shutil
import subprocess
import time
import uuid
import apps


class Confirm(Exception):
    """The step needs a yes first. facts describe exactly what would happen."""
    def __init__(self, kind, target):
        super().__init__(kind)
        self.kind, self.target = kind, target


# --- programs

_menu = (0., {})


def start_menu(fresh=900):
    """Every Start menu entry with the identifier Windows itself launches it by."""
    global _menu
    if _menu[1] and time.monotonic() - _menu[0] < fresh:
        return _menu[1]
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
              "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    raw = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True,
                         timeout=25, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    found = {}
    for item in json.loads(raw.decode("utf8") or "[]"):
        name, target = item["Name"].strip(), item["AppID"]
        if not apps.CLUTTER.search(name) and not target.lower().startswith(("http:", "https:")):
            found.setdefault(name, target)
    _menu = time.monotonic(), found
    return found


def match(name, choices):
    """The one real entry meant by name, or None with the closest real names."""
    low = {c.lower(): c for c in choices}
    want = name.strip().lower()
    if want in low:
        return low[want], []
    inside = [c for k, c in low.items() if want and (want in k.split() or k.startswith(want))]
    if len(inside) == 1:
        return inside[0], []
    near = [low[k] for k in get_close_matches(want, low, 4, .6)]
    if near and get_close_matches(want, [near[0].lower()], 1, .84):
        return near[0], []
    return None, list(dict.fromkeys(inside + near))[:6]


LATIN = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", (
    "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh sch  y  e yu ya").split(" ")))


def latin(text):
    return "".join(LATIN.get(c, c) for c in text.lower())


def sounds_like(text, least=.7):
    """Installed programs whose names sound like words that were said, in either alphabet."""
    words = re.findall(r"[a-z0-9]+", latin(text))
    said = {"".join(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)}
    found = []
    for name in start_menu():
        whole = "".join(re.findall(r"[a-z0-9]+", name.lower()))
        score = max((SequenceMatcher(None, w, whole).ratio() for w in said
                     if len(w) > 3 and abs(len(w) - len(whole)) < 4), default=0)
        if score >= least:
            found.append((score, name))
    return [name for _, name in sorted(found, reverse=True)[:4]]


def named_in(text):
    """Installed programs that were really named, give or take a letter."""
    return sounds_like(text, .88)


def windows():
    """[(handle, program entry)] for what is really open."""
    return apps.windows()


def focus(handle):
    user = ct.WinDLL("user32")
    user.SwitchToThisWindow.argtypes = [wt.HWND, wt.BOOL]
    if user.IsIconic(wt.HWND(handle)):
        user.ShowWindow(wt.HWND(handle), 9)
    user.SwitchToThisWindow(handle, True)


def open_app(name, patience=7):
    menu = start_menu()
    found, near = match(name, menu)
    if not found:
        hint = f" Different programs with similar names: {', '.join(near)}." if near else ""
        return f"Nothing called {name} is installed.{hint}"
    before = windows()
    for handle, app in before:
        if app["name"].lower() == found.lower():
            focus(handle)
            return f"{found} was already open and is now in front."
    known = {handle for handle, _ in before}
    target = menu[found]
    os.startfile(target if "://" in target else "shell:AppsFolder\\" + target)
    deadline = time.monotonic() + patience
    while time.monotonic() < deadline:
        time.sleep(.12)
        if any(handle not in known for handle, _ in windows()):
            return f"{found} is open and in front."
    return f"{found} was started. Its window has not appeared yet, large programs and games take a while."


def close_app(name):
    opened = {}
    for handle, app in windows():
        opened.setdefault(app["name"], []).append(handle)
    found, near = match(name, opened)
    if not found:
        return f"{name} is not open. Open now: {', '.join(opened) or 'nothing'}."
    for handle in opened[found]:
        # The same as pressing X, so the program can still ask about unsaved work.
        ct.windll.user32.PostMessageW(wt.HWND(handle), 0x10, 0, 0)
    time.sleep(1.2)
    left = {handle for handle, _ in windows()} & set(opened[found])
    return f"{found} is asking something before it closes." if left else f"{found} is closed."


# --- files

FOLDERS = dict(desktop="B4BFCC3A-DB2C-424C-B029-7FE99A87C641", documents="FDD39AD0-238F-46AF-ADB4-6C85480369C7",
               downloads="374DE290-123F-4565-9164-39C4925E467B", pictures="33E28130-4E1E-4676-835A-98395C3BC3BB",
               music="4BD8D571-6D19-48D3-BE97-422220080E43", videos="18989B1D-99B5-455B-841C-AB7C74E4DDFC")
# Files that run something when opened. Jarvis neither writes nor opens these.
PROGRAMS = set(".exe .com .scr .msi .msix .bat .cmd .ps1 .psm1 .vbs .vbe .js .jse .wsf .wsh .hta .lnk .url .reg "
               ".pif .cpl .jar .dll .sys .inf .application .appref-ms .library-ms .settingcontent-ms".split())


def known_folder(name):
    if name == "home":
        return Path.home()
    guid = (ct.c_byte * 16).from_buffer_copy(uuid.UUID(FOLDERS[name]).bytes_le)
    out = ct.c_wchar_p()
    if ct.windll.shell32.SHGetKnownFolderPath(ct.byref(guid), 0, None, ct.byref(out)):
        return Path.home() / name.title()
    path = Path(out.value)
    ct.windll.ole32.CoTaskMemFree(out)
    return path


def place(text, browse=False):
    """A real path for "desktop/Plans/todo.txt" or "D:/Films", refused outside the listener's folders."""
    text = text.strip().strip('"').replace("\\", "/")
    first, _, rest = text.partition("/")
    if first.lower() in (*FOLDERS, "home"):
        path = known_folder(first.lower()) / rest
    else:
        path = Path(text)
        if not path.is_absolute():
            raise ValueError(f"Start the path with one of: {', '.join(FOLDERS)}, home, or a drive letter.")
    if any(c in str(path)[2:] for c in '<>:"|?*'):
        raise ValueError("That name has characters Windows does not allow.")
    if not path.is_absolute() or path.drive.startswith("\\\\"):
        raise ValueError("Use a local path on this PC.")
    path = Path(os.path.realpath(path))
    # Navigator access to a discovered folder never authorizes reading files or changing that directory.
    # Whether he may look there at all is asked before, in access.py.
    if (browse and not path.drive.startswith("\\\\")
            and ct.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3) and path.is_dir()):
        return path
    home, system = Path(os.path.realpath(Path.home())), Path(os.environ["SystemDrive"] + "/")
    import access
    own = path.is_relative_to(home) or (path.drive and path.drive.lower() != system.drive.lower()
                                        and not str(path).startswith("\\\\")) or access.inside(path) and not access.system(path)
    inner = path.relative_to(home).parts if path.is_relative_to(home) else path.parts[1:]
    if not own or any(p.startswith(".") or p.lower() in ("appdata", "$recycle.bin", "system volume information")
                      for p in inner):
        raise ValueError("That is outside the folders Jarvis may touch.")
    return path


def shown(path):
    """The short way to write a path, the same form the model uses."""
    for name in FOLDERS:
        base = Path(os.path.realpath(known_folder(name)))
        if path.is_relative_to(base):
            return "/".join((name, *path.relative_to(base).parts))
    home = Path(os.path.realpath(Path.home()))
    return "/".join(("home", *path.relative_to(home).parts)) if path.is_relative_to(home) else path.as_posix()


def root(path):
    """Desktop, Documents and the rest are never moved or deleted themselves."""
    fixed = {Path(os.path.realpath(known_folder(n))) for n in (*FOLDERS, "home")}
    return path in fixed or path == Path(path.anchor) or any(f.is_relative_to(path) for f in fixed)


def safe_type(path):
    if path.suffix.lower() in PROGRAMS:
        raise ValueError(f"Jarvis does not write or open {path.suffix} files, because they can run commands.")


def missing(path):
    """What to say when something is not there, with where it might be instead."""
    return f"There is nothing at {shown(path)}. {find_files(path.stem)}"


def list_folder(path):
    folder = place(path, browse=True)
    if not folder.is_dir():
        return f"There is no folder {shown(folder)}."
    items = [p for p in folder.iterdir() if not p.name.startswith((".", "~$")) and p.name.lower() != "desktop.ini"]
    items.sort(key=lambda p: p.lstat().st_mtime, reverse=True)
    lines = [p.name + ("/" if p.is_dir() else "") for p in items[:50]]
    more = f" and {len(items) - 50} more" if len(items) > 50 else ""
    return f"{shown(folder)}, newest first: {'; '.join(lines)}{more}" if lines else f"{shown(folder)} is empty."


def create_folder(path):
    folder = place(path)
    if folder.exists():
        return f"{shown(folder)} already exists."
    folder.mkdir(parents=True)
    undo.note("made", f"Created folder {shown(folder)}", path=str(folder), state=undo.state(folder))
    return f"Created folder {shown(folder)}."


def write_file(path, text):
    """The old version and the new one are one act, so that taking it back brings the old one back."""
    with undo.batch():
        return _write_file(path, text)


def _write_file(path, text):
    file = place(path)
    if not file.suffix:
        file = file.with_suffix(".txt")
    safe_type(file)
    if file.is_dir():
        return f"{shown(file)} is a folder."
    before = file.exists()
    if before:
        kept = recycle(shown(file) if file.is_relative_to(Path(os.path.realpath(Path.home()))) else str(file))
        if file.exists():
            return f"Not written, the old version is in the way. {kept}"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf8")
    undo.note("made", f"Wrote {shown(file)}", path=str(file), state=undo.state(file))
    return f"Wrote {shown(file)}." + (" The old version is in the Recycle Bin." if before else "")


def held(path):
    """What a text file holds now, as far as it matters for not losing it."""
    try:
        file = place(path)
        return file.read_bytes()[:6000].decode("utf8", "replace").strip() if file.is_file() else ""
    except (OSError, ValueError):
        return ""


def add_to_file(path, text):
    file = place(path)
    if not file.is_file():
        return missing(file)
    safe_type(file)
    data = file.read_bytes()
    if b"\0" in data[:2000]:
        return f"{shown(file)} is not a text file."
    with file.open("a", encoding="utf8") as out:
        out.write(("\n" if data and not data.endswith(b"\n") else "") + text + "\n")
    undo.note("added", f"Added to {shown(file)}", path=str(file), length=len(data), state=undo.state(file))
    return f"Added it to {shown(file)}."


def read_file(path):
    file = place(path)
    if not file.is_file():
        return missing(file)
    data = file.read_bytes()[:24000]
    if b"\0" in data[:2000]:
        return f"{shown(file)} is not a text file. It can be opened instead."
    return f"{shown(file)} says:\n" + data.decode("utf8", "replace")[:6000]


def move(source, target, copy=False):
    start, end = place(source), place(target)
    if not start.exists():
        return missing(start)
    if root(start):
        raise ValueError("That folder belongs to Windows and stays where it is.")
    if end.is_dir():
        end /= start.name
    if end.exists():
        return f"{shown(end)} already exists, so nothing was changed."
    if start.is_file() and end.suffix.lower() != start.suffix.lower():
        safe_type(end)
    if end.is_relative_to(start):
        return "A folder cannot go inside itself."
    end.parent.mkdir(parents=True, exist_ok=True)
    if copy:
        (shutil.copytree if start.is_dir() else shutil.copy2)(start, end)
    else:
        shutil.move(start, end)
    undo.note("made" if copy else "moved", f"{'Copied' if copy else 'Moved'} {shown(start)} to {shown(end)}", path=str(end if copy else start), to=str(end), state=undo.state(end))
    return f"{'Copied' if copy else 'Moved'} {shown(start)} to {shown(end)}."


def recycle(path, quiet=False):
    """quiet: he only takes back something of his own, which is no new act."""
    target = place(path)
    if not target.exists():
        return missing(target)
    if root(target):
        raise ValueError("That folder belongs to Windows and cannot be deleted.")

    class Operation(ct.Structure):
        _fields_ = [("hwnd", wt.HWND), ("wFunc", wt.UINT), ("pFrom", wt.LPCWSTR), ("pTo", wt.LPCWSTR),
                    ("fFlags", wt.WORD), ("fAnyOperationsAborted", wt.BOOL), ("hNameMappings", ct.c_void_p),
                    ("lpszProgressTitle", wt.LPCWSTR)]
    names = ct.create_unicode_buffer(str(target) + "\0")
    # Undo allowed, no prompts, but Windows still warns if it cannot use the Recycle Bin.
    job = Operation(None, 3, ct.cast(names, wt.LPCWSTR), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
    failed = ct.windll.shell32.SHFileOperationW(ct.byref(job))
    if failed or job.fAnyOperationsAborted or target.exists():
        return f"{shown(target)} could not be moved to the Recycle Bin."
    if not quiet:
        undo.note("deleted", f"Deleted {shown(target)}", path=str(target))
    return f"{shown(target)} is in the Recycle Bin."


def open_path(path):
    target = place(path, browse=True)
    if not target.exists():
        return missing(target)
    if target.is_file():
        safe_type(target)
    os.startfile(target)
    return f"Opened {shown(target)}."


def find_files(name):
    from file_search import search
    return search(name).describe()


# --- system

def press(*keys):
    user = ct.windll.user32
    for key in keys:
        user.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        user.keybd_event(key, 0, 2, 0)


SYSTEM = ["lock", "screenshot", "show_desktop", "mute", "volume", "sleep", "shut_down", "restart", "cancel_shutdown"]


def system(command, level=0):
    if command == "lock":
        ct.windll.user32.LockWorkStation()
        return "The PC is locked."
    if command == "screenshot":
        press(0x5B, 0x2C)
        return "Took a screenshot. Windows saved it in Pictures, Screenshots."
    if command == "show_desktop":
        press(0x5B, 0x44)
        return "Showing the desktop."
    if command == "mute":
        press(0xAD)
        return "Switched the PC's sound off or back on."
    if command == "volume":
        # Each press is two percent, so go to zero and count up.
        for _ in range(50):
            press(0xAE)
        for _ in range(round(max(0, min(100, level)) / 2)):
            press(0xAF)
        return f"The PC's volume is {level} percent."
    if command == "sleep":
        ct.windll.powrprof.SetSuspendState(0, 0, 0)
        return "Going to sleep."
    if command == "cancel_shutdown":
        subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        return "The shutdown is cancelled."
    subprocess.Popen(["shutdown", "/r" if command == "restart" else "/s", "/t", "30"],
                     creationflags=subprocess.CREATE_NO_WINDOW)
    return "The PC will do that in 30 seconds. Until then they can say cancel."
