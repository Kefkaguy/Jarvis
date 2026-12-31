"""Small tools Jarvis builds in a conversation, written in A2UI, Google's open format for interfaces made by a model.

The model writes A2UI Express, a few lines instead of long JSON. This file reads them and makes the messages of A2UI 1.0 (createSurface), which
ui/src/a2ui.tsx draws with Jarvis' own parts. A2UI's basic parts cannot calculate and send every press back to a server. Jarvis therefore has a
catalogue of his own: sums anywhere, values that change at once, and finished parts such as a quiz, a timer or a 3D model. Nothing in it runs code,
loads a picture or opens an address.
"""
import math
import re
import uuid

CATALOGUE = "jarvis:tools/1"
VERSION = "1.0"
# name: (property, type)*. Types: text and number may change, fixed may not, child and children are parts, act is what a press does.
PARTS = {
    "Column": "children:children justify:fixed align:fixed", "Row": "children:children justify:fixed align:fixed", "List": "children:children direction:fixed align:fixed",
    "Card": "child:child", "Tabs": "tabs:tabs", "Divider": "axis:fixed", "Show": "when:value child:child",
    "Text": "text:value variant:fixed", "Number": "label:value value:value unit:value decimals:fixed", "Progress": "label:value value:value max:value",
    "Chart": "kind:fixed labels:value series:series unit:value", "Plot": "formula:curve min:value max:value label:value", "Table": "columns:value rows:value",
    "Slider": "label:value min:fixed max:fixed value:bound steps:fixed", "TextField": "label:value value:bound placeholder:value variant:fixed",
    "CheckBox": "label:value value:bound", "ChoicePicker": "label:value variant:fixed options:options value:bound displayStyle:fixed",
    "Button": "child:child variant:fixed action:act", "Quiz": "questions:value", "FlashCards": "cards:value", "CheckList": "items:value", "TickTable": "rows:value columns:value",
    "Timer": "label:value minutes:value pause:value", "Model3D": "name:fixed",
}
PARTS = {name: [tuple(p.split(":")) for p in spec.split()] for name, spec in PARTS.items()}
ALIVE = {"Slider", "TextField", "CheckBox", "ChoicePicker", "Button", "Quiz", "FlashCards", "CheckList", "TickTable", "Timer", "Model3D", "Tabs"}
ENUMS = {"justify": {"start", "center", "end", "spaceBetween", "spaceAround", "spaceEvenly", "stretch"}, "align": {"start", "center", "end", "stretch"},
         "axis": {"horizontal", "vertical"}, "direction": {"vertical", "horizontal"}, "displayStyle": {"checkbox", "chips"}, "kind": {"line", "bar", "pie"},
         ("Text", "variant"): {"body", "caption", "title"}, ("Button", "variant"): {"default", "primary", "borderless"},
         ("TextField", "variant"): {"shortText", "longText", "number"}, ("ChoicePicker", "variant"): {"mutuallyExclusive", "multipleSelection"}}
CALLS = {"if": 3, "round": 2, "min": 9, "max": 9, "sum": 2, "count": 1, "sqrt": 1, "abs": 1, "sin": 1, "cos": 1, "tan": 1, "log": 1, "ln": 1, "exp": 1, "floor": 1, "ceil": 1,
         "formatNumber": 2, "formatCurrency": 2, "and": 9, "or": 9, "not": 1, "pick": 3, "random": 2, "contains": 2, "clock": 1}
MOST = 90          # parts in one tool

