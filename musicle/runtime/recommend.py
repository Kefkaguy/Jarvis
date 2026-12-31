"""Which language model suits this PC, and why.

The list of models and their scores is the one all-uncensored-ai (MIT, 51bodila) refreshes every week from the UGI
Leaderboard. File sizes, licence, context length and tool support come from each model's page on Hugging Face.
Whether the engine can run it is read from the engine itself, speed from what was measured on this PC.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
import threading
import time
import requests
import components
import hardware
from assets import HOME

LIVE = "https://raw.githubusercontent.com/51bodila/all-uncensored-ai/main/data/models.json"
CACHE = HOME / "model-list.json"
SHIPPED = Path(__file__).resolve().parent / "model_list.json"
FACTS = HOME / "model-facts.json"
SPEEDS = HOME / "model-speeds.json"
GIB = 2 ** 30
HEARING = 3.0 * 1e9        # and what the good listening model takes, which works beside the one that thinks
WINDOWS = 2.0 * 1e9        # video memory the desktop keeps, as conversation.layers_that_fit allows for
_facts = threading.Lock()
LADDER = ("Q4_K_M", "Q3_K_M", "IQ3_M", "Q2_K")
PROVEN = "unsloth/Qwen3.5-9B-GGUF"      # every prompt in Jarvis was tested with this one
PROFILES = dict(
    performance=dict(name="Performance", about="Quickest answers, least memory", quality=.38, speed=.62, split=False, spare=.45),
    balanced=dict(name="Balanced", about="The best mix of wit, speed and memory", quality=.66, speed=.34, split=False, spare=.12),
    maximum=dict(name="Maximum intelligence", about="The strongest model this PC can hold", quality=.93, speed=.07, split=True, spare=0.),
)
OPEN = {"apache-2.0", "mit", "bsd-3-clause", "openrail", "gemma", "llama3.3", "llama3.1", "llama4"}


def trimmed(raw):
    """Only what is used here, and only models for computers."""
    keep = ("name", "author", "maker", "params", "thinking", "vision", "natint", "ugi", "w10", "gguf", "kind", "date", "good")
    rows = []
    for m in raw["models"]:
        if m.get("platform") == "computer" and m.get("gguf") and m.get("qs"):
            sizes = {q: v[0] if isinstance(v, list) else v for q, v in m["qs"].items() if v}
            rows.append(dict({k: m.get(k) for k in keep}, sizes=sizes))
    return rows


def models(refresh=False):
    """(rows, where they come from, when). Works offline with the last list, or the one that was shipped."""
    try:
        stored = json.loads(CACHE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        stored = None
    if refresh or not stored or time.time() - stored["at"] > 3 * 86400:
        try:
            r = requests.get(LIVE, timeout=12)
            r.raise_for_status()
            rows = trimmed(r.json())
            if len(rows) > 50:
                stored = dict(at=time.time(), rows=rows)
                components.write(CACHE, stored)
        except (requests.RequestException, ValueError, KeyError, TypeError, OSError):
            pass
    if stored:
        return stored["rows"], "live", stored["at"]
    shipped = json.loads(SHIPPED.read_text(encoding="utf8"))
    return shipped["rows"], "shipped", shipped["at"]


def weights(params):
    """(all, active) parameters in billions, from texts like "35B · 3B active"."""
    found = [float(n) for n in re.findall(r"([\d.]+)\s*B", params or "")]
    return (found[0], found[1] if len(found) > 1 else found[0]) if found else (0., 0.)


def load(path):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def bandwidth():
    """Bytes of active weights the card gets through in a second, from measurements on this PC. None until there is one."""
    rates = sorted(s["rate"] * s["active"] for s in load(SPEEDS).values() if s.get("on_card") and s.get("active"))
    return rates[len(rates) // 2] if rates else None


def remember_speed(path, rate, size, params="", on_card=True, prompt=None):
    data = load(SPEEDS)
    whole, active = weights(params)
    data[str(path)] = dict(rate=round(rate, 1), prompt=round(prompt) if prompt else None, at=time.time(), on_card=on_card,
                           active=size * (active / whole if whole else 1))
    components.write(SPEEDS, data)


def fit(size, eyes, room):
    """card, split or no. The same sum localai uses, with the part that sees added."""
    need = size * 1.08 + 900 * 2 ** 20 + eyes * 1.1
    card = max(0, room["vram"] - WINDOWS - (HEARING if room["vram"] > 11e9 else 0))
    if need <= card:
        return "card", need, 1 - need / card
    if need <= card + max(0, room["ram"] * .6 - 3 * GIB):
        return "split", need, 0.
    return "no", need, 0.


def room_here(found=None):
    found = found or hardware.detect()
    cards = [c for c in found["graphics"] if c["vendor"] == "nvidia" or found["engine"] == "vulkan"]
    return dict(vram=cards[0]["vram"] if cards else 0, ram=found["memory"]["total"], disk=found["disk"]["free"])


def look_up(repo):
    """What the model's own page says. Kept for a week."""
    known = load(FACTS)
    if repo in known and time.time() - known[repo]["at"] < 7 * 86400:
        return known[repo]
    r = requests.get(f"https://huggingface.co/api/models/{repo}", timeout=12, params=[
        ("expand[]", "gguf"), ("expand[]", "cardData"), ("expand[]", "siblings"), ("expand[]", "sha"), ("expand[]", "downloads")])
    r.raise_for_status()
    page = r.json()
    gguf, card = page.get("gguf") or {}, page.get("cardData") or {}
    template = gguf.get("chat_template") or ""
    languages = card.get("language") or []
    facts = dict(at=time.time(), kind=gguf.get("architecture", ""), context=gguf.get("context_length") or 0,
                 licence=str(card.get("license") or ""), tools="tools" in template,
                 # A reply held to a format needs a model that can answer without thinking aloud first.
                 quiet="enable_thinking" in template or "<think>" not in template,
                 languages=[languages] if isinstance(languages, str) else list(languages)[:40], downloads=page.get("downloads", 0))
    with _facts:
        known = load(FACTS)
        known[repo] = facts
        components.write(FACTS, known)
    return facts


