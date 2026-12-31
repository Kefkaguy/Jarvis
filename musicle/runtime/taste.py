"""The listener's own music, understood: genre, mood and energy of every song in the library, and what suits a request.

It works with the names of songs the listener put into the library or imported from their own data. Genres of artists come from Wikidata,
which anyone may use. Mood and energy are judged by the local model from artist, title and genre, and only counted when it knows the song or
the genre speaks for itself. Nothing is read from a streaming account's interface here, their rules do not allow that.
"""
from collections import Counter
import json
import random
import re
import threading
import time
import requests
import conversation
import library

MOODS = ["calm", "ambient", "dreamy", "sad", "romantic", "happy", "party", "energetic", "aggressive", "dark", "epic", "nostalgic", "focus", "sleep"]
AGENT = {"User-Agent": "JarvisAssistant/3.0 (personal desktop assistant)"}
WIKIDATA = "https://query.wikidata.org/sparql"
BATCH = 10
_running = threading.Lock()


def table(c):
    c.execute("""create table if not exists track_facts(artist text, title text, genre text, moods text, energy integer, sure integer,
              at real, primary key(artist,title))""")
    c.execute("create table if not exists artist_genres(artist text primary key, genres text, at real)")


def lead(artist):
    """The first of several credited artists."""
    return re.split(r"\s*(?:,|;| & | feat\.? | ft\.? | x )\s*", artist, maxsplit=1, flags=re.I)[0].strip()


# --- open facts about artists

def wikidata(names):
    """Genres for up to 50 artists in one question: {name: [genres]}. Only entries that MusicBrainz knows as an artist count, so a film or a
    town of the same name does not."""
    quoted = " ".join(json.dumps(n, ensure_ascii=False) + "@" + lang for n in names for lang in ("en", "ru"))
    r = requests.get(WIKIDATA, headers=AGENT, timeout=20, params=dict(format="json", query=f"""select ?name ?genre where {{
        values ?name {{ {quoted} }} ?a rdfs:label ?name; wdt:P434 []; wdt:P136 ?g. ?g rdfs:label ?genre. filter(lang(?genre)="en") }} limit 600"""))
    r.raise_for_status()
    out = {}
    for row in r.json()["results"]["bindings"]:
        found = out.setdefault(row["name"]["value"], [])
        if row["genre"]["value"] not in found and len(found) < 5:
            found.append(row["genre"]["value"])
    return out


JUDGE = f"""You know music. For every song in songs, judged by its artist, title and the genres given for the artist:
genre: its main genre in one to three words, lowercase, such as ambient, techno, russian pop, phonk, drum and bass.
moods: one to three that fit best, from {", ".join(MOODS)}.
energy: 1 very calm, 2 calm, 3 middling, 4 lively, 5 intense.
sure: true only when you know this song or its genre leaves no doubt. false when you go by the title alone.
Answer for every number once, in order."""


def judge(rows, genres):
    songs = [dict(n=n, artist=a, title=t, genres=genres.get(lead(a), [])) for n, (a, t) in enumerate(rows, 1)]
    one = dict(type="object", additionalProperties=False, required=["n", "genre", "moods", "energy", "sure"], properties=dict(
        n=dict(type="integer", minimum=1, maximum=len(rows)), genre=dict(type="string", maxLength=32),
        moods=dict(type="array", minItems=1, maxItems=3, items=dict(type="string", enum=MOODS)),
        energy=dict(type="integer", minimum=1, maximum=5), sure=dict(type="boolean")))
    text = conversation.turn(JUDGE, dict(songs=songs), dict(type="object", additionalProperties=False, required=["songs"], properties=dict(
        songs=dict(type="array", minItems=len(rows), maxItems=len(rows), items=one))), max_tokens=70 * len(rows) + 60, temperature=0, passive=True, slot=3)
    return {rows[s["n"] - 1]: s for s in json.loads(text)["songs"]}


def missing():
    with library.db() as c:
        table(c)
        return c.execute("""select artist,title from library l where not exists(select 1 from track_facts f where f.artist=l.artist and f.title=l.title)
                            and not exists(select 1 from from_accounts x where x.artist=l.artist and x.title=l.title) order by l.rowid""").fetchall()


def analyse(progress=lambda done, total: None, active=lambda: True, rest=.4):
    """Works through what is new in the library. Can stop at any time and goes on where it stopped."""
    if not _running.acquire(blocking=False):
        return False
    try:
        left = missing()
        with library.db() as c:
            whole = c.execute("select count(*) from library").fetchone()[0]
        while left and active():
            rows = left[:BATCH]
            names = list(dict.fromkeys(lead(a) for a, _ in rows))
            with library.db() as c:
                known = {a: json.loads(g) for a, g in c.execute(f"select artist,genres from artist_genres where artist in ({','.join('?' * len(names))})", names)}
            if new := [n for n in names if n not in known]:
                try:
                    found = wikidata(new)
                    known |= {n: found.get(n, []) for n in new}
                    with library.db() as c:
                        c.executemany("insert or replace into artist_genres values(?,?,?)", [(n, json.dumps(found.get(n, []), ensure_ascii=False), time.time()) for n in new])
                except (requests.RequestException, ValueError, KeyError):
                    pass        # judged without them, better than waiting for the internet
            facts = judge(rows, known)
            with library.db() as c:
                c.executemany("insert or replace into track_facts values(?,?,?,?,?,?,?)", [
                    (a, t, f["genre"].strip().lower().removesuffix(" music"), json.dumps(f["moods"]), f["energy"], int(f["sure"]), time.time()) for (a, t), f in facts.items()])
            left = [r for r in left if r not in facts]
            progress(whole - len(left), whole)
            time.sleep(rest)        # speech and answers come first
        return not left
    finally:
        _running.release()


