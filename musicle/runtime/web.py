"""Jarvis on the internet, out of sight: search, reading pages and weather.

Pages are read in a windowless Chrome with a profile of its own. What the listener wants to see opens in
their own Chrome instead, see chrome.py.
"""
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree
import json
import socket
import subprocess
import threading
import time
import winreg
import requests
import websocket
from assets import HOME

READ = r"""(() => {
 const main = document.querySelector('article,main,[role=main]');
 const text = e => (e?.innerText || '').replace(/[ \t]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
 const body = text(main).length > 400 ? text(main) : text(document.body);
 return {title: document.title, url: location.href, text: body.slice(0, 5000)};
})()"""


def chrome_path():
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for exe in ("chrome.exe", "msedge.exe"):
            try:
                path = winreg.QueryValue(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe)
                if path and Path(path.strip('"')).is_file():
                    return path.strip('"')
            except OSError:
                continue
    raise ValueError("Chrome is not installed.")


def address(url, private=False):
    """An http address. Private ones (this PC, the home network) only when the listener asked."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("Only ordinary web addresses can be opened.")
    if not private:
        try:
            found = {ip_address(a[4][0]) for a in socket.getaddrinfo(parts.hostname, None)}
        except (OSError, ValueError):
            raise ValueError(f"There is no website at {parts.hostname}.") from None
        if any(not ip.is_global for ip in found):
            raise ValueError("That address is inside the home network.")
    return url


class Chrome:
    def __init__(self, folder, windowless):
        self.folder, self.windowless = HOME.parent / folder, windowless
        self.port = self.ws = self.target = None
        self.count = 0
        self.proc = None
        self.lock = threading.RLock()

    # --- connection

    def pages(self):
        return [p for p in requests.get(f"http://127.0.0.1:{self.port}/json/list", timeout=3).json()
                if p["type"] == "page" and not p["url"].startswith("devtools")]

    def alive(self):
        note = self.folder / "DevToolsActivePort"
        try:
            self.port = int(note.read_text().split()[0])
            return bool(requests.get(f"http://127.0.0.1:{self.port}/json/version", timeout=1.5).ok)
        except (OSError, ValueError, IndexError, requests.RequestException):
            return False

    def start(self):
        if self.alive():
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "DevToolsActivePort").unlink(missing_ok=True)
        args = [chrome_path(), f"--user-data-dir={self.folder}", "--remote-debugging-port=0",
                "--no-first-run", "--no-default-browser-check", "--disable-background-mode"]
        args += ["--headless=new", "--window-size=1280,900", "--mute-audio"] if self.windowless else ["--start-maximized"]
        self.proc = subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.alive():
                return
            time.sleep(.15)
        raise ValueError("Chrome did not start.")

    def attach(self, target=None):
        """Talk to the given tab, or to the one used last if it is still there."""
        self.start()
        pages = self.pages()
        page = next((p for p in pages if p["id"] == (target or self.target)), pages[0] if pages else None)
        if page is None:
            page = requests.put(f"http://127.0.0.1:{self.port}/json/new?about:blank", timeout=5).json()
        if self.ws and self.ws.connected and page["id"] == self.target:
            return
        if self.ws:
            self.ws.close()
        self.ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=20, suppress_origin=True)
        self.target = page["id"]
        self.call("Page.enable")

    def call(self, method, **params):
        self.count += 1
        mine = self.count
        self.ws.send(json.dumps(dict(id=mine, method=method, params=params)))
        while True:
            reply = json.loads(self.ws.recv())
            if reply.get("id") == mine:
                if "error" in reply:
                    raise ValueError(reply["error"].get("message", "Chrome refused")[:160])
                return reply["result"]

    def js(self, code):
        result = self.call("Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise ValueError("The page did not answer.")
        return result["result"].get("value")

    def settle(self, limit=9.):
        """Wait until the page has loaded and its contents have stopped growing."""
        deadline, last, still = time.monotonic() + limit, -1, 0
        while time.monotonic() < deadline:
            time.sleep(.2)
            try:
                state, size = self.js("[document.readyState, document.getElementsByTagName('*').length]")
            except (ValueError, TypeError):
                continue
            still = still + 1 if state != "loading" and size > 15 and abs(size - last) < 12 else 0
            last = size
            if still >= 3:
                return

    def goto(self, url, limit=9.):
        self.ws.settimeout(12)
        try:
            result = self.call("Page.navigate", url=url)
        except websocket.WebSocketTimeoutException:
            self.ws.close()
            raise ValueError("The page took too long.") from None
        finally:
            self.ws.settimeout(20)
        if result.get("errorText"):
            raise ValueError(f"The page did not open: {result['errorText']}.")
        self.settle(limit)

    def close(self):
        if self.ws:
            self.ws.close()
        if self.proc and self.windowless:
            self.proc.terminate()
        self.ws = self.proc = None


reader = Chrome("reader", windowless=True)


# --- searching and reading, out of sight

def feed(url, **params):
    reply = requests.get(url, params=params, timeout=7, headers={"User-Agent": "Mozilla/5.0 (local assistant)"})
    reply.raise_for_status()
    return reply


def from_bing(query, russian):
    items = ElementTree.fromstring(feed("https://www.bing.com/search", format="rss", q=query).content).iter("item")
    return [f"- {i.findtext('title')} <{i.findtext('link')}> {(i.findtext('description') or '')[:260]}" for i in items][:6]


def results(query):
    """What the web has for some words, as rows with title, address and a few lines."""
    russian = any("а" <= c <= "я" for c in query.lower())
    reply = feed("https://www.bing.com/search", q=query, format="rss", setlang="ru" if russian else "en")
    rows = [dict(title=i.findtext("title") or "", url=i.findtext("link") or "", text=i.findtext("description") or "") for i in ElementTree.fromstring(reply.content).iter("item")]
    return [r for r in rows if r["url"].startswith("http") and r["title"]]


def from_wikipedia(query, russian):
    data = feed(f"https://{'ru' if russian else 'en'}.wikipedia.org/w/api.php", action="query", format="json",
                generator="search", gsrsearch=query, gsrlimit=3, prop="extracts", exintro=1, explaintext=1,
                exchars=420).json()
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"])
    return [f"- Wikipedia, {p['title']}: {p.get('extract', '')}" for p in pages]


def from_news(query, russian):
    where = dict(hl="ru", gl="RU", ceid="RU:ru") if russian else dict(hl="en-US", gl="US", ceid="US:en")
    items = ElementTree.fromstring(feed("https://news.google.com/rss/search", q=query, **where).content).iter("item")
    return [f"- News {i.findtext('pubDate')[5:16]}: {i.findtext('title')}" for i in items][:6]


def search(query):
    """Three open sources at once. Engines that ask automated visitors to stay out are left alone."""
    russian = any("а" <= c <= "я" for c in query.lower())
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(source, query, russian) for source in (from_wikipedia, from_bing, from_news)]
    lines = []
    for job in jobs:
        try:
            lines += job.result()
        except (requests.RequestException, ElementTree.ParseError, ValueError, KeyError, TypeError):
            continue
    if not lines:
        return "The search found nothing. Try other words."
    return f"Results for {query}. Some may be about something else:\n" + "\n".join(lines)


def read(url):
    with reader.lock:
        url = address(url)
        reader.attach()
        reader.goto(url, 5)
        page = reader.js(READ)
        address(page["url"])
    return f"{page['title']} <{page['url'][:140]}>\n{page['text']}"


SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "icy fog", 51: "light drizzle",
       53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain",
       65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow",
       77: "snow grains", 80: "showers", 81: "showers", 82: "violent showers", 85: "snow showers", 86: "snow showers",
       95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}


def weather(place):
    if not place.strip():
        return "The city is not known. Ask which city."
    spot = requests.get("https://geocoding-api.open-meteo.com/v1/search", timeout=8, params=dict(
        name=place, count=1, language="ru" if any("а" <= c <= "я" for c in place.lower()) else "en")).json().get("results")
    if not spot:
        return f"There is no weather for {place}."
    spot = spot[0]
    data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params=dict(
        latitude=spot["latitude"], longitude=spot["longitude"], timezone="auto", forecast_days=4,
        current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        daily="temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max")).json()
    now, daily = data["current"], data["daily"]
    days = [f"{day}: {SKY.get(daily['weather_code'][i], '')}, {daily['temperature_2m_min'][i]:.0f} to "
            f"{daily['temperature_2m_max'][i]:.0f} °C, {daily['precipitation_probability_max'][i]}% chance of rain or snow"
            for i, day in enumerate(daily["time"])]
    return (f"{spot['name']}, {spot.get('country', '')} now: {SKY.get(now['weather_code'], '')}, {now['temperature_2m']:.0f} °C, "
            f"feels like {now['apparent_temperature']:.0f}, wind {now['wind_speed_10m']:.0f} km/h.\n" + "\n".join(days))


def shut():
    reader.close()
