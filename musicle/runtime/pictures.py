"""Pictures for a conversation, put together from sixteen hundred finished ones (Fluent Emoji by Microsoft, MIT) that came with Jarvis.

A small model draws badly and slowly, but it knows well what belongs in a scene and where. So it only says that: which things, how large, where
they stand, what the sky and the ground are, and for a scheme which arrow leads where. Everything visible was drawn by people or by this file.
"""
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape
import math
import re
import zipfile
import conversation

STORE = Path(__file__).with_name("pictures.zip")
W, H = 800, 480
SKIES = dict(day=("#8fd0ff", "#e4f5ff"), sunset=("#40356f", "#ffb27a"), night=("#070b1d", "#26345f"), snow=("#a9bccf", "#eef4fa"), space=("#04050c", "#141233"),
             storm=("#39424f", "#8b97a5"), underwater=("#1c7fae", "#062c4a"), room=("#e9dfd2", "#f7f1e8"), plain=("#14181d", "#1c2229"))
GROUNDS = dict(grass=("#7cc36a", "#3f8b46"), snow=("#ffffff", "#cbdcec"), sand=("#f2d79b", "#d9ab62"), water=("#3f9fdc", "#155c98"), street=("#6d747d", "#454b53"),
               floor=("#c89b6d", "#9b7048"), moon=("#b9bcc4", "#7d818c"), none=None)
SCENE = """You put a picture together from ready-made pieces, one piece for each Unicode emoji. Write in the form of the examples and nothing else.
First line: picture for something to look at, flow for a scheme of steps from a beginning to an end, cycle for a scheme that begins again.
Then the pieces, the most important first. A piece is the English name of one emoji of one single thing, then / and a second English emoji name that would do as well.
Choose things that really are emojis: fox, house, deciduous tree, evergreen tree, automobile, person running, desktop computer, computer mouse, video game, seedling, glass of milk.
In a picture follows where it is: sky, far, middle or front, and how large: small, medium or large. Three to eight pieces make a full scene, also with things that belong
around, such as trees, clouds, flowers, stars. In a scheme follows = and a short word in the language of the request, and after > what leads to the next one. Three to six
pieces, each step once, and the piece shows the very thing its word names.

draw a boat at night
picture
sky night
ground water
sailboat / ferry, middle, large
full moon / crescent moon, sky, medium
cloud / fog, sky, small
fish / tropical fish, front, small

how does bread get made
flow
sheaf of rice / ear of corn = Wheat
> is ground
bowl with spoon / pot of food = Dough
> is baked
bread / baguette bread = Bread

draw the life of a chicken
cycle
egg / nest with eggs = Egg
> hatches
hatching chick / baby chick = Chick
> grows up
chicken / rooster = Hen
> lays"""
# Everyday words that the set calls something else.
CALLED = dict(tree="deciduous-tree", flower="sunflower", flowers="sunflower", plant="seedling", water="droplet", sea="water-wave", ocean="water-wave", river="water-wave", lake="water-wave", rain="cloud-with-rain",
              snow="snowflake", leaf="leaf-fluttering-in-wind", forest="evergreen-tree", car="automobile", plane="airplane", computer="desktop-computer", boat="sailboat", ship="ship",
              air="wind-face", wind="wind-face", oxygen="bubbles", gas="dashing-away", factory="factory", city="cityscape", sugar="honey-pot", heat="fire", light="light-bulb", person="person-standing",
              man="man-standing", woman="woman-standing", boy="boy", girl="girl", table="chair", home="house", stone="rock", soil="potted-plant", moon="full-moon", bird="bird", music="musical-notes")


