"""Parse explicit constraints independently of the listener's stated condition."""

import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Request(Input):
    year_from: int | None = Field(default=None, ge=1000, le=2100)
    year_to: int | None = Field(default=None, ge=1000, le=2100)
    context: str | None = Field(default=None, min_length=1, max_length=120)
    request: str = Field(min_length=1, max_length=600)
    language: str | None = Field(default=None, pattern="^[a-z]{2,3}$")
    desired: str | None = Field(default=None, min_length=1, max_length=180)
    avoid: list[str] = Field(default_factory=list, max_length=12)
    energy: float | None = Field(default=None, ge=1, le=9)
    valence: float | None = Field(default=None, ge=1, le=9)
    artist: str | None = Field(default=None, min_length=1, max_length=120)


class Track(Input):
    year: int | None = Field(default=None, ge=1000, le=2100)
    contexts: list[str] = Field(default_factory=list, max_length=12)
    id: str = Field(min_length=1, max_length=150, pattern=r"^[^ \t\r\n]+$")
    artist: str = Field(min_length=1, max_length=150)
    title: str = Field(min_length=1, max_length=200)
    language: str | None = Field(default=None, pattern="^[a-z]{2,3}$")
    tags: list[str] = Field(default_factory=list, max_length=24)
    energy: float | None = Field(default=None, ge=1, le=9)
    valence: float | None = Field(default=None, ge=1, le=9)
    source: Literal["catalog", "playlist", "history", "search"] = "catalog"


class Start(Request):
    search_terms: str | None = Field(default=None, min_length=2, max_length=120)
    listener: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    tracks: list[Track] = Field(default_factory=list, max_length=150)
    use_local: bool = True
    exclude: list[str] = Field(default_factory=list, max_length=250)
    limit: int = Field(default=5, ge=1, le=15)


class Event(Input):
    event_id: str = Field(min_length=1, max_length=100)
    track_id: str = Field(min_length=1, max_length=180)
    action: Literal["like", "dislike", "skip", "finished", "next", "started"]


LANG = {
    "ru": r"\brussian\b|русск\w*|по-русски|ռուսերեն",
    "en": r"\benglish\b|английск\w*|անգլերեն",
    "hy": r"\barmenian\b|армянск\w*|հայերեն|հայկական",
}


def interpret(x):
    state = []
    positive = []
    avoid = list(x.avoid)
    text = x.request.casefold().replace("’", "'")
    for clause in re.split(
        r"[.,!;?։\n]|(?:\b(?:but|но|բայց)\b)|(?=\b(?:play|put on|включи|поставь|ուզում եմ)\b)",
        text,
    ):
        clause = clause.strip()
        if not clause:
            continue
        if re.match(
            r"^(?:i'm|i am|i feel|feeling|я |мне |ես |հոգնել)", clause
        ) and not re.search(r"\b(?:want|looking|хочу|нужн\w*)\b", clause):
            state.append(clause)
            continue
        pair = re.split(
            r"\b(?:not|no|avoid|without|без|не|առանց|ոչ)\b", clause, maxsplit=1
        )
        if pair[0].strip():
            positive.append(pair[0].strip())
        if len(pair) > 1 and pair[1].strip():
            avoid.append(pair[1].strip())
    goal = " ".join(positive)
    lo, hi = x.year_from, x.year_to
    assumed = False
    if lo is None and hi is None:
        dates = re.search(
            r"\b((?:19|20)\d{2})(?:\s*(?:-|–|to|through|по)\s*((?:19|20)\d{2})|('?[s]|-х|s'))?\b",
            goal,
        )
        if dates:
            lo = int(dates[1])
            assumed = (
                not dates[2]
                and not dates[3]
                and lo % 10 == 0
                and not re.search(
                    r"\b(?:in|from|year|в|из)\s+" + dates[1] + r"\b", goal
                )
            )
            hi = int(dates[2]) if dates[2] else lo + (9 if assumed or dates[3] else 0)
            goal = goal[: dates.start()] + " " + goal[dates.end() :]
    activity = re.search(r"(?:^|\s)(?:for|while|during|для|во время)\s+(.+)$", goal)
    context = x.context or (activity[1].strip() if activity else None)
    languages = [k for k, v in LANG.items() if re.search(v, goal)]
    language = x.language or (languages[0] if len(languages) == 1 else None)
    negative = " ".join(avoid).casefold()
    excluded = [k for k, v in LANG.items() if re.search(v, negative)]
    comfort = bool(re.search(r"depress|sad|gloom|груст|депресс|տխուր", negative))
    mood = x.desired or re.sub(
        r"\b(?:yo|turn on|some|play|something|music|songs?|please|включи|поставь|музыку|что-нибудь)\b",
        " ",
        goal,
    )
    if not x.desired:
        for v in LANG.values():
            mood = re.sub(v, " ", mood)
        mood = " ".join(mood.split())
        if comfort:
            mood = (mood + " comforting").strip()
    energy = x.energy
    val = x.valence
    m = mood.casefold()
    if energy is None:
        if re.search("workout|gym|energetic|intense|тренир|энергич|մարզ", m):
            energy = 7.5
        elif re.search("relax|sleep|calm|quiet|спокой|сна|հանգիստ|քնելու", m):
            energy = 3
        elif comfort or re.search("moderate|умерен", m):
            energy = 5
    if val is None:
        if re.search("happy|upbeat|cheer|весел|ուրախ", m):
            val = 7
        elif comfort:
            val = 6
        elif re.search("sad|melanchol|груст|տխուր", m):
            val = 3
    return dict(
        year_from=lo,
        year_to=hi,
        assumed_decade=assumed,
        context=context,
        current_state=state,
        desired=mood or "music",
        language=language,
        excluded_languages=excluded,
        avoid=avoid,
        energy=energy,
        valence=val,
        min_valence=4 if comfort else None,
        artist=x.artist,
    )
