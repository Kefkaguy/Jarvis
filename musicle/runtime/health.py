"""How this PC is doing: what slows it down, what crashed, the network, what is plugged in, which programs are old, and whether it is strong enough for
something. Everything is measured or read from Windows. What a number means is decided here in the open and not by the model."""
from datetime import datetime
import json
import os
import re
import shutil
import socket
import time
import winreg
import xml.etree.ElementTree as tree
import psutil
import conversation
import hardware
import shellrun
from rpc import Problem

GB = 1 << 30


def say(state, title, text, **more):
    return dict(state=state, title=title, text=text, **more)


# --- what slows it down

def startup():
    """Programs that start together with Windows."""
    found = []
    for top in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(top, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                found += [winreg.EnumValue(key, i)[0] for i in range(winreg.QueryInfoKey(key)[1])]
        except OSError:
            continue
    off = set()
    for top, name in ((winreg.HKEY_CURRENT_USER, "Run"), (winreg.HKEY_LOCAL_MACHINE, "Run")):
        try:
            with winreg.OpenKey(top, rf"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\{name}") as key:
                off |= {n for n, raw, _ in (winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1])) if isinstance(raw, bytes) and raw and raw[0] & 1}
        except OSError:
            continue
    return sorted({f for f in found if f not in off}, key=str.lower)


def busiest(seconds=1.2):
    """Programs by what they use, all their parts taken together."""
    parts = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            p.cpu_percent()
            parts.append(p)
        except psutil.Error:
            continue
    time.sleep(seconds)
    rows = {}
    for p in parts:
        try:
            if p.pid in (0, 4):
                continue
            row = rows.setdefault(p.info["name"], dict(name=p.info["name"].rsplit(".", 1)[0], cpu=0., memory=0, count=0))
            row["cpu"] += p.cpu_percent() / psutil.cpu_count()
            row["memory"] += p.memory_info().rss
            row["count"] += 1
        except psutil.Error:
            continue
    return [dict(r, cpu=round(r["cpu"], 1)) for r in rows.values()]


def performance():
    """[{state, title, text}] with the worst first, and the numbers behind it."""
    psutil.cpu_percent()
    rows = busiest()
    cpu, memory, cards = psutil.cpu_percent(), psutil.virtual_memory(), hardware.graphics()
    by_cpu, by_memory = sorted(rows, key=lambda r: -r["cpu"])[:5], sorted(rows, key=lambda r: -r["memory"])[:5]
    found = []
    top = by_cpu[0] if by_cpu else None
    if cpu > 85:
        found.append(say("bad", "The processor is at its limit", f"{cpu:.0f} % are in use, most of it by {top['name']} ({top['cpu']:.0f} %)."))
    elif top and top["cpu"] > 25:
        found.append(say("warn", f"{top['name']} works hard", f"It takes {top['cpu']:.0f} % of the processor."))
    if memory.percent > 88:
        found.append(say("bad", "The memory is nearly full", f"{memory.available / GB:.1f} GB of {memory.total / GB:.0f} GB are free. Most is used by {', '.join(r['name'] for r in by_memory[:3])}."))
    elif memory.percent > 75:
        found.append(say("warn", "Much memory is in use", f"{memory.percent:.0f} %, most of it by {', '.join(r['name'] for r in by_memory[:3])}."))
    for d in psutil.disk_partitions():
        if "fixed" in d.opts:
            try:
                u = shutil.disk_usage(d.mountpoint)
            except OSError:
                continue
            if u.free < 10 * GB or u.free / u.total < .06:
                found.append(say("bad" if u.free < 5 * GB else "warn", f"Disk {d.device[:2]} is almost full", f"{u.free / GB:.0f} GB of {u.total / GB:.0f} GB are free. Windows gets slow when little is left.", go="storage"))
    for c in cards[:1]:
        if c.get("heat") and c["heat"] >= 85:
            found.append(say("bad", "The graphics card is hot", f"{c['heat']} °C. It slows itself down from there on. Dust or a blocked fan is the usual reason."))
        if c.get("used") and c["used"] / c["vram"] > .94:
            found.append(say("warn", "The video memory is full", f"{c['used'] / GB:.1f} of {c['vram'] / GB:.0f} GB. Games stutter then."))
    begun = startup()
    if len(begun) > 9:
        found.append(say("warn", f"{len(begun)} programs start with Windows", ", ".join(begun[:8]) + " and more. Each makes the start slower.", open="ms-settings:startupapps"))
    days = (time.time() - psutil.boot_time()) / 86400
    if days > 10:
        found.append(say("warn", f"Not restarted for {days:.0f} days", "A restart clears what programs left behind and finishes updates."))
    ok, plan = shellrun.run(["powercfg", "/getactivescheme"])
    if ok and "a1841308-3541-4fab-bc81-f71556f20b4a" in plan:
        found.append(say("warn", "Windows is saving power", "The power plan holds the processor back.", open="ms-settings:powersleep"))
    battery = psutil.sensors_battery()
    if battery and not battery.power_plugged and battery.percent < 20:
        found.append(say("warn", f"Battery at {battery.percent:.0f} %", "Many laptops slow down without the charger."))
    found.sort(key=lambda f: f["state"] != "bad")
    return dict(found=found or [say("ok", "Nothing slows this PC down", f"Processor {cpu:.0f} %, memory {memory.percent:.0f} %.")], cpu=cpu, memory=memory.percent, by_cpu=by_cpu, by_memory=by_memory, startup=begun, days=round(days, 1))


