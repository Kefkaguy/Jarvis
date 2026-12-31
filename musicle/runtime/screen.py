"""Jarvis's eyes and hands: looks at the window in front, finds what was named, and uses it.

The local model looks at the picture, so this works in any program, with nothing prepared for a
particular one. Pictures stay in memory on this PC.
"""
import base64
import ctypes as ct
from ctypes import wintypes as wt
import json
import time
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
import apps
import conversation

LONG_SIDE = 1920     # small text in big windows gets lost below this
user, gdi = ct.WinDLL("user32"), ct.WinDLL("gdi32")
for name in ("GetWindowDC", "GetDC"):
    getattr(user, name).restype = wt.HDC
    getattr(user, name).argtypes = [wt.HWND]
user.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
gdi.CreateCompatibleDC.restype = wt.HDC
gdi.CreateCompatibleDC.argtypes = [wt.HDC]
gdi.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi.CreateCompatibleBitmap.argtypes = [wt.HDC, ct.c_int, ct.c_int]
gdi.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi.SelectObject.restype = wt.HGDIOBJ
gdi.SetStretchBltMode.argtypes = [wt.HDC, ct.c_int]
gdi.StretchBlt.argtypes = [wt.HDC] + [ct.c_int] * 4 + [wt.HDC] + [ct.c_int] * 4 + [wt.DWORD]
gdi.BitBlt.argtypes = [wt.HDC] + [ct.c_int] * 4 + [wt.HDC, ct.c_int, ct.c_int, wt.DWORD]
gdi.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ct.c_void_p, ct.c_void_p, wt.UINT]
gdi.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi.DeleteDC.argtypes = [wt.HDC]
user.SwitchToThisWindow.argtypes = [wt.HWND, wt.BOOL]
user.GetForegroundWindow.restype = wt.HWND


def front():
    """(handle, program name) of the topmost real window that is not Jarvis himself."""
    for handle, app in apps.windows():
        if not user.IsIconic(wt.HWND(handle)):
            return handle, app["name"]
    return None, ""


def bounds(handle):
    rect = wt.RECT()
    # The visible frame, without the invisible resize border.
    if ct.WinDLL("dwmapi").DwmGetWindowAttribute(wt.HWND(handle), 9, ct.byref(rect), ct.sizeof(rect)):
        user.GetWindowRect(wt.HWND(handle), ct.byref(rect))
    left, top = user.GetSystemMetrics(76), user.GetSystemMetrics(77)
    right, bottom = left + user.GetSystemMetrics(78), top + user.GetSystemMetrics(79)
    return max(rect.left, left), max(rect.top, top), min(rect.right, right), min(rect.bottom, bottom)


def raise_up(handle):
    if user.IsIconic(wt.HWND(handle)):
        user.ShowWindow(wt.HWND(handle), 9)
    if user.GetForegroundWindow() != handle:
        user.SwitchToThisWindow(handle, True)
        time.sleep(.35)


def picture(handle):
    """The window as an image, and where its top left corner is on the desktop."""
    x1, y1, x2, y2 = bounds(handle)
    width, height = x2 - x1, y2 - y1
    if width < 40 or height < 40:
        raise ValueError("That window is not visible.")

    class Header(ct.Structure):
        _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD),
                    ("kind", wt.DWORD), ("bytes", wt.DWORD), ("xp", wt.LONG), ("yp", wt.LONG),
                    ("used", wt.DWORD), ("important", wt.DWORD)]
    desk = user.GetDC(None)
    memory = gdi.CreateCompatibleDC(desk)
    bitmap = gdi.CreateCompatibleBitmap(desk, width, height)
    try:
        gdi.SelectObject(memory, bitmap)
        gdi.BitBlt(memory, 0, 0, width, height, desk, x1, y1, 0x40CC0020)
        head = Header(ct.sizeof(Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        data = ct.create_string_buffer(width * height * 4)
        gdi.GetDIBits(memory, bitmap, 0, height, data, ct.byref(head), 0)
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, desk)
    return QImage(data.raw, width, height, width * 4, QImage.Format_RGB32).copy(), (x1, y1)


def as_message(image, side=LONG_SIDE):
    if max(image.width(), image.height()) > side:
        image = image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "JPEG", 88)
    code = base64.b64encode(bytes(buffer.data())).decode()
    return dict(type="image_url", image_url=dict(url="data:image/jpeg;base64," + code))


