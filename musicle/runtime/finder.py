"""From "where is that thing about bees I wrote in spring" to a card with the files. What is meant is worked out by the model, what is there by the index."""
import json
import conversation
from atlas import atlas, start_of, usual

WISH = """A person looks for files of their own on this PC. request says which. Write down what to search for and add nothing.
kinds: the kind of file they name: document for a text, letter, table, slides or PDF, picture for a photo, image or screenshot, and so on. any: they name none. A thing the file is about is no kind: a file
about a game, a song or a film is any.
about: one short text with what the file is called or about, as it may stand in its name or inside. Left out are words that only name the kind, such as document or photos, and file, find, my, show and
PC. A name with an ending stays as it is. Empty when only a kind or a time was named: “show my photos” has none.
in_english: about in English when it is in another language, otherwise empty.
time: when it was changed last, if they say so.
like: the full name of a file from request when they want others similar to it, otherwise empty."""
KINDS = ["any", "document", "picture", "video", "audio", "code", "model", "archive", "program"]


def wish(request):
    text = dict(type="string", maxLength=70)
    return json.loads(conversation.turn(WISH, dict(request=request[:500]), dict(type="object", additionalProperties=False, required=["kinds", "about", "in_english", "time", "like"], properties=dict(
        kinds=dict(type="array", minItems=1, maxItems=2, items=dict(type="string", enum=KINDS)), about=text, in_english=text,
        time=dict(type="string", enum=["any", "today", "week", "month", "year"]), like=dict(type="string", maxLength=90))), max_tokens=110, temperature=0, slot=2))


def find(request):
    if not atlas.folders():
        return dict(type="files", title="", allow=usual(), request=request[:500], items=[])
    want = wish(request)
    return look([t for t in (want["about"], want["in_english"]) if t.strip()], [k for k in want["kinds"] if k != "any"], want["time"], like=want["like"])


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
