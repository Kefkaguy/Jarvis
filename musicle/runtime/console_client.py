"""Interactive stream client. Keyboard input remains active during discovery."""

import base64, json, threading, uuid, winsound, requests, webbrowser
from audio_player import Player


class RadioClient:
    def __init__(self, http, root, args):
        self.http = http
        self.url = root + "/v1"
        self.args = args
        self.lock = threading.RLock()
        self.sid = None
        self.rev = 0
        self.serial = 0
        self.current = None
        self.ready = threading.Event()
        self.ready.set()
        self.player = Player(self.advance)

    def advance(self, t, action):
        with self.lock:
            if not self.sid:
                return
            try:
                r = self.http.post(
                    self.url + "/sessions/" + self.sid + "/events",
                    json=dict(
                        event_id=uuid.uuid4().hex, track_id=t["id"], action=action
                    ),
                    timeout=10,
                )
                r.raise_for_status()
                self.update(r.json(), True)
            except requests.RequestException as e:
                print("Could not advance", e)

    def update(self, state, play):
        self.current = state
        self.rev = state["revision"]
        if play and not self.args.no_autoplay:
            self.player.start(state["current"])
        if self.player.track and state["up_next"]:
            self.player.preload(state["up_next"][0])

    def submit(self, text):
        if not self.ready.wait(5):
            print("Still connecting to the DJ.")
            return
        with self.lock:
            self.serial += 1
            self.ready.clear()
            body = dict(
                request=text,
                listener=self.args.listener,
                session_id=self.sid,
                revision=self.rev,
                voice=not self.args.quiet,
            )
            threading.Thread(
                target=self.listen, args=(body, self.serial), daemon=True
            ).start()

    def listen(self, body, n):
        try:
            with self.http.post(
                self.url + "/radio", json=body, stream=True, timeout=360
            ) as r:
                r.raise_for_status()
                for line in r.iter_lines(chunk_size=256):
                    msg = json.loads(line)
                    kind = msg["event"]
                    with self.lock:
                        if self.serial != n:
                            return
                        if kind == "accepted":
                            self.sid = msg["session_id"]
                            self.rev = msg["revision"]
                            self.ready.set()
                        elif kind == "reply":
                            print("\nKefich >", msg["text"], flush=True)
                        elif kind == "speech":
                            threading.Thread(
                                target=winsound.PlaySound,
                                args=(
                                    base64.b64decode(msg["wav"]),
                                    winsound.SND_MEMORY,
                                ),
                                daemon=True,
                            ).start()
                        elif kind in ("error", "empty"):
                            print("\n", msg["reason"], flush=True)
                        elif kind in ("play", "queue", "done"):
                            state = msg["state"]
                            if state["revision"] < self.rev:
                                continue
                            self.update(
                                state,
                                kind == "play"
                                or msg.get("action") in ("skip", "dislike"),
                            )
                            if kind == "play":
                                t = state["current"]
                                print("1", t["video_title"], t["playback"], flush=True)
                            elif kind == "queue":
                                print(
                                    "Preparing",
                                    len(state["up_next"]),
                                    "more tracks",
                                    flush=True,
                                )
                            elif msg.get("action") == "search":
                                for i, t in enumerate(state["up_next"], 2):
                                    print(
                                        i, t["video_title"], t["playback"], flush=True
                                    )
        except (requests.RequestException, ValueError) as exc:
            print("DJ connection failed", exc)
            if self.sid:
                try:
                    r = self.http.get(self.url + "/sessions/" + self.sid, timeout=5)
                    with self.lock:
                        if n == self.serial:
                            if r.ok:
                                self.update(r.json(), False)
                            elif r.status_code == 404:
                                self.sid = None
                                self.rev = 0
                except requests.RequestException:
                    pass
        finally:
            if self.serial == n:
                self.ready.set()

    def command(self, text):
        if text == "/stop":
            with self.lock:
                self.serial += 1
                self.ready.set()
                self.player.stop()
            return True
        if text.startswith("/play") or text.startswith("/open"):
            with self.lock:
                if self.current:
                    num = text.split()[-1]
                    i = int(num) if num.isdecimal() else 1
                    choices = [self.current["current"], *self.current["up_next"]]
                    if 1 <= i <= len(choices) and choices[i - 1]:
                        t = choices[i - 1]
                        if text.startswith("/open"):
                            self.player.stop()
                            webbrowser.open(t["playback"])
                        else:
                            if i > 1:
                                r = self.http.post(
                                    self.url + "/radio/" + self.sid + "/pick",
                                    json=dict(track_id=t["id"], revision=self.rev),
                                    timeout=5,
                                )
                                if not r.ok:
                                    print("Queue changed. Try again.")
                                    return True
                                self.update(r.json(), False)
                            self.player.start(t)
            return True
        return False

    def close(self):
        self.command("/stop")
        if self.sid:
            self.http.delete(self.url + "/sessions/" + self.sid, timeout=5)
