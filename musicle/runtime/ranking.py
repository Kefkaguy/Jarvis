"""Low latency ranking from frozen acoustic, semantic and affect evidence."""

import json, sqlite3
from lazy import Lazy
from functools import lru_cache
from models import ROOT
from encoder import text_vectors

torch, F = Lazy("torch"), Lazy("torch.nn.functional")

V = ROOT.parent / "v03"
W = ROOT.parent / "v04"
M = W / "meaning"
STYLES = ["Blues", "Classical", "Country", "Easy Listening", "Electronic", "Experimental", "Folk", "Hip-Hop",
          "Instrumental", "International", "Jazz", "Old-Time / Historic", "Pop", "Rock", "Soul-RnB", "Spoken"]


def read(path):
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def unit(x):
    return F.normalize(x, dim=-1)


@lru_cache(1)
def catalog():
    if not (M / "index.pt").exists():  # the optional research catalogue is not part of the app
        return [], torch.zeros(0, 384), torch.zeros(0, 1024)
    bank = torch.load(M / "index.pt", map_location="cpu", weights_only=True)
    with read(V / "catalog.sqlite") as db:
        rows = {i: json.loads(s) for i, s in db.execute("select id,meta from tracks")}
    with read(W / "culture.sqlite") as db:
        genres = {
            i.split(":")[1]: s.split(" | ")[0]
            for i, s in db.execute(
                "select id,description from concepts where id like 'genre:%'"
            )
        }
    tracks = []
    for i, e in zip(bank["ids"], bank["emotion"].tolist()):
        r = rows[i]
        tags = list(
            dict.fromkeys(
                [r["genre"]]
                + [genres[str(g)] for g in json.loads(r["genres"]) if str(g) in genres]
            )
        )
        tracks.append(
            dict(
                id="fma:" + str(i),
                title=r["title"],
                artist=r["credit"],
                language=r["language"] or None,
                year=int(r["released"][:4])
                if (r["released"] or "")[:4].isdigit()
                else None,
                contexts=[],
                tags=tags,
                energy=e[1],
                valence=e[0],
                source="local_preview",
                license=r["license_url"],
                playback="/v1/previews/" + str(i),
            )
        )
    # Build a fixed projection once. Waveform evidence can influence similarity even without tags.
    z = unit(bank["semantic"] + bank["observed"] + bank["culture"] + bank["tags"])
    acoustic = bank["acoustic"]
    return tracks, z, unit(acoustic - acoustic.mean(0))


@lru_cache(1)
def center():
    """What every music phrase has in common. Taking it away leaves what sets them apart."""
    return text_vectors(STYLES).mean(0)


def query(intent):
    phrase = intent["desired"]
    if intent.get("context") and intent["context"] not in phrase:
        phrase += " " + intent["context"]
    words = [phrase] + intent["avoid"]
    z = unit(text_vectors(words, True) - center())
    return unit(z[0] - 0.65 * z[1:].mean(0)) if len(words) > 1 else z[0]


def eligible(t, intent, exclude):
    if intent["year_from"] and (not t["year"] or t["year"] < intent["year_from"]):
        return False
    if intent["year_to"] and (not t["year"] or t["year"] > intent["year_to"]):
        return False
    if t["id"] in exclude:
        return False
    if intent["language"] and t["language"] != intent["language"]:
        return False
    if t["language"] in intent["excluded_languages"]:
        return False
    if intent["artist"] and t["artist"].casefold() != intent["artist"].casefold():
        return False
    if (
        intent["min_valence"]
        and t["valence"] is not None
        and t["valence"] < intent["min_valence"]
    ):
        return False
    if set(a.casefold() for a in intent["avoid"]) & set(
        x.casefold() for x in t["tags"]
    ):
        return False
    if (
        intent["min_valence"]
        and t["valence"] is None
        and any(
            x.casefold() in {"depressing", "sad", "gloomy", "грустная", "տխուր"}
            for x in t["tags"]
        )
    ):
        return False
    return True


