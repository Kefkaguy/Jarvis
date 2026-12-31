"""Interactive cards in a conversation: sliders with a formula, charts, drawings, questions with buttons, 3D models.

Following the published guidelines of the large assistants: one card for one purpose, shown where words alone are weaker, never more than
needed, and the answer still makes sense without it. The model only fills in data. Everything that moves is drawn by Jarvis' own code,
so a card can neither run anything nor reach the network.
"""
import json
import re
import conversation

KINDS = ["none", "sliders", "chart", "drawing", "model_3d", "questions", "tool"]
TEXT = lambda n, least=0: dict(type="string", maxLength=n, minLength=least)
NUM = dict(type="number")


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


def many(item, least, most):
    return dict(type="array", minItems=least, maxItems=most, items=item)


WHEN = """show: whether an interactive card belongs to the answer.
  tool: they want something to use or play with here: a calculator, converter, quiz, flash cards, a timer to look at, a list or table to tick off, dice, a counter, a
  dashboard. Always this when they ask for two or more things in one, such as a 3D model and a quiz. A reminder or alarm for later is no tool.
  Planning their day, their own calendar, plans, to-do list, notes, mail and music are never a tool, because Jarvis keeps the real ones: then none, and kind is deed.
  sliders: how a formula, a cost or a quantity changes when something is altered: science, maths, loans, savings, speed. Only when there is a quantity to
  play with, never for one sum with fixed numbers or for instructions.
  chart: several numbers that are known and compared, or a development over time. drawing: a simple picture or scheme explains it better, or they
  ask to draw something flat. model_3d: they want to see one thing, an animal, a building, a planet, a body or a molecule in 3D and nothing else, or ask what it
  looks like in space. questions: they want help choosing, planning or finding out what suits them, and you must first know two to four things.
  none for everything else, and always for small talk and for a question with one short answer."""

ASKS = dict(
    sliders="""Make a small interactive model for the question. variables: one to four things the person can move, with sensible limits and start value. name is one
lowercase letter or short word used in the formulas. results: one to three formulas over these names, with + - * / ^ ( ) and sqrt sin cos tan log ln exp abs
min max pi e. Angles are in radians, so write sin(a*pi/180) for degrees. plot: a curve of one result over one variable, x is the variable's name and y
a formula, or both empty when a curve says nothing. Every name in a formula must be a variable. Units are short. Labels in the language of the question.""",
    chart="""Make a chart of numbers that stand in the answer or are beyond doubt. Never invent numbers. kind: line for a development over time, bar to compare, pie for
parts of a whole with at most six parts. labels and every row of values have the same length. unit is short. In the language of the question.""",
    questions="""Ask the person what you need to know, as a small form with buttons. One to four questions, each with two to six short answers that cover what is likely and
exclude each other, unless several is true. For a quiz the questions test knowledge. title says what it is for. In the language of the question.""")
SCHEMAS = dict(
    sliders=obj(title=TEXT(60, 2), variables=many(obj(name=dict(type="string", pattern="^[a-z][a-z0-9_]{0,9}$"), label=TEXT(40, 1), min=NUM, max=NUM, value=NUM, unit=TEXT(10)), 1, 4),
                results=many(obj(label=TEXT(40, 1), formula=TEXT(120, 1), unit=TEXT(12)), 1, 3), plot=obj(x=TEXT(12), y=TEXT(120))),
    chart=obj(title=TEXT(70, 2), kind=dict(type="string", enum=["line", "bar", "pie"]), labels=many(TEXT(24, 1), 2, 16),
              series=many(obj(name=TEXT(30), values=many(NUM, 2, 16)), 1, 4), unit=TEXT(12)),
    questions=obj(title=TEXT(70, 2), questions=many(obj(ask=TEXT(110, 4), options=many(TEXT(48, 1), 2, 6), several=dict(type="boolean")), 1, 4)))
NAMES = {"sqrt", "sin", "cos", "tan", "log", "ln", "exp", "abs", "min", "max", "pi", "e"}


def formula_ok(text, known):
    return bool(re.fullmatch(r"[\w\s+\-*/^().,]+", text)) and all(w in known or w in NAMES for w in re.findall(r"[a-zA-Z_]\w*", text))


