"""DJKefka listening API. Local, single-process, no website."""

import os, time, secrets, sqlite3, threading, re
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException, Request as HTTPRequest
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import numpy as np
from lazy import Lazy

torch = Lazy("torch")     # four seconds to load, and nothing at the start needs it
from ranking import ROOT, V, catalog, query, prepare, rank
from intent import Start, Event, Request, Input, Track, interpret, Field
from dialogue import Message, reply, refine, speech
from fastapi.responses import Response

HOME = ROOT.parent.parent / "dj-api"
HOME.mkdir(parents=True, exist_ok=True)
TOKEN_FILE = HOME / "token"
if not TOKEN_FILE.exists():
    with TOKEN_FILE.open("x") as f:
        f.write(secrets.token_urlsafe(36))
TOKEN = os.environ.get("DJK_API_TOKEN") or TOKEN_FILE.read_text().strip()
if len(TOKEN) < 24:
    raise RuntimeError("Use a long random API token")
sessions = {}
lock = threading.RLock()
search_pool = ThreadPoolExecutor(max_workers=2)


def database():
    return sqlite3.connect(HOME / "feedback.sqlite")


@asynccontextmanager
async def lifespan(app):
    with database() as db:
        db.execute(
            "create table if not exists recent(listener text,track text,stamp real,primary key(listener,track))"
        )
        db.execute(
            """create table if not exists judgments(listener text,session text,track text,context blob,features blob,label integer,stamp real,primary key(listener,session,track))"""
        )
        if "artist" not in {r[1] for r in db.execute("pragma table_info(judgments)")}:
            db.execute("alter table judgments add column artist text default ''")

    def prepare_music():
        """Hearing and speaking are ready at once, matching music a few seconds later."""
        catalog()
        query(dict(desired="music", avoid=[]))

    later = threading.Timer(15, prepare_music)      # after the voice and hearing have had the processor to themselves
    later.daemon = True
    later.start()
    yield
    later.cancel()
    sessions.clear()


app = FastAPI(
    title="DJKefka",
    version="1.1",
    docs_url=None,
    redoc_url=None,
    openapi_url="/v1/openapi.json",
    lifespan=lifespan,
)
origins = os.getenv("DJK_ORIGINS", "").split(",")
if origins[0]:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["POST", "GET", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Range"],
    )


@app.middleware("http")
async def auth(req: HTTPRequest, next_handler):
    if req.method != "OPTIONS" and not secrets.compare_digest(
        req.headers.get("authorization", "").encode(), ("Bearer " + TOKEN).encode()
    ):
        return JSONResponse({"detail": "Bearer token required"}, 401)
    if int(req.headers.get("content-length", "0")) > 1048576:
        return JSONResponse({"detail": "Request too large"}, 413)
    result = await next_handler(req)
    result.headers["Cache-Control"] = "no-store"
    return result


def cleanup():
    for sid in list(sessions):
        if time.monotonic() - sessions[sid]["time"] > 3600:
            del sessions[sid]


def get(sid):
    cleanup()
    if sid not in sessions:
        raise HTTPException(404, "Session expired or unknown")
    sessions[sid]["time"] = time.monotonic()
    return sessions[sid]


def history(s):
    listener = s["input"].listener
    if not listener:
        return list(s["votes"].values())[-100:]
    with database() as db:
        rows = db.execute(
            "select context,features,label,artist,track from judgments where listener=? order by stamp desc limit 100",
            (listener,),
        ).fetchall()
    return [
        (
            torch.from_numpy(np.frombuffer(a, "<f4").copy()),
            torch.from_numpy(np.frombuffer(b, "<f4").copy()),
            y,
            artist,
            track,
        )
        for a, b, y, artist, track in rows
    ]


def response(s):
    job = s.get("external")
    discovery = None
    if job is not None:
        if not job.done():
            discovery = {"status": "searching"}
        elif job.exception():
            discovery = {"status": "unavailable"}
        else:
            discovery = {"status": "complete", **job.result()}
    choices = []
    for i in s["queue"]:
        t = s["items"][i]
        choices.append(
            dict(
                **t,
                evidence="youtube_metadata"
                if t.get("video_title")
                else "audio_and_catalog"
                if t["source"] == "local_preview"
                else "app_metadata",
                affect_unknown=t["valence"] is None or t["energy"] is None,
            )
        )
    return dict(
        session_id=s["id"],
        reply=s.get("spoken") or reply(s),
        action=s.get("action"),
        live_search=s.get("search_info"),
        turn_seconds=s.get("elapsed"),
        speech_url=f"/v1/sessions/{s['id']}/speech?revision={s['revision']}",
        revision=s["revision"],
        intent=s["intent"],
        discovery=discovery,
        current=choices[0] if choices else None,
        up_next=choices[1:],
        eligible=len(s["items"]),
        status="ready" if choices else ("exhausted" if s["items"] else "no_match"),
        personalization_votes=len(history(s)),
    )


