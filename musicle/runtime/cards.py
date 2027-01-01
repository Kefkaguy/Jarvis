"""Interactive cards in a conversation: sliders with a formula, charts, pictures, questions with buttons, 3D models.

Following the published guidelines of the large assistants: one card for one purpose, shown where words alone are weaker, never more than
needed, and the answer still makes sense without it. The model only fills in data. Everything that moves is drawn by Jarvis' own code,
so a card can neither run anything nor reach the network.
"""
import json
import re
import conversation

KINDS = ["model_3d", "photo", "files", "collection_3d", "tool", "sliders", "chart", "drawing", "questions", "none"]
TEXT = lambda n, least=0: dict(type="string", maxLength=n, minLength=least)
NUM = dict(type="number")


def obj(**fields):
    return dict(type="object", additionalProperties=False, required=list(fields), properties=fields)


def many(item, least, most):
    return dict(type="array", minItems=least, maxItems=most, items=item)


WHEN = """Jarvis can show things right in the conversation. message is what the person said last, conversation came before it. show: which card message asks for, if any.
  model_3d: 3D or model is said about the thing they want to see, or they want to turn it or see it from all sides: an animal, somebody from a game, a building, a planet, a molecule.
  photo: they want to see something, or ask for a picture, photo or image of it, or how it looks, without a word about 3D: real pictures of things in the world, from the internet, never the ones they have themselves. “Show me a cat” is this, and “show
  me a table” too. Right after a 3D model “show me a …” is meant in 3D again.
  files: they look for files, documents, folders, photos or videos of their own, which lie on this PC: by name or a part of it, where one is, by what they are about, from when they are, or ones similar to another. “Find my essay about the war”, “where
  is the invoice from March”, “similar files”. Not when a file shall be opened, changed or sent, or written into.
  drawing: they say draw, paint or sketch, or a scheme with pictures and arrows explains it best, such as how rain is made.
  collection_3d: they ask which 3D models or things there are, or what other ones.
  tool: something to use or play with here: a calculator, converter, quiz, flash cards, a timer to look at, a list to tick off, dice, a counter, or several of these in one. A reminder or an
  alarm is none.
  sliders: how something grows, falls or changes with a quantity they could move, such as compound interest, a loan or a braking distance.
  chart: several known numbers compared, or a development over time.
  questions: “help me choose” and the like, where you must first know two to four things about them.
  none: everything else, and that is most of it. Every question that words answer, such as how old, how many, who, why, what something costs or what to do. Small talk, his name, a sum such as 17 times 23 or five percent of 80. Everything
  to be done on the PC, in a program or in the browser, music, mail, a search. Everything about their own calendar, plans, day, to-do list, reminders and notes, because Jarvis keeps the real ones.
  What is on their screen. A yes or “do it”, unless a card was offered just before."""


def wanted(conversation_before, message):
    """Asked apart from the question what is to be done: a small model decides two things well one after the other, but not in one breath."""
    try:
        return json.loads(conversation.turn(WHEN, dict(conversation=conversation_before, message=message), dict(type="object", additionalProperties=False, required=["show"],
                                            properties=dict(show=dict(type="string", enum=KINDS))), max_tokens=14, temperature=0, slot=6))["show"]
    except (ValueError, KeyError):
        return "none"