def sound(kind, card):
    """A card that would show nonsense is not shown at all."""
    if kind == "sliders":
        names = {v["name"] for v in card["variables"]}
        card["variables"] = [dict(v, value=min(v["max"], max(v["min"], v["value"]))) for v in card["variables"] if v["max"] > v["min"]]
        card["results"] = [r for r in card["results"] if formula_ok(r["formula"], names)]
        if card["plot"]["x"] not in names or not formula_ok(card["plot"]["y"] or " ", names) or not card["plot"]["y"]:
            card["plot"] = dict(x="", y="")
        return bool(card["variables"] and card["results"]) and len(names) == len(card["variables"])
    if kind == "chart":
        n = len(card["labels"])
        card["series"] = [s for s in card["series"] if len(s["values"]) == n]
        return bool(card["series"]) and (card["kind"] != "pie" or n <= 8 and all(v >= 0 for v in card["series"][0]["values"]) and sum(card["series"][0]["values"]) > 0)
    if kind == "questions":
        for q in card["questions"]:
            q["options"] = list(dict.fromkeys(o.strip() for o in q["options"] if o.strip()))
        card["questions"] = [q for q in card["questions"] if len(q["options"]) > 1]
        return bool(card["questions"])
    return True


DRAW = """You are an illustrator who draws in SVG. Draw what is asked as one complete <svg viewBox="0 0 400 260"> picture on a dark ground (#0a0c0f).
Decide first where each thing stands. Build it from filled shapes with believable proportions, back to front: ground and sky, large bodies, then details. Parts touch
as they do in reality and nothing floats. Use path for organic forms, gradients for depth, and a restrained palette: #58c0ff #eceef0 #a8aeb6 #ffb067 #ff7d6b #7fcf8a
#a48bff and darker shades of them. For a scheme that explains something use clear parts, arrows and short labels, font-size 11, fill #eceef0, that do not overlap.
A picture has no words in it, only a scheme has labels. Twelve to twenty-two elements. No scripts, no links, no images, no comments. Answer with the SVG only."""
TAGS = {"svg", "g", "rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "tspan", "defs", "linearGradient", "radialGradient", "stop", "clipPath"}
MARKS = set("""x y x1 y1 x2 y2 cx cy r rx ry fx fy width height d points fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray stroke-opacity fill-opacity
 fill-rule opacity transform font-size font-weight font-family text-anchor dominant-baseline letter-spacing dx dy offset stop-color stop-opacity gradientUnits gradientTransform
 id clip-path viewBox""".split())


def finished(text):
    """A drawing that was cut at the length limit keeps every shape that was complete."""
    text = text[:text.rfind(">") + 1]
    open_tags = []
    for close, name, alone in re.findall(r"<(/?)([a-zA-Z]+)(?:[^<>]*?)(/?)>", text):
        if close:
            while open_tags and open_tags.pop() != name:
                pass
        elif not alone:
            open_tags.append(name)
    return text + "".join(f"</{name}>" for name in reversed(open_tags))


def clean_svg(text):
    """Only shapes, colours and words survive. Nothing that runs, loads or links."""
    from xml.etree import ElementTree
    found = re.search(r"<svg.*</svg>", text, re.S) or re.search(r"<svg.*", finished(text), re.S)
    if not found:
        return ""
    raw = re.sub(r"<!--.*?-->|<!DOCTYPE.*?>|<\?.*?\?>", "", found[0], flags=re.S)
    raw = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", raw)
    raw = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;)", "&amp;", raw)
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError:
        return ""

    def keep(e):
        for child in list(e):
            if child.tag not in TAGS:
                e.remove(child)
            else:
                keep(child)
        for name, value in list(e.attrib.items()):
            if name not in MARKS or re.search(r"url\((?!#[\w-]+\))|javascript|&|<", value, re.I) or len(value) > 6000:
                del e.attrib[name]
    if root.tag != "svg":
        return ""
    keep(root)
    root.attrib = dict(viewBox="0 0 400 260")
    shapes = sum(1 for e in root.iter() if e.tag not in ("svg", "g", "defs", "stop", "linearGradient", "radialGradient"))
    return ElementTree.tostring(root, encoding="unicode") if shapes >= 3 else ""


def draw(question):
    text = conversation.write(DRAW, "Draw: " + question[:600], max_tokens=1700, temperature=.35)
    svg = clean_svg(text)
    return dict(type="drawing", title="", svg=svg) if svg else None


def make(kind, question, answer="", facts=""):
    """The data of one card, or None when nothing useful came out."""
    if kind == "model_3d":
        import models3d
        return models3d.find(question)
    if kind == "drawing":
        return draw(question)
    if kind == "tool":
        import a2ui
        return a2ui.make(question, facts)
    if kind not in SCHEMAS:
        return None
    text = conversation.turn(ASKS[kind], dict(question=question[:900], answer=answer[:2600], known=facts[:3000]), SCHEMAS[kind],
                             max_tokens=dict(sliders=700, chart=900, questions=600)[kind], temperature=.2, slot=2)
    try:
        card = json.loads(text)
    except ValueError:
        return None
    return dict(card, type=kind) if sound(kind, card) else None