def prepare(session):
    req = session["input"]
    intent = session["intent"]
    q = session["q"]
    items = []
    text = []
    audio = []
    exclude = set(req.exclude)
    if req.use_local:
        lib, z, w = catalog()
        idx = [i for i, t in enumerate(lib) if eligible(t, intent, exclude)]
        items.extend(lib[i] for i in idx)
        text.append(z[idx])
        audio.append(w[idx])
    app = [
        dict(t.model_dump(), playback=None)
        for t in req.tracks
        if eligible(t.model_dump(), intent, exclude)
    ]
    if app:
        items.extend(app)
        text.append(
            unit(
                text_vectors(
                    [
                        ", ".join([*t["contexts"], *t["tags"], t["artist"], t["title"]])
                        for t in app
                    ]
                )
                - center()
            )
        )
        audio.append(torch.zeros(len(app), 1024))
    if not items:
        session.update(items=[], queue=[])
        return
    z = torch.cat(text)
    w = torch.cat(audio)
    affect = torch.tensor(
        [[t["valence"] or 5, t["energy"] or 5] for t in items], dtype=torch.float32
    )
    target = torch.tensor([intent["valence"] or 5, intent["energy"] or 5])
    mask = torch.tensor([intent["valence"] is not None, intent["energy"] is not None])
    known = torch.tensor(
        [[t["valence"] is not None, t["energy"] is not None] for t in items]
    )
    distance = torch.where(known, (affect - target).abs(), 2.0)
    penalties = (distance * mask).sum(1) * 0.17
    if intent["min_valence"]:
        penalties += 0.3 * (~known[:, 0])
    lexical = torch.tensor(
        [
            float(
                any(
                    g and g.casefold() in intent["desired"].casefold()
                    for g in t["tags"]
                )
            )
            for t in items
        ]
    )
    base = (
        (
            z @ q
            if intent["desired"] != "music" or intent["context"]
            else torch.zeros(len(items))
        )
        + 0.38 * lexical
        - penalties
    )
    if intent["context"] and app:
        # Compare open vocabulary playlist/activity descriptions in the same space.
        phrases = list(dict.fromkeys(p for t in app for p in t["contexts"] if p))
        if phrases:
            vectors = unit(text_vectors([intent["context"]] + phrases) - center())
            sims = dict(zip(phrases, (vectors[1:] @ vectors[0]).tolist()))
            base[-len(app) :] += 0.45 * torch.tensor(
                [max([0.0] + [sims[p] for p in t["contexts"] if p]) for t in app]
            )
    if session["recent"]:
        import time

        now = time.time()
        base -= torch.tensor(
            [
                max(0.0, 1 - (now - session["recent"].get(t["id"], 0)) / 86400) * 0.5
                for t in items
            ]
        )
    feature = unit(torch.cat([z, w * 0.65, (affect - 5) / 4], dim=1))
    context = unit(torch.cat([q, (target - 5) / 3]))
    session.update(items=items, base=base, feature=feature, context=context)


def fit(session, history):
    # Kernel ridge on explicit judgments. Interaction kernel changes the same song's
    # contribution with request similarity. Implicit skips only affect this session.
    if not history:
        return None
    contexts = torch.stack([r[0] for r in history])
    songs = torch.stack([r[1] for r in history])
    labels = torch.tensor([float(r[2]) for r in history])
    # A positive semidefinite product kernel shares evidence across related
    # requests, recordings and artist catalogs without assuming universal taste.
    artists = [r[3] for r in history]
    ids = [r[4] for r in history]

    def same(keys):
        return torch.tensor([[float(bool(a) and a == b) for a in keys] for b in keys])

    gram = torch.exp(5 * ((contexts @ contexts.T) - 1)) * (
        songs @ songs.T + 0.8 * same(artists) + same(ids)
    )
    alpha = torch.linalg.solve(gram + 0.35 * torch.eye(len(history)), labels)
    weights = alpha * torch.exp(5 * ((contexts @ session["context"]) - 1))
    from collections import Counter

    prior, exact = Counter(), Counter()
    for a, i, v in zip(artists, ids, weights.tolist()):
        if a:
            prior[a] += 0.8 * v
        exact[i] += v
    bonus = torch.tensor(
        [prior[t["artist"].casefold()] + exact[t["id"]] for t in session["items"]]
    )
    return session["feature"] @ (songs.T @ weights) + bonus


def rank(session, history, keep=False):
    items = session["items"]
    if not items:
        return
    score = session["base"].clone()
    features = session["feature"]
    pref = fit(session, history)
    if pref is not None:
        score += 0.85 * torch.tanh(pref)
    session["pref"] = pref
    for i in session["skips"][-4:]:
        score -= 0.12 * (features @ features[i]).clamp_min(0)
    queue = session["queue"][:1] if keep else []
    artists = set()
    titles = set()
    for i in session["seen"] | set(queue):
        score[i] = -torch.inf
        titles.add((items[i]["artist"].casefold(), items[i]["title"].casefold()))
    if session["seen"] and not queue and session["queue"]:
        artists.add(items[session["queue"][0]]["artist"].casefold())
    for i in queue:
        artists.add(items[i]["artist"].casefold())
    # Prefer variety without discarding scarce language matches.
    deferred = []
    for i in score.argsort(descending=True).tolist():
        if len(queue) >= session["input"].limit:
            break
        if not score[i].isfinite():
            break
        t = items[i]
        a = t["artist"].casefold()
        pair = (a, t["title"].casefold())
        if pair in titles:
            continue
        titles.add(pair)
        if a in artists:
            deferred.append(i)
            continue
        queue.append(i)
        artists.add(a)
    session["queue"] = (queue + deferred)[: session["input"].limit]
    session["scores"] = score
