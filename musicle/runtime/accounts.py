"""One-session, read-only account metadata. Never pass provider results to a model."""
import base64
from dataclasses import dataclass, field
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import secrets
import time
from urllib.parse import urlencode, parse_qs, urlsplit
import webbrowser

import requests


REDIRECT = "http://127.0.0.1:43821/callback"
SPOTIFY = "Spotify"
YOUTUBE = "YouTube"
PROVIDERS = {
    SPOTIFY: ("https://accounts.spotify.com/authorize", "https://accounts.spotify.com/api/token",
              "https://api.spotify.com/v1/", "user-library-read playlist-read-private playlist-read-collaborative"),
    YOUTUBE: ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token",
              "https://www.googleapis.com/youtube/v3/", "https://www.googleapis.com/auth/youtube.readonly"),
}


def credentials(provider, value):
    if provider == SPOTIFY:
        if not re.fullmatch(r"[A-Za-z0-9]{16,64}", value):
            raise ValueError("Use the public client ID of your Spotify app.")
        return dict(client_id=value)
    try:
        obj = json.loads(Path(value).read_text(encoding="utf-8-sig"))["installed"]
        client, secret = obj["client_id"], obj["client_secret"]
        if isinstance(secret, str) and secret and client.endswith(".apps.googleusercontent.com"):
            return dict(client_id=client, client_secret=secret)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise ValueError("Choose the Google OAuth Desktop app JSON for a project with YouTube Data API v3 enabled.")


def authorize(provider, client, cancelled):
    auth, token, _, scope = PROVIDERS[provider]
    verifier, state = secrets.token_urlsafe(55), secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if url.path != "/callback" or params.get("state") != [state]:
                self.send_response(400)
                self.end_headers()
                return
            result.update(params)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Return to Musicle. You may close this tab.")

    port = 43821 if provider == SPOTIFY else 0
    with HTTPServer(("127.0.0.1", port), Handler) as server:
        server.timeout = .5
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        params = dict(response_type="code", client_id=client["client_id"], redirect_uri=redirect,
                      code_challenge_method="S256", code_challenge=challenge, state=state, scope=scope)
        if not webbrowser.open(auth + "?" + urlencode(params)):
            raise ValueError("Could not open your default browser.")
        end = time.monotonic() + 180
        while not result and not cancelled() and time.monotonic() < end:
            server.handle_request()
    if cancelled() or not result.get("code"):
        raise ValueError(f"{provider} authorization cancelled or expired.")
    r = requests.post(token, data=dict(client, code=result["code"][0], redirect_uri=redirect,
                                      code_verifier=verifier, grant_type="authorization_code"),
                      allow_redirects=False, timeout=15)
    if r.status_code != 200 or not r.json().get("access_token"):
        raise ValueError(f"{provider} sign-in failed. Check the OAuth app and redirect settings.")
    return r.json()["access_token"]


@dataclass
class Listing:
    provider: str
    rows: dict = field(default_factory=dict)
    transferable: set = field(default_factory=set)
    missed: int = 0
    warning: str = ""

    def add(self, key, artist, title, group, music=True, transfer=False):
        if not artist or not title or not key:
            self.missed += 1
            return
        if key not in self.rows:
            self.rows[key] = dict(artist=artist, title=title, groups=[], music=music)
        groups = self.rows[key]["groups"]
        if group not in groups:
            groups.append(group)
        if transfer:
            self.transferable.add(key)

    def url(self, key):
        if key not in self.rows or not re.fullmatch(r"[\w-]+", key):
            raise ValueError("Unavailable account item")
        return ("https://open.spotify.com/track/" if self.provider == SPOTIFY
                else "https://www.youtube.com/watch?v=") + key


class Unavailable(Exception):
    pass


