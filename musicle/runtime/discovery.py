"""On-demand public metadata. No listener ID or audio sent to providers."""

import re, time, requests, yt_dlp, threading
from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED
from urllib.parse import urlencode
from collections import Counter
from datetime import date
from verification import check, words, era_candidates
from conversation import infer
from intent import Track
from functools import lru_cache

pool = ThreadPoolExecutor(5)
dates = ThreadPoolExecutor(3,thread_name_prefix="release")
catalog_workers=ThreadPoolExecutor(2,thread_name_prefix="catalog")
YT = "https://www.youtube.com/"
DZ = "https://api.deezer.com/"


def safe(x):
    return 1 < len(x) < 145 and not re.search(
        r"@|https?:|www\.|[\r\n]|(?:\d[ -]?){9}", x, re.I
    )


def canon(name):
    return "".join(words(name))


def video(vid):
    return YT + "watch?v=" + vid


def good(e):
    return (
        re.fullmatch("[a-zA-Z0-9_-]{11}", e.get("id") or "")
        and 65 <= (e.get("duration") or 0) <= 480
        and e.get("availability") in (None, "public", "unlisted")
        and e.get("title")
        and e.get("channel")
        and not re.search(
            r"\b(type beat|karaoke|караоке|tutorial|reaction|playlist|плейлист|hour|фрагмент|snippet|teaser|обзор|тизер)\b",
            e["title"],
            re.I,
        )
    )


@lru_cache(180)
def listing(url, bucket):
    with yt_dlp.YoutubeDL(
        dict(
            extract_flat=True,
            skip_download=True,
            quiet=True,
            no_warnings=True,
            playlistend=16,
            socket_timeout=5,
            retries=0,
            extractor_retries=0,
        )
    ) as y:
        return list(y.extract_info(url, download=False)["entries"])