PROMPT = """You build one small interactive tool in A2UI Express. It must work completely by itself, there is no server.

Write statements only, one per line, between <a2ui> and </a2ui>.
First all start values, then root, then the parts root names, and nothing that root does not contain.
$/name = value sets a start value: number, "text", true, [list] or {key: value}. name = Part(...) names a part. root is the whole tool.
Arguments go in the order shown, _ skips one. Parts may stand inside each other.

Sums work wherever a value stands: $/price * $/count, ($/a + $/b) / 2, $/x ^ 2, $/age >= 18, $/a == "x" && !$/done.
Functions: if(test, a, b) round(x, digits) min max sum(list) sqrt abs sin cos tan log ln exp floor ceil random(from, to) contains(list, x) count(list)
clock(hours) writes a time of day, clock(7.5 - 9) is 22:30.
Text takes values: "You save ${round($/a * 12, 2)} € a year".

Layout: Column([parts]) Row([parts]) Card(part) Tabs([{label: "One", child: part}]) Divider() Show(test, part)
Show: Text(text, "title"|"body"|"caption") Number(label, value, unit, digits) Progress(label, value, max) Table(["head"], [["cell"]])
Chart("line"|"bar"|"pie", [labels], [{name: "A", values: [1, $/b * 2]}], unit)  Plot("$/a * x ^ 2", from, to, label) draws a curve over x
Change: Slider(label, min, max, $/value, steps) TextField(label, $/value, placeholder, "shortText"|"number") CheckBox(label, $/value)
ChoicePicker(label, "mutuallyExclusive", [{label: "Metric", value: "m"}], $/value)
Button("words", "primary"|"default", action) for everything that happens at once, such as a roll of dice, a point or a new round.
Actions: set($/count, $/count + 1), several as [set(...), set(...)], say("words") asks Jarvis, only when he has to answer.
Finished parts. A quiz, cards, a list to tick or anything that counts down is always made with them. Nothing else can count time:
Quiz([{question: "", options: ["", ""], answer: "the right option", why: ""}]) keeps score. FlashCards([{front: "", back: ""}]) turns and
leafs by itself. CheckList(["thing"]) things to tick off. TickTable(["Read"], ["Mon", "Tue"]) a box for every row and column, for habits and plans. Timer(label, minutes, pause) has its own buttons for start, stop and
the pause, so no others belong to it and it is never hidden in Show. Model3D("saturn") a 3D model that can be turned.

Example, a loan:
<a2ui>
$/amount = 10000
$/rate = 5
$/years = 5
root = Column([inputs, results, curve])
inputs = Column([Slider("Amount", 1000, 50000, $/amount, 49), Slider("Interest in %", 0.5, 15, $/rate, 29), Slider("Years", 1, 20, $/years, 19)])
monthly = $/amount * ($/rate / 1200) / (1 - (1 + $/rate / 1200) ^ (-12 * $/years))
results = Row([Number("Each month", monthly, "€", 2), Number("Interest in total", monthly * 12 * $/years - $/amount, "€", 0)])
curve = Plot("$/amount * (1 + $/rate / 100) ^ x", 0, 20, "Years without paying")
</a2ui>

Whatever the person may want to change, such as income or prices, gets a Slider or TextField, results get a Number.
Never invent people, names, scores or other data to fill a table. When the request gives none, leave cells to be typed with TextField.
Keep it to what the request needs, usually five to fifteen parts, no heading that repeats the request and nothing that is not used. For two units or two cases
use one ChoicePicker and if(), not two sets of values. Pie charts have one row: [{name: "", values: [$/a, $/b]}]. Every value that is read must be set or
belong to a control. Facts must be right. Labels and all words in the language of the request. Answer with the <a2ui> block only."""

LEAST = {"Slider": 4, "TextField": 2, "CheckBox": 2, "ChoicePicker": 4, "Button": 3, "Number": 2, "Chart": 3, "Plot": 3, "Table": 2, "Progress": 3, "Timer": 2, "Show": 2, "TickTable": 2, "Divider": 0}


def grammar():
    """The catalogue as a grammar for the engine, so that the model cannot write a part, a bracket or an action that does not exist."""
    kinds = dict(value="val", child="part", children="parts", act="act", bound="path", fixed="plain", tabs="tabs", options="options", series="list", curve="val")
    words = lambda options: "(" + " | ".join(f'"\\"{o}\\""' for o in sorted(options)) + ")"
    lines = ['root ::= "<a2ui>\\n" (path " = " val "\\n"){0,14} "root = " made "\\n" line{0,20} "</a2ui>"', 'line ::= (path " = " val | name " = " (made | val)) "\\n"', "part ::= made | name | str",
             'parts ::= "[" part (", " part){0,14} "]"', 'tabs ::= "[" tab (", " tab)+ "]"', 'tab ::= "{label: " str ", child: " part "}"',
             'act ::= do | "[" do (", " do)* "]"', 'do ::= "set(" path ", " val ")" | "say(" str ")"',
             'val ::= term (" " op " " term)*', 'op ::= "+" | "-" | "*" | "/" | "%" | "^" | "==" | "!=" | "<" | ">" | "<=" | ">=" | "&&" | "||"',
             'term ::= ("-" | "!")? (num | str | path | "true" | "false" | name | call | "(" val ")" | list | map) ("[" val "]" ("." name)?)?',
             "call ::= (" + " | ".join(f'"{c}"' for c in CALLS) + ') "(" val (", " val)* ")"', 'options ::= "[" option (", " option){1,11} "]"', 'option ::= "{label: " str ", value: " (str | num) "}"',
             'list ::= "[" (val (", " val){0,30})? "]"',
             'map ::= "{" name ": " val (", " name ": " val)* "}"', "plain ::= num | str | \"-\" num", 'num ::= [0-9]+ ("." [0-9]+)?',
             'str ::= "\\"" ([^"\\\\\\n] | "\\\\" ["n]){0,200} "\\""', "path ::= \"$/\" name", "name ::= [a-z] [a-zA-Z0-9]*"]
    items = dict(Quiz='"{question: " str ", options: [" str (", " str)+ "], answer: " str (", why: " str)? "}"', FlashCards='"{front: " str ", back: " str "}"', CheckList="str")
    rules = []
    for what, spec in PARTS.items():
        if what in items:       # their contents are written out in place
            rules.append(f'"{what}([" ({items[what]}) (", " ({items[what]}))* "])"')
            continue
        text = ""
        for i, (prop, kind) in reversed(list(enumerate(spec))):
            allowed = ENUMS.get((what, prop)) or ENUMS.get(prop)
            one = (words(allowed) if kind == "fixed" and allowed else kinds[kind]) + (" " + text if text else "")
            comma = '", " ' if i else ""
            text = f"{comma}{one}" if i < LEAST.get(what, 1) else f"({comma}{one})?"
        rules.append(f'"{what}(" {text} ")"')
    return "\n".join(lines + ["made ::= " + " | ".join(rules)])


