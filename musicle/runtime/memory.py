"""How much of the PC Jarvis may keep for himself while nobody talks to him.

A resting model leaves the graphics card and the memory and waits on the SSD. It is the same model, so nothing of its wits is lost, only a
moment: about three seconds for thinking and one for hearing. It begins to wake as soon as his name is heard or a letter is typed.
"""
import json
import components
from assets import HOME

FILE = HOME / "memory.json"
MODES = dict(fast=1200, balanced=180, light=40)        # seconds until the models rest


def mode():
    try:
        found = json.loads(FILE.read_text(encoding="utf8"))["mode"]
        return found if found in MODES else "balanced"
    except (OSError, ValueError, KeyError, TypeError):
        return "balanced"


def seconds():
    return MODES[mode()]


def choose(name):
    if name not in MODES:
        raise ValueError("Unknown memory setting")
    components.write(FILE, dict(mode=name))


def lean():
    """Settings every model server gets: no second copy in memory, hardly any old prompts, and rest after a while."""
    return ["--load-mode", "none", "--sleep-idle-seconds", str(seconds())]