def shows(image, x, y, what):
    """A close look at one spot by the thinking model. The pointing model always points somewhere, even at nothing."""
    close = image.copy(max(0, x - 90), max(0, y - 55), 180, 110)
    seen = json.loads(conversation.chat(
        [dict(role="system", content="Say what is in the middle of this small piece of a program window, and whether it could "
                                     "be what is being looked for. The words may be in another language. A logo or button of "
                                     "something else is not it."),
         dict(role="user", content=[as_message(close), dict(type="text", text="Looking for: " + what)])],
        dict(type="object", additionalProperties=False, required=["shows", "match"], properties=dict(
            shows=dict(type="string", maxLength=40), match=dict(type="boolean"))), max_tokens=40, temperature=0, slot=2))
    return seen["match"]


# --- hands

def mouse(x, y, clicks=1, right=False):
    user.SetCursorPos(int(x), int(y))
    time.sleep(.06)
    down, up = (8, 16) if right else (2, 4)
    for _ in range(clicks):
        user.mouse_event(down, 0, 0, 0, 0)
        time.sleep(.03)
        user.mouse_event(up, 0, 0, 0, 0)
        time.sleep(.06)


class Key(ct.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("extra", ct.c_size_t), ("pad", ct.c_ubyte * 8)]


class Input(ct.Structure):
    _fields_ = [("kind", wt.DWORD), ("key", Key)]


def write(text):
    """Types any alphabet, whatever keyboard layout is on."""
    codes = text.encode("utf-16-le")
    for i in range(0, len(codes), 2):
        code = int.from_bytes(codes[i:i + 2], "little")
        events = (Input * 2)(Input(1, Key(0, code, 4)), Input(1, Key(0, code, 6)))
        user.SendInput(2, events, ct.sizeof(Input))
        time.sleep(.006)


KEYS = dict(enter=[0x0D], escape=[0x1B], tab=[0x09], space=[0x20], backspace=[0x08], delete=[0x2E], up=[0x26],
            down=[0x28], left=[0x25], right=[0x27], page_down=[0x22], page_up=[0x21], home=[0x24], end=[0x23],
            back=[0x12, 0x25], refresh=[0x74], fullscreen=[0x7A], address_bar=[0x11, 0x4C], new_tab=[0x11, 0x54],
            close_tab=[0x11, 0x57], next_tab=[0x11, 0x09], find=[0x11, 0x46], select_all=[0x11, 0x41],
            copy=[0x11, 0x43], paste=[0x11, 0x56], cut=[0x11, 0x58], undo=[0x11, 0x5A], save=[0x11, 0x53])


def press_key(name):
    keys = KEYS[name]
    for key in keys:
        user.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        user.keybd_event(key, 0, 2, 0)


def scroll(steps):
    user.mouse_event(0x800, 0, 0, ct.c_ulong(-120 * steps & 0xFFFFFFFF), 0)


def secret_field():
    """True when the keyboard is in a password box, as Windows itself reports it."""
    try:
        import comtypes
        comtypes.CoInitialize()
        import uiautomation
        uiautomation.SetGlobalSearchTimeout(1)
        focused = uiautomation.GetFocusedControl()
        return bool(focused and focused.Element.CurrentIsPassword)
    except Exception:
        return False


def sounding(handle):
    """True when the program that owns the window is making sound right now, as Windows measures it."""
    try:
        import comtypes
        comtypes.CoInitialize()
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(wt.HWND(handle), ct.byref(pid))
        own = apps.process_path(pid.value).lower()
        meters = [s._ctl.QueryInterface(IAudioMeterInformation) for s in AudioUtilities.GetAllSessions()
                  if s.ProcessId and apps.process_path(s.ProcessId).lower() == own]
        for _ in range(6):
            if any(m.GetPeakValue() > .002 for m in meters):
                return True
            time.sleep(.08)
    except Exception:
        pass
    return False


def fingerprint(image):
    small = image.scaled(96, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_Grayscale8)
    return bytes(small.constBits())[:96 * 64]


def same(one, two):
    """No spot of the window looks different. A small button changing colour counts as a change."""
    return max(abs(a - b) for a, b in zip(one, two)) < 9


def changed(handle, before, limit=1.3):
    """Returns as soon as the window looks different, True, or False when it stays the same."""
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        time.sleep(.04)
        try:
            if not same(fingerprint(picture(handle)[0]), before):
                return True
        except ValueError:
            return True    # the window closed or was replaced
        if not user.IsWindow(wt.HWND(handle)):
            return True
    return False


def settle(handle, limit=1.6):
    """Wait until the window has mostly stopped changing."""
    last, deadline = None, time.monotonic() + limit
    while time.monotonic() < deadline:
        try:
            now = fingerprint(picture(handle)[0])
        except ValueError:
            return
        # A video keeps moving, so most of the window being still is enough.
        if last and sum(abs(a - b) > 6 for a, b in zip(now, last)) < 96 * 64 * .03:
            return
        last = now
        time.sleep(.12)
