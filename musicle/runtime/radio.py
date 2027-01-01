"""NDJSON radio. Publish the first verified choice before expanding the queue."""

import json, logging, time, base64, uuid
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from intent import Start, Event, interpret, Field
from fastapi import Request
import threading
from ranking import query, prepare, rank
from conversation import route
from discovery import choices
from mouth import mouth

say = mouth.say
import verification
from intent import Input

speech = ThreadPoolExecutor(1)
workers = ThreadPoolExecutor(2)


class Live(Input):
    request: str = Field(min_length=1, max_length=600)
    listener: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    limit: int = Field(default=4, ge=1, le=4)


class Turn(Input):
    request: str = Field(min_length=1, max_length=600)
    revision: int = Field(ge=0)


slots = threading.BoundedSemaphore(2)


class SearchPlan(Input):
    reference: str = Field(default="", max_length=200)
    similar: bool = False


class Radio(Live):
    direct: SearchPlan | None = None
    playing_title: str = Field(default="", max_length=320)
    first_only: bool = False
    session_id: str | None = Field(default=None, max_length=64)
    revision: int = Field(default=0, ge=0)
    voice: bool = True


class Pick(Input):
    track_id: str
    revision: int


def attach(app, ns):
    lock = ns["lock"]
    get = ns["get"]

    from urllib.parse import unquote

    @app.post("/v1/assistant/speak")
    def speak(x: Live):
        from fastapi.responses import Response
        return Response(speech.submit(mouth.spoken, x.request).result(), media_type="audio/wav")

    @app.post("/v1/transcribe")
    async def audio(request: Request):
        from starlette.concurrency import run_in_threadpool

        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 6000000:
                raise HTTPException(413, "Recording too large")
            body.extend(chunk)
        try:
            text, other = await run_in_threadpool(mouth.transcribe, bytes(body), unquote(request.headers.get("X-Names", ""))[:1500])
            return dict(request=text, also=other)
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.post("/v1/names/trial")
    def name_trial(body: dict):
        """A new name to listen to, said by the voices on this PC."""
        try:
            return mouth.trial(str(body.get("name", ""))[:60])
        except (ValueError, RuntimeError) as e:
            raise HTTPException(422, str(e))

    @app.post("/v1/ears/wake")
    def wake_ears():
        workers.submit(mouth.awake)
        return dict(waking=True)

    @app.post("/v1/radio/warm")
    def warm():
        from conversation import infer

        def models():
            # The chat model loads first so a fallback to Whisper sees the memory actually left.
            import localai
            try:
                if localai.enabled():
                    infer("Return ready.", {}, dict(status=dict(type="string", enum=["ready"])))
            finally:
                mouth.warm()

        workers.submit(models)
        return dict(warming=True)

    @app.post("/v1/radio/{sid}/pick")
    def pick(sid: str, x: Pick):
        with lock:
            s = get(sid)
            if s["revision"] != x.revision or not s.get("generation"):
                raise HTTPException(409, "Stale pick")
            idx = next(
                (i for i in s["queue"] if s["items"][i]["id"] == x.track_id), None
            )
            if idx is None:
                raise HTTPException(409, "Not queued")
            if idx != s["queue"][0]:
                s["seen"].add(s["queue"].pop(0))
            s["queue"].remove(idx)
            s["queue"].insert(0, idx)
            s["revision"] += 1
            return ns["response"](s)

    def events(x: Radio):
        with lock:
            sid = (
                x.session_id
                or ns["start"](
                    Start(
                        request=x.request,
                        listener=x.listener,
                        use_local=False,
                        limit=x.limit,
                    )
                )["session_id"]
            )
            current = get(sid)
            if current["revision"] != x.revision:
                raise HTTPException(409, "Stale turn")
            token = uuid.uuid4().hex
            current.update(generation=token, revision=x.revision + 1)
            s = dict(current)

        def stream():
            t = time.monotonic()

            def packet(kind, **kw):
                return dict(
                    event=kind,
                    session_id=sid,
                    revision=s["revision"],
                    seconds=round(time.monotonic() - t, 3),
                    **kw,
                )

            def active():
                state = ns["sessions"].get(sid)
                if state is None:
                    return False
                return (
                    state.get("generation") == token
                    and state["revision"] == s["revision"]
                )

            try:
                yield packet("accepted")
                data = dict(
                    request=x.request,
                    history=s.get("dialog", [])[-3:],
                    playing=[
                        s["items"][i]["video_title"]
                        for i in s["queue"][:1]
                        if "video_title" in s["items"][i]
                    ],
                )
                if x.first_only:
                    data["playing"] = [x.playing_title] if x.playing_title else []
                audio = None
                if x.first_only and x.direct:
                    plan = dict(action="search", reply="", topic=x.request, **x.direct.model_dump())
                    data["history"] = []
                    results = ()
                else:
                    results = route(data)
                for result in results:
                    if isinstance(result, str):
                        if x.voice:
                            audio = speech.submit(say, result)
                        yield packet("reply", text=result)
                    else:
                        plan = result
                action = plan["action"]
                with lock:
                    if not active():
                        return
                    if (
                        not x.first_only
                        and action in ("like", "dislike", "skip")
                        and s["queue"]
                    ):
                        ns["event"](
                            sid,
                            Event(
                                event_id=token,
                                track_id=s["items"][s["queue"][0]]["id"],
                                action=action,
                            ),
                        )
                        s.update(get(sid))
                    s.update(
                        live=True,
                        action=action,
                        spoken=plan["reply"],
                        dialog=(
                            s.get("dialog", [])
                            + [dict(user=x.request, assistant=plan["reply"])]
                        )[-4:],
                    )
                    ns["sessions"][sid] = dict(s)
                if action == "search":
                    goal = interpret(Start(request=x.request, use_local=False))
                    excluded = set(s.get("previous_ids", [])) | {
                        s["items"][i]["id"] for i in set(s["queue"]) | s["seen"]
                    }
                    votes = ns["history"](s)
                    if x.first_only and s["input"].listener:
                        from library import preferences

                        votes.extend(
                            (None, None, v["vote"], v["artist"], "yt:" + v["id"])
                            for v in preferences(s["input"].listener)
                        )
                    it = choices(plan, data, goal, excluded, votes)
                    first = workers.submit(next, it, None)
                if audio:
                    yield packet(
                        "speech", wav=base64.b64encode(audio.result()).decode()
                    )
                if action != "search":
                    with lock:
                        state = ns["response"](get(sid))
                    yield packet("done", action=action, state=state)
                    return
                item = first.result()
                if not item:
                    yield packet(
                        "empty",
                        reason="No verified music match. Try another detail or a different artist.",
                    )
                    return

                def build(rows):
                    req = Start(
                        request=x.request,
                        use_local=False,
                        listener=s["input"].listener,
                        tracks=[r[0] for r in rows],
                        limit=s["input"].limit,
                    )
                    state = dict(
                        s,
                        input=req,
                        intent=dict(
                            goal,
                            language=None,
                            artist=None,
                            year_from=None,
                            year_to=None,
                        ),
                        q=query(goal),
                        queue=[],
                        seen=set(),
                        skips=[],
                        previous_ids=sorted(excluded)[-120:],
                        turn=s["turn"] + 1,
                    )
                    prepare(state)
                    state["intent"] = goal
                    byid = {a.id: b for a, b in rows}
                    for v in state["items"]:
                        v.update(byid[v["id"]])
                    rank(state, ns["history"](state))
                    state["time"] = time.monotonic()
                    state["search_info"] = dict(
                        provider="YouTube",
                        resolved=len(state["items"]),
                        evidence="Public metadata, not verified audio similarity. Uploaded dates may differ from releases.",
                    )
                    return state

                def commit(st):
                    with lock:
                        if not active():
                            return None
                        ns["sessions"][sid] = st
                        return ns["response"](st)

                st = build([item])
                if not st["queue"]:
                    yield packet("empty", reason="Excluded by listener constraints")
                    return
                state = commit(st)
                if not state:
                    return
                yield packet("play", state=state)
                if x.first_only:
                    it.close()
                    yield packet("done", action=action, state=state)
                    return
                remaining = next(it, [])
                with lock:
                    if not active():
                        return
                if remaining and s["input"].limit > 1:
                    st = build([item, *remaining])
                    for i, v in enumerate(st["items"]):
                        st["base"][i] += 0.3 / (1 + i) + 0.15 * len(
                            v.get("playlist_sources", [])
                        )
                    st["queue"] = [0]
                    rank(st, ns["history"](st), keep=True)
                    ids = [
                        i for i in st["scores"].argsort(descending=True).tolist() if i
                    ]
                    options = [st["items"][i] for i in ids]
                    if options:
                        state = commit(st)
                        if not state:
                            return
                        yield packet("queue", state=state)
                        st = dict(st, base=st["base"].clone())
                        try:
                            decision = verification.select(
                                dict(
                                    request=x.request,
                                    already_playing=item[0].title,
                                    context=[
                                        (
                                            v["context_label"][:40],
                                            v["basis"],
                                            (v.get("uploaded") or "")[:4],
                                        )
                                        for v in options
                                    ],
                                ),
                                options,
                            )
                            order = list(
                                dict.fromkeys(
                                    ids[int(decision[k])]
                                    for k in ["pick", "next1", "next2", "next3"]
                                    if decision[k] != "none"
                                )
                            )
                        except Exception:
                            logging.exception("Queue refinement failed")
                            order = st["queue"][1:]
                        if not order:
                            order = st["queue"][1:]
                        st["queue"] = [0, *order[: s["input"].limit - 1]]
                        st["seen"] = set(ids) - set(order)
                        for j, i in enumerate(st["queue"]):
                            st["base"][i] += 0.4 * (len(st["queue"]) - j)
                        state = commit(st)
                        if not state:
                            return
                yield packet("done", action=action, state=state)
            except Exception as e:
                logging.exception("Radio turn failed")
                yield packet("error", reason=type(e).__name__)

        return stream()

    @app.post("/v1/radio")
    def radio(x: Radio):
        packets = events(x)
        return StreamingResponse(
            (json.dumps(p, ensure_ascii=False) + "\n" for p in packets),
            media_type="application/x-ndjson",
        )

    def blocking(x: Radio):
        if not slots.acquire(blocking=False):
            raise HTTPException(429, "Kefich is busy")
        sid = x.session_id
        try:
            start = time.monotonic()
            for packet in events(x):
                sid = packet["session_id"]
                if packet["event"] == "error":
                    raise HTTPException(503, packet["reason"])
                if packet["event"] not in ("done", "empty"):
                    continue
                empty = packet["event"] == "empty"
                track = packet.get("state", {}).get("current")
                intro = None
                if empty or packet.get("action") == "search":
                    intro = verification.introduce(
                        dict(request=x.request),
                        [track["artist"] + " — " + track["title"]] if track else [],
                    )
                with lock:
                    state = get(sid)
                    if state["revision"] != packet["revision"]:
                        break
                    if empty:
                        state.update(
                            queue=[],
                            items=[],
                            seen=set(),
                            skips=[],
                            search_info=dict(provider="YouTube", resolved=0),
                        )
                    if intro:
                        state["spoken"] = intro
                        state["dialog"][-1]["assistant"] = intro
                    state["elapsed"] = round(time.monotonic() - start, 2)
                    return ns["response"](state)
            raise HTTPException(409, "Session changed during search")
        except Exception:
            if sid and not x.session_id:
                with lock:
                    ns["sessions"].pop(sid, None)
            raise
        finally:
            slots.release()

    @app.post("/v1/dj")
    def new(x: Live):
        return blocking(Radio(**x.model_dump(), voice=False))

    @app.post("/v1/dj/{sid}")
    def turn(sid: str, x: Turn):
        return blocking(Radio(**x.model_dump(), session_id=sid, voice=False))

    return turn