def read_account(provider, value, cancelled, progress):
    client = credentials(provider, value)
    token = authorize(provider, client, cancelled)
    base = PROVIDERS[provider][2]
    listing = Listing(provider)

    def get(path, **params):
        if cancelled():
            raise ValueError("Disconnected.")
        progress(len(listing.rows))
        res = requests.get(base + path, params=params, headers={"Authorization": "Bearer " + token},
                           allow_redirects=False, timeout=18)
        if res.status_code == 429:
            raise ValueError(f"{provider} rate limit reached. Try again later.")
        if res.status_code == 401:
            raise ValueError("Sign-in expired. Connect again to refresh.")
        if res.status_code in (403, 404):
            if provider == YOUTUBE and "quotaExceeded" in res.text:
                raise ValueError("YouTube API quota reached. Try again later.")
            raise Unavailable
        if res.status_code != 200:
            raise ValueError(f"{provider} could not read this library (HTTP {res.status_code}).")
        return res.json()

    try:
        (spotify if provider == SPOTIFY else youtube)(get, listing)
    except (Unavailable, ValueError, requests.RequestException) as error:
        if isinstance(error, Unavailable):
            message = f"Check {provider} API access and the permissions you approved."
        elif isinstance(error, requests.RequestException):
            message = f"Connection to {provider} interrupted."
        else:
            message = str(error)
        if not listing.rows or cancelled():
            raise ValueError(message) from None
        listing.warning = "Partial list. " + message
    return listing


def spotify(get, listing):
    def pages(path):
        offset = 0
        previous = None
        while True:
            data = get(path, limit=50, offset=offset)
            rows = data.get("items") or []
            yield from (r for r in rows if r)
            if not data.get("next") or not rows:
                return
            if data["next"] == previous:
                raise ValueError("Spotify returned a repeated page. Try again later.")
            previous = data["next"]
            offset += len(rows)

    def add(song, group, transfer=False):
        if not song or song.get("type", "track") != "track":
            listing.missed += 1
            return
        artists = ", ".join(a["name"] for a in song.get("artists", []) if a and a.get("name"))
        listing.add(song.get("id"), artists, song.get("name"), group, transfer=transfer)

    user = get("me")["id"]
    for row in pages("me/tracks"):
        add(row.get("track") or row.get("item"), "Liked Songs", True)
    for playlist in pages("me/playlists"):
        owned = (playlist.get("owner") or {}).get("id") == user
        if not owned and not playlist.get("collaborative"):
            continue
        try:
            for row in pages("playlists/" + playlist["id"] + "/items"):
                add(row.get("item") or row.get("track"), playlist["name"], owned)
        except Unavailable:
            listing.missed += 1
    for row in pages("me/albums"):
        album = row.get("album")
        if not album:
            continue
        tracks = album.get("tracks") or {}
        try:
            items = (pages("albums/" + album["id"] + "/tracks") if tracks.get("next") or not tracks.get("items")
                     else tracks["items"])
            for song in items:
                add(song, album["name"])
        except Unavailable:
            listing.missed += 1


def youtube(get, listing):
    def pages(path, **params):
        seen = set()
        while True:
            data = get(path, maxResults=50, **params)
            yield data.get("items") or []
            page = data.get("nextPageToken")
            if not page:
                return
            if page in seen:
                raise ValueError("YouTube returned a repeated page. Try again later.")
            seen.add(page)
            params["pageToken"] = page

    def add(row, group):
        snippet = row.get("snippet") or {}
        listing.add(row.get("id"), snippet.get("channelTitle"), snippet.get("title"), group,
                    music=snippet.get("categoryId") == "10")

    for rows in pages("videos", part="snippet", myRating="like"):
        for row in rows:
            add(row, "Liked videos")
    for lists in pages("playlists", part="snippet", mine="true"):
        for playlist in lists:
            group = playlist["snippet"]["title"]
            try:
                for rows in pages("playlistItems", part="contentDetails", playlistId=playlist["id"]):
                    ids = {row["contentDetails"]["videoId"] for row in rows if row.get("contentDetails", {}).get("videoId")}
                    missing = ids - listing.rows.keys()
                    if missing:
                        for video in get("videos", part="snippet", id=",".join(sorted(missing))).get("items", []):
                            add(video, group)
                    for key in ids:
                        if key not in listing.rows:
                            listing.missed += 1
                        elif group not in listing.rows[key]["groups"]:
                            listing.rows[key]["groups"].append(group)
            except Unavailable:
                listing.missed += 1