def grammar():
    alt = lambda words: "(" + " | ".join(f'"{w}"' for w in words) + ")"
    return "\n".join([
        "root ::= picture | scheme",
        f'picture ::= "picture\\nsky " {alt(k for k in SKIES if k != "plain")} "\\nground " {alt(GROUNDS)} "\\n" thing{{1,8}} "\\n"?',
        f'thing ::= name " / " name ", " {alt(PLACES)} ", " {alt(SIZES)} "\\n"',
        'scheme ::= ("flow" | "cycle") "\\n" step ("> " word "\\n" step){1,6} ("> " word "\\n")?',
        'step ::= name " / " name " = " word "\\n"',
        'name ::= [a-z] [a-z0-9 -]{1,30}',
        'word ::= [^\\n<>=/]{1,26}'])


PLACES = dict(sky=0, far=.67, middle=.80, front=.95)
SIZES = dict(small=.62, medium=1, large=1.5)


@lru_cache(1)
def names():
    with zipfile.ZipFile(STORE) as z:
        return {n[:-4]: set(n[:-4].split("-")) for n in z.namelist() if n.endswith(".svg") and n != "white-flower.svg"}


@lru_cache(64)
def piece(name):
    with zipfile.ZipFile(STORE) as z:
        return z.read(name + ".svg").decode()


def match(*wishes):
    """The piece that is meant: the name itself, or the shortest name that holds every word."""
    for wish in wishes:
        words = [w for w in re.findall(r"[a-z0-9]+", wish.lower()) if w not in ("a", "an", "the", "of")]
        if not words:
            continue
        for w in (words, [w.removesuffix("s") for w in words]):
            if "-".join(w) in names():
                return "-".join(w)
            if CALLED.get(" ".join(w)) in names():
                return CALLED[" ".join(w)]
            holding = [n for n, has in names().items() if set(w) <= has]
            if holding:
                return min(holding, key=lambda n: (len(names()[n]), "face" in n, len(n)))
    for wish in wishes:       # "red apple tree": its last word is what it is
        words = re.findall(r"[a-z0-9]+", wish.lower())
        holding = [n for n, has in names().items() if words and words[-1].removesuffix("s") in has]
        if holding:
            return min(holding, key=lambda n: (len(names()[n]), "face" in n, len(n)))
    return None


def placed(name, n, x, y, side):
    """The piece as part of the picture. Its inner names get a number, because every piece calls its colours f0, f1 and so on."""
    body = re.sub(r'\bid="([^"]+)"', rf'id="p{n}\1"', piece(name))
    body = re.sub(r"url\(#([^)]+)\)", rf"url(#p{n}\1)", body)
    body = re.sub(r'href="#([^"]+)"', rf'href="#p{n}\1"', body)
    return f'<svg x="{x:.0f}" y="{y:.0f}" width="{side:.0f}" height="{side:.0f}" viewBox="0 0 32 32">{body}</svg>'


