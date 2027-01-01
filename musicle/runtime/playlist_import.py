"""Read one public playlist at a time within an import batch."""

import json, re, time, threading
from urllib.parse import urlsplit, urljoin, parse_qs
import requests
from library import db

SHORT = {"spotify.link", "spotify.app.link", "spoti.fi"}
DIRECT = {"open.spotify.com", "play.spotify.com"}
lock = threading.Lock()


def looks_like(text):
    if youtube_id(text):
        return True
    return bool(
        re.match(
            r"^(?:spotify:playlist:|https?://(?:open\.spotify\.com|play\.spotify\.com|spotify\.link|spotify\.app\.link|spoti\.fi)/)",
            text,
            re.I,
        )
    )


def playlist_id(link):
    link = link.strip()
    uri = re.fullmatch(r"spotify:playlist:([a-zA-Z0-9]{22})", link)
    if uri:
        return uri[1]
    for _ in range(5):
        u = urlsplit(link)
        if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
            break
        if u.hostname in DIRECT:
            m = re.fullmatch(
                r"/(?:intl-[\w-]+/)?(?:embed/)?playlist/([A-Za-z0-9]{22})/?", u.path
            )
            if m:
                return m[1]
            break
        if u.hostname not in SHORT:
            break
        with requests.get(link, allow_redirects=False, timeout=8, stream=True) as r:
            if not r.is_redirect:
                break
            link = urljoin(link, r.headers["Location"])
    raise ValueError("Paste a public https://open.spotify.com/playlist/… link")


def youtube_id(link):
    try:
        url = urlsplit(link.strip())
        if url.scheme=="https" and url.hostname in ("www.youtube.com","youtube.com","music.youtube.com","m.youtube.com","youtu.be"):
            key=parse_qs(url.query).get("list",[""])[0]
            if re.fullmatch(r"[A-Za-z0-9_-]{10,128}",key) and not key.startswith("RD"):
                return key
    except ValueError:
        pass
    return ""


def youtube_playlist(key):
    from yt_dlp import YoutubeDL
    with YoutubeDL(dict(quiet=True,no_warnings=True,extract_flat=True,skip_download=True,
                        socket_timeout=10,retries=1,extractor_retries=1)) as ydl:
        info=ydl.extract_info("https://www.youtube.com/playlist?list="+key,download=False)
    pid="yt:"+key
    entries=info.get("entries") or []
    tracks=[]
    for pos,it in enumerate(entries):
        if not it or it.get("availability") in ("private","premium_only","subscriber_only"):
            continue
        vid=it.get("id") or ""
        title=(it.get("track") or it.get("title") or "").strip()
        artist=(it.get("artist") or it.get("channel") or it.get("uploader") or "").removesuffix(" - Topic").strip()
        if not re.fullmatch(r"[a-zA-Z0-9_-]{11}",vid) or not artist or not title:
            continue
        tracks.append((pid,pos,artist,title,it.get("duration") or 0,vid))
    if not tracks:
        raise ValueError("No available tracks. Use a public YouTube playlist, not a mix.")
    with db() as c:
        c.execute("insert or replace into public_lists values(?,?,?,?)",
                  (pid,info.get("title") or "YouTube",len(entries),time.time()))
        c.execute("delete from public_entries where pid=?",(pid,))
        c.executemany("insert into public_entries(pid,pos,artist,title,seconds,original_video) values(?,?,?,?,?,?)",tracks)
        c.executemany("insert into library values(?,?,?) on conflict(artist,title) do update set video=coalesce(library.video,excluded.video)",
                      [(a,t,v) for _,_,a,t,_,v in tracks])
    return pid


