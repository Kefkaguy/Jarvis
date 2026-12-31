"""Library transfer and local feedback are intentionally independent."""

import sqlite3, json, csv, time, hashlib, io, math, zipfile
from collections import Counter
from assets import HOME
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def db():
    c = sqlite3.connect(HOME / "musicle.sqlite", timeout=8)
    c.executescript("""CREATE TABLE IF NOT EXISTS library(artist text,title text,video text,PRIMARY KEY(artist,title));
 CREATE TABLE IF NOT EXISTS public_lists(pid text primary key,name text,exposed integer,stamp real);
 CREATE TABLE IF NOT EXISTS public_entries(pid text,pos integer,artist text,title text,seconds real,attempted integer default 0,primary key(pid,pos));
 CREATE TABLE IF NOT EXISTS votes(listener text,video text,artist text,title text,vote integer,stamp real,PRIMARY KEY(listener,video));""")
    if "original_video" not in {r[1] for r in c.execute("pragma table_info(public_entries)")}:
        c.execute("alter table public_entries add column original_video text")
    c.execute("create table if not exists seeds(listener text,pid text,activity text,primary key(listener,pid))")
    c.execute("""create table if not exists history_taste(listener text,source text,artist text,title text,
              plays integer,primary key(listener,source,artist,title))""")
    c.execute("""create index if not exists disliked_credits on votes(listener,artist collate nocase,
              title collate nocase) where vote < 0""")
    # Songs copied through a service's own interface. Its rules keep them away from the model, so they are only listed and played.
    c.execute("create table if not exists from_accounts(artist text,title text,primary key(artist,title))")
    try:
        with c:
            yield c
    finally:
        c.close()


def save(rows, account=False):
    rows = [(a.strip(), t.strip()) for a, t in rows if a and t]
    with db() as c:
        if account:
            c.executemany("""insert or ignore into from_accounts select ?1,?2
                             where not exists(select 1 from library where artist=?1 and title=?2)""", rows)
        before = c.total_changes
        c.executemany("insert or ignore into library values(?,?,null)", rows)
        return c.total_changes - before


def imported():
    with db() as c:
        return [
            dict(artist=a, title=t, id=v, source="Library")
            for a, t, v in c.execute(
                "select artist,title,video from library order by rowid desc"
            )
        ]


def remember(listener, t, vote):
    with db() as c:
        c.execute(
            "insert or replace into votes values(?,?,?,?,?,?)",
            (listener, t["id"], t["artist"], t["title"], vote, time.time()),
        )


TABLES = ("library", "public_lists", "public_entries", "votes", "seeds", "history_taste", "from_accounts", "track_facts", "artist_genres")


def size():
    with db() as c:
        return dict(songs=c.execute("select count(*) from library").fetchone()[0], lists=c.execute("select count(*) from public_lists").fetchone()[0])


def wipe():
    """The whole music section, as on the first day."""
    with db() as c:
        there = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
        for t in TABLES:
            if t in there:
                c.execute(f"delete from {t}")


def preferences(listener):
    with db() as c:
        return [
            dict(id=i, artist=a, title=t, vote=v, source="Favorites")
            for i, a, t, v in c.execute(
                "select video,artist,title,vote from votes where listener=? order by stamp desc",
                (listener,),
            )
        ]


def associate(listener,pid,activity):
    if not pid.startswith("yt:"):
        return
    with db() as c:
        c.execute("insert or replace into seeds values(?,?,?)",(listener,pid,activity.strip().casefold()))


def seeds(listener, activity):
    with db() as c:
        return [dict(artist=a,title=t,id=v,source="Library",specific=bool(activity_key)) for a,t,v,activity_key in c.execute("""
          select p.artist,p.title,coalesce(p.original_video,l.video) vid,s.activity
          from seeds s join public_entries p using(pid) join library l using(artist,title)
          left join votes v on v.listener=s.listener and v.video=coalesce(p.original_video,l.video)
          where s.listener=? and s.pid like 'yt:%' and s.activity in ('',?) and coalesce(v.vote,0)>=0
          order by (s.activity<>'') desc, coalesce(v.vote,0) desc,p.pos limit 1500
        """,(listener,activity.casefold()))]


def personalize(listener, rows, activity=None):
    prefs = preferences(listener)
    artist = artist_weights(listener, activity) if activity is not None else Counter()
    for x in prefs:
        artist[x["artist"].casefold()] += x["vote"]
    banned = {x["id"] for x in prefs if x["vote"] < 0}
    return [
        t
        for i, t in sorted(
            enumerate(rows),
            key=lambda p: p[0] - 3 * max(-2, min(2, artist[p[1]["artist"].casefold()])),
        )
        if t["id"] not in banned
    ]


def export_rows(path):
    """Read only music credits and coarse listening evidence from a file chosen by the listener."""
    kind = Path(path).suffix.lower()
    if kind == ".zip":
        yield from archive_rows(path)
        return
    with Path(path).open(encoding="utf-8-sig") as f:
        yield from file_rows(f, kind)


