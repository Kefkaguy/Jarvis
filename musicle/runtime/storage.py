"""What takes up the room, what may go, files that are there twice, and folders put in order. Looking is free. What is removed goes to the Recycle Bin, apart
from the two things whose whole point is to free room: the bin itself and what programs left in the folder for temporary files."""
from pathlib import Path
import ctypes as ct
import json
import os
import shutil
import subprocess
import time
import access
import pc
import undo
from atlas import DB, EXE, atlas
from rpc import Problem

OLD = 2 * 86400


def _ask(*words, seconds=300):
    try:
        done = subprocess.run([str(EXE), *map(str, words)], capture_output=True, timeout=seconds, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        return json.loads(done.stdout.decode("utf8"))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Problem("The disk could not be looked through.", "Repair the file search under Models.") from None


def space(drive="C:\\"):
    if drive not in access.drives():
        raise Problem("There is no such disk.")
    found, u = _ask("--space", drive), shutil.disk_usage(drive)
    return dict(found, free=u.free, total=u.total, drive=drive, drives=access.drives(), cleanup=cleanup(found))


def twins():
    if not atlas.kept():
        raise Problem("First tell me which folders I may look into.", "Settings, Permissions.")
    return _ask("--twins", DB)


class Bin(ct.Structure):
    _fields_ = [("size", ct.c_ulong), ("bytes", ct.c_longlong), ("count", ct.c_longlong)]


def binned():
    b = Bin(ct.sizeof(Bin))
    ct.windll.shell32.SHQueryRecycleBinW(None, ct.byref(b))
    return b.bytes, b.count


def temporary():
    """Files in the folder for temporary ones that nobody has written for two days."""
    base, before = Path(os.path.realpath(os.environ.get("TEMP", ""))), time.time() - OLD
    if not base.is_dir() or base.name.lower() not in ("temp", "tmp"):       # somebody has bent it to another place, hands off
        return
    for folder, folders, files in os.walk(base):
        folders[:] = [f for f in folders if not os.path.islink(os.path.join(folder, f)) and not os.path.isjunction(os.path.join(folder, f))] if hasattr(os.path, "isjunction") else [
            f for f in folders if not os.lstat(os.path.join(folder, f)).st_file_attributes & 0x400]
        for name in files:
            path = os.path.join(folder, name)
            try:
                s = os.lstat(path)
            except OSError:
                continue
            if max(s.st_mtime, s.st_ctime) < before and not s.st_file_attributes & 0x400:
                yield path, s.st_size


def cleanup(found):
    """[{id, title, text, size, files}] of what may go, and why."""
    out = []
    size, count = binned()
    if size > 50 << 20:
        out.append(dict(id="bin", title="Recycle Bin", text=f"{count} things you have deleted already", size=size, files=[]))
    if (left := sum(s for _, s in temporary())) > 50 << 20:
        out.append(dict(id="temp", title="Temporary files", text="Left behind by programs and not touched for two days", size=left, files=[]))
    month, year, downloads = time.time() - 60 * 86400, time.time() - 365 * 86400, str(pc.known_folder("downloads")).lower()
    makers = [f for f in found["remade"] if f["at"] < month and f["what"] != "cache"]
    if makers:
        out.append(dict(id="remade", title="Parts of old projects", text="Packages and builds in projects nobody touched for two months. Their tools fetch or make them again", size=sum(f["size"] for f in makers), files=makers[:30]))
    setups = [f for f in found["largest"] if f["path"].lower().startswith(downloads) and f["at"] < month and Path(f["path"]).suffix.lower() in (".exe", ".msi", ".zip", ".7z", ".rar", ".iso")]
    if setups:
        out.append(dict(id="setups", title="Old installers and archives", text="In Downloads for more than two months", size=sum(f["size"] for f in setups), files=setups))
    taken = {f["path"] for f in setups}
    home = str(Path.home()).lower()
    big = [f for f in found["largest"] if f["at"] < year and f["size"] > 300 << 20 and f["path"].lower().startswith(home) and "\\appdata\\" not in f["path"].lower() and f["path"] not in taken]
    if big:
        out.append(dict(id="big", title="Large and not changed for a year", text="Only you know whether you still need them", size=sum(f["size"] for f in big), files=big[:30], look=True))
    return sorted(out, key=lambda c: (c.get("look", False), -c["size"]))


def clean(id, paths=()):
    """One of the suggestions. Returns (how much room, what stayed)."""
    if id == "bin":
        size = binned()[0]
        ct.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        return dict(freed=size - binned()[0], stayed=0)
    if id == "temp":
        freed = stayed = 0
        for path, size in list(temporary()):
            try:
                os.unlink(path)
                freed += size
            except OSError:         # still in use, which is a good reason to leave it
                stayed += 1
        return dict(freed=freed, stayed=stayed)
    freed = stayed = 0
    with undo.batch(0, f"clean {time.time():.3f}"):
        for p in paths:
            path = pc.place(str(p))
            size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else path.stat().st_size if path.exists() else 0
            try:
                gone = "Recycle Bin" in pc.recycle(str(path)) and not path.exists()
            except (OSError, ValueError):
                gone = False
            freed, stayed = freed + size * gone, stayed + (not gone)
    return dict(freed=freed, stayed=stayed)


# --- order in a folder

INTO = dict(document="Documents", picture="Pictures", video="Videos", audio="Audio", archive="Archives", program="Programs", model="3D", code="Code")
KINDS = dict(document="pdf doc docx odt rtf txt md tex epub ppt pptx odp xls xlsx ods csv pages numbers", picture="png jpg jpeg gif webp bmp svg heic tif tiff psd kra ai xcf ico raw dng", video="mp4 mkv mov avi webm wmv m4v aep prproj",
             audio="mp3 wav flac ogg m4a aac opus flp als mid", archive="zip 7z rar gz tar iso", program="exe msi appx msix", model="blend fbx obj glb gltf stl 3mf step rbxl rbxlx rbxm rbxmx",
             code="rs py js ts tsx jsx lua luau c h cpp hpp cs java kt go rb php html css json toml yaml yml xml sql sh ps1 bat ini cfg ipynb")
OF = {e: k for k, names in KINDS.items() for e in names.split()}


def plan(folder):
    """What would go where. Only files that lie loose in this folder, never what is in folders already."""
    folder = pc.place(str(folder))
    if not folder.is_dir():
        raise Problem("There is no such folder.")
    found = {}
    for p in folder.iterdir():
        s = p.lstat()
        if not p.is_file() or s.st_file_attributes & 0x6 or p.name.startswith((".", "~$")) or p.suffix.lower() in (".lnk", ".url", ".crdownload", ".part", ".tmp", ".partial") or time.time() - s.st_mtime < 120:
            continue
        kind = OF.get(p.suffix.lower()[1:])
        if kind:
            found.setdefault(INTO[kind], []).append(p.name)
    return folder, found


def tidy(folder, job=0):
    """Puts the loose files of a folder into folders by kind. One act, taken back as one."""
    folder, found = plan(folder)
    moved = stayed = 0
    with undo.batch(job, f"tidy {time.time():.3f}"):
        for name, files in found.items():
            if not (folder / name).is_dir():
                pc.create_folder(str(folder / name))
            for f in files:
                start, end = folder / f, folder / name / f
                n = 2
                while end.exists():      # never over another one
                    end = folder / name / f"{start.stem} ({n}){start.suffix}"
                    n += 1
                try:
                    shutil.move(start, end)
                    undo.note("moved", f"Moved {pc.shown(start)} to {pc.shown(end)}", path=str(start), to=str(end), state=undo.state(end))
                    moved += 1
                except OSError:
                    stayed += 1
    if not moved and not stayed:
        return f"{pc.shown(folder)} is in order already, nothing lies loose there."
    return f"Put {moved} files of {pc.shown(folder)} into {', '.join(found)}." + (f" {stayed} are in use and stayed." if stayed else "")
