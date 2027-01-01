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


def let_go():
    """A model server that has gone to sleep is closed. Asleep it still held half a gigabyte, and starting anew takes no longer than waking."""
    import conversation
    import ears
    import pointer
    closed = []
    for name, url, lock, headers, shut in (("thinking", conversation.URL, "front.lock", conversation.local_key, conversation.shut), ("hearing", ears.URL, "ears.lock", ears.headers, ears.shut),
                                           ("pointing", pointer.URL, "pointer.lock", conversation.local_key, pointer.shut)):
        holding = conversation.Starting(lock)
        try:
            if conversation.asleep(headers(), url) and holding.claim():        # nobody may start it while it ends
                if conversation.asleep(headers(), url):
                    shut()
                    closed.append(name)
        except OSError:        # nothing was ever started, so there is not even a key
            continue
        finally:
            holding.release()
    return closed


def lean():
    """Settings every model server gets: no second copy in memory, hardly any old prompts, and rest after a while."""
    return ["--load-mode", "none", "--sleep-idle-seconds", str(seconds())]
