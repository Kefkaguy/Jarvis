"""From "where is that thing about bees I wrote in spring" to a card with the files. What is meant is worked out by the model, what is there by the index."""
import json
import os
from pathlib import Path
import conversation
import pc
from atlas import atlas, start_of, usual

WISH = """A person looks for files of their own on this PC. request says which. Write down what to search for and add nothing.
kinds: the kind of thing they name: folder for a folder or directory, archive for a zip, document for a text, letter, table, slides or PDF, picture for a photo, image or screenshot, and so on. any: they name none or say
only file. A thing the file is about is no kind: a file
about a game, a song or a film is any.
called: the name or the part of a name they remember, letter for letter as they wrote it, also when it is only some letters or makes no sense: “a folder, it was like qwe” is qwe, “where is 7.txt” is 7.txt. Only
when they speak of what it is called, or give something that can only be a name. Empty when they describe what it is about.
inside: the name of a folder, when they ask what is in it, which folders or files it has, or for everything in it. “Which folders are in Downloads” is Downloads, “what is in my Maths folder” is Maths. Those of Windows itself in English: Desktop, Documents, Downloads, Pictures, Music, Videos. Empty when one certain thing is
looked for.
about: one short text with what the file is called or about, as it may stand in its name or inside. Left out are words that only name the kind, such as document or photos, and file, find, my, show and
PC. A name with an ending stays as it is. Empty when only a kind or a time was named: “show my photos” has none.
in_english: about in English when it is in another language, otherwise empty.
time: when it was changed last, if they say so.
like: the full name of a file from request when they want others similar to it, otherwise empty."""
KINDS = ["any", "folder", "document", "picture", "video", "audio", "code", "model", "archive", "program"]


def wish(request):
    text = dict(type="string", maxLength=70)
    return json.loads(conversation.turn(WISH, dict(request=request[:500]), dict(type="object", additionalProperties=False, required=["kinds", "called", "inside", "about", "in_english", "time", "like"], properties=dict(
        called=text, inside=text,
        kinds=dict(type="array", minItems=1, maxItems=2, items=dict(type="string", enum=KINDS)), about=text, in_english=text,
        time=dict(type="string", enum=["any", "today", "week", "month", "year"]), like=dict(type="string", maxLength=90))), max_tokens=170, temperature=0, slot=2))


def find(request):
    if not atlas.folders():
        return dict(type="files", title="", allow=usual(), request=request[:500], items=[])
    want = wish(request)
    kinds = [k for k in want["kinds"] if k != "any"]
    if want["inside"].strip() and (place := folder_called(want["inside"])):
        return within(place, kinds)
    name = want["called"].strip(" .\"“”'")
    if name and name.lower() in request.lower():       # only what they really wrote is a name
        return by_name(name, [k for k in want["kinds"] if k != "any"], want["time"])
    return look([t for t in (want["about"], want["in_english"]) if t.strip()], [k for k in want["kinds"] if k != "any"], want["time"], like=want["like"])


ROWS = ("qwertyuiop[]asdfghjkl;'zxcvbnm,.", "йцукенгшщзхъфывапролджэячсмитьбю")


def written(name):
    """The ways a name may have been written: as said, typed with the keyboard in the other language, and in the other alphabet."""
    low = name.lower()
    ways = [low]
    for a, b in (ROWS, ROWS[::-1]):
        if sum(c in a for c in low if c.isalpha()) == sum(c.isalpha() for c in low) > 0:
            ways.append(low.translate(str.maketrans(a, b)) if "." not in low else low.rpartition(".")[0].translate(str.maketrans(a, b)) + "." + low.rpartition(".")[2])
    ways.append(pc.latin(low))
    return list(dict.fromkeys(w for w in ways if w.strip()))


def called(name, kinds=(), time="any", most=40):
    """What has this in its name. Never anything else just to have an answer."""
    ways, exact = written(name), dict(sources=("file",), most=most)
    for some in (dict(kinds=list(kinds), since=int(start_of(time))), {}):       # the kind or the time may be remembered wrongly, the letters come first
        if rows := [f for f in atlas.search(names=ways, **exact, **some)]:
            if rows[0]["match"] != "close" or not some.get("kinds"):
                return rows
    return []


def folder_called(name):
    """The folder that is meant: one of those everybody has, in whatever language Windows shows it, or one that is called so."""
    low = name.strip(" .\"“”'").lower()
    for key in pc.FOLDERS:
        path = pc.known_folder(key)
        if low in (key, path.name.lower(), key.rstrip("s")):
            return path
    import access
    if own := next((p for p in access.given() if p.name.lower() == low), None):      # a place of its own is no entry in the index
        return own
    rows = [r for r in called(low, ["folder"]) if r["kind"] == "folder" and r["match"] != "close"]
    return Path(rows[0]["folder"], rows[0]["name"]) if rows else None


def within(folder, kinds=()):
    """The card of what lies in a folder. Read from the index, so every row can be opened."""
    import access
    if not access.inside(Path(os.path.realpath(folder))):
        return dict(type="files", title=folder.name, allow=usual(), request=f"What is in {folder.name}?", items=[])
    rows = atlas.ask("inside", folder=str(Path(os.path.realpath(folder))), kinds=list(kinds))["found"]
    return dict(type="files", title=folder.name, inside=str(folder), items=[{k: f[k] for k in ("id", "name", "folder", "kind", "size", "at", "match", "text")} for f in rows[:200]], count=len(rows),
                query=dict(about=[], kinds=list(kinds), time="any", like=0, folder=str(folder)))


def by_name(name, kinds=(), time="any"):
    """The card of what is called so. Empty when nothing is."""
    rows = called(name, kinds, time)
    return dict(type="files", title=name, items=[{k: f[k] for k in ("id", "name", "folder", "kind", "size", "at", "match", "text")} for f in rows], named=name, close=bool(rows) and rows[0]["match"] == "close",
                query=dict(about=[name], kinds=[], time="any", like=0, folder=""))


def look(about=(), kinds=(), time="any", folder="", like="", most=40):
    """like: the number or the name of a file."""
    if like and not str(like).isdigit():
        named = next((f for f in atlas.search([str(like)], most=3) if f["name"].lower() == str(like).lower()), None)
        like = named["id"] if named else 0
        about = list(about) or ([] if like else [str(like)])
    about = [] if like else list(about)
    found = atlas.search(about, kinds=list(kinds), since=int(start_of(time)), folder=folder, like=int(like or 0), most=most)
    if not found and (kinds or time != "any") and (about or like):      # the kind or the time was remembered wrongly, which happens
        found = atlas.search(about, folder=folder, like=int(like or 0), most=most)
    return dict(type="files", title=" / ".join(about), items=[{k: f[k] for k in ("id", "name", "folder", "kind", "size", "at", "match", "text")} for f in found],
                query=dict(about=about, kinds=list(kinds), time=time, like=int(like or 0), folder=folder))