def choices(repo):
    """The files a model can be downloaded as: {quant: [files]} and its vision part, with checksums."""
    r = requests.get(f"https://huggingface.co/api/models/{repo}", params=dict(blobs="true"), timeout=15)
    r.raise_for_status()
    page, quants, eyes = r.json(), {}, []
    for s in page["siblings"]:
        name = s["rfilename"]
        digest = (s.get("lfs") or {}).get("sha256")
        if not name.lower().endswith(".gguf") or not digest or not s.get("size"):
            continue
        row = (name, s["size"], digest)
        if "mmproj" in name.lower():
            eyes.append(row)
        elif found := re.search(r"((?:UD-)?I?Q\d\w*|BF16|F16)(?:-\d{5}-of-\d{5})?\.gguf$", name, re.I):
            # Unsloth's dynamic files carry a prefix, they are the same size class.
            quants.setdefault(found[1].upper().removeprefix("UD-"), {}).setdefault(name.upper().count("UD-") > 0, []).append(row)
    quants = {q: kinds.get(False) or kinds[True] for q, kinds in quants.items()}
    eyes.sort(key=lambda row: ("f16" not in row[0].lower() or "bf16" in row[0].lower(), row[1]))
    return dict(repo=repo, revision=page["sha"], quants=quants, eyes=eyes[:1])


def folder():
    """Where added models go. The owner can choose another drive."""
    chosen = load(HOME / "storage.json").get("models")
    return Path(chosen) if chosen else HOME.parent / "models"


def component(repo, quant=None, name=None, eyes=True):
    """A model from Hugging Face as a part the download manager can install."""
    found = choices(repo)
    if not found["quants"]:
        raise ValueError("That page has no GGUF files. Jarvis needs the GGUF version of a model.")
    quant = quant or next((q for q in LADDER if q in found["quants"]), min(found["quants"], key=lambda q: sum(s for _, s, _ in found["quants"][q])))
    if quant not in found["quants"]:
        raise ValueError(f"{quant} is not offered for this model.")
    place = folder() / repo.replace("/", "--")
    files = components.hub(repo, found["revision"], found["quants"][quant] + (found["eyes"] if eyes else []), place)
    facts = look_up(repo)
    return components.Component(
        "model:" + repo + ":" + quant, name or repo.split("/")[-1].removesuffix("-GGUF"), "Added models", "Language model"
        + (" that can see" if found["eyes"] and eyes else ""), quant, files, required=False, test="language", after=("engine",),
        licence=facts["licence"], model=dict(repo=repo, quant=quant, revision=found["revision"]))


def percentile(values):
    known = sorted(v for v in values if v is not None)
    return lambda v: None if v is None or not known else sum(x <= v for x in known) / len(known)


def owned():
    """Models whose files are already here, so a tie is not settled by another download."""
    parts = components.catalogue()
    have = {(p.model["repo"], p.model["quant"]) for p in parts.values() if p.model and components.installed(p)}
    return have | {(n["part"]["model"]["repo"], n["part"]["model"]["quant"]) for n in components.notes().values() if n.get("part") and n.get("done")}