def archive_rows(path):
    """The archive Spotify and Google send, as it is. Only its music lists are read, nothing is unpacked to the disk."""
    found = 0
    with zipfile.ZipFile(path) as whole:
        for info in whole.infolist():
            kind = Path(info.filename).suffix.lower()
            if info.is_dir() or kind not in (".json", ".csv") or info.file_size > 300_000_000:
                continue
            try:
                with whole.open(info) as raw:
                    for row in file_rows(io.TextIOWrapper(raw, encoding="utf-8-sig"), kind):
                        found += 1
                        yield row
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, csv.Error):   # address books, payments and the like look different
                continue
    if not found:
        raise ValueError("There are no songs in that archive. For Google choose YouTube and YouTube Music, with the history as JSON.")


def file_rows(f, kind):
    if kind == ".csv":
        entries = csv.DictReader(f)
    else:
        data = json.load(f)
        if isinstance(data, list):
            entries = data
        elif isinstance(data, dict):
            entries = list(data.get("tracks") or [])
            for playlist in data.get("playlists") or [data]:
                if isinstance(playlist, dict):
                    entries.extend(playlist.get("items") or [])
        else:
            raise ValueError("Choose a music history or playlist export.")
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        item = entry.get("track") if isinstance(entry.get("track"), dict) else entry
        artist = (item.get("master_metadata_album_artist_name") or item.get("artistName") or
                  item.get("Artist Name(s)") or item.get("Artist") or item.get("artist") or
                  item.get("Artist Name 1") or item.get("Artist names") or item.get("Artist Names") or
                  item.get("Channel Title"))
        title = (item.get("master_metadata_track_name") or item.get("trackName") or
                 item.get("Track Name") or item.get("Song Title") or item.get("Song title") or item.get("Title") or item.get("title") or
                 item.get("Video Title") or item.get("track"))
        # Takeout watch history mixes videos and songs. Restrict it to Music links or Topic channels.
        if item.get("subtitles") and isinstance(title, str):
            subtitles = item["subtitles"]
            if not isinstance(subtitles, list) or not isinstance(subtitles[0], dict):
                continue
            channel = subtitles[0].get("name") or ""
            if not isinstance(channel, str):
                continue
            if not (str(item.get("titleUrl", "")).startswith("https://music.youtube.com/")
                    or channel.endswith(" - Topic")):
                continue
            artist = channel.removesuffix(" - Topic")
            title = title.removeprefix("Watched ")
        if not isinstance(artist, str) or not isinstance(title, str):
            continue
        artist, title = artist.strip(), title.strip()
        if not artist or not title:
            continue
        ms = entry.get("ms_played", entry.get("msPlayed"))
        heard = ms is None or (isinstance(ms, (int, float)) and ms >= 30000)
        yield artist, title, int(heard and entry.get("skipped") is not True)


def import_exports(paths, listener=None):
    """Re-importing identical credited plays is idempotent. Never store raw history, times or paths."""
    added = learned = 0
    with db() as c:
        for path in paths:
            counts = Counter()
            for artist, title, heard in export_rows(path):
                counts[artist, title] += heard
            if not counts:
                raise ValueError(f"No music credits in {Path(path).name}. Choose a file with artist and title fields.")
            c.executemany("delete from from_accounts where artist=? and title=?", list(counts))     # now it is the listener's own data
            before = c.total_changes
            c.executemany("insert or ignore into library values(?,?,null)", counts.keys())
            added += c.total_changes - before
            if listener:
                source = hashlib.sha256(json.dumps(sorted(counts.items())).encode()).hexdigest()
                before = c.total_changes
                c.executemany("insert or ignore into history_taste values(?,?,?,?,?)",
                              ((listener, source, a, t, n) for (a, t), n in counts.items() if n))
                learned += c.total_changes - before
    return added, learned


def file_import(path):
    return import_exports([path])[0]


def favorites_from_history(listener, limit=100):
    """Listening frequency is weak evidence. A local dislike always excludes that track."""
    with db() as c:
        return [dict(artist=a, title=t, plays=n) for a, t, n in c.execute("""
            select h.artist,h.title,sum(h.plays) as n from history_taste h
            where h.listener=? and not exists (select 1 from votes v where v.listener=h.listener
                and v.vote<0 and v.artist=h.artist collate nocase and v.title=h.title collate nocase)
            group by h.artist,h.title order by n desc, h.artist,h.title limit ?
        """, (listener, limit))]


def artist_weights(listener, activity):
    weights = Counter()
    with db() as c:
        for artist, count in c.execute("""select artist,sum(plays) from history_taste
                                       where listener=? group by artist""", (listener,)):
            weights[artist.casefold()] += min(.8, .15 * math.log2(1 + count))
    for track in seeds(listener, activity):
        key = track["artist"].casefold()
        weights[key] = max(weights[key], .5 if track["specific"] else .2)
    return weights


def clear_learning(listener):
    with db() as c:
        for table in ("history_taste", "seeds"):
            c.execute(f"delete from {table} where listener=?", (listener,))


def lookup(t):
    from discovery import match

    a = t["artist"].split(";")[0]
    pair = match(a, t["title"], "manual", "Library", "")
    if not pair:
        raise ValueError("No matching recording found")
    vid = pair[0].id[3:]
    with db() as c:
        c.execute(
            "update library set video=? where artist=? and title=?",
            (vid, t["artist"], t["title"]),
        )
    return dict(t, id=vid)


def prepare_library():
    for t in imported():
        if t["id"]:
            continue
        try:
            lookup(t)
        except ValueError:
            continue
        time.sleep(1.5)