def validate(items):
    ids = {t.id for t in items}
    if len(ids) != len(items) or any(i.startswith("fma:") for i in ids):
        raise HTTPException(422, "Duplicate or reserved track ID")
    if any(any(len(v) > 120 for v in t.tags + t.contexts) for t in items):
        raise HTTPException(422, "Tag too long")


@app.get("/v1/health")
def health():
    with lock:
        cleanup()
        return dict(
            version="1.1", local_previews=len(catalog()[0]), sessions=len(sessions)
        )


@app.post("/v1/intent")
def intent(x: Request):
    return interpret(x)


@app.post("/v1/sessions")
def start(x: Start):
    with lock:
        cleanup()
        if len(sessions) >= 16:
            raise HTTPException(429, "Close an inactive session")
        validate(x.tracks)
        goal = interpret(x)
        external = (
            search_pool.submit(search, Search(terms=x.search_terms))
            if x.search_terms
            else None
        )
        recent = {}
        if x.listener:
            with database() as db:
                recent = dict(
                    db.execute(
                        "select track,stamp from recent where listener=? and stamp>? order by stamp desc limit 100",
                        (x.listener, time.time() - 86400),
                    )
                )
        sid = secrets.token_urlsafe(20)
        s = dict(
            id=sid,
            input=x,
            intent=goal,
            q=query(goal),
            recent=recent,
            external=external,
            seen=set(),
            queue=[],
            votes={},
            turn=0,
            skips=[],
            events={},
            revision=0,
            time=time.monotonic(),
        )
        prepare(s)
        rank(s, history(s))
        sessions[sid] = s
        return response(s)


@app.get("/v1/sessions/{sid}")
def read_session(sid: str):
    with lock:
        return response(get(sid))


@app.post("/v1/sessions/{sid}/events")
def event(sid: str, event: Event):
    with lock:
        s = get(sid)
        if event.event_id in s["events"]:
            if s["events"][event.event_id] != event:
                raise HTTPException(409, "Reused event ID")
            return response(s)
        if not s["queue"]:
            raise HTTPException(409, "No current song")
        i = s["queue"][0]
        if s["items"][i]["id"] != event.track_id:
            raise HTTPException(409, "Stale current song")
        if s["input"].listener and event.action in ("started", "finished", "skip"):
            with database() as db:
                db.execute("delete from recent where stamp<?", (time.time() - 86400,))
                db.execute(
                    "insert or replace into recent values(?,?,?)",
                    (s["input"].listener, event.track_id, time.time()),
                )
        if event.action in ("like", "dislike"):
            y = 1 if event.action == "like" else -1
            context, features = s["context"], s["feature"][i].clone()
            listener = s["input"].listener
            if listener:
                with database() as db:
                    db.execute(
                        "insert or replace into judgments values(?,?,?,?,?,?,?,?)",
                        (
                            listener,
                            sid + "-" + str(s["turn"]),
                            event.track_id,
                            context.numpy().tobytes(),
                            features.numpy().tobytes(),
                            y,
                            time.time(),
                            s["items"][i]["artist"].casefold(),
                        ),
                    )
            else:
                s["votes"][(s["turn"], event.track_id)] = (
                    context,
                    features,
                    y,
                    s["items"][i]["artist"].casefold(),
                    event.track_id,
                )
        if event.action == "skip":
            s["skips"].append(i)
        advance = event.action in ("finished", "skip", "dislike", "next")
        if advance:
            s["seen"].add(i)
        if event.action != "started":
            rank(s, history(s), keep=not advance)
        s["events"][event.event_id] = event
        if s.get("live") and advance:
            s.pop("spoken", None)
        s["revision"] += 1
        return response(s)


@app.get("/v1/sessions/{sid}/speech")
def speak(sid: str, revision: int):
    with lock:
        s = get(sid)
        if revision != s["revision"]:
            raise HTTPException(409, "Stale reply")
        text = s.get("spoken") or reply(s)
        live = s.get("live")
    if live:
        from voice import say

        return Response(say(text), media_type="audio/wav")
    return Response(speech(text), media_type="audio/wav")


