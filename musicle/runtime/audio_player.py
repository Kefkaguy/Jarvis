"""Console-only streaming playback. No song files or shared HTTP credentials."""

import threading, subprocess, re
import yt_dlp
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import time


@lru_cache(6)
def stream_info(url, bucket):
    if not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[a-zA-Z0-9_-]{11}", url):
        raise ValueError("Unexpected player URL")
    with yt_dlp.YoutubeDL(
        dict(
            skip_download=True,
            quiet=True,
            no_warnings=True,
            noplaylist=True,
            format="bestaudio[protocol=https]/best[protocol=https]",
            retries=0,
            extractor_retries=0,
            socket_timeout=8,
        )
    ) as y:
        info = y.extract_info(url, download=False)
    if info["id"] != url[-11:] or not info["url"].startswith("https://"):
        raise ValueError("Track mismatch")
    return info


def decode(track, stop):
    for attempt in range(2):
        if stop.is_set():
            return
        started = False
        try:
            info = stream_info(
                track["playback"],
                int(time.time() // 900) if not attempt else time.time(),
            )
            if stop.is_set():
                return
            for b in audio(info, stop):
                started = True
                yield b
            if started:
                return
        except (RuntimeError, yt_dlp.utils.DownloadError):
            if started or attempt:
                raise


def audio(info, stop):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-rw_timeout",
        "10000000",
        "-protocol_whitelist",
        "https,tls,tcp",
        "-user_agent",
        info["http_headers"]["User-Agent"],
        "-i",
        info["url"],
        "-vn",
        "-f",
        "s16le",
        "-ar",
        "48000",
        "-ac",
        "2",
        "pipe:1",
    ]
    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as proc:
        try:
            while not stop.is_set():
                block = proc.stdout.read(19200)
                if not block:
                    break
                yield block
            if not stop.is_set() and proc.wait() != 0:
                raise RuntimeError("Audio stream unavailable")
        finally:
            if proc.poll() is None:
                proc.terminate()


class Player:
    def __init__(self, event):
        self.event = event
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.track = None
        self.prepare = ThreadPoolExecutor(1)
        self.pending = None

    def preload(self, t):
        if self.pending:
            self.pending.cancel()
        if t:
            self.pending = self.prepare.submit(
                stream_info, t["playback"], int(time.time() // 900)
            )

    def stop(self):
        with self.lock:
            self.cancel.set()
            self.track = None
            self.preload(None)

    def start(self, t):
        if not t:
            return self.stop()
        with self.lock:
            if self.track == t["id"]:
                return
            self.cancel.set()
            self.cancel = threading.Event()
            self.track = t["id"]
            threading.Thread(
                target=self.run, args=(t, self.cancel), daemon=True
            ).start()

    def run(self, t, stop):
        import sounddevice as sd

        try:
            blocks = decode(t, stop)
            first = next(blocks, None)
            if stop.is_set():
                return
            if not first:
                raise RuntimeError("No audio")
            with sd.RawOutputStream(channels=2, samplerate=48000, dtype="int16") as dev:
                print("\nPlaying", t["video_title"], flush=True)
                dev.write(first)
                for b in blocks:
                    if stop.is_set():
                        return
                    dev.write(b)
            if not stop.is_set():
                self.event(t, "finished")
        except Exception as exc:
            if not stop.is_set():
                print("Could not play", t["playback"], type(exc).__name__, flush=True)
                self.event(t, "next")