ASKS = dict(
    sliders="""Make a small interactive model for the question. variables: one to four things the person can move, with sensible limits and start value. name is one
lowercase letter or short word used in the formulas. results: one to three formulas over these names, with + - * / ^ ( ) and sqrt sin cos tan log ln exp abs
min max pi e. Angles are in radians, so write sin(a*pi/180) for degrees. plot: a curve of one result over one variable, x is the variable's name and y
a formula, or both empty when a curve says nothing. Every name in a formula must be a variable. Units are short. Labels in the language of the question.""",
    chart="""Make a chart of numbers that stand in the answer or are beyond doubt. Never invent numbers. kind: line or area for a development over time, bar to compare, stacked for parts that add up, pie for
parts of a whole with at most six parts, radar for several properties of a few things, heatmap for a table of many numbers, scatter for how two quantities go together, then the first two series are these two and labels name the points. labels and every row of values have the same length. unit is short. In the language of the question.""",
    questions="""Ask the person what you need to know, as a small form with buttons. One to four questions, each with two to six short answers that cover what is likely and
exclude each other, unless several is true. For a quiz the questions test knowledge. title says what it is for. In the language of the question.""")
CHARTS = ["line", "area", "bar", "stacked", "pie", "radar", "heatmap", "scatter"]
SCHEMAS = dict(
    sliders=obj(title=TEXT(60, 2), variables=many(obj(name=dict(type="string", pattern="^[a-z][a-z0-9_]{0,9}$"), label=TEXT(40, 1), min=NUM, max=NUM, value=NUM, unit=TEXT(10)), 1, 4),
                results=many(obj(label=TEXT(40, 1), formula=TEXT(120, 1), unit=TEXT(12)), 1, 3), plot=obj(x=TEXT(12), y=TEXT(120))),
    chart=obj(title=TEXT(70, 2), kind=dict(type="string", enum=CHARTS), labels=many(TEXT(24, 1), 2, 16),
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


def lead(kind, card, russian=False):
    """What he says with a card. The card is the answer, so there is no speech around it, and no model that could invent one."""
    name = ((card or {}).get("title") or (card or {}).get("name") or "").strip()
    name = name[:1].upper() + name[1:] if kind in ("photo", "model_3d") else ""
    if not card:
        return dict(photo="Такой картинки я не нашёл, сэр.", model_3d="Такой модели я не нашёл, сэр.", drawing="Это я нарисовать не могу, сэр.").get(kind, "Не получилось, сэр. Скажите чуть иначе?") if russian else dict(
            photo="I found no picture of that, sir.", model_3d="I found no model of that, sir.", drawing="That one I cannot draw, sir.").get(kind, "That did not work, sir. Could you put it a little differently?")
    if kind == "files":
        if card.get("allow"):
            return "Сначала скажите, в какие папки мне можно смотреть, сэр." if russian else "First tell me which folders I may look into, sir."
        n = len(card["items"])
        if card.get("inside"):
            # Names of the first ones, so that somebody who only listens has an answer as well.
            first, place, folders = ", ".join(i["name"] for i in card["items"][:5]), card["title"], all(i["kind"] == "folder" for i in card["items"])
            if not n:
                return f"В «{place}» такого нет, сэр." if russian else f"There is nothing of that in {place}, sir."
            rest = card["count"] - 5
            if russian:
                return f"В «{place}», сэр: {first}" + (f" и ещё {rest}." if rest > 0 else ".")
            return f"{card['count']} {'folder' if folders else 'thing'}{'s' * (card['count'] > 1)} in {place}, sir: {first}" + (f", and {rest} more." if rest > 0 else ".")
        if card.get("named"):       # a name was given, and it is there or it is not
            name = card["named"]
            if not n:
                return f"С «{name}» в названии я ничего не нашёл, сэр." if russian else f"Nothing with “{name}” in its name, sir."
            if card["close"]:
                return f"Точно так ничего не называется, сэр. Вот самое похожее на «{name}»." if russian else f"Nothing is called exactly that, sir. These come closest to “{name}”."
            first = card["items"][0]
            if n == 1 or first["name"].lower() == name.lower():
                where = first["folder"].replace("\\", " / ") if len(first["folder"]) < 60 else "… / " + " / ".join(first["folder"].split("\\")[-3:])
                return f"{first['name']}, сэр. Лежит здесь: {where}." if russian else f"{first['name']} is in {where}, sir."
            return f"С «{name}» в названии нашлось {n}, сэр." if russian else f"{n} with “{name}” in the name, sir."
        if russian:
            return f"Нашёл, сэр: {n}." if n else "Такого файла я не нашёл, сэр."
        return f"{card['items'][0]['name']}, sir." if n == 1 else f"{n} files, sir. The likeliest first." if n else "I found no such file, sir."
    if kind == "questions":
        return "Сначала пара вопросов, сэр." if russian else "A few questions first, sir."
    if kind == "collection_3d":
        return f"{card['count']} моделей у меня под рукой, сэр. Остальное найду в сети." if russian else f"{card['count']} I keep at hand, sir. Anything else I find on the net."
    if name:
        return f"{name}, сэр." if russian else f"{name}, sir."
    return "Прошу, сэр." if russian else "There you are, sir."


CHANGED = """A person looks at chart and says request. about: this chart: they want it in another form, with fewer rows, or called differently. This is usual, and a few words such as “thicker” or “as a circle” are enough. other numbers: they name
something that is neither a row nor a label of it. form: what it shall be now, the present kind when they do not speak of it. Columns or pillars are bar, a cake is pie. rows: the rows that shall be seen, all of them when they name none.
title: what it is called then, the present one unless they want another."""


def changed(card, request):
    """The chart that is there in another form. Its numbers are never touched, so none can be invented on the way."""
    names = [s["name"] for s in card["series"]]
    got = json.loads(conversation.turn(CHANGED, dict(chart=dict(title=card["title"], kind=card["kind"], rows=names, labels=card["labels"][:12]), request=request[:400]), obj(
        about=dict(type="string", enum=["this chart", "other numbers"]), form=dict(type="string", enum=CHARTS), rows=many(dict(type="string", enum=names), 1, len(names)), title=TEXT(70, 1)), max_tokens=150, temperature=0, slot=2))
    if got["about"] != "this chart":
        return None
    return dict(card, kind=got["form"], title=got["title"], series=[s for s in card["series"] if s["name"] in got["rows"]])


def from_file(question):
    """“A chart of sales.csv”: the numbers stand in the file, so no model has to know them."""
    import finder
    import numbers_
    from atlas import atlas
    if not atlas.kept():
        return None
    for name in re.findall(r"[\w\-]+(?:\.[\w\-]+)*\.(?:csv|tsv)\b", question, re.I):
        rows = [f for f in finder.called(name) if f["match"] != "close"]
        if rows:
            return numbers_.chart(atlas.file(rows[0]["id"]))
    return None


def make(kind, question, answer="", facts=""):
    """The data of one card, or None when nothing useful came out."""
    if kind == "model_3d":
        import finds
        return finds.models(question)
    if kind == "photo":
        import finds
        return finds.photos(question)
    if kind == "files":
        import finder
        return finder.find(question)
    if kind == "chart" and (made := from_file(question)):
        return made
    if kind == "drawing":
        import pictures
        return pictures.draw(question)
    if kind == "collection_3d":
        import models3d
        return dict(type="collection_3d", title="3D collection", count=len(models3d.catalogue()))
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