TOKEN = re.compile(r'''(?P<skip>\s+|(?:\#|//)[^\n]*)|(?P<text>r?"""(?:.|\n)*?"""|r?"(?:\\.|[^"\\])*")|(?P<path>\$(?:/\w+)+|\$/?[^\W\d]\w*(?:/\w+)*|\$/)'''
                   r'''|(?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|(?P<name>@?[^\W\d]\w*)|(?P<op>\*\*|==|!=|<=|>=|&&|\|\||[-+*/%^<>!?:=()\[\]{},.])''', re.X)
LEVEL = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6, "^": 8}


class Wrong(ValueError):
    """What is wrong, in words the model can use to put it right."""


def tokens(text):
    out, at = [], 0
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            raise Wrong(f"line {text.count(chr(10), 0, at) + 1}: cannot read {text[at:at + 20]!r}")
        if m.lastgroup != "skip":
            out.append((m.lastgroup, "^" if m[0] == "**" else m[0], text.count("\n", 0, at) + 1))
        at = m.end()
    return out + [("end", "", 0)]


def spoken(raw):
    plain = raw.startswith("r")
    raw = raw[1:] if plain else raw
    raw = raw[3:-3] if raw.startswith('"""') else raw[1:-1]
    return raw if plain else re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), raw)


class Reader:
    def __init__(self, text, inside=False):
        self.t, self.i, self.inside = tokens(text), 0, inside

    def see(self, *ops, ahead=0):
        kind, word, _ = self.t[min(self.i + ahead, len(self.t) - 1)]
        return kind == "op" and word in ops

    def take(self, op):
        if not self.see(op):
            kind, word, line = self.t[self.i]
            raise Wrong(f"line {line}: expected {op!r} but found {word or 'the end'!r}")
        self.i += 1

    def statements(self):
        parts, data = {}, []
        while self.t[self.i][0] != "end":
            kind, word, line = self.t[self.i]
            if kind in ("name", "path") and self.see("=", ahead=1):
                self.i += 2
                value = self.value()
                if kind == "name":
                    parts[word] = value
                else:
                    data.append(("/" + word[1:].strip("/"), value))
            elif kind == "name" and self.see("(", ahead=1):
                self.value()        # surface(...) and the like: there is only one here
            else:
                raise Wrong(f"line {line}: a statement starts with name = or $/name =, not {word!r}")
        return parts, data

    def value(self, least=0):
        left = self.one()
        while True:
            kind, word, _ = self.t[self.i]
            if kind != "op":
                return left
            if word == "?" and least == 0:
                self.i += 1
                a = self.value()
                self.take(":")
                left = ("call", "if", [left, a, self.value()], {})
            elif word == ".":
                self.i += 1
                left = ("call", "pick", [left, ("lit", self.t[self.i][1])], {})
                self.i += 1
            elif word in LEVEL and LEVEL[word] >= max(least, 1):
                self.i += 1
                left = ("op", word, left, self.value(LEVEL[word] + (word != "^")))
            else:
                return left

    def one(self):
        kind, word, line = self.t[self.i]
        self.i += 1
        if kind == "text":
            made = ("lit", spoken(word))
        elif kind == "num":
            made = ("lit", float(word) if re.search(r"[.eE]", word) else int(word))
        elif kind == "path":
            made = ("path", word[1:])
        elif kind == "name" and self.see("("):
            args, named = [], {}
            self.i += 1
            while not self.see(")"):
                if self.t[self.i][0] == "name" and (self.see("=", ahead=1) or self.see(":", ahead=1)):
                    key = self.t[self.i][1]
                    self.i += 2
                    named[key] = self.value()
                elif self.see("?") or self.see("[") and self.see("?", ahead=1):         # ?required and the like are checks for forms that are sent. Nothing is sent here.
                    many = self.see("[")
                    self.i += 1
                    while many and not self.see("]"):
                        self.i += self.see("?", ",")
                        self.value(9)
                    self.i += many
                    if not many:
                        self.value(9)
                else:
                    args.append(self.value())
                if not self.see(")"):
                    self.take(",")
            self.i += 1
            made = ("call", word, args, named)
        elif kind == "name":
            made = ("lit", {"true": True, "false": False}[word]) if word in ("true", "false") else ("skip",) if word in ("_", "null") else ("path", "/" + word) if self.inside else ("ref", word)
        elif word == "/" and self.inside and self.t[self.i][0] == "name":      # ${/price} is A2UI's own way to write it
            made = ("path", "/" + self.t[self.i][1])
            self.i += 1
            while self.see("/") and self.t[self.i + 1][0] in ("name", "num"):
                made = ("path", made[1] + "/" + self.t[self.i + 1][1])
                self.i += 2
        elif word == "(":
            made = self.value()
            self.take(")")
        elif word == "[":
            made = ("list", self.many("]"))
        elif word == "{":
            fields = {}
            while not self.see("}"):
                k, key, _ = self.t[self.i]
                self.i += 1
                self.take(":")
                fields[spoken(key) if k == "text" else key] = self.value()
                if not self.see("}"):
                    self.take(",")
            self.i += 1
            made = ("map", fields)
        elif word == "-":
            made = self.value(7)
            made = ("lit", -made[1]) if made[0] == "lit" and isinstance(made[1], (int, float)) else ("op", "-", ("lit", 0), made)
        elif word == "+":
            made = self.value(7)
        elif word == "!":
            made = ("call", "not", [self.value(7)], {})
        else:
            raise Wrong(f"line {line}: did not expect {word or 'the end'!r}")
        while self.see("["):
            self.i += 1
            made = ("call", "pick", [made, self.value()], {})
            self.take("]")
        return made

    def many(self, close):
        out = []
        while not self.see(close):
            out.append(self.value())
            if not self.see(close):
                self.take(",")
        self.i += 1
        return out


