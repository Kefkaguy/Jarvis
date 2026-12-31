"""The apps really on this PC: what is installed and what is open right now.

Only program names and paths are read. Window titles are checked for being non-empty and discarded.
"""
from functools import lru_cache
from pathlib import Path
import ctypes as ct
from ctypes import wintypes as wt
import os
import re
import struct
import winreg

# Musicle itself and Windows' own background surfaces are not apps the listener is using.
HIDDEN = {"pythonw", "python", "musicle", "applicationframehost", "shellexperiencehost", "textinputhost",
          "searchhost", "startmenuexperiencehost", "lockapp", "logonui", "systemsettingsbroker"}
# Start menu entries that open documentation or remove something.
CLUTTER = re.compile(r"uninstall|unins\d|readme|help|documentation|website|license|release notes|manual|^about ", re.I)


def shortcut_target(path):
    """The program a .lnk points at, from the documented shell link layout."""
    data = path.read_bytes()
    if len(data) < 78 or data[:4] != b"L\x00\x00\x00":
        return ""
    flags = struct.unpack_from("<I", data, 20)[0]
    at = 76
    if flags & 1:
        at += 2 + struct.unpack_from("<H", data, at)[0]
    if not flags & 2:
        return ""
    info = at
    header, kinds, base = struct.unpack_from("<I I", data, info + 4)[0], struct.unpack_from("<I", data, info + 8)[0], 0
    if not kinds & 1:
        return ""
    if header >= 0x24:
        base = struct.unpack_from("<I", data, info + 28)[0]
        end = info + base
        while data[end:end + 2] != b"\0\0":
            end += 2
        return data[info + base:end].decode("utf-16-le", "ignore")
    base = struct.unpack_from("<I", data, info + 16)[0]
    return data[info + base:data.index(b"\0", info + base)].decode("mbcs", "ignore")


def start_menu():
    found = {}
    for root in (os.environ.get("ProgramData", ""), os.environ.get("APPDATA", "")):
        for link in Path(root, "Microsoft/Windows/Start Menu/Programs").rglob("*.lnk"):
            try:
                target = shortcut_target(link)
            except (OSError, ValueError, struct.error, IndexError):
                continue
            if target.lower().endswith(".exe") and not CLUTTER.search(link.stem + " " + Path(target).stem):
                found.setdefault(target.lower(), dict(name=link.stem, path=target))
    return found


def steam_games():
    """(install folder, game name) for every Steam game."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return []
    libraries = {steam}
    try:
        text = (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf8", errors="ignore")
        libraries |= {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)}
    except OSError:
        pass
    games = []
    for library in libraries:
        for manifest in library.glob("steamapps/appmanifest_*.acf"):
            fields = dict(re.findall(r'"(name|installdir)"\s+"([^"]*)"',
                                     manifest.read_text(encoding="utf8", errors="ignore")))
            name = fields.get("name", "")
            if name and fields.get("installdir") and not re.search(r"redistributable|runtime|proton", name, re.I):
                games.append((str(library / "steamapps/common" / fields["installdir"]).lower() + os.sep, name))
    return games


def description(path):
    """The product's own name for itself, from the exe's version resource."""
    api = ct.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(path, None)
    if not size:
        return ""
    block = ct.create_string_buffer(size)
    if not api.GetFileVersionInfoW(path, 0, size, block):
        return ""
    value, length = ct.c_void_p(), wt.UINT()
    if not api.VerQueryValueW(block, "\\VarFileInfo\\Translation", ct.byref(value), ct.byref(length)) or length.value < 4:
        return ""
    language, page = struct.unpack("<HH", ct.string_at(value, 4))
    query = f"\\StringFileInfo\\{language:04x}{page:04x}\\FileDescription"
    if not api.VerQueryValueW(block, query, ct.byref(value), ct.byref(length)) or not length.value:
        return ""
    return ct.wstring_at(value, length.value).strip("\0 ")


@lru_cache(1)
def catalog():
    return start_menu(), steam_games()


def friendly(path):
    links, games = catalog()
    low = path.lower()
    for folder, name in games:
        if low.startswith(folder):
            return name
    if low in links:
        return links[low]["name"]
    stem = Path(path).stem
    try:
        named = description(path)
    except OSError:
        named = ""
    return named if 1 < len(named) <= 60 else stem


def process_path(pid):
    kernel = ct.WinDLL("kernel32")
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD)]
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buffer = ct.create_unicode_buffer(2048)
        size = wt.DWORD(len(buffer))
        return buffer.value if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ct.byref(size)) else ""
    finally:
        kernel.CloseHandle(handle)


def windows():
    """(handle, app) for every real window, the ones you would see on the taskbar."""
    user, dwm = ct.WinDLL("user32"), ct.WinDLL("dwmapi")
    callback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user.EnumWindows.argtypes = [callback, wt.LPARAM]
    user.EnumChildWindows.argtypes = [wt.HWND, callback, wt.LPARAM]
    user.IsWindowVisible.argtypes = [wt.HWND]
    user.GetWindowTextLengthW.argtypes = [wt.HWND]
    user.GetWindowLongW.argtypes = [wt.HWND, ct.c_int]
    user.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ct.c_int]
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, ct.POINTER(wt.DWORD)]
    dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ct.c_void_p, wt.DWORD]
    seen = []

    def owner(hwnd):
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
        return pid.value

    @callback
    def window(hwnd, _):
        if not user.IsWindowVisible(hwnd) or not user.GetWindowTextLengthW(hwnd):
            return True
        cloaked = wt.DWORD()
        dwm.DwmGetWindowAttribute(hwnd, 14, ct.byref(cloaked), 4)
        kind = ct.create_unicode_buffer(64)
        user.GetClassNameW(hwnd, kind, 64)
        if cloaked.value or user.GetWindowLongW(hwnd, -20) & 0x80 or kind.value == "Progman":
            return True
        pid = owner(hwnd)
        if kind.value == "ApplicationFrameWindow":
            # Store apps live in a child window owned by the real program.
            inner = []

            @callback
            def child(part, _):
                if owner(part) != pid:
                    inner.append(owner(part))
                return True

            user.EnumChildWindows(hwnd, child, 0)
            pid = inner[0] if inner else pid
        seen.append((hwnd, pid))
        return True

    user.EnumWindows(window, 0)
    found = []
    for hwnd, pid in seen:
        path = process_path(pid)
        exe = Path(path).stem.lower()
        if path and exe not in HIDDEN:
            found.append((hwnd, dict(exe=exe, name=friendly(path), path=path)))
    return found


def running():
    """Each open app once."""
    found = {}
    for _, app in windows():
        found.setdefault(app["exe"], app)
    return sorted(found.values(), key=lambda app: app["name"].lower())


@lru_cache(1)
def installed():
    """Start menu programs and Steam games, one entry per program name."""
    links, games = catalog()
    found = {}
    for entry in links.values():
        exe = Path(entry["path"]).stem.lower()
        if exe not in HIDDEN and Path(entry["path"]).exists():
            found.setdefault(exe, dict(exe=exe, name=entry["name"], path=entry["path"]))
    for folder, name in games:
        # A game's exe is unknown until it runs, so it is keyed by name. Brain matches either.
        key = name.lower()
        found.setdefault(key, dict(exe=key, name=name, path=folder))
    return sorted(found.values(), key=lambda app: app["name"].lower())


def names():
    """exe -> display name, for labelling tracked time."""
    known = {app["exe"]: app["name"] for app in installed()}
    known.update({app["exe"]: app["name"] for app in running()})
    return known