def backdrop(sky, ground):
    top, low = SKIES[sky]
    out = [f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{low}"/></linearGradient></defs><rect width="{W}" height="{H}" fill="url(#sky)"/>']
    spread = lambda n, high: [((i * 197 + 61) % W, (i * 131 + 37) % high, i % 5) for i in range(n)]
    if sky in ("night", "space"):
        out += [f'<circle cx="{x}" cy="{y}" r="{.8 + k * .3:.1f}" fill="#fff" opacity="{.45 + k * .12:.2f}"/>' for x, y, k in spread(70, H if sky == "space" else 280)]
    if GROUNDS[ground]:
        light, deep = GROUNDS[ground]
        out.append(f'<defs><linearGradient id="ground" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{light}"/><stop offset="1" stop-color="{deep}"/></linearGradient></defs>')
        if ground in ("water", "street", "floor"):
            out.append(f'<rect y="{H * .62:.0f}" width="{W}" height="{H * .38:.0f}" fill="url(#ground)"/>')
        else:
            out.append(f'<path d="M0 {H * .6:.0f}C160 {H * .55:.0f} 260 {H * .57:.0f} 420 {H * .61:.0f}S700 {H * .64:.0f} {W} {H * .57:.0f}V{H}H0Z" fill="{light}" opacity=".62"/>'
                       f'<path d="M0 {H * .67:.0f}C180 {H * .61:.0f} 330 {H * .68:.0f} 500 {H * .66:.0f}S720 {H * .61:.0f} {W} {H * .66:.0f}V{H}H0Z" fill="url(#ground)"/>')
        if ground == "water":
            out += [f'<path d="M{x} {y}q14 -7 28 0t28 0" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" opacity=".32"/>' for x, y in ((90, 340), (300, 372), (560, 346), (700, 402), (180, 430), (460, 438))]
        if ground == "street":
            out += [f'<rect x="{x}" y="{H * .84:.0f}" width="58" height="7" rx="3" fill="#f3e7b5" opacity=".8"/>' for x in range(20, W, 120)]
    return out


def snowfall():
    return [f'<circle cx="{(i * 173 + 29) % W}" cy="{(i * 107 + 13) % H}" r="{1.8 + i % 4 * .8:.1f}" fill="#fff" opacity=".85"/>' for i in range(60)]


def read(text):
    """What the model wrote, as things and arrows."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines or lines[0] not in ("picture", "flow", "cycle"):
        return None
    scene, things, arrows = dict(kind=lines[0], sky="plain", ground="none"), [], []
    for line in lines[1:]:
        if m := re.fullmatch(r"(sky|ground) (\w+)", line):
            scene[m[1]] = m[2]
        elif line.startswith(">"):
            arrows.append(line[1:].strip())
        elif m := re.fullmatch(r"(.+?) / (.+?)(?:, (\w+), (\w+)| = (.+))", line):
            things.append(dict(what=m[1], other=m[2], place=m[3] or "middle", size=m[4] or "medium", label=(m[5] or "").strip()))
    return dict(scene, things=things, arrows=arrows)


def slots(n):
    """Where n things stand from left to right, the first and most important one near the middle."""
    return {1: [.5], 2: [.36, .7], 3: [.5, .17, .83], 4: [.42, .7, .13, .9], 5: [.5, .26, .75, .08, .93]}.get(n) or [.5 + (-1) ** k * ((k + 1) // 2) * (.86 / (n - 1 or 1)) for k in range(n)]


def scenery(things, ground):
    up, down = [t for t in things if t["place"] == "sky"], [t for t in things if t["place"] != "sky"]
    for t, x, dip in zip(up, {1: [.8], 2: [.82, .2], 3: [.84, .18, .5]}.get(len(up)) or [.08 + .84 * i / max(1, len(up) - 1) for i in range(len(up))], [0, .05, -.02, .04, 0, .03, 0, .05]):
        t["side"] = H * .17 * SIZES[t["size"]]
        t["x"], t["foot"] = W * x, H * (.21 + dip) + t["side"] / 2
    for t, x in zip(down, slots(len(down))):
        t["side"] = H * (.32 if t["place"] != "far" else .29) * SIZES[t["size"]]
        if len(down) == 1:
            t["side"] = max(t["side"], H * .44)
        t["x"], t["foot"] = W * x, H * (PLACES[t["place"]] if ground != "none" else PLACES[t["place"]] - .1)
    for t in things:
        t["x"] = min(W - t["side"] / 2 - 6, max(t["side"] / 2 + 6, t["x"]))
        t["foot"] = max(t["side"] + 8, t["foot"])


def scheme(things, ring):
    n = len(things)
    side = {2: 150, 3: 132, 4: 112, 5: 100}.get(n, 88)
    if ring and n > 2:
        for i, t in enumerate(things):
            turn = 2 * math.pi * i / n - math.pi / 2
            t.update(side=side, x=W / 2 + math.cos(turn) * W * .34, foot=H * .47 + math.sin(turn) * H * .32 + side / 2)
    else:       # two rows when one would be too tight, the second runs back
        rows = [things] if n <= 4 else [things[:(n + 1) // 2], things[(n + 1) // 2:][::-1]]
        for r, row in enumerate(rows):
            for i, t in enumerate(row):
                t.update(side=side, x=W * (i + .5) / len(row), foot=H * (.46 if len(rows) == 1 else .25 + .47 * r) + side / 2)


def compose(scene):
    """The finished picture as SVG, and the things there was no piece for."""
    drawn, things, missing = scene["kind"] == "picture", [], []
    for i, t in enumerate(scene["things"]):
        name = match(t["what"], t["other"])
        if name:
            things.append(dict(t, n=i, name=name))
        else:
            missing.append(t["what"])
    sky, ground = (scene["sky"], scene["ground"]) if drawn else ("plain", "none")
    if not things:
        return "", missing, things
    scenery(things, ground) if drawn else scheme(things, scene["kind"] == "cycle")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Segoe UI,sans-serif">', *backdrop(sky, ground)]
    if not drawn:
        out.append('<defs><marker id="tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 1L9 5L0 9Z" fill="#58c0ff"/></marker></defs>')
        pairs = list(zip(things, things[1:])) + ([(things[-1], things[0])] if scene["kind"] == "cycle" and len(things) > 2 else [])
        for one, two in pairs:
            label = scene["arrows"][one["n"]] if one["n"] < len(scene["arrows"]) else ""
            x1, y1, x2, y2 = one["x"], one["foot"] - one["side"] / 2, two["x"], two["foot"] - two["side"] / 2
            far = max(1, math.hypot(x2 - x1, y2 - y1))
            ux, uy, off, end = (x2 - x1) / far, (y2 - y1) / far, one["side"] * .55 + 8 + 24 * max(0, (y2 - y1) / far), two["side"] * .55 + 12 + 24 * max(0, (y1 - y2) / far)
            x1, y1, x2, y2 = x1 + ux * off, y1 + uy * off, x2 - ux * end, y2 - uy * end
            bend = min(30, far * .1)
            mx, my = (x1 + x2) / 2 + uy * bend, (y1 + y2) / 2 - ux * bend
            out.append(f'<path d="M{x1:.0f} {y1:.0f}Q{mx:.0f} {my:.0f} {x2:.0f} {y2:.0f}" fill="none" stroke="#58c0ff" stroke-width="3" stroke-linecap="round" marker-end="url(#tip)"/>')
            if label:
                tx, ty = (x1 + x2 + 2 * mx) / 4 + uy * 10, (y1 + y2 + 2 * my) / 4 - ux * 12
                out.append(f'<text x="{tx:.0f}" y="{ty + 4:.0f}" text-anchor="{"middle" if abs(uy) < .5 else "start" if uy > 0 else "end"}" font-size="15" fill="#9fdcff" stroke="#171b20" stroke-width="5" paint-order="stroke">{escape(label)}</text>')
    for t in sorted(things, key=lambda t: t["foot"]):
        x, foot, side = t["x"], t["foot"], t["side"]
        if ground not in ("none", "water") and t["place"] != "sky":
            out.append(f'<ellipse cx="{x:.0f}" cy="{foot - side * .05:.0f}" rx="{side * .36:.0f}" ry="{side * .06:.0f}" fill="#0b1420" opacity=".22"/>')
        out.append(placed(t["name"], t["n"], x - side / 2, foot - side, side))
        if t["label"]:
            out.append(f'<text x="{x:.0f}" y="{foot + 21:.0f}" text-anchor="middle" font-size="17" font-weight="600" fill="#eef1f4">{escape(t["label"])}</text>')
    if "snow" in (sky, ground) and sky != "space":
        out += snowfall()
    return "".join(out) + "</svg>", missing, things


def draw(request):
    """A card with the picture, or None when there is no piece for what matters most."""
    text = conversation.write(SCENE, f"{request[:500]}\n(words after = and > in {conversation.script(request)})", max_tokens=330, temperature=.3, grammar=grammar())
    scene = read(text)
    if not scene or not scene["things"]:
        return None
    svg, missing, things = compose(scene)
    if not things or scene["things"][0]["what"] in missing:
        return None
    return dict(type="picture", title="", svg=svg, scheme=scene["kind"] != "picture", missing=missing[:4], made=text)