def songs():
    with library.db() as c:
        table(c)
        return [dict(artist=a, title=t, id=v, genre=g, moods=json.loads(m), energy=e, sure=bool(s)) for a, t, v, g, m, e, s in c.execute("""
            select l.artist,l.title,l.video,f.genre,f.moods,f.energy,f.sure from library l join track_facts f using(artist,title)""")]


def plays(listener):
    with library.db() as c:
        return {(a, t): n for a, t, n in c.execute("select artist,title,sum(plays) from history_taste where listener=? group by artist,title", (listener,))}


def profile(listener="local01"):
    """The taste in numbers, for the page and in short for his prompts."""
    rows, heard = songs(), plays(listener)
    if not rows:
        return dict(songs=0, waiting=len(missing()), genres=[], moods=[], artists=[], energy=None, words="")
    weight = lambda r: 1 + min(4, heard.get((r["artist"], r["title"]), 0) ** .5)
    genres, moods, artists = Counter(), Counter(), Counter()
    for r in rows:
        w = weight(r)
        genres[r["genre"].removesuffix(" music")] += w
        artists[lead(r["artist"])] += w
        for m in r["moods"]:
            moods[m] += w
    whole = sum(weight(r) for r in rows)
    top = lambda c, n: [dict(name=k, share=round(v / whole, 3)) for k, v in c.most_common(n)]
    out = dict(songs=len(rows), waiting=len(missing()), genres=top(genres, 8), moods=top(moods, 8), artists=top(artists, 8),
               energy=round(sum(r["energy"] * weight(r) for r in rows) / whole, 1), heard=sum(heard.values()))
    out["words"] = (f"{', '.join(g['name'] for g in out['genres'][:5])}; moods {', '.join(m['name'] for m in out['moods'][:4])}; "
                    f"often {', '.join(a['name'] for a in out['artists'][:6])}")
    return out


WISH = f"""What music does this request ask for? moods: every one of {", ".join(MOODS)} that fits, best first, empty when it names no mood, use or
feeling. low and high: the range of energy that fits, 1 very calm to 5 intense. names_genre: whether a genre of music is written in the
request itself. genres: that genre in English, lowercase, empty when names_genre is false. never: moods that would spoil it."""


def wish(request):
    mood = dict(type="string", enum=MOODS)
    want = json.loads(conversation.turn(WISH, dict(request=request), dict(
        type="object", additionalProperties=False, required=["moods", "low", "high", "names_genre", "genres", "never"], properties=dict(names_genre=dict(type="boolean"),
            moods=dict(type="array", maxItems=4, items=mood), low=dict(type="integer", minimum=1, maximum=5), high=dict(type="integer", minimum=1, maximum=5),
            genres=dict(type="array", maxItems=3, items=dict(type="string", maxLength=24)), never=dict(type="array", maxItems=4, items=mood))),
        max_tokens=130, temperature=0))
    return want if want["names_genre"] else dict(want, genres=[])


def fit(song, want, heard=0):
    """How well a song of the library suits, 0 when it does not."""
    if any(m in want["never"] for m in song["moods"]):
        return 0.
    named = [g for g in want["genres"] if g in song["genre"] or song["genre"] in g]
    if want["genres"] and not named:
        return 0.
    shared = [1 / (1 + .35 * want["moods"].index(m)) for m in song["moods"] if m in want["moods"]]
    if want["moods"] and not shared:
        return 0.
    low, high = sorted((want["low"], want["high"]))
    off = max(0, low - song["energy"], song["energy"] - high)
    if off > 1:
        return 0.
    return (sum(shared) + 1.2 * bool(named) + .3) * (1 if song["sure"] else .45) * (.45 if off else 1) * (1 + .15 * min(4, heard ** .5))


def suggest(request, listener="local01", recent=(), blocked=()):
    """(songs of the library that suit, best first; what was wanted). Empty when the library has nothing for it."""
    rows = songs()
    if len(rows) < 5:
        return [], None
    want = wish(request)
    if not want["moods"] and not want["genres"]:
        return [], want
    heard = plays(listener)
    scored = [(fit(r, want, heard.get((r["artist"], r["title"]), 0)), r) for r in rows if r["id"] not in recent and r["id"] not in blocked]
    scored = sorted(((s, r) for s, r in scored if s > .5), key=lambda p: -p[0])
    return [dict(r, score=round(s, 2)) for s, r in scored], want


def choose(rows, pick=random.choices):
    """Not always the same one: better songs are likelier."""
    best = rows[:12]
    return pick(best, [r["score"] ** 2 for r in best])[0]