def fetch(link):
    key=youtube_id(link)
    if key:
        return youtube_playlist(key)
    pid = playlist_id(link)
    r = requests.get(
        "https://open.spotify.com/embed/playlist/" + pid,
        timeout=14,
        allow_redirects=False,
    )
    if r.status_code != 200:
        raise ValueError("Playlist unavailable. Check sharing or import an export.")
    from bs4 import BeautifulSoup       # only for a Spotify link, so nobody waits for it at the start
    node = BeautifulSoup(r.content, "html.parser").find(id="__NEXT_DATA__")
    if not node:
        raise ValueError("Spotify did not expose the playlist. Try a file export.")
    try:
        e = json.loads(node.string)["props"]["pageProps"]["state"]["data"]["entity"]
        if e["id"] != pid or e["type"] != "playlist":
            raise KeyError()
        items = e["trackList"]
        if not isinstance(items, list):
            raise KeyError()
    except (ValueError, KeyError, TypeError):
        raise ValueError("No public playlist. Use your own export or Spotify sign-in.")
    rows = []
    for pos, it in enumerate(items):
        if not isinstance(it, dict) or not str(it.get("uri", "")).startswith(
            "spotify:track:"
        ):
            continue
        title = (it.get("title") or "").replace("\xa0", " ").strip()
        artist = (it.get("subtitle") or "").replace("\xa0", " ").strip()
        if title and artist:
            rows.append((pid, pos, artist, title, (it.get("duration") or 0) / 1000))
    if not rows:
        raise ValueError("No public tracks found. Try a playlist export.")
    name = e.get("title") or e.get("name") or "Playlist"
    with db() as c:
        c.execute(
            "insert or replace into public_lists values(?,?,?,?)",
            (pid, name, len(items), time.time()),
        )
        c.execute("delete from public_entries where pid=?", (pid,))
        c.executemany(
            "insert into public_entries(pid,pos,artist,title,seconds) values(?,?,?,?,?)",
            rows,
        )
        c.executemany(
            "insert or ignore into library values(?,?,null)",
            [(a, t) for _, _, a, t, _ in rows],
        )
    return pid


def lists():
    with db() as c:
        return c.execute(
            "select pid,name from public_lists order by stamp desc"
        ).fetchall()


def contents(pid):
    with db() as c:
        size = c.execute(
            "select exposed from public_lists where pid=?", (pid,)
        ).fetchone()[0]
        rows = c.execute(
            "select p.artist,p.title,coalesce(p.original_video,l.video),p.attempted from public_entries p join library l using(artist,title) where pid=? order by p.pos",
            (pid,),
        ).fetchall()
    return size, [
        dict(artist=a, title=t, id=v, source="Library", attempted=attempt)
        for a, t, v, attempt in rows
    ]


def resolve(artist, title, seconds):
    from discovery import search, words

    primary = artist.split(", ")[0].split(";")[0]
    query = primary + " - " + title
    desired = set(words(query))
    variants = set(
        "cover remix slowed sped karaoke nightcore instrumental live reverb acoustic tribute".split()
    )
    found = []
    for hit in search(query):
        tokens = set(words(hit["title"] + " " + hit["channel"]))
        if not desired <= tokens or (tokens - desired) & variants:
            continue
        delta = abs(hit["duration"] - seconds) if seconds else 0
        if delta > max(14, seconds * 0.085):
            continue
        score = (
            (2 if "Topic" in hit["channel"] else 0)
            + int("official" in tokens)
            - delta / 4
        )
        found.append((score, hit["id"]))
    return max(found)[1] if found else None


def prepare(update, running):
    with lock:
        while running():
            with db() as c:
                row = c.execute("""select p.artist,p.title,p.seconds from public_entries p
                  join public_lists using(pid) join library l using(artist,title)
                  where l.video is null and p.attempted=0 order by stamp desc,pos limit 1""").fetchone()
            if not row:
                return
            a, t, d = row
            vid = resolve(a, t, d)
            with db() as c:
                if vid:
                    c.execute(
                        "update library set video=? where artist=? and title=? and video is null",
                        (vid, a, t),
                    )
                c.execute(
                    "update public_entries set attempted=1 where artist=? and title=?",
                    (a, t),
                )
            update()
            time.sleep(0.7)
