"""Reads a window as text: a numbered list of what can be pressed, in a fraction of a second.

Two sources at once. Windows' own accessibility list knows buttons, links and fields where a program
offers it. Windows' text reader finds the words on everything else, games and launchers included.
Nothing leaves the PC and nothing is kept.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher
import asyncio
import re
import threading
import time
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

KINDS = {50000: "button", 50002: "checkbox", 50003: "list", 50004: "field", 50005: "link", 50007: "item", 50011: "menu",
         50013: "option", 50019: "tab", 50024: "item", 50029: "item", 50031: "button", 50030: "field"}
MOST = 130
RUSSIAN = re.compile("[бгджзийлпфцчшщъыьэюяё]", re.I)   # letters the English reader cannot confuse
_own = threading.local()
_pool = ThreadPoolExecutor(3, thread_name_prefix="reading")


@dataclass
class Item:
    kind: str      # button, link, field, tab, item ... or text
    text: str
    x: int         # middle, in window pixels
    y: int
    w: int
    h: int


# --- words on the picture

def engines():
    if not hasattr(_own, "engines"):
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        found = {}
        for tag in ("en-US", "ru"):
            engine = OcrEngine.try_create_from_language(Language(tag))
            if engine:
                found[tag] = engine
        _own.engines = found or {"user": OcrEngine.try_create_from_user_profile_languages()}
    return _own.engines


def words(image):
    """Text items on a picture, each a run of words that belong together."""
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    grow = min(1.5, 2550 / max(image.width(), image.height()))
    big = image.scaled(int(image.width() * grow), int(image.height() * grow), Qt.IgnoreAspectRatio,
                       Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
    writer = DataWriter()
    writer.write_bytes(bytes(big.constBits()))
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                    big.width(), big.height())

    async def read():
        return await asyncio.gather(*(one(engine) for engine in engines().values()))

    async def one(engine):
        return await engine.recognize_async(bitmap)

    results = []
    for tag, page in zip(engines(), asyncio.run(read())):
        items = []
        for line in page.lines:
            run = []
            for word in line.words:
                box = word.bounding_rect
                # A wide gap separates two buttons on one line.
                if run and box.x - (run[-1][1].x + run[-1][1].width) > 1.1 * max(box.height, run[-1][1].height):
                    items.append(run)
                    run = []
                run.append((word.text, box))
            if run:
                items.append(run)
        results.append((tag, [joined(run, grow) for run in items]))
    if len(results) == 1:
        return results[0][1]
    english, russian = results[0][1], results[1][1]
    cyrillic = [i for i in russian if is_russian(i.text)]
    return cyrillic + [i for i in english if not any(overlap(i, c) for c in cyrillic)]


def is_russian(text):
    """Whether a line really is Russian. The Russian reader makes Cyrillic look-alikes out of small Latin letters, and those come mixed with Latin ones or as scraps of two or three letters."""
    letters = [c for c in text if c.isalpha()]
    own = [c for c in letters if "\u0400" <= c <= "\u04ff"]
    words_ = re.findall(r"[^\W\d_]+", text)
    whole = [w for w in words_ if all("\u0400" <= c <= "\u04ff" for c in w)]
    mixed = [w for w in words_ if w not in whole and any("\u0400" <= c <= "\u04ff" for c in w)]
    if len(RUSSIAN.findall(text)) < max(2, .22 * len(letters)) or len(own) < .6 * len(letters) or len(mixed) > len(whole) / 3:
        return False
    return any(len(w) > 3 for w in whole) or len(words_) <= 2 and len(whole) == len(words_)


def joined(run, grow):
    left = min(b.x for _, b in run)
    top = min(b.y for _, b in run)
    right = max(b.x + b.width for _, b in run)
    bottom = max(b.y + b.height for _, b in run)
    return Item("text", " ".join(t for t, _ in run), int((left + right) / 2 / grow), int((top + bottom) / 2 / grow),
                int((right - left) / grow), int((bottom - top) / grow))


def overlap(a, b):
    return abs(a.x - b.x) < (a.w + b.w) / 2.4 and abs(a.y - b.y) < (a.h + b.h) / 2.4


# --- what the program itself offers

def automation():
    if not hasattr(_own, "auto"):
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as api
        auto = comtypes.client.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=api.IUIAutomation)
        cache = auto.CreateCacheRequest()
        for prop in (30001, 30003, 30005, 30010, 30019):   # box, kind, name, enabled, password
            cache.AddProperty(prop)
        wanted = None
        for kind in KINDS:
            one = auto.CreatePropertyCondition(30003, kind)
            wanted = auto.CreateOrCondition(wanted, one) if wanted else one
        seen = auto.CreateAndCondition(auto.CreatePropertyCondition(30022, False), wanted)
        _own.auto = auto, cache, seen
    return _own.auto


def controls(handle, corner, size):
    auto, cache, seen = automation()
    found = auto.ElementFromHandle(handle).FindAllBuildCache(4, seen, cache)
    items = []
    for i in range(min(found.Length, 900)):
        e = found.GetElement(i)
        box, name = e.CachedBoundingRectangle, (e.CachedName or "").strip()
        kind = "password field" if e.CachedIsPassword else KINDS.get(e.CachedControlType, "text")
        x, y = (box.left + box.right) // 2 - corner[0], (box.top + box.bottom) // 2 - corner[1]
        if (name or "field" in kind) and e.CachedIsEnabled and 0 <= x < size[0] and 0 <= y < size[1]:
            items.append(Item(kind, re.sub(r"\s+", " ", name)[:90], x, y, box.right - box.left, box.bottom - box.top))
    return items


def chosen(handle, longest=3000):
    """What is selected in a window: words in a text, or the things marked in a list, such as files. Empty when nothing is, or the program does not say."""
    auto, _, _ = automation()
    from comtypes.gen import UIAutomationClient as api
    top = auto.ElementFromHandle(handle)
    deadline = time.monotonic() + .9

    def words_of(element):
        pattern = element.GetCurrentPattern(10014)
        if not pattern or element.CurrentIsPassword:
            return ""
        ranges = pattern.QueryInterface(api.IUIAutomationTextPattern).GetSelection()
        return " ".join(ranges.GetElement(i).GetText(longest).strip() for i in range(min(ranges.Length, 8))).strip()

    def marked(element):
        pattern = element.GetCurrentPattern(10001)
        if not pattern:
            return ""
        found = pattern.QueryInterface(api.IUIAutomationSelectionPattern).GetCurrentSelection()
        return ", ".join(filter(None, ((found.GetElement(i).CurrentName or "").strip() for i in range(min(found.Length, 20)))))

    # The one with the keyboard first and what it lies in, then whatever in the window can hold a selection.
    places, walker = [], auto.ControlViewWalker
    try:
        place = auto.GetFocusedElement()
        while place and len(places) < 7:
            places.append(place)
            if auto.CompareElements(place, top):
                break
            place = walker.GetParentElement(place)
        else:
            places = []
        if places and not auto.CompareElements(places[-1], top):
            places = []
    except Exception:
        places = []
    for read_, found in ((words_of, 30040), (marked, 30037)):
        for place in places:
            try:
                if text := read_(place):
                    return text[:longest]
            except Exception:
                pass
        if time.monotonic() > deadline:
            return ""
        try:
            more = top.FindAll(4, auto.CreateAndCondition(auto.CreatePropertyCondition(found, True), auto.CreatePropertyCondition(30022, False)))
        except Exception:
            continue
        for i in range(min(more.Length, 12)):
            if time.monotonic() > deadline:
                break
            try:
                # A list always has one thing marked. That means something only when several are, or nothing else was found.
                if text := read_(more.GetElement(i)):
                    return text[:longest]
            except Exception:
                pass
    return ""


def selected(handle, wait=1.1):
    """The selection, or an empty text when a program takes too long to answer."""
    try:
        return _pool.submit(chosen, handle).result(timeout=wait)
    except Exception:
        return ""


# --- together

def read(handle, image, corner):
    """Everything readable in the window, top to bottom."""
    import page
    web = page.read(handle, 1.5) if handle else None        # a browser, or a program built like one, tells its words itself
    told = [Item("text", text, (b[0] + b[2]) // 2 - corner[0], (b[1] + b[3]) // 2 - corner[1], b[2] - b[0], b[3] - b[1]) for b, text in web.texts] if web and len(web.lines) > 8 else []
    text = _pool.submit((lambda _: [i for i in told if 0 <= i.x < image.width() and 0 <= i.y < image.height()]) if told else words, image)
    offered = _pool.submit(controls, handle, corner, (image.width(), image.height())) if handle else None
    try:
        items = offered.result(timeout=.7) if offered else []
    except Exception:       # a program that does not answer is read by its words alone
        items = []
    kept = []
    for item in sorted(items, key=lambda i: i.w * i.h):
        if not any(k.text == item.text and overlap(k, item) for k in kept):
            kept.append(item)
    try:
        for item in text.result(timeout=3):
            inside = [k for k in kept if k.kind != "text" and abs(item.x - k.x) <= k.w / 2 and abs(item.y - k.y) <= k.h / 2]
            if len(item.text.strip()) > 1 and not any(
                    SequenceMatcher(None, item.text.lower(), k.text.lower()[:len(item.text) + 12]).ratio() > .5 for k in inside):
                kept.append(item)
    except Exception:
        pass
    kept.sort(key=lambda i: (i.y // 14, i.x))
    return kept[:MOST]


def listed(items, longest=64):
    """The numbered lines the model picks from."""
    return "\n".join(f"{n} {'' if i.kind == 'text' else i.kind + ' '}{i.text[:longest] or '(no name)'}"
                     for n, i in enumerate(items, 1))


def warm():
    """The first reading loads the engines. Do that before it is needed."""
    for _ in range(3):
        _pool.submit(lambda: (engines(), automation(), time.sleep(.05)))
