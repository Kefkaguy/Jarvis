"""The sound of this PC: how loud each program is, and out of which device it comes. Spoken to Windows directly, nothing is installed for it."""
from ctypes import HRESULT, POINTER, Structure, Union, byref, c_float, c_int, c_uint, c_ulonglong, c_ushort, c_void_p, c_wchar_p, cast, windll
from ctypes.wintypes import BOOL, DWORD, LPWSTR
import comtypes
from comtypes import COMMETHOD, GUID, IUnknown
import psutil
import apps
import pc
from rpc import Problem


class Value(Structure):
    class Inner(Union):
        _fields_ = [("text", LPWSTR), ("number", c_ulonglong)]
    _fields_ = [("kind", c_ushort), ("a", c_ushort), ("b", c_ushort), ("c", c_ushort), ("value", Inner), ("rest", c_void_p)]


class Key(Structure):
    _fields_ = [("group", GUID), ("number", DWORD)]


def blank(*names):
    """Places in the table that are never called."""
    return [COMMETHOD([], HRESULT, n) for n in names]


class Store(IUnknown):
    _iid_ = GUID("{886d8eeb-8cf2-4446-8d02-cdba1dbdcf99}")
    _methods_ = blank("a", "b") + [COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(Key)), (["in"], POINTER(Value)))]


class Device(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], DWORD), (["in"], c_void_p), (["out"], POINTER(POINTER(IUnknown)))),
                 COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD), (["out"], POINTER(POINTER(Store)))), COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(c_void_p))), COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD)))]


class Devices(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint))), COMMETHOD([], HRESULT, "Item", (["in"], c_uint), (["out"], POINTER(POINTER(Device))))]


class Finder(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int), (["in"], DWORD), (["out"], POINTER(POINTER(Devices)))), COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int), (["in"], c_int), (["out"], POINTER(POINTER(Device))))]


class Session(IUnknown):
    _iid_ = GUID("{bfb7ff88-7239-4fc9-8fa2-07c950be9c6d}")
    _methods_ = [COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int)))] + blank(*"bcdefghi") + blank("j", "k") + [COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD))), COMMETHOD([], HRESULT, "IsSystem")]


class Sessions(IUnknown):
    _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
    _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int))), COMMETHOD([], HRESULT, "GetSession", (["in"], c_int), (["out"], POINTER(POINTER(IUnknown))))]


class Manager(IUnknown):
    _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    _methods_ = blank("a", "b") + [COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(Sessions))))]


class Loudness(IUnknown):
    _iid_ = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
    _methods_ = [COMMETHOD([], HRESULT, "SetMasterVolume", (["in"], c_float), (["in"], c_void_p)), COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float))),
                 COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL), (["in"], c_void_p)), COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL)))]


class Whole(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = blank("a", "b", "c", "d") + [COMMETHOD([], HRESULT, "SetLevel", (["in"], c_float), (["in"], c_void_p)), COMMETHOD([], HRESULT, "e"), COMMETHOD([], HRESULT, "GetLevel", (["out"], POINTER(c_float)))] + blank(*"fghi") + [
        COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL), (["in"], c_void_p)), COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL)))]


class Policy(IUnknown):
    _iid_ = GUID("{f8679f50-850a-41cf-9c72-430f290290c8}")
    _methods_ = blank(*"abcdefghij") + [COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], c_wchar_p), (["in"], c_int))]


NAME = Key(GUID("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)


def finder():
    comtypes.CoInitialize()
    return comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=Finder, clsctx=23)


def identity(device):
    raw = device.GetId()
    text = cast(raw, c_wchar_p).value
    windll.ole32.CoTaskMemFree(c_void_p(raw))
    return text


def called(device):
    value = Value()
    device.OpenPropertyStore(0).GetValue(byref(NAME), byref(value))
    return value.value.text or "Unknown"


def devices(microphones=False):
    """[{id, name, now}] of what can be heard from, or spoken into."""
    f, flow = finder(), int(microphones)
    try:
        now = identity(f.GetDefaultAudioEndpoint(flow, 0))
    except comtypes.COMError:
        now = ""
    found = f.EnumAudioEndpoints(flow, 1)
    return [dict(id=identity(d), name=called(d), now=identity(d) == now) for d in (found.Item(i) for i in range(found.GetCount()))]


def switch(wanted, microphones=False):
    """To the device that is meant. An id of the list or a name."""
    rows = devices(microphones)
    row = next((d for d in rows if d["id"] == wanted), None)
    if not row:
        by = {d["name"]: d for d in rows}
        name, near = pc.match(wanted, by)
        row = by.get(name) if name else next((d for d in rows if wanted.lower() in d["name"].lower()), None)
    if not row:
        raise Problem(f"There is no sound device called {wanted}.", "There are: " + ", ".join(d["name"] for d in rows))
    policy = comtypes.CoCreateInstance(GUID("{870af99c-171d-4f9e-af0d-e63df40c2bc9}"), interface=Policy, clsctx=23)
    for role in range(3):
        policy.SetDefaultEndpoint(row["id"], role)
    return row["name"]


def _sessions():
    manager = finder().GetDefaultAudioEndpoint(0, 0).Activate(byref(Manager._iid_), 23, None).QueryInterface(Manager).GetSessionEnumerator()
    for i in range(manager.GetCount()):
        raw = manager.GetSession(i)
        try:
            control = raw.QueryInterface(Session)
            if control.GetState() == 2:       # its program is gone
                continue
            yield control.GetProcessId(), control.GetState() == 1, raw.QueryInterface(Loudness)
        except comtypes.COMError:
            continue


def _name(pid):
    if not pid:
        return "System sounds"
    try:
        exe = psutil.Process(pid).exe()
        return next((a["name"] for a in apps.running() if a.get("path", "").lower() == exe.lower()), "") or psutil.Process(pid).name().rsplit(".", 1)[0].capitalize()
    except (psutil.Error, OSError):
        return ""


def programs():
    """[{name, level, mute, playing}] of all programs that make sound now or a moment ago."""
    found = {}
    for pid, playing, loud in _sessions():
        name = _name(pid)
        if name:
            row = found.setdefault(name, dict(name=name, level=round(loud.GetMasterVolume() * 100), mute=bool(loud.GetMute()), playing=False))
            row["playing"] |= playing
    return sorted(found.values(), key=lambda r: (not r["playing"], r["name"]))


def set_program(name, level=None, mute=None):
    rows = [(n, loud) for pid, _, loud in _sessions() if (n := _name(pid))]
    real = next((n for n, _ in rows if n == name), None) or pc.match(name, {n for n, _ in rows})[0] or next((n for n, _ in rows if name.lower() in n.lower()), None)
    if not real:
        raise Problem(f"{name} makes no sound at the moment.", "These do: " + (", ".join(dict.fromkeys(n for n, _ in rows)) or "none"))
    for n, loud in rows:
        if n == real:
            if level is not None:
                loud.SetMasterVolume(max(0, min(100, int(level))) / 100, None)
                loud.SetMute(False, None)
            if mute is not None:
                loud.SetMute(bool(mute), None)
    return real


def whole(level=None, mute=None):
    it = finder().GetDefaultAudioEndpoint(0, 0).Activate(byref(Whole._iid_), 23, None).QueryInterface(Whole)
    if level is not None:
        it.SetLevel(max(0, min(100, int(level))) / 100, None)
    if mute is not None:
        it.SetMute(bool(mute), None)
    return dict(level=round(it.GetLevel() * 100), mute=bool(it.GetMute()))