class Builder:
    def __init__(self, text):
        found = re.search(r"<a2ui>(.*?)(?:</a2ui>|$)", text, re.S)
        self.names, data = Reader(found[1] if found else re.sub(r"^```\w*|```$", "", text.strip(), flags=re.M)).statements()
        self.made, self.data, self.sums, self.read, self.busy, self.own = {}, {}, {}, set(), [], 0
        moved = set()       # what a control or a press changes. It starts with a plain value, everything else may be a sum that stays alive
        for node in [*self.names.values(), *(n for _, n in data)]:
            self.changing(node, moved)
        for path, node in data:
            try:
                value = self.fixed(node)
                self.sums.pop(path, None)
                self.put(path, value)
            except Wrong:
                if path not in moved:
                    self.sums[path] = node
                elif self.get(path) is None:
                    self.put(path, self.guess(node))

    # --- values

    def changing(self, node, found):
        if node[0] == "call":
            bound = next((i for i, (_, kind) in enumerate(PARTS.get(node[1], [])) if kind == "bound"), 0 if node[1] == "set" else None)
            if bound is not None and len(node[2]) > bound and node[2][bound][0] == "path":
                found.add(node[2][bound][1])
        for inner in node[1:]:
            for one in inner if isinstance(inner, list) else inner.values() if isinstance(inner, dict) else [inner]:
                if isinstance(one, tuple):
                    self.changing(one, found)

    def guess(self, node):
        """A sum that a press replaces later starts with a plain number, a die for instance with its lowest."""
        if node[0] == "call" and node[1] == "random":
            return self.guess(node[2][0]) if len(node[2]) > 1 else 1
        if node[0] == "lit":
            return node[1]
        return 0

    def fixed(self, node):
        if node[0] == "lit":
            return node[1]
        if node[0] == "list":
            return [self.fixed(n) for n in node[1]]
        if node[0] == "map":
            return {k: self.fixed(n) for k, n in node[1].items()}
        if node[0] == "skip":
            return None
        if node[0] == "ref" and node[1] in self.names:
            return self.fixed(self.names[node[1]])
        raise Wrong("a start value must be a plain number, text, list or map")

    def put(self, path, value):
        at, keys = self.data, path.strip("/").split("/")
        for k in keys[:-1]:
            at = at.setdefault(k, {}) if isinstance(at, dict) else at[int(k)]
        if isinstance(at, list):
            at[int(keys[-1])] = value
        else:
            at[keys[-1]] = value

    def get(self, path):
        at = self.data
        for k in path.strip("/").split("/"):
            if isinstance(at, dict) and k in at:
                at = at[k]
            elif isinstance(at, list) and k.isdigit() and int(k) < len(at):
                at = at[int(k)]
            else:
                return None
        return at

    def value(self, node):
        """One value as A2UI writes it: a constant, {"@path"} or {"@call"}."""
        kind = node[0]
        if kind == "lit":
            return self.words(node[1]) if isinstance(node[1], str) and "${" in node[1] else node[1]
        if kind == "skip":
            return None
        if kind == "path":
            path = node[1]
            if not path.startswith("/"):
                return {"@path": path}      # a field of the current row
            head, _, last = path.rpartition("/")
            if last.isdigit() and head and isinstance(self.get(head), (int, float)):
                return self.value(("op", "/", ("path", head), ("lit", int(last))))      # $/bill/100 is a sum
            if path in self.sums:
                if path in self.busy:
                    raise Wrong(f"${path} is worked out from itself")
                self.busy.append(path)
                try:
                    return self.value(self.sums[path])
                finally:
                    self.busy.pop()
            if path[1:] in self.names and self.get(path) is None:
                return self.value(("ref", path[1:]))
            if path in ("/pi", "/e") and self.get(path) is None:
                return math.pi if path == "/pi" else math.e
            self.read.add(path)
            return {"@path": path}
        if kind == "list":
            return [self.value(n) for n in node[1]]
        if kind == "map":
            return {k: self.value(n) for k, n in node[1].items()}
        if kind == "op":
            return {"@call": "math", "args": dict(op=node[1], a=self.value(node[2]), b=self.value(node[3]))}
        if kind == "ref":
            if node[1] not in self.names and node[1] in ("pi", "e"):
                return math.pi if node[1] == "pi" else math.e
            if node[1] not in self.names:
                if self.get("/" + node[1]) is not None or "/" + node[1] in self.sums:
                    return self.value(("path", "/" + node[1]))      # the $/ was forgotten
                raise Wrong(f"{node[1]} is not defined")
            if node[1] in self.busy:
                raise Wrong(f"{node[1]} contains itself")
            self.busy.append(node[1])
            try:
                return self.value(self.names[node[1]])
            finally:
                self.busy.pop()
        name, args, named = node[1:]
        if name == "formatString":
            return self.value((args or list(named.values()))[0])
        if name == "@index":
            return {"@call": "@index", "args": {}}
        if name in PARTS:
            raise Wrong(f"{name} is a part and cannot stand where a value is needed")
        if name not in CALLS:
            raise Wrong(f"there is no function {name}")
        given = [self.value(a) for a in [*args, *named.values()]]
        if not given:
            raise Wrong(f"{name} needs a value")
        return {"@call": name, "args": {"values": given[:CALLS[name]] if CALLS[name] < 9 else given}}

    def words(self, text):
        """"Total ${$/a * 2} €" becomes pieces that are put together whenever a value changes."""
        pieces, at = [], 0
        while (start := text.find("${", at)) >= 0:
            depth, end = 1, start + 2
            while end < len(text) and depth:
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                end += 1
            inner = Reader(re.sub(r"\$\{\s*\$?/?([^\W\d][\w/]*)\s*\}|\$\s+/(\w+)", lambda m: "$/" + (m[1] or m[2]), re.sub(r"\$/?\$/?", "$/", text[start + 2:end - 1]).replace("'", '"')), inside=True)
            pieces += [text[at:start], self.value(inner.value())]
            if inner.t[inner.i][0] != "end":
                raise Wrong(f"cannot read {text[start:end]!r} in a text")
            at = end
        return {"@call": "formatString", "args": {"parts": [p for p in [*pieces, text[at:]] if p != ""]}}

    # --- parts

    def part(self, node, name):
        """Makes the part and everything in it, and returns its name."""
        if node[0] == "ref" and node[1] in self.names and self.shape(node):
            return self.named(node[1])
        if node[0] == "call" and node[1] in PARTS:
            return self.build(name, *node[1:])
        if node[0] == "ref" and node[1] in self.names and self.names[node[1]][0] == "list":
            node = self.names[node[1]]
        if node[0] == "list":       # several parts where one belongs stand below each other
            return self.build(name, "Column", [node], {})
        self.made[name] = {"id": name, "component": "Text", "text": self.value(node)}      # plain words where a part belongs
        return name

    def shape(self, node):
        """Whether this name holds a part, perhaps through another name."""
        seen = set()
        while node[0] == "ref" and node[1] in self.names and node[1] not in seen:
            seen.add(node[1])
            node = self.names[node[1]]
        return node[0] == "call" and node[1] in PARTS

    def named(self, name):
        if name in self.busy:
            raise Wrong(f"{name} contains itself")
        if name not in self.made:
            self.busy.append(name)
            self.part(self.names[name], name)
            self.busy.pop()
        return name if name in self.made else self.names[name][1]

    def build(self, name, what, args, named):
        if len(self.made) >= MOST:
            raise Wrong(f"too large, at most {MOST} parts")
        spec, made = PARTS[what], {"id": name, "component": what}
        self.made[name] = made
        given = {**{p: a for (p, _), a in zip(spec, args)}, **{k: v for k, v in named.items() if k in dict(spec)}}
        if what == "Button" and "variant" in given and given["variant"][0] in ("call", "list"):
            given["action"] = given.pop("variant")      # Button("Add", set(...)) says all that is needed
        if what == "Button" and len(args) > 3:
            given["action"] = ("list", [a for a in args[1:] if a[0] == "call"])
        for prop, kind in spec:
            node = given.get(prop)
            if not node or node[0] == "skip":
                if kind == "bound":
                    made[prop] = self.start(what, made, None)
                continue
            if kind == "child":
                made[prop] = self.part(node, f"{name}_{prop}")
            elif kind == "children":
                made[prop] = self.children(node, f"{name}_{prop}")
            elif kind == "tabs":
                tabs = node[1] if node[0] == "list" else []
                tabs = [("map", {**t[1], "label": t[1].get("label") or t[1].get("title")}) if t[0] == "map" else t for t in tabs]
                if not tabs or any(t[0] != "map" or not t[1]["label"] or "child" not in t[1] for t in tabs):
                    raise Wrong('Tabs needs [{label: "One", child: part}]')
                made[prop] = [dict(label=self.value(t[1]["label"]), child=self.part(t[1]["child"], f"{name}_tab{i}")) for i, t in enumerate(tabs)]
            elif kind == "act":
                made[prop] = self.action(node)
            elif kind == "bound":
                made[prop] = self.start(what, made, node)
            elif kind == "curve":
                formula = Reader(node[1], inside=True).value() if node[0] == "lit" and isinstance(node[1], str) else node
                made[prop] = self.over_x(formula)
            elif kind == "fixed":
                value = self.fixed(node)
                if value in (allowed := ENUMS.get((what, prop)) or ENUMS.get(prop) or {value}) or not allowed:
                    made[prop] = value
            elif kind == "options":
                options = self.fixed(node)
                made[prop] = [o if isinstance(o, dict) and "value" in o and "label" in o else dict(label=str(o), value=o) for o in options if not isinstance(o, dict) or "label" in o]
            elif kind == "series":
                rows = self.value(node)
                made[prop] = [r if isinstance(r, dict) and "values" in r else dict(name="", values=r) for r in (rows if isinstance(rows, list) and rows and isinstance(rows[0], (list, dict)) and (
                    not isinstance(rows[0], dict) or "values" in rows[0]) else [rows])]
            else:
                made[prop] = self.value(node)
        self.check(what, made)
        return name

    def children(self, node, name):
        if node[0] == "call" and node[1] == "_template":
            rows, one = node[2][0], node[2][1]
            path = self.value(rows)
            if not isinstance(path, dict) or "@path" not in path:
                raise Wrong("_template needs a $/list")
            return {"path": path["@path"], "componentId": self.part(one, name)}
        if node[0] == "ref" and not self.shape(node) and node[1] in self.names:
            node = self.names[node[1]]
        return [self.part(n, f"{name}_{i}") for i, n in enumerate(node[1] if node[0] == "list" else [node]) if n[0] != "skip"]

    def over_x(self, node):
        """x runs along the axis of the curve, whatever else has that name."""
        if node[0] in ("path", "ref") and node[1].strip("/") == "x":
            return {"@call": "x", "args": {}}
        if node[0] == "op":
            return {"@call": "math", "args": dict(op=node[1], a=self.over_x(node[2]), b=self.over_x(node[3]))}
        if node[0] == "call" and node[1] in CALLS:
            return {"@call": node[1], "args": {"values": [self.over_x(n) for n in node[2]]}}
        return self.value(node)

    def start(self, what, made, node):
        """A control always changes a value. When none was named it gets one of its own."""
        value = self.value(node) if node else None
        if isinstance(value, dict) and "@path" in value:
            path = value["@path"]
            if path.startswith("/"):
                now = self.get(path)
                if now is None:
                    self.put(path, self.first(what, made))
                elif what == "Slider" and isinstance(now, (int, float)) and isinstance(made.get("max"), (int, float)):
                    self.put(path, min(made["max"], max(made.get("min", 0), now)))
            return value
        if isinstance(value, dict):
            raise Wrong(f"{what} needs a value it can change, such as $/name, not a sum")
        self.own += 1
        self.put(f"/own{self.own}", self.first(what, made) if value is None else value)
        return {"@path": f"/own{self.own}"}

    def first(self, what, made):
        return made.get("min", 0) if what == "Slider" else False if what == "CheckBox" else "" if what == "TextField" and made.get("variant") != "number" else 0 if what == "TextField" else []

    def action(self, node):
        changes, says = [], None
        for one in node[1] if node[0] == "list" else [node]:
            if one[0] == "ref" and one[1] in self.names:
                one = self.names[one[1]]
            name, args, named = one[1:] if one[0] == "call" else ("", [], {})
            if name == "set" and len(args) == 2:
                to = args[0]
                path = to[1] if to[0] == "path" else to[1] if to[0] == "lit" and isinstance(to[1], str) else ""
                if not path:
                    raise Wrong("set needs $/name first")
                path = path if to[0] == "path" else "/" + path.strip("/")
                if path in self.sums:
                    raise Wrong(f"${path} is worked out from other values and cannot be set. Give it a plain start value")
                if path.startswith("/") and self.get(path) is None:
                    self.put(path, 0)
                changes.append(dict(path=path, value=self.value(args[1])))
            elif name == "say" and args:
                says = self.value(args[0])
            elif name == "Event":
                says = self.value(named["userMessage"]) if "userMessage" in named else None
                if says is None:
                    raise Wrong("there is no server for Event. Use set($/name, value) or say(\"words\")")
            else:
                raise Wrong(f"{name or 'this'} is not an action. Use set($/name, value) or say(\"words\")")
        if not changes:
            return {"event": dict(name="say", userMessage=says)}
        return {"functionCall": {"@call": "set", "args": dict(changes=changes, **(dict(say=says) if says else {}))}}

    def check(self, what, made):
        need = {"Number": ["value"], "Progress": ["value"], "Chart": ["labels", "series"], "Plot": ["formula", "min", "max"], "Table": ["rows"], "Slider": ["max"],
                "ChoicePicker": ["options"], "Button": ["child", "action"], "Quiz": ["questions"], "FlashCards": ["cards"], "CheckList": ["items"], "TickTable": ["rows", "columns"], "Timer": ["minutes"], "Model3D": ["name"],
                "Show": ["when", "child"], "Card": ["child"], "Column": ["children"], "Row": ["children"], "List": ["children"], "Tabs": ["tabs"]}.get(what, [])
        for prop in need:
            if made.get(prop) in (None, "", []):
                raise Wrong(f"{what} needs {prop}")
        if what == "Chart":
            made.setdefault("kind", "bar")
            rows, labels = made["series"], made["labels"]
            if isinstance(labels, list) and len(rows) == len(labels) > 1 and all(isinstance(r.get("values"), list) and len(r["values"]) == 1 for r in rows):
                made["series"] = [dict(name="", values=[r["values"][0] for r in rows])]     # one row per label was meant as one row
            if isinstance(labels, list) and any(isinstance(r.get("values"), list) and len(r["values"]) != len(labels) for r in made["series"]):
                raise Wrong("every row of a Chart needs one value for each label")
        if what == "Slider":
            made.setdefault("min", 0)
            if not all(isinstance(made[k], (int, float)) for k in ("min", "max")) or made["max"] <= made["min"]:
                raise Wrong("Slider needs numbers for min and max, the larger last")
        rows = dict(Quiz="questions", FlashCards="cards", CheckList="items").get(what)
        if rows:
            value = made[rows]
            value = self.get(value["@path"]) if isinstance(value, dict) and "@path" in value else value
            if what == "Quiz":
                for q in value if isinstance(value, list) else []:
                    if isinstance(q, dict) and isinstance(q.get("answer"), int) and q["answer"] not in q.get("options", []) and 0 <= q["answer"] < len(q.get("options", [])):
                        q["answer"] = q["options"][q["answer"]]
                good = isinstance(value, list) and value and all(isinstance(q, dict) and q.get("question") and len(q.get("options") or []) > 1 and q.get("answer") in q["options"] for q in value)
                if not good:
                    raise Wrong("every question of a Quiz needs question, options and an answer that is one of the options, word for word")
            elif what == "FlashCards" and not (isinstance(value, list) and all(isinstance(c, dict) and c.get("front") and c.get("back") for c in value)):
                raise Wrong("every one of the FlashCards needs front and back")
            elif not isinstance(value, list) or not value:
                raise Wrong(f"{what} needs a list")
            made[rows] = [str(i.get("label") or i.get("text") or next(iter(i.values()), "")) if isinstance(i, dict) else str(i) for i in value] if what == "CheckList" else value

    def surface(self):
        if "root" not in self.names:
            raise Wrong("root is missing")
        self.busy.append("root")
        self.part(self.names["root"], "root")
        self.busy.pop()
        rest = [n for n in self.names if n != "root" and n not in self.made and self.shape(("ref", n))]
        rest = [n for n in rest if n not in self.made and self.named(n)]        # made and then forgotten, so it stands below
        inside = {c for p in self.made.values() for c in [p.get("child"), *(p["children"] if isinstance(p.get("children"), list) else [])]}
        rest = [n for n in rest if n not in inside]
        lost = [p for p in self.read if self.get(p) is None]
        if lost:
            raise Wrong("these values are read but never set: " + ", ".join("$" + p for p in sorted(lost)))
        if not any(p["component"] in ALIVE for p in self.made.values()):
            for p in self.made.values():        # a plain start value that is only shown was meant to be typed in
                if p["component"] == "Number" and isinstance(p["value"], dict) and isinstance(self.get(p["value"].get("@path", "")) if "@path" in p["value"] else None, (int, float)):
                    label, unit = p.get("label", ""), p.pop("unit", "")
                    p.pop("decimals", None)
                    p.update(component="TextField", variant="number", label=f"{label} ({unit})" if unit and isinstance(unit, str) and isinstance(label, str) else label)
        if not any(p["component"] in ALIVE for p in self.made.values()):
            raise Wrong("nothing in it can be used. Every number the person may want to change needs a Slider or TextField instead of a Number, and everything that happens needs a Button with set(...)")
        parts = list(self.made.values())
        if rest:
            self.made["root"]["id"] = "main"
            parts.append({"id": "root", "component": "Column", "children": ["main", *rest]})
        return {"version": VERSION, "createSurface": {"surfaceId": "tool", "catalogId": CATALOGUE, "components": parts, "dataModel": self.data}}