@app.post("/v1/sessions/{sid}/messages")
def message(sid: str, msg: Message):
    with lock:
        live = get(sid).get("live")
    if live:
        return live_turn(sid, Turn(request=msg.request, revision=msg.revision))
    with lock:
        s = get(sid)
        if msg.revision != s["revision"]:
            raise HTTPException(409, "Stale turn")
        text = msg.request.casefold().strip(" .!?")
        preference = re.fullmatch(
            r"(?:actually,? )?(?:i prefer|i'd prefer|i like|go with|предпочитаю) (.+)",
            text,
        )
        if preference and not msg.choice:
            candidates = [
                i
                for i, t in enumerate(s["items"])
                if i not in s["seen"] and t["artist"].casefold() == preference[1]
            ]
            if not candidates:
                raise HTTPException(
                    422,
                    "Artist unavailable under the current filters. Add playable tracks first.",
                )
            msg.choice = s["items"][max(candidates, key=lambda i: float(s["base"][i]))][
                "id"
            ]
        if msg.choice:
            idx = next(
                (
                    i
                    for i, t in enumerate(s["items"])
                    if t["id"] == msg.choice and i not in s["seen"]
                ),
                None,
            )
            if idx is None:
                raise HTTPException(422, "Choice outside current eligible tracks")
            s["queue"] = [idx]
            # Explicitly choosing a replacement is positive feedback in the original context.
            return event(
                sid,
                Event(
                    event_id="choice-" + str(msg.revision),
                    track_id=msg.choice,
                    action="like",
                ),
            )
        if text in ("why", "why this", "why this song", "почему"):
            return response(s)
        actions = {
            "yes": "like",
            "perfect": "like",
            "i like it": "like",
            "more like this": "like",
            "да": "like",
            "no": "dislike",
            "not for me": "dislike",
            "нет": "dislike",
            "skip": "skip",
            "next": "next",
            "дальше": "next",
        }
        if text in actions and s["queue"]:
            idx = s["queue"][0]
            return event(
                sid,
                Event(
                    event_id="turn-" + str(msg.revision),
                    track_id=s["items"][idx]["id"],
                    action=actions[text],
                ),
            )
        goal = refine(s["intent"], msg)
        played = {s["items"][i]["id"] for i in s["seen"]}
        updated = dict(
            s,
            intent=goal,
            turn=s["turn"] + 1,
            q=query(goal),
            queue=[],
            skips=[],
            seen=set(),
            revision=s["revision"] + 1,
            external=None,
        )
        prepare(updated)
        updated["seen"] = {
            i for i, t in enumerate(updated["items"]) if t["id"] in played
        }
        rank(updated, history(updated))
        sessions[sid] = updated
        return response(updated)


class Batch(Input):
    tracks: list[Track] = Field(min_length=1, max_length=150)


@app.post("/v1/sessions/{sid}/candidates")
def extend(sid: str, batch: Batch):
    with lock:
        s = get(sid)
        if s.get("live"):
            raise HTTPException(409, "Use a DJ turn for live discovery")
        tracks = s["input"].tracks + batch.tracks
        if len(tracks) > 150:
            raise HTTPException(422, "150 app tracks per session")
        validate(tracks)
        updated = dict(s, input=s["input"].model_copy(update=dict(tracks=tracks)))
        prepare(updated)
        rank(updated, history(updated), keep=True)
        updated["revision"] += 1
        sessions[sid] = updated
        return response(updated)


@app.delete("/v1/sessions/{sid}")
def close(sid: str):
    with lock:
        sessions.pop(sid, None)
        return dict(closed=True)


@app.delete("/v1/listeners/{listener}")
def erase(listener: str):
    with lock:
        with database() as db:
            db.execute("delete from recent where listener=?", (listener,))
            count = db.execute(
                "delete from judgments where listener=?", (listener,)
            ).rowcount
        for sid in list(sessions):
            if sessions[sid]["input"].listener == listener:
                del sessions[sid]
        return dict(deleted=count)


@app.get("/v1/previews/{track}")
def preview(track: int):
    if track not in previews():
        raise HTTPException(404, "Unknown preview")
    path = V / "audio" / f"{track}.ogg"
    if not path.is_file():
        raise HTTPException(404, "Preview unavailable")
    return FileResponse(path, media_type="audio/ogg")


from functools import lru_cache


@lru_cache(1)
def previews():
    return {int(t["id"][4:]) for t in catalog()[0]}


class Search(Input):
    terms: str = Field(min_length=2, max_length=120)


@app.post("/v1/search")
def search(x: Search):
    import yt_dlp
    from urllib.parse import urlencode

    url = "https://www.youtube.com/results?" + urlencode(dict(search_query=x.terms))
    try:
        with yt_dlp.YoutubeDL(
            dict(
                extract_flat=True,
                skip_download=True,
                quiet=True,
                cachedir=False,
                playlistend=8,
                socket_timeout=8,
                retries=0,
                extractor_retries=0,
            )
        ) as y:
            hits = y.extract_info(url, download=False)["entries"]
            return dict(
                results=[
                    dict(
                        title=h.get("title"),
                        channel=h.get("channel"),
                        seconds=h.get("duration"),
                        url="https://www.youtube.com/watch?v=" + h["id"],
                    )
                    for h in hits
                    if re.fullmatch("[A-Za-z0-9_-]{11}", h.get("id") or "")
                ]
            )
    except yt_dlp.utils.DownloadError:
        raise HTTPException(503, "External search unavailable")


from radio import attach, Turn

live_turn = attach(app, globals())

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app, host="127.0.0.1", port=int(os.getenv("DJK_PORT", "8778")), access_log=False
    )
