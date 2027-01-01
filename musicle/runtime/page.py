"""A web page the way the browser itself describes it: its address, its headings, its text and everything that can be pressed, also what lies further down.

Chrome, Edge and programs built on them offer this to screen readers. It is exact where reading a picture guesses, it takes a few hundredths of
a second, and things can be pressed through it without the mouse. Nothing is added to the page and nothing leaves the PC.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import re
import time

# What can be pressed or filled in. Everything else is only read.
USED = {50000: "button", 50002: "checkbox", 50003: "list", 50004: "field", 50005: "link", 50011: "menu item", 50013: "option", 50015: "slider", 50019: "tab", 50031: "button", 50007: "item", 50024: "item"}
TEXT, IMAGE, DOCUMENT = 50020, 50006, 50030
PROPS = dict(box=30001, kind=30003, name=30005, enabled=30010, password=30019, off=30022, value=30045, level=30173, toggle=30086, expanded=30070, selected=30079, focusable=30009, can_invoke=30031)
MOST = 6000             # nodes, more than that is a page nobody reads to the end
_one = ThreadPoolExecutor(1, thread_name_prefix="page")       # the parts of a page belong to the thread that read them


@dataclass
class Thing:
    n: int
    kind: str
    text: str
    box: tuple              # left, top, right, bottom on the screen
    off: bool               # not in view at the moment
    element: object = field(repr=False, default=None)
    note: str = ""          # on, chosen, open, or what stands in a field
    url: str = ""           # where a link leads


@dataclass
class Page:
    handle: int
    title: str
    url: str
    things: list
    lines: list             # the page as text, controls with their number in brackets
    texts: list = field(default_factory=list)       # (box, words) of what is only read and in view

    def text(self, part=1, size=9000):
        """One part of the page, cut between two lines."""
        parts = self.parts(size)
        return parts[max(0, min(part, len(parts)) - 1)] if parts else ""

    def parts(self, size=9000):
        out, now, long = [], [], 0
        for line in self.lines:
            if long + len(line) > size and now:
                out.append("\n".join(now))
                now, long = [], 0
            now.append(line)
            long += len(line) + 1
        return out + ["\n".join(now)] if now else out

    def print(self):
        """Changes when something on the page does."""
        return hash((self.url, self.title, tuple(self.lines)))


def _api():
    import reading
    auto, _, _ = reading.automation()
    if not hasattr(_api, "cache"):
        cache = auto.CreateCacheRequest()
        for prop in PROPS.values():
            cache.AddProperty(prop)
        cache.TreeScope = 7       # the thing itself and all below it, in one go
        light = auto.CreateCacheRequest()
        for prop in (PROPS["box"], PROPS["name"], PROPS["value"], PROPS["off"]):
            light.AddProperty(prop)
        _api.cache, _api.light, _api.auto = cache, light, auto
    return _api.auto, _api.cache, _api.light


def _document(handle):
    """The page that fills the window. Small ones beside it, such as a side bar or the frame of an advertisement, are not it."""
    auto, _, light = _api()
    found = auto.ElementFromHandle(handle).FindAllBuildCache(4, auto.CreatePropertyCondition(PROPS["kind"], DOCUMENT), light)
    best, size = None, 0
    for i in range(min(found.Length, 30)):
        e = found.GetElement(i)
        b = e.CachedBoundingRectangle
        area = max(0, b.right - b.left) * max(0, b.bottom - b.top)
        if area > size * 1.05:
            best, size = e, area
    return best, size


def clean(text):
    return re.sub(r"[\s\u200b-\u200f\ufeff\u00ad]+", " ", re.sub("[\ue000-\uf8ff]", "", text or "")).strip()       # letters of their own are pictures of icon fonts


def _walk(top):
    """Every part of the page in the order it is read, as (depth, element, whether there is nothing below it)."""
    out, pile = [], [(0, top)]
    while pile and len(out) < MOST:
        depth, e = pile.pop()
        kids = e.GetCachedChildren()
        out.append((depth, e, not kids or not kids.Length))
        if kids:
            pile += [(depth + 1, kids.GetElement(i)) for i in range(kids.Length - 1, -1, -1)]
    return out


def _read(handle):
    auto, cache, _ = _api()
    doc, size = _document(handle)
    if not doc:
        return None
    url, title = clean(doc.GetCachedPropertyValue(PROPS["value"])), clean(doc.CachedName)
    things, plain, pieces, silent = [], [], [], None        # pieces: (top, bottom, left, text), silent: below this depth everything was said already
    for depth, e, last in _walk(doc.BuildUpdatedCache(cache)):
        if silent is not None and depth > silent[0]:
            said = silent[1]
        else:
            silent, said = None, ""
        kind, name = e.CachedControlType, clean(e.CachedName)
        b = e.CachedBoundingRectangle
        box = (b.left, b.top, b.right, b.bottom)
        if depth == 0:
            continue
        use = USED.get(kind)
        if use == "item" and not (e.GetCachedPropertyValue(PROPS["can_invoke"]) and e.GetCachedPropertyValue(PROPS["focusable"])):
            use = None
        if use and e.CachedIsEnabled:
            secret = bool(e.CachedIsPassword)
            value = "" if secret or use not in ("field", "list", "slider") else clean(e.GetCachedPropertyValue(PROPS["value"]))[:60]
            if not name and not value and use not in ("field", "checkbox", "list"):
                inner = next((clean(k.CachedName) for _, k, _ in _walk(e)[1:8] if clean(k.CachedName)), "")
                if not inner:
                    continue
                name = inner
            if said and name and name in said and use in ("button", "link") and things and things[-1].text == name:
                continue        # the same thing twice, a link around a button
            notes = [f"holds “{value}”"] if value and value != name else []
            if use == "checkbox" and e.GetCachedPropertyValue(PROPS["toggle"]) == 1:
                notes.append("on")
            if use in ("tab", "option") and e.GetCachedPropertyValue(PROPS["selected"]):
                notes.append("chosen")
            if use in ("button", "list", "menu item") and e.GetCachedPropertyValue(PROPS["expanded"]) == 1:
                notes.append("open")
            things.append(Thing(len(things) + 1, "password field" if secret else use, name[:160], box, bool(e.CachedIsOffscreen), e, ", ".join(notes), clean(e.GetCachedPropertyValue(PROPS["value"]))[:600] if use == "link" else ""))
            pieces.append((box, f"[{len(things)}] {things[-1].kind} {name[:160]}{' (' + ', '.join(notes) + ')' if notes else ''}".rstrip(), depth))
            silent = silent or (depth, name + " " + value)
        elif name and (kind in (TEXT, IMAGE) or last) and not (said and name in said):
            level = e.GetCachedPropertyValue(PROPS["level"]) or 0
            level = level - 80050 if isinstance(level, int) and level > 80050 else 0
            pieces.append((box, ("#" * level + " " if level else "picture: " if kind == IMAGE else "") + name[:900], depth))
            if not e.CachedIsOffscreen:
                plain.append((box, name[:200]))
            silent = silent or (depth, name)
    return Page(handle, title, url, things, _lines(pieces), plain)


def _lines(pieces):
    """Things that stand beside each other come onto one line, so that a table stays a table."""
    out, row, last = [], [], None
    for box, text, _ in pieces:
        high, seen = box[3] - box[1], box[2] > box[0] and box[3] > box[1]
        beside = (last and seen and row and box[0] >= last[0] and not text.startswith("#") and high < 90 and last[3] - last[1] < 90
                  and abs((box[1] + box[3]) - (last[1] + last[3])) / 2 < max(9, min(high, last[3] - last[1]) * .5) and sum(map(len, row)) < 420)
        if beside:
            row.append(text)
        else:
            if row:
                out.append(" | ".join(row))
            row = [text]
        last = box if seen else last
    if row:
        out.append(" | ".join(row))
    return [line for n, line in enumerate(out) if n == 0 or line != out[n - 1]]


def read(handle, wait=6):
    """The page in a window, or None when there is none or the program does not describe it."""
    try:
        return _one.submit(_read, handle).result(timeout=wait)
    except Exception:
        return None


def settled(handle, before=None, most=9., quiet=.45):
    """Waits for a page to come and to stand still. before: how it looked, then first something has to change, but not for ever."""
    began, last, since, page = time.monotonic(), None, time.monotonic(), None
    while (gone := time.monotonic() - began) < most:
        now = read(handle)
        mark = now.print() if now else None
        if mark != last:
            last, since, page = mark, time.monotonic(), now
        still = time.monotonic() - since
        fresh = before is None or mark != before
        if page and still >= quiet and (fresh or gone > 2.6) and (len(page.lines) > 6 or gone > 4):
            break
        time.sleep(.12)
    return page


def _press(thing):
    from comtypes.gen import UIAutomationClient as api
    e = thing.element
    if thing.off and (p := e.GetCurrentPattern(10017)):
        p.QueryInterface(api.IUIAutomationScrollItemPattern).ScrollIntoView()
        time.sleep(.15)
    order = [(10010, api.IUIAutomationSelectionItemPattern, "Select")] if thing.kind in ("tab", "option") else []
    order += [(10015, api.IUIAutomationTogglePattern, "Toggle")] if thing.kind == "checkbox" else []
    order += [(10000, api.IUIAutomationInvokePattern, "Invoke"), (10005, api.IUIAutomationExpandCollapsePattern, "Expand"), (10018, api.IUIAutomationLegacyIAccessiblePattern, "DoDefaultAction")]
    for id, pattern, deed in order:
        found = e.GetCurrentPattern(id)
        if not found:
            continue
        try:
            getattr(found.QueryInterface(pattern), deed)()
            return True
        except Exception:
            continue
    return False


def _again(handle, thing):
    """The same control on the page as it is now. Many pages build a field or a button anew the moment it is touched."""
    now = _read(handle) if handle else None
    same = [t for t in now.things if t.text == thing.text and (t.kind == thing.kind or {t.kind, thing.kind} == {"field", "list"})] if now else []
    return min(same, key=lambda t: abs(t.box[0] - thing.box[0]) + abs(t.box[1] - thing.box[1]), default=None)


def press(thing, handle=None):
    """Presses it the way a screen reader does. The mouse of the person stays where it is."""
    def work():
        try:
            if _press(thing):
                return True
        except Exception:
            pass
        fresh = _again(handle, thing)
        return bool(fresh) and _press(fresh)
    try:
        return _one.submit(work).result(timeout=8)
    except Exception:
        return False


def _fill(thing, text, handle):
    from comtypes.gen import UIAutomationClient as api
    try:
        if thing.element.CurrentIsPassword:
            return "secret"
        thing.element.SetFocus()
    except Exception:
        pass
    how = ""
    for wait in (.1, .5, .9):
        time.sleep(wait)
        fresh = _again(handle, thing) or thing
        if fresh.kind == "password field":
            return "secret"
        try:
            e = fresh.element
            if not (found := e.GetCurrentPattern(10002)):
                continue
            how = "focused"
            found.QueryInterface(api.IUIAutomationValuePattern).SetValue(text)
            time.sleep(.2)
            if text[:40].lower() in clean(e.GetCurrentPropertyValue(PROPS["value"])).lower():
                return "done"
        except Exception:
            continue
    return how


def fill(thing, text, handle=None):
    """Writes into a field. "done", "focused" when it has to be typed, "secret" for a password, "" when it cannot be reached."""
    try:
        return _one.submit(_fill, thing, text, handle).result(timeout=9)
    except Exception:
        return ""


def _where(thing):
    b = thing.element.CurrentBoundingRectangle
    return b.left, b.top, b.right, b.bottom


def where(thing):
    """Where it is on the screen now."""
    try:
        return _one.submit(_where, thing).result(timeout=3)
    except Exception:
        return thing.box
