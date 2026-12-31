"""Choose the desktop's next recording from YouTube Music's own search.

The catalog already ranks the well known original first. This only checks that
what comes back is the song or artist that was asked for, without a model call.
"""
import random
import re
from difflib import SequenceMatcher

import music_client
from verification import words

# Other versions of a recording. Fine when asked for, otherwise ranked down.
VERSIONS = {"cover", "karaoke", "instrumental", "remix", "mix", "slowed", "sped",
            "nightcore", "reverb", "live", "acoustic", "кавер", "караоке", "минус", "ремикс"}


def catalog(op, query):
    if not query.strip():
        return []
    try:
        return music_client.request(op, query[:200], 8)
    except (OSError, RuntimeError):
        return []


def songs(query):
    rows = catalog("songs", query)
    if rows:
        return rows
    from discovery import search  # Video search still works if the Music session fails.
    return [dict(e, artists=[e["channel"].removesuffix(" - Topic")]) for e in search(query)]


def joined(text):
    return "".join(words(text))


def alike(a, b):
    a, b = joined(a), joined(b)
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def bare(title):
    """The title without bracketed notes or featured artists."""
    title = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
    return re.sub(r"\b(?:feat|ft)\b\.?.*", " ", title, flags=re.I)


def cyrillic(text):
    return bool(re.search("[а-яё]", text, re.I))


def versions(title, asked):
    return len((set(words(title)) - set(words(asked))) & VERSIONS)


def title_match(row, song):
    score = max(alike(row["title"], song), alike(bare(row["title"]), song))
    wanted = set(words(song))
    # "Artist - Song (Official Video)" still contains every word of the song.
    if len(wanted) > 1 and wanted <= set(words(row["title"])):
        score = max(score, .85)
    return score


def artist_match(row, artist):
    wanted = set(words(artist))
    best = 0.0
    for name in row.get("artists") or [row.get("channel", "")]:
        best = max(best, alike(name, artist))
        if wanted and wanted <= set(words(name)):
            best = max(best, .9)
    return best


def best_title(rows, song, asked):
    """The closest title, preferring the original version and the catalog's order."""
    scored = [(4 * title_match(r, song) - 1.2 * versions(r["title"], asked) - .08 * rank, -rank, r)
              for rank, r in enumerate(rows) if title_match(r, song) >= .72]
    return max(scored, key=lambda x: x[:2])[2] if scored else None


def find_song(song, artist, blocked=()):
    asked = f"{artist} {song}".strip()
    if artist:
        rows = [r for r in songs(asked) if r["id"] not in blocked and artist_match(r, artist) >= .75]
        if hit := best_title(rows, song, asked):
            return hit
    # The artist may be a wrong guess, so let the title alone decide.
    rows = [r for r in songs(song) if r["id"] not in blocked]
    if hit := best_title(rows, song, asked):
        return hit
    # Titles in another alphabet can't be compared, so trust the catalog's order.
    if rows and cyrillic(rows[0]["title"]) != cyrillic(song):
        return rows[0]
    return None


def find_artist(artist, recent=(), blocked=(), choose=random.choice):
    rows = [r for r in songs(artist) if r["id"] not in blocked]
    theirs = [r for r in rows if artist_match(r, artist) >= .8]
    if not theirs and rows and cyrillic(rows[0].get("channel", "")) != cyrillic(artist):
        theirs = rows[:5]
    plain = [r for r in theirs if not versions(r["title"], artist)] or theirs
    fresh = [r for r in plain if r["id"] not in recent] or plain
    return choose(fresh[:5]) if fresh else None


def find_mood(query, recent=(), blocked=(), taste=None):
    rows = [r for r in catalog("playlist", query)
            if r["id"] not in blocked and 40 <= (r.get("duration") or 180) <= 600
            and not versions(r["title"], query)]
    rows = rows or [r for r in songs(query) if r["id"] not in blocked]
    fresh = [r for r in rows if r["id"] not in recent] or rows
    fresh = fresh[:30]
    if not fresh:
        return None
    taste = taste or {}
    weights = [1 + 2 * max(0.0, taste.get(joined(r.get("channel", "")), 0)) for r in fresh]
    return random.choices(fresh, weights)[0]


def find_similar(song, artist, blocked=()):
    seed = find_song(song, artist) if song else None
    if not song:
        # Start from the performer's best known track, or treat the name as a title.
        seed = find_artist(artist, choose=lambda top: top[0]) or find_song(artist, "", blocked)
    if not seed:
        return None
    name = seed.get("channel", "")
    for row in catalog("radio", seed["id"]):
        if row["id"] not in blocked and row["id"] != seed["id"] and alike(row["artist"], name) < .8:
            return dict(row, artists=[row["artist"]])
    return None


def desktop_pick(plan, listener, recent, learn):
    from library import preferences, artist_weights, favorites_from_history

    direct = plan["direct"]
    song, artist, game = direct["song"], direct["artist"], direct["game"]
    query = plan["topic"]
    if game and joined(game) not in joined(query):
        query = f"{game} {query}"
    votes = preferences(listener)
    blocked = {v["id"] for v in votes if v["vote"] < 0}

    if direct["similar"] and (song or artist):
        row = find_similar(song, artist, blocked)
    elif song:
        row = find_song(song, artist)  # Asking by name overrides an old dislike.
    elif artist:
        # A name with no such performer is most likely a title.
        row = find_artist(artist, recent, blocked) or find_song(artist, "", blocked)
    else:
        if learn and plan.get("usual"):
            candidates = favorites_from_history(listener)
            if candidates:
                # Preserve explicit tastes and context-specific picks made by Brain.
                seed = random.choices(candidates, [t["plays"] ** .5 for t in candidates])[0]
                match = find_song(seed["title"], seed["artist"], blocked)
                if match and match["id"] not in recent:
                    return dict(id=match["id"], artist=seed["artist"], title=match["title"], source="History")
        if not game:
            # The listener's own music comes first. Only when nothing there suits, the public playlists are asked.
            import taste as own
            try:
                rows, _ = own.suggest(query, listener, recent, blocked)
            except (ValueError, OSError, KeyError, RuntimeError):
                rows = []
            tried = 0
            while rows and tried < 3:
                pick = own.choose(rows)
                rows, tried = [r for r in rows if r is not pick], tried + 1
                hit = pick if pick["id"] else find_song(pick["title"], pick["artist"], blocked)
                if hit:
                    return dict(id=hit["id"], artist=pick["artist"], title=pick["title"], source="Library", rest=rows[:8])
        taste = {}
        if learn and not game:
            for name, weight in artist_weights(listener, plan["context"]).items():
                taste[joined(name)] = weight
        for v in votes:
            key = joined(v["artist"])
            taste[key] = taste.get(key, 0) + v["vote"]
        row = find_mood(query, recent, blocked, taste)
    if not row:
        wanted = " by ".join(filter(None, (song, artist))) or query
        raise ValueError(f"I couldn't find {wanted}. Could you say it another way?")
    name = ", ".join(row.get("artists") or [row.get("channel", "")])
    return dict(id=row["id"], artist=name, title=row["title"], source="Jarvis")