def rank(profile="balanced", found=None, kind="original", refresh=False, deep=8):
    """Every model that can run here, best first, each with the facts the choice rests on."""
    import setup_steps
    want, room = PROFILES[profile], room_here(found)
    rows, source, at = models(refresh)
    rows = [m for m in rows if kind == "all" or m["kind"] == kind]
    sharp, answers = percentile([m["natint"] for m in rows]), percentile([m["w10"] for m in rows])
    pace, measured, here = bandwidth(), load(SPEEDS), owned()
    out = []
    for m in rows:
        quality = sharp(m["natint"])
        if quality is None:
            continue
        quality = .75 * quality + .25 * (answers(m["w10"]) or 0)
        whole, active = weights(m["params"])
        best = None
        for quant in [q for q in LADDER if q in m["sizes"]] or sorted(m["sizes"], key=lambda q: -m["sizes"][q])[:1]:
            size = m["sizes"][quant] * 1e9
            state, need, spare = fit(size, .9e9 if m["vision"] else 0, room)
            if state == "no" or size + 5e9 > room["disk"]:
                continue
            share = active / whole if whole else 1
            tokens = pace / (size * share) if pace and state == "card" else None
            # Without a measurement, smaller active weights still mean a quicker answer.
            swift = min(1., tokens / 70) if tokens else min(1., 5.5e9 / max(1e9, size * share)) * (1 if state == "card" else .3)
            loss = {"Q4_K_M": 0, "Q3_K_M": .05, "IQ3_M": .07, "Q2_K": .16}.get(quant, .03)
            score = want["quality"] * (quality - loss) + want["speed"] * swift
            score += .05 * bool(m["vision"]) + (.07 if m["gguf"] == PROVEN else 0) + .06 * ((m["gguf"], quant) in here and not want["split"])
            if state == "split" and share > .5:
                score -= .22     # every word would have to cross slow memory, too slow to talk with
            score -= .5 * (state == "split" and not want["split"]) + .25 * (state == "card" and spare < want["spare"])
            row = dict(repo=m["gguf"], name=m["name"], maker=m["maker"] or m["author"], params=m["params"], quant=quant, size=round(size),
                       fit=state, need=round(need), quality=round(quality, 3), better=round(100 * sharp(m["natint"])), natint=m["natint"], vision=bool(m["vision"]),
                       date=m["date"], about=m["good"], tokens=round(tokens) if tokens else None, score=round(score, 4), kind=m["kind"],
                       proven=m["gguf"] == PROVEN)
            if not best or row["score"] > best["score"]:
                best = row
        if best:
            out.append(best)
    out.sort(key=lambda r: -r["score"])
    # Facts from the model pages for the front of the list only. Offline they are simply unknown.

    def enrich(row):
        try:
            facts = look_up(row["repo"])
        except (requests.RequestException, ValueError, KeyError):
            return row.update(known=False)
        row.update(known=True, licence=facts["licence"], context=facts["context"], tools=facts["tools"], quiet=facts["quiet"],
                   languages=facts["languages"], supported=setup_steps.engine_knows(facts["kind"]), architecture=facts["kind"])
        row["score"] = round(row["score"] - .6 * (not row["supported"]) - .3 * (not facts["quiet"]) - .1 * (not facts["tools"])
                             - .08 * bool(facts["context"] and facts["context"] < 32000)
                             - .04 * bool(facts["licence"] and facts["licence"] not in OPEN), 4)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(enrich, out[:deep]))
    out[:deep] = sorted(out[:deep], key=lambda r: -r["score"])
    return dict(rows=out, source=source, at=at, room=room, measured=bool(measured))


def reasons(row, room):
    gb = lambda n: f"{n / 1e9:.1f} GB"
    said = [f"Fits in video memory with {gb(max(0, room['vram'] - row['need']))} to spare" if row["fit"] == "card"
            else "Shared between the graphics card and memory, so it answers more slowly" if room["vram"]
            else "Runs on the processor from memory"]
    if row["tokens"]:
        said.append(f"About {row['tokens']} words and word parts a second, estimated from a measurement on this PC")
    said.append(f"Scores {row['natint']:.0f} for knowledge and reasoning, as good as or better than {row['better']}% of the list")
    if row["proven"]:
        said.append("Every skill Jarvis has was tested with it")
    if row["vision"]:
        said.append("Can look at the screen and at pictures")
    if row.get("known") and row["tools"]:
        said.append("Made for using tools")
    return said


def recommend(profile="balanced", found=None, refresh=False):
    """The pick, why it was picked, and what else would do."""
    ranked = rank(profile, found, refresh=refresh)
    good = [r for r in ranked["rows"] if r.get("supported", True) and r.get("quiet", True)]
    if not good:
        return dict(ranked, profile=profile, pick=None, others=[], why=[])
    pick = good[0]
    return dict(profile=profile, pick=pick, why=reasons(pick, ranked["room"]), others=good[1:4], source=ranked["source"],
                at=ranked["at"], room=ranked["room"], measured=ranked["measured"])


if __name__ == "__main__":
    for name in PROFILES:
        result = recommend(name)
        print(name, "->", result["pick"]["name"], result["pick"]["quant"], result["pick"]["score"])
        print("   ", "\n    ".join(result["why"]))
        print("   others:", [(o["name"], o["quant"], o["fit"], o["tokens"], o["score"]) for o in result["others"]])
