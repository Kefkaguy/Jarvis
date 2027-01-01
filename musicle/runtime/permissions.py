"""What Jarvis may do on this PC. The owner sets it, every tool asks here before it does anything."""
import json
import components
from assets import HOME

FILE = HOME / "permissions.json"
CHOICES = [["on", "Allowed"], ["ask", "Ask"], ["off", "Never"]]
GROUPS = dict(
    programs=("Open and close programs", "Programs, games and files in their own program", {"open_app", "close_app", "open_path"}),
    screen=("Click and type", "Presses buttons, types and scrolls in the window in front", {"press", "type", "key", "scroll", "look"}),
    browser=("Use Chrome", "Opens pages, videos and your Chrome accounts", {"chrome"}),
    read=("Read files", "Finds files and folders and reads what you name", {"list_folder", "find_files", "read_file", "check"}),
    files=("Change files", "Creates, moves, renames and deletes. Deleted files go to the Recycle Bin",
           {"create_folder", "write_file", "add_to_file", "move", "copy", "delete", "tidy"}),
    online=("Search the internet", "Looks things up, reads pages and checks the weather", {"search", "read_page", "weather", "can_run"}),
    calendar=("Keep the calendar", "Adds, moves and removes what is in his own calendar on this PC", {"calendar"}),
    mail=("Use Gmail", "Reads your mail and writes drafts once you connect it. A mail is only sent when you say so", {"mail"}),
    power=("Control the PC", "Sound, brightness, windows, lock, sleep and shut down. Shutting down can be cancelled for 30 seconds", {"system", "sound", "brightness", "arrange"}),
    care=("Look after the PC", "Makes backups, updates programs, lets go of drives and frees room, when you ask for it", {"look_after"}),
)
OF = {tool: group for group, (_, _, tools) in GROUPS.items() for tool in tools}


def load():
    try:
        data = json.loads(FILE.read_text(encoding="utf8"))
        return {k: v for k, v in data.items() if k in GROUPS and v in ("on", "ask", "off")}
    except (OSError, ValueError, AttributeError):
        return {}


def rule(tool):
    return load().get(OF.get(tool, ""), "on")


def listed():
    now = load()
    return [dict(id=k, name=name, about=about, value=now.get(k, "on"), choices=CHOICES) for k, (name, about, _) in GROUPS.items()]


def choose(group, value):
    if group not in GROUPS or value not in ("on", "ask", "off"):
        raise ValueError("Unknown permission or choice.")
    components.write(FILE, dict(load(), **{group: value}))
    return listed()
