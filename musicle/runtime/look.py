"""Pictures, answered from evidence. First what can be seen is written down, then names are checked, then the question is answered.

A model that is asked "what is this" in one go names the nearest thing it knows. Here a name only counts when it stands in the
picture, or when something found on the web matches what was seen. Otherwise the honest answer is that it cannot be told.
"""
import json
import re
import conversation

TEXT = lambda n: dict(type="string", maxLength=n)
SEEN = dict(type="object", additionalProperties=False,
            required=["visible_text", "shows", "style", "name", "name_from", "asks_identity", "searches"],
            properties=dict(visible_text=TEXT(300), shows=TEXT(520), style=TEXT(180), name=TEXT(70),
                            name_from=dict(type="string", enum=["written", "logo", "famous_face_or_character", "nothing"]),
                            asks_identity=dict(type="boolean"), searches=dict(type="array", maxItems=2, items=TEXT(90))))
SEE = """Write down what is in the picture. You are collecting evidence, not answering yet.
visible_text: every readable word and number exactly as written, or empty.
shows: what is there: people, characters, objects, what they do, how the picture is built.
style: first the platform, engine, series or art form whose look this is, such as Roblox, Minecraft, LEGO, anime or a photograph, then what gives it
  away, then how sure that is.
name: the exact title of the game, film, product, place or person, only if name_from is true of it. Otherwise empty. Never the closest thing
  you know.
name_from: written when the name can be read in the picture, logo for a logo you recognise, famous_face_or_character when a fictional character
  or landmark is unmistakable, nothing otherwise.
asks_identity: true when question wants to know what, who, which or where from this is.
searches: only if asks_identity and the name is not certain: one or two short web searches that could find it, made of the platform or style,
  the most unusual things shown and the words of a title or sign. Never names of people, nor words from chats, letters, documents or
  programs. Otherwise empty.
Real people are never named from their face. file_name and read_by_windows are extra clues and can be meaningless."""

ANSWER = """The picture was examined before you answer. seen is the evidence.
When they ask what, which or who this is:
- With a name in seen or in a source that describes this very thing: say it, and where it can be read.
- Without one: begin with what kind of thing it is, naming the platform, engine or look that style gives, and say in the same sentence that its
  title does not appear in the picture. A platform or look is not a guess, a title would be. Then two sentences at most: what in the picture
  shows it, and what would settle the rest.
Always:
- Name a title or a maker only from visible_text, a logo or such a source. Looking alike is not enough, and neither is a file name. Do not offer
  titles it might be, not even as examples or when asked again.
- Never invent a developer, a year, rules or a reputation. Real people are described, not named.
- End there. No question whether they want more, no offer to search."""


def describe(message, question, file_name="", written=""):
    """What is seen, as facts. message is the picture as the model takes it."""
    data = dict(question=question, file_name=file_name, read_by_windows=written[:400])
    seen = json.loads(conversation.chat([dict(role="system", content=SEE), dict(role="user", content=[
        message, dict(type="text", text=json.dumps(data, ensure_ascii=False))])], SEEN, max_tokens=420, temperature=0, slot=2))
    return grounded(seen, written)


def grounded(seen, written=""):
    """The model's claim that a name is written there is checked against the words that were read."""
    letters = lambda s: re.sub(r"[\W_]+", "", s.lower())
    there = letters(seen["visible_text"] + written)
    if seen["name_from"] in ("nothing", "") or not seen["name"] or (
            seen["name_from"] == "written" and letters(seen["name"]) not in there):
        seen.update(name="", name_from="nothing")
    return seen


MATCH = """A picture was examined, seen says what it shows. sources come from a web search. Find out whether one of them is about this very thing.
unusual: the two to four things in the picture that few other works of its kind share. Not its platform, its art style, coins or score numbers.
source: the number of the one source that describes those unusual things together as its own content, 0 when none does. Something of the same
  kind, or with one thing in common, is not it.
quote: the sentence of that source which describes them, copied word for word, or empty.
name: the name that source gives it, or empty."""


def matched(seen, question, sources, shown):
    """The one source that really describes it, or None. The quote has to exist, so a match cannot be made up."""
    out = json.loads(conversation.chat([dict(role="system", content=MATCH), dict(role="user", content=json.dumps(dict(
        question=question, seen={k: seen.get(k, "") for k in ("visible_text", "shows", "style")}), ensure_ascii=False) + "\n\nsources:\n" + shown)],
        dict(type="object", additionalProperties=False, required=["unusual", "source", "quote", "name"], properties=dict(
            unusual=dict(type="array", maxItems=4, items=TEXT(50)), source=dict(type="integer", minimum=0, maximum=len(sources)),
            quote=TEXT(260), name=TEXT(60))), max_tokens=230, temperature=0, slot=2))
    hit = next((s for s in sources if s.number == out["source"]), None)
    if not hit or not out["name"]:
        return None
    letters = lambda s: re.sub(r"[\W_]+", "", s.lower())
    page = letters(hit.title + hit.text + hit.snippet)
    stems = lambda s: {w[:4] for w in re.findall(r"\w{4,}", s.lower())}
    told = stems(out["quote"])
    shared = sum(bool(stems(u) & told) for u in out["unusual"])
    real = len(out["quote"]) > 20 and letters(out["quote"])[:60] in page and letters(out["name"]) in page
    return hit if real and shared >= 2 else None


def certain(seen):
    return bool(seen["name"]) or not seen["asks_identity"]


def read_words(image):
    """Windows' own text reader. It cannot imagine words, which makes it a good witness."""
    try:
        import reading
        return " ".join(w.text for w in reading.words(image))[:900]
    except Exception:       # an old Windows without the reader, or an odd picture
        return ""


def evidence(seen, written=""):
    keep = {k: v for k, v in seen.items() if k not in ("asks_identity", "searches") and v}
    if written:
        keep["read_by_windows"] = written[-700:]
    return ANSWER + "\nseen: " + json.dumps(keep, ensure_ascii=False)
