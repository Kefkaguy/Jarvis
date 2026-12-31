"""Grounded DJ replies and local speech synthesis. No remote text service."""

import base64, subprocess, threading, re
from intent import Request, interpret, Field


class Message(Request):
    revision: int = Field(ge=0)
    choice: str | None = Field(default=None, max_length=150)


def reply(s):
    goal = s["intent"]
    first = goal["year_from"]
    last = goal["year_to"]
    era = ""
    if first and last:
        era = str(first) if first == last else f"{first}–{last}"
    if not s["queue"]:
        if s["seen"]:
            return "We've reached the end of the queue. Want to try a different sound?"
        if era:
            return f"I couldn't find a playable match for {era}. Should I try a wider range of years?"
        return "I couldn't find a playable match. What would you like to change?"
    i = s["queue"][0]
    t = s["items"][i]
    who = f"{t['title']} by {t['artist']}"
    if t["year"]:
        who += f" ({t['year']})"
    why = []
    if goal["language"]:
        why.append("the language tag matches")
    if goal["context"] and any(
        x.casefold() == goal["context"].casefold() for x in t["contexts"]
    ):
        why.append("the playlist context matches")
    if goal["energy"] and t["energy"] and abs(goal["energy"] - t["energy"]) <= 1:
        why.append("the energy is close to what you asked for")
    if s.get("pref") is not None and s["pref"][i] > 0.08:
        why.append("your previous feedback favored this pick")
    prefix = f"I took {first} to mean {era}. " if goal["assumed_decade"] else ""
    return (
        prefix
        + "I'd try "
        + who
        + ". "
        + ((", ".join(why)).capitalize() + ". " if why else "")
        + "Does that fit?"
    )


def refine(old, msg):
    goal = interpret(msg)
    text = msg.request.casefold().strip(" .!?")
    if not goal["language"] and old["language"] not in goal["excluded_languages"]:
        goal["language"] = old["language"]
    for k in ("artist", "context", "energy", "valence", "min_valence", "current_state"):
        if not goal[k]:
            goal[k] = old[k]
    if not goal["year_from"] and not goal["year_to"]:
        for k in ("year_from", "year_to"):
            goal[k] = old[k]
    if re.search(r"\b(any year|all years|wider range|any era)\b", text):
        goal.update(year_from=None, year_to=None)
    if text in ("any language", "all languages"):
        goal["language"] = None
    if text in ("any artist", "different artist"):
        goal["artist"] = None
    if text in ("more energy", "more energetic", "faster", "louder", "бодрее"):
        goal["energy"] = min(9, (old["energy"] or 5) + 2)
    if text in ("less energy", "slower", "calmer", "softer", "спокойнее"):
        goal["energy"] = max(1, (old["energy"] or 5) - 2)
    if text in ("happier", "brighter", "веселее"):
        goal["valence"] = min(9, (old["valence"] or 5) + 2)
    if goal["desired"] == "music" or text in (
        "any year",
        "any era",
        "any language",
        "any artist",
        "all years",
        "wider range",
    ):
        goal["desired"] = old["desired"]
    goal["avoid"] = list(dict.fromkeys(old["avoid"] + goal["avoid"]))[-12:]
    return goal


voice_lock = threading.Lock()


def speech(text):
    # Keep all untrusted metadata out of the command, including song titles.
    script = """$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
$w=New-Object System.IO.MemoryStream
$s.SetOutputToWaveStream($w)
$s.Speak([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())))
$s.SetOutputToNull()
$s.Dispose()
[Console]::Write([Convert]::ToBase64String($w.ToArray()))"""
    with voice_lock:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            input=base64.b64encode(text[:600].encode()),
            capture_output=True,
            check=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    audio = base64.b64decode(out.stdout)
    if not audio.startswith(b"RIFF"):
        raise RuntimeError("Speech unavailable")
    return audio