# --- what crashed

WHY = {"c0000005": "It reached into memory that was not its own.", "c0000409": "It stopped itself because its memory was damaged.", "c0000374": "Its memory was damaged.", "e0434352": "An error inside the program that nobody caught.",
       "c00000fd": "It called itself without end.", "c0000135": "A part of it is missing.", "c0000142": "It could not start properly.", "80000003": "It stopped itself on purpose after an error.", "c000001d": "It used a command this processor does not know.",
       "c0000006": "A file could not be read from the disk."}
SPACE = "{http://schemas.microsoft.com/win/2004/08/events/event}"


def _events(log, which, days, most=80):
    """Entries of the Windows event log, newest first."""
    asked = f"*[System[({which}) and TimeCreated[timediff(@SystemTime) <= {int(days * 86400000)}]]]"
    ok, text = shellrun.run(["wevtutil", "qe", log, "/q:" + asked, "/f:xml", "/rd:true", f"/c:{most}"])
    if not ok or not text.strip():
        return []
    rows = []
    for e in re.findall(r"<Event .*?</Event>", text, re.S):
        try:
            node = tree.fromstring(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", e))
        except tree.ParseError:
            continue
        system = node.find(SPACE + "System")
        at = datetime.fromisoformat(system.find(SPACE + "TimeCreated").get("SystemTime")[:19] + "+00:00").timestamp()
        rows.append(dict(id=int(system.find(SPACE + "EventID").text), at=at, source=system.find(SPACE + "Provider").get("Name"), data=[d.text or "" for d in node.iter(SPACE + "Data")]))
    return rows


def crashes(days=14):
    """[{name, at, kind, why, part}] newest first. kind: crash, hang, pc."""
    out = []
    for e in _events("Application", "EventID=1000 or EventID=1002", days):
        d = e["data"]
        if e["source"] == "Application Error" and len(d) > 6:
            out.append(dict(name=d[0].rsplit(".", 1)[0], at=e["at"], kind="crash", why=WHY.get(d[6].lower().removeprefix("0x").zfill(8), f"Windows noted the error {d[6]}."), part=d[3] if d[3].lower() not in (d[0].lower(), "unknown") else ""))
        elif e["source"] == "Application Hang" and d:
            out.append(dict(name=d[0].rsplit(".", 1)[0], at=e["at"], kind="hang", why="It did not answer any more and was closed.", part=""))
    for e in _events("System", "EventID=41 or EventID=1001", days, 20):
        if e["id"] == 41 and "Kernel-Power" in e["source"]:
            out.append(dict(name="This PC", at=e["at"], kind="pc", why="It went off without being shut down: a blue screen, a power cut or the power button.", part=""))
        elif e["id"] == 1001 and "SystemErrorReporting" in e["source"]:
            out.append(dict(name="Windows", at=e["at"], kind="pc", why="A blue screen: " + (e["data"][0][:60] if e["data"] else "no reason was noted") + ".", part=""))
    return sorted(out, key=lambda c: -c["at"])


# --- the network

def _ping(host, n=4):
    """(answers, average ms) of a few calls."""
    _, text = shellrun.run(["ping", "-n", str(n), "-w", "1000", host], 12)
    times = [int(t) for t in re.findall(r"[=<](\d+)\s*(?:ms|мс)", text, re.I)][:n]
    return len(times), round(sum(times) / len(times)) if times else None


def _gateway():
    ok, text = shellrun.run(["route", "print", "-4", "0.0.0.0"])
    found = re.search(r"0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", text)
    return found[1] if found else ""


def network():
    """From the cable outwards, so that the first thing that fails is the one to look at."""
    from concurrent.futures import ThreadPoolExecutor
    up = [(n, s) for n, s in psutil.net_if_stats().items() if s.isup and not re.search("loopback|vethernet|virtual|vmware|bluetooth", n, re.I) and any(a.family == socket.AF_INET and not a.address.startswith("169.254") for a in psutil.net_if_addrs().get(n, []))]
    _, wifi = shellrun.run(["netsh", "wlan", "show", "interfaces"])
    strength = re.search(r":\s*(\d+)\s*%", wifi)
    steps = [say("ok" if up else "bad", "Connection", ", ".join(f"{n}{f', {s.speed} Mbit/s' if s.speed else ''}" for n, s in up) if up else "No cable and no Wi-Fi is connected.")]
    if strength:
        s = int(strength[1])
        steps.append(say("ok" if s > 60 else "warn" if s > 35 else "bad", "Wi-Fi", f"{s} % signal" + ("" if s > 60 else ". Go nearer to the router or use a cable.")))

    def resolve():
        began = time.monotonic()
        try:
            socket.getaddrinfo("dns.msftncsi.com", 80)      # the address Windows itself tests with
            return round(1000 * (time.monotonic() - began))
        except OSError:
            return None

    def page():
        import requests
        try:
            return "Microsoft Connect Test" in requests.get("http://www.msftconnecttest.com/connecttest.txt", timeout=5).text
        except requests.RequestException:
            return None
    gate = _gateway()
    with ThreadPoolExecutor(4) as pool:
        near, far, names, web = pool.submit(_ping, gate) if gate else None, pool.submit(_ping, "1.1.1.1", 8), pool.submit(resolve), pool.submit(page)
        near, far, names, web = near.result() if near else (0, None), far.result(), names.result(), web.result()
    if gate:
        # Some routers do not answer calls. That is only a fault when nothing behind it answers either.
        steps.append(say("ok" if near[0] else "bad" if not far[0] and not web else "ok", "Router", f"{near[1]} ms" if near[0] else "It does not answer" + (", which some routers never do." if far[0] or web else ". Restart it.")))
    lost = 100 - round(100 * far[0] / 8)
    steps.append(say("bad" if not far[0] and not web else "warn" if far[0] and (lost > 10 or far[1] > 90) else "ok", "Internet", f"{far[1]} ms, {lost} % lost" if far[0] else "Reached" if web else "Not reached. When the router answers, the fault lies with the provider or its cable."))
    steps.append(say("ok" if names is not None and names < 400 else "warn" if names is not None else "bad", "Names of sites", f"{names} ms" if names is not None else "Addresses of sites are not found. Another DNS server, such as 1.1.1.1, often helps."))
    steps.append(say("ok" if web else "warn" if web is False else "bad", "Web pages", "They open" if web else "Something answers in their place. Perhaps a login page of this network." if web is False else "They do not open."))
    worst = next((s for state in ("bad", "warn") for s in steps if s["state"] == state), None)
    return dict(steps=steps, verdict=f"{worst['title']}: {worst['text']}" if worst else f"The connection is fine, {far[1]} ms to the internet." if far[0] else "The connection is fine.")


# --- what is plugged in

KINDS = dict(Bluetooth="Bluetooth", Camera="Cameras", Image="Cameras", Printer="Printers", PrintQueue="Printers", Keyboard="Keyboards", Mouse="Mice", Monitor="Screens", AudioEndpoint="Sound", DiskDrive="Disks", HIDClass="Controllers", XnaComposite="Controllers", XboxComposite="Controllers", WPD="Phones and sticks", Net="Network", Display="Graphics")


FAULT = {10: "it could not start", 18: "its driver has to be installed again", 24: "it does not answer", 28: "its driver is missing", 31: "its driver does not fit", 39: "its driver is damaged", 43: "it reported a fault and was stopped"}


def devices():
    """[{kind, name, ok}] and the drives that can be pulled out."""
    raw = shellrun.ps("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.Class -in $env:JARVIS_A.Split(',') -or $_.Status -eq 'Error' } | Select-Object Class,FriendlyName,Status,Problem | ConvertTo-Json -Compress", JARVIS_A=",".join(KINDS))
    try:
        rows = json.loads(raw or "[]")
    except ValueError:
        rows = []
    found = {}
    for d in rows if isinstance(rows, list) else [rows]:
        name, kind = (d.get("FriendlyName") or "").strip(), d.get("Class") or ""
        off = d.get("Problem") in (22, "CM_PROB_DISABLED")       # switched off on purpose is no fault
        fine = d.get("Status") == "OK" or off
        if not name or fine and (kind == "HIDClass" and not re.search("gamepad|controller|joystick|геймпад|контроллер", name, re.I) or kind == "Net" and re.search("WAN Miniport|Kernel Debug|Virtual", name, re.I) or kind == "Bluetooth" and re.search(
                "Enumerator|RFCOMM|Transport|Service|Profile|Avrcp|служб|Перечислитель|протокол", name, re.I) or re.search("Print to PDF|XPS|OneNote|Fax", name)):
            continue
        row = found.setdefault((KINDS.get(kind, "Other"), name), dict(kind=KINDS.get(kind, "Other"), name=name, ok=True, problem=""))
        if not fine:
            row.update(ok=False, problem=FAULT.get(d.get("Problem"), "Windows says it does not work properly"))
    return dict(rows=sorted(found.values(), key=lambda r: (r["ok"], r["kind"], r["name"])), drives=removable())


def removable():
    out = []
    for d in psutil.disk_partitions():
        if "removable" in d.opts:
            try:
                u = shutil.disk_usage(d.mountpoint)
            except OSError:
                continue
            out.append(dict(letter=d.device[:2], free=u.free, size=u.total))
    return out


def eject(letter):
    """Lets go of a stick or a card, so that it can be pulled out."""
    letter = letter.strip().upper()[:1] + ":"
    if letter not in {d["letter"] for d in removable()}:
        raise Problem(f"{letter} is no drive that can be pulled out.", "There are: " + (", ".join(d["letter"] for d in removable()) or "none"))
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    comtypes.client.CreateObject("Shell.Application").NameSpace(17).ParseName(letter + "\\").InvokeVerb("Eject")
    until = time.monotonic() + 8
    while time.monotonic() < until:
        time.sleep(.5)
        if letter not in {d["letter"] for d in removable()}:
            return f"{letter} can be pulled out."
    raise Problem(f"Something still uses {letter}.", "Close the programs that have a file of it open.")


# --- programs that are old

def table(text):
    """The rows of what winget prints. Its words change with the language of Windows, its columns do not."""
    lines = [l.split("\r")[-1].rstrip() for l in text.replace("\r\n", "\n").split("\n")]
    at = next((i for i, l in enumerate(lines) if i and re.fullmatch(r"-{20,}", l)), None)
    if at is None:
        return []
    starts = [m.start() for m in re.finditer(r"\S+", lines[at - 1])]
    rows = []
    for l in lines[at + 1:]:
        if len(starts) < 4 or len(l) < starts[3]:
            break
        cells = [l[a:b].strip() for a, b in zip(starts, [*starts[1:], None])]
        if not re.fullmatch(r"[\w.+\-]+", cells[1]):
            break
        rows.append(dict(name=cells[0], id=cells[1], now=cells[2], new=cells[3].split()[0] if cells[3] else ""))
    return rows


def updates():
    if not shutil.which("winget"):
        raise Problem("Windows' own program manager is missing.", "Install “App Installer” from the Microsoft Store.")
    _, text = shellrun.run(["winget", "upgrade", "--source", "winget", "--disable-interactivity"], 90)
    return [r for r in table(text) if r["new"]]


def update(id):
    """Brings one program up to date. Only one that was really in the list."""
    row = next((r for r in updates() if id in (r["id"], r["name"])), None) or next((r for r in updates() if id.lower() in r["name"].lower()), None)
    if not row:
        raise Problem(f"There is no update for {id}.")
    ok, text = shellrun.run(["winget", "upgrade", "--id", row["id"], "--exact", "--source", "winget", "--silent", "--disable-interactivity", "--accept-package-agreements"], 900)
    if not ok:
        raise Problem(f"{row['name']} could not be updated.", "Close it first, or update it from inside the program. " + (text.strip().splitlines() or [""])[-1][:120])
    return f"{row['name']} is now version {row['new']}."


# --- whether it is strong enough

def inside():
    """What this PC is made of."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except OSError:
        cpu = "Unknown"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
        build = int(winreg.QueryValueEx(key, "CurrentBuildNumber")[0])
    cards = hardware.graphics()
    free = {d.device[:2]: round(shutil.disk_usage(d.mountpoint).free / GB) for d in psutil.disk_partitions() if "fixed" in d.opts}
    return dict(processor=cpu, cores=psutil.cpu_count(logical=False), threads=psutil.cpu_count(), ram=round(psutil.virtual_memory().total / GB), graphics=cards[0]["name"] if cards else "", vram=round(cards[0]["vram"] / GB) if cards and cards[0].get("vram") else 0,
                windows=11 if build >= 22000 else 10, build=build, free=free)


NEEDS = """sources are passages from web pages. What does the product named in wanted need of a PC? Only what sources say about this very product. processor and graphics as they are written, the first one named when there are several. Numbers in GB, 0 when
nothing is said. found: no when sources do not give the needs of this product."""
STRONGER = """Two parts of a PC of the same sort. Is mine as good as needed or better for running games and programs? yes, no, or not sure when you do not know one of them well."""


def can_run(wanted, progress=lambda text: None, stop=lambda: False):
    """What a program or game needs, beside what is here. Memory and room are compared in numbers, processor and card are the model's judgement and say so."""
    import research
    sources = research.look(f"What does {wanted} need of a PC: minimum and recommended processor, graphics card and memory?",
                            [f"{wanted} system requirements steam", f"can I run {wanted} minimum recommended specs GPU CPU RAM"], progress, stop, rounds=1)
    text, number = dict(type="string", maxLength=70), dict(type="integer", minimum=0, maximum=2000)
    want = dict(type="object", additionalProperties=False, required=["processor", "graphics", "ram", "vram", "room"], properties=dict(processor=text, graphics=text, ram=number, vram=number, room=number))
    got = json.loads(conversation.turn(NEEDS, dict(wanted=wanted, sources=research.shown(sources)[:9000]), dict(type="object", additionalProperties=False, required=["found", "minimum", "recommended"], properties=dict(
        found=dict(type="string", enum=["yes", "no"]), minimum=want, recommended=want)), max_tokens=330, temperature=0, slot=3)) if sources else dict(found="no")
    if got["found"] == "no":
        raise Problem(f"I found nothing certain about what {wanted} needs.")
    mine, out = inside(), {}
    for level in ("minimum", "recommended"):
        need, rows = got[level], []
        for key, title in (("processor", "Processor"), ("graphics", "Graphics")):
            if need[key].strip():
                fits = json.loads(conversation.turn(STRONGER, dict(mine=mine[key], needed=need[key]), dict(type="object", additionalProperties=False, required=["as_good"], properties=dict(as_good=dict(type="string", enum=["yes", "no", "not sure"]))),
                                                    max_tokens=20, temperature=0, slot=3))["as_good"] if mine[key] else "not sure"
                rows.append(say(dict(yes="ok", no="bad").get(fits, "warn"), title, f"{need[key]} needed, you have {mine[key] or 'none that I know'}", guess=True))
        for key, title, have in (("ram", "Memory", mine["ram"]), ("vram", "Video memory", mine["vram"]), ("room", "Free room", max(mine["free"].values(), default=0))):
            if need[key]:
                rows.append(say("ok" if have >= need[key] else "bad", title, f"{need[key]} GB needed, you have {have} GB"))
        if rows:
            out[level] = rows
    if not out:
        raise Problem(f"I found nothing certain about what {wanted} needs.")
    good = lambda level: level in out and not any(r["state"] == "bad" for r in out[level])
    verdict = f"{wanted} should run well here." if good("recommended") else f"{wanted} should run, though perhaps not with everything turned up." if good("minimum") else f"{wanted} is too much for this PC."
    return dict(name=wanted, verdict=verdict, **out, sources=[s.url for s in sources][:3])