def read(text):
    """A2UI Express as an A2UI 1.0 message. Raises Wrong with the reason."""
    try:
        return Builder(text).surface()
    except RecursionError:
        raise Wrong("nested too deeply") from None
    except (IndexError, KeyError, TypeError, AttributeError) as e:
        raise Wrong(f"cannot be read ({e})") from None


def make(question, facts="", write=None):
    """A tool for the request, or None. When the first try has a mistake, the model hears what it is and tries once more."""
    if write is None:
        import conversation
        write = conversation.write
    ask = f"Request: {question[:900]}" + (f"\n\nKnown facts to use:\n{facts[:3000]}" if facts else "")
    why = ""
    for attempt in range(2):
        text = write(PROMPT, ask + why, max_tokens=850, temperature=.2 + .2 * attempt, grammar=grammar())
        try:
            return dict(type="tool", id=uuid.uuid4().hex[:12], title="", a2ui=three_d(read(text)))
        except Wrong as e:
            why = f"\n\nYour last try:\n{text[-3500:]}\n\nIt does not work: {e}. Write the whole tool again, put right."
    return None


def three_d(message):
    """Names of 3D models become the models themselves. A part whose model is not there says so in words."""
    parts = message["createSurface"]["components"]
    for p in parts:
        if p["component"] == "Model3D":
            import models3d
            card = models3d.find(str(p["name"]))
            if card:
                p["model"] = card
            else:
                p.update(component="Text", text=str(p.pop("name")), variant="caption")
    return message