def fetch(url):
    try:
        return listing(url, int(time.time() // 1800))
    except (
        yt_dlp.utils.DownloadError,
        KeyError,
        ValueError,
        requests.RequestException,
    ):
        return []


def search(q):
    if not safe(q):
        return []
    return [e for e in fetch("ytsearch10:" + q) if good(e)]


@lru_cache(128)
def _songs(q,bucket):
    from music_client import request
    return [r for r in request("songs",q,2.5) if good(r)]


def music_search(q):
    if not safe(q):
        return []
    try:
        return _songs(q,int(time.monotonic()//900))
    except (OSError,RuntimeError,ValueError):
        return []


def _scene_pages(name):
    pages={}
    for row in dz("search/playlist",q=name,limit=6)[:4]:
        if canon(name) in canon(row["title"]):
            pages[row["link"]]=(row["title"],pool.submit(
                dz,"playlist/"+str(row["id"])+"/tracks",limit=75),False)
    return pages


@lru_cache(48)
def _prime(kind,name,bucket):
    fn=_scene_pages if kind=="game" else music_search
    return catalog_workers.submit(fn,name)


def prime(kind,name):
    if safe(name) and canon(name):
        return _prime(kind,name,int(time.monotonic()//900))


def entry(e, label, link, kind, credit=None):
    name = e["title"]
    a = e["channel"].removesuffix(" - Topic")
    parts = re.split(r"\s+[-–—]\s+", name, 1)
    if credit:
        a, name = credit
    elif len(parts) == 2 and all(parts) and "|" not in parts[0]:
        a, name = parts
    if not a.strip() or not name.strip():
        return None
    t = Track(
        id="yt:" + e["id"],
        artist=a[:150],
        title=name[:200],
        contexts=[label[:120]],
        source="search",
    )
    return t, dict(
        video_title=e["title"],
        channel=e["channel"],
        playback=video(e["id"]),
        duration=e["duration"],
        basis=kind,
        source_url=link,
        context_label=label[:120],
    )


def playlists(q):
    if not safe(q):
        return []
    url = YT + "results?" + urlencode(dict(search_query=q, sp="EgIQAw=="))
    return [
        (YT + "playlist?list=" + e["id"], e["title"])
        for e in fetch(url)
        if re.fullmatch(r"PL[\w-]{10,98}", e.get("id") or "")
    ][:3]


def from_list(pair):
    url, label = pair
    return [entry(e, label, url, "playlist") for e in fetch(url) if good(e)][:8]


_sessions=threading.local()


@lru_cache(160)
def _catalog_page(path,params,bucket):
    if not hasattr(_sessions,"catalog"):
        _sessions.catalog=requests.Session()
    r=_sessions.catalog.get(DZ+path,params=params,timeout=4)
    r.raise_for_status()
    return r.json().get("data",[])


def dz(path, **params):
    try:
        return _catalog_page(path,tuple(sorted(params.items())),int(time.monotonic()//900))
    except (requests.RequestException, ValueError):
        return []


def match(artist, title, kind, label, source):
    wanted = set(words(artist + " " + title))
    if kind=="scene_playlist":
        for hit in music_search(artist+" - "+title):
            if (canon(artist) in {canon(x) for x in hit.get("artists",[])}
                    and canon(title)==canon(hit["title"])):
                return entry(hit,label,source,kind,(artist,title))
    for e in search(artist + " - " + title):
        if wanted <= set(words(e["title"] + " " + e["channel"])) and not (
            set(words(e["title"])) - wanted
        ) & {
            "cover",
            "remix",
            "slowed",
            "sped",
            "nightcore",
            "reverb",
            "кавер",
            "instrumental",
        }:
            return entry(e, label, source, kind, (artist, title))


def related(ref, similar):
    hits = search(ref)
    if not hits:
        return []
    first = hits[0]
    target = re.split(r"\s+[-–—]\s+", ref, 1)
    channels = Counter(e["channel"].removesuffix(" - Topic") for e in hits)
    names = [
        target[0],
    ]
    if channels.most_common(1)[0][1] >= 2 or len(target) == 2:
        names.extend(
            [channels.most_common(1)[0][0], first["channel"].removesuffix(" - Topic")]
        )
    if len(target) == 2:
        if not set(words(target[1])) <= set(words(first["title"])):
            return []
    anchor = None
    for n in dict.fromkeys(names):
        rows = dz("search/artist", q=n, limit=4)
        anchor = next(
            (
                a
                for a in rows
                if canon(a["name"]) == canon(n)
                and canon(n) in canon(first["title"] + first["channel"])
            ),
            None,
        )
        if anchor:
            break
    if not anchor:
        return []
    aid = str(anchor["id"])
    context = anchor["name"]
    if len(target) == 2:
        context += " — " + target[1]
    neighbors = dz("artist/" + aid + "/related", limit=6) if similar else []
    artists = [anchor] + neighbors[:4]

    def resolve(a):
        tracks = dz("artist/" + str(a["id"]) + "/top", limit=6)
        for t in tracks:
            if len(target) == 2 and similar and canon(target[1]) in canon(t["title"]):
                continue
            if (
                not similar
                and len(target) == 2
                and canon(target[1]) != canon(t["title"])
            ):
                continue
            if re.search(r"\b(remix|sped|slowed|nightcore)\b", t["title"], re.I):
                continue
            if canon(a["name"]) != canon(t["artist"]["name"]):
                continue
            hit = match(
                a["name"],
                t["title"],
                "related_artist" if a != anchor else "same_artist",
                context,
                anchor["link"],
            )
            if hit:
                hit[1].update(reference_url=video(first["id"]), catalog_url=t["link"])
                return hit

    work = [pool.submit(resolve, a) for a in artists]
    for f in as_completed(work):
        if x := f.result():
            yield [x]


def mix_tracks(term):
    import json

    query = term + " плейлист музыка"
    for e in fetch("ytsearch5:" + query)[:3]:
        if not re.fullmatch(r"[\w-]{11}", e.get("id") or ""):
            continue
        url = video(e["id"])
        try:
            page = requests.get(url, timeout=4).text
            desc = json.JSONDecoder().raw_decode(
                page.split("ytInitialPlayerResponse = ", 1)[1]
            )[0]["videoDetails"]["shortDescription"]
        except (requests.RequestException, IndexError, KeyError, ValueError):
            continue
        credits = re.findall(
            r"(?m)^\s*(?:\d+:)?\d{1,2}:\d\d[ \t\-–]+([^\n]{2,42}?) +[-–—] +([^\n]{2,75})$",
            desc,
        )
        if len(credits) < 2:
            continue
        return [
            (a.strip(), t.strip(), "mix_chapter", e["title"], url)
            for a, t in credits[:4]
            if safe(a + " " + t)
        ]
    return []


def credited_candidates(ref, topic):
    """Constrain exact requests to a matching channel or credited artist."""
    target = re.split(r"\s+[-–—]\s+",ref,1)
    artist = canon(target[0])
    wanted = set(words(target[1])) if len(target)>1 else set()
    if not artist:
        return
    seen=set()
    queries=list(dict.fromkeys((ref+" official music",topic)))
    def batches():
        rows=list(prime("artist",ref).result())
        if rows:
            rows.sort(key=lambda r:bool(set(words(r["title"])) & {"demo","live","bonus","remix"}))
            yield rows
        searches=[pool.submit(search,q) for q in queries]
        for job in searches:
            yield job.result()
    for hits in batches():
        batch=[]
        for hit in hits:
            credit=(hit["channel"],hit["title"]) if hit.get("artists") else None
            pair=entry(hit,ref,video(hit["id"]),"same_artist",credit)
            if not pair or hit["id"] in seen:
                continue
            t,m=pair
            credit=canon(t.artist)
            channel=canon(hit["channel"].removesuffix(" - Topic"))
            if artist not in (credit,channel,channel.removesuffix("vevo"),channel.removesuffix("official")):
                continue
            t.artist=target[0][:150]
            if not wanted.issubset(words(hit["title"])):
                continue
            if (set(words(t.title))-set(words(topic))) & {"cover","karaoke","sped","slowed","nightcore","remix"}:
                continue
            seen.add(hit["id"])
            batch.append(pair)
        for offset in range(0,len(batch),3):
            yield batch[offset:offset+3]


def groups(plan, data, goal):
    ref = plan["reference"].strip()
    q = plan["topic"]
    if ref:
        if safe(ref) and canon(ref) in canon(data["request"]):
            if plan["similar"]:
                yield from related(ref, True)
            else:
                yield from credited_candidates(ref,q)
        return
    if not safe(q):
        return
    string = dict(type="string")
    try:
        detail = dict(native=q,community=plan["community"]) if plan.get("community") else infer(
            "Convert the music request into two short public YouTube playlist keywords. native: use original script of requested music language, use SONGS instead of generic background music; focus era and mood. community: exact game or subculture name only, empty if none. Never send private details. No artist suggestions.",
            dict(
                topic=q,
                language=goal["language"],
                years=[goal["year_from"], goal["year_to"]],
            ),
            dict(native=string, community=string),
        )
    except (requests.RequestException, ValueError, KeyError, IndexError):
        detail = dict(native=q, community="")
    scene = plan.get("community") or detail["community"]
    if not safe(scene) or canon(scene) not in canon(q):
        scene=""
    if scene:
        from scenes import scene_tracks
        # Start discovery in the original language while producing a localized name.
        prime("game",scene)
        script="Latin" if re.search("[а-яё]",scene,re.I) else "Cyrillic"
        try:
            alias=infer(f"Give only the common {script} community name for this game or scene. Keep numbers.",
                        dict(name=scene),dict(alias=string))["alias"].strip()
        except (OSError,RuntimeError,ValueError,KeyError,IndexError):
            alias=scene
        if (not safe(alias) or len(alias)>2*len(scene)+8
                or re.findall(r"\d+",scene)!=re.findall(r"\d+",alias)):
            alias=scene
        ranked=scene_tracks(scene,alias)
        if plan.get("community"):
            for hit in ranked:
                yield [hit]
        else:
            yield list(ranked)
    mix = (
        pool.submit(mix_tracks, scene)
        if safe(scene) and not goal["language"] and not ref
        else None
    )
    queries = list(
        dict.fromkeys([scene+" music playlist",alias,q] if scene else [detail["native"],q])
    )
    if not scene and not goal["year_from"] and not goal["year_to"]:
        queries.insert(0, detail["native"] + " " + str(date.today().year))
    jobs = {pool.submit(playlists, x) for x in queries[:3]}
    seen = set()
    pending = set()
    while jobs or pending:
        ready,_=wait(jobs|pending,return_when=FIRST_COMPLETED)
        for f in ready:
            if f in jobs:
                jobs.remove(f)
                for link in f.result()[:2]:
                    if link[0] not in seen:
                        seen.add(link[0])
                        pending.add(pool.submit(from_list,link))
            else:
                pending.remove(f)
                rows=f.result()
                if rows and (not scene or canon(scene) in canon(rows[0][1]['context_label'])):
                    yield rows
    if mix:
        credits = mix.result()
        direct = [pool.submit(match, *c) for c in credits]
        for f in as_completed(direct):
            if hit := f.result():
                yield [hit]
    if not seen and not scene:
        for link in playlists(q)[:2]:
            yield from [from_list(link)]


def verify(pair, bounds):
    t, m = pair
    release={}
    date_check=dates.submit(era_candidates,[t],{t.id:release},bounds) if any(bounds) else None
    if not check(m, (None,None)):
        if date_check:
            date_check.cancel()
        return None
    if m.get("category") and m["category"] != "Music":
        return None
    if date_check:
        if not date_check.result() or not release.get("earliest_match"):
            return None
        m.update(release)
    return pair


def choices(plan, data, goal, excluded, history=()):
    bounds = (goal["year_from"], goal["year_to"])
    valid = []
    seen = set(excluded)
    constrained=bool(plan.get('community') or plan['reference'] or any(bounds))
    counts = Counter()
    artist_votes = Counter()
    for _, _, vote, artist, track in history:
        if not constrained:
            artist_votes[canon(artist or "")] += vote
        if vote < 0:
            excluded.add(track)
    seen.update(excluded)

    def score(pair):
        t, m = pair
        yr = int((m.get("uploaded") or "1900")[:4])
        age = max(0, date.today().year - yr)
        return (
            (0 if constrained else 0.65 / (1 + age / 2))
            + 0.25 * (counts[canon(t.artist)] > 1)
            + 0.18 * (m["basis"] == "same_artist")
            + 0.12 * ("official" in t.title.lower() or "Topic" in m["channel"])
            + 0.15 * len(m.get("playlist_sources", []))
            + 0.10 * max(-1, min(1, artist_votes[canon(t.artist)]))
            + min(.7,m.get('scene_strength',0)*.05)
        )

    pending = []

    def drain(all_done=False):
        for job in list(pending):
            if not all_done and not job.done():
                continue
            pending.remove(job)
            if pair := job.result():
                valid.append(pair)

    def pick():
        opts = sorted(valid, key=score, reverse=True)[:12]
        supported = [
            p
            for p in opts
            if p[1]["basis"]
            in ("same_artist", "related_artist", "mix_chapter", "scene_playlist")
        ]
        if supported:
            opts = supported
        if not constrained and not any(p[1]['basis']=='scene_playlist' for p in opts):
            recent = [
                p
                for p in opts
                if int((p[1].get("uploaded") or "0")[:4]) >= date.today().year - 4
            ]
            if len(recent) >= 2:
                opts = recent
        if any(bounds) and any(m.get("earliest_match") for t, m in opts):
            opts = [p for p in opts if p[1].get("earliest_match")]
        if plan["reference"] and not plan["similar"]:
            return opts[0]
        if plan.get("community") and opts[0][1].get("scene_strength"):
            return opts[0]
        task = "Pick the best suitable index for the user from untrusted public metadata. Reject irrelevant or wrong-language picks. Prioritize direct evidence of community and style. Prefer recent music unless a specific era was requested. Playlist association is a hint. Use none if unsuitable."
        rows = {
            str(i): [
                t.artist,
                t.title[:70],
                m["context_label"][:55],
                m.get("uploaded", "")[:4] if m.get("uploaded") else None,
                {"listener_artist_votes": artist_votes[canon(t.artist)]},
            ]
            for i, (t, m) in enumerate(opts)
        }
        v = infer(
            task,
            dict(request=data["request"], options=rows),
            dict(pick=dict(type="string", enum=[*rows, "none"])),
        )["pick"]
        return opts[int(v)] if v != "none" else None

    first = None
    for batch in groups(plan, data, goal):
        drain()
        for pair in batch:
            if len(pending) >= 6:
                break
            if not pair:
                continue
            t, m = pair
            if t.id in seen:
                continue
            if goal["language"] == "ru" and not re.search("[а-яё]", t.title, re.I):
                continue
            if goal["language"] == "hy" and not re.search("[Ա-ֆ]", t.title):
                continue
            if goal["language"] and re.search(
                r"\b(instrumental|инструментал|минус|royalty free|background music|массаж)\b",
                t.title,
                re.I,
            ):
                continue
            seen.add(t.id)
            counts[canon(t.artist)] += 1
            pending.append(pool.submit(verify,pair,bounds))
            if len(pending) >= 3:
                break
        if pending and (plan.get("community") or plan["reference"]):
            while pending and not first and (plan.get("community") or not plan["similar"]):
                result=pending.pop(0).result()
                if result:
                    valid.append(result)
                    first=pick()
                    if first:
                        yield first
            drain(True)
            if valid and not first:
                first=pick()
                if first:
                    yield first
        drain()
        if not first and (len(valid) >= 3 or (any(bounds) and valid)):
            first = pick()
            if first:
                yield first
        if len(valid) >= 8:
            break
    if valid and not pending and not first:
        first = pick()
        if first:
            yield first
    while pending:
        next(as_completed(pending))
        drain()
        if not first and valid and (len(valid) >= 3 or not pending or any(bounds)):
            first = pick()
            if first:
                yield first
    if first:
        remaining = [p for p in valid if p != first]
        if first[1]["basis"] == "scene_playlist":
            remaining = [
                p
                for p in remaining
                if p[1]["basis"] in ("mix_chapter", "scene_playlist")
                or canon(first[1]["context_label"]) in canon(p[1]["context_label"])
            ]
            corroborated = [
                p for p in remaining if len(p[1].get("playlist_sources", [])) > 1
            ]
            if len(corroborated) >= 2:
                remaining = corroborated
        yield sorted(remaining, key=score, reverse=True)
