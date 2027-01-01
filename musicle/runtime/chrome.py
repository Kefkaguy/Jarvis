"""The listener's own Chrome, with the accounts they already have in it."""
from pathlib import Path
from urllib.parse import quote_plus
import json
import os
import subprocess
import time
import apps
import pc
import web

STATE = Path(os.environ["LOCALAPPDATA"]) / "Google/Chrome/User Data/Local State"


def accounts():
    """[(folder, name shown in Chrome, person, address)] exactly as Chrome lists them."""
    try:
        profile = json.loads(STATE.read_text(encoding="utf8"))["profile"]
    except (OSError, ValueError, KeyError):
        return []
    return [(folder, p.get("name", ""), p.get("gaia_name", ""), p.get("user_name", ""))
            for folder, p in profile.get("info_cache", {}).items()]


def listed():
    """How the model sees them. Everything stays on this PC."""
    return [" / ".join(dict.fromkeys(filter(None, a[1:]))) or a[0] for a in accounts()]


def pick(account):
    """The folder of the account meant, or None with the real names."""
    known = accounts()
    want = account.strip().lower()
    for test in (lambda v: v == want, lambda v: want in v.split() or want in v.replace("@", " ").replace(".", " ").split(),
                 lambda v: want in v):
        hits = [a for a in known if any(v and test(v.lower()) for v in a[1:])]
        if hits:
            return hits[0][0]
    for full, a in zip(listed(), known):
        if full.lower() == want:
            return a[0]
    names = {v: a[0] for a in known for v in a[1:] if v}
    said = pc.latin(want)
    found, _ = pc.match(said, names)
    return names.get(found)


def destination(text):
    """An address as it is, anything else as a Google search, the way the address bar does it."""
    text = text.strip()
    if " " not in text and ("." in text or "://" in text or text.startswith("localhost")):
        return web.address(text, private=True)
    return "https://www.google.com/search?q=" + quote_plus(text)


def in_front():
    import screen
    handle, _ = screen.front()
    return any(h == handle and app["exe"] == "chrome" for h, app in apps.windows())


def open_chrome(account, url):
    if url.strip():
        url = destination(url)
    args = [web.chrome_path()]
    if account.strip():
        folder = pick(account)
        if not folder:
            return f"Chrome has no account called {account}. It has: {'; '.join(listed())}."
        args.append("--profile-directory=" + folder)
    before = {handle for handle, app in apps.windows() if app["exe"] == "chrome"}
    subprocess.Popen(args + ([url] if url.strip() else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        time.sleep(.1)
        now = {handle for handle, app in apps.windows() if app["exe"] == "chrome"}
        if now - before or (before and time.monotonic() > deadline - 5.5):
            break
    return f"Chrome is open{' as ' + account if account.strip() else ''}{' at ' + url if url.strip() else ''}."
