"""Native video transport for Musicle's YouTube Music queue."""

from pathlib import Path
import os, re, threading, time, yt_dlp, shutil
import music_client
from concurrent.futures import ThreadPoolExecutor
from assets import HOME, PROGRAM

MEDIA = PROGRAM / "musicle"
ROOT = Path(__file__).resolve().parents[2]
os.environ["PATH"] = str(MEDIA) + os.pathsep + os.environ["PATH"]
import mpv


def radio(vid):
    if not re.fullmatch(r"[\w-]{11}", vid):
        raise ValueError("Invalid recording")
    return music_client.request("radio",vid,20)


_streams = {}
_lock = threading.Lock()
_resolvers = ThreadPoolExecutor(3, thread_name_prefix="media")
_local=threading.local()


class Media(tuple):
    """Playback tuple with the public metadata from the same response."""
    def __new__(cls,streams,info):
        item=super().__new__(cls,streams)
        item.category=next(iter(info.get("categories") or []),None)
        item.uploaded=info.get("upload_date")
        return item


def prefetch(vid, mode="audio", fresh=False):
    key = (vid, mode)
    with _lock:
        now = time.monotonic()
        for k,(stamp,job) in list(_streams.items()):
            if job.done() and (now-stamp>900 or job.exception() is not None):
                del _streams[k]
        if key in _streams and not fresh:
            return _streams[key][1]
        if len(_streams)>=12:
            _streams.pop(next(iter(_streams)))
        future = _resolvers.submit(_lookup,vid,mode)
        _streams[key] = (now,future)
        return future


def resolve(vid, mode="audio", fresh=False):
    return prefetch(vid,mode,fresh).result(timeout=9)


def _lookup(vid, mode):
    formats = {
        "audio":"bestaudio[protocol^=m3u8]",
        "alternate":"bestaudio[protocol=https]/best[protocol=https][height<=720]/bestaudio",
        "video":"bestvideo[protocol=https][height<=1080][ext=mp4]+bestaudio[protocol=https]/best[protocol=https]",
    }
    if not re.fullmatch(r"[\w-]{11}", vid):
        raise ValueError("Invalid recording")
    client=getattr(_local,"audio",None) if mode=="audio" else None
    if client is None:
        client=yt_dlp.YoutubeDL(dict(
            quiet=True,
            no_warnings=True,
            skip_download=True,
            js_runtimes={"node": {}, "deno": {}} if shutil.which("node") else {"deno": {}},
            noplaylist=True,
            retries=1,
            extractor_retries=0,
            socket_timeout=5,
            extractor_args={"youtube":{"player_client":["visionos"],"skip":["dash"]}} if mode=="audio" else {},
            format=formats[mode],
        ))
    try:
        info=client.extract_info("https://www.youtube.com/watch?v="+vid,download=False)
    except yt_dlp.utils.DownloadError:
        if mode=="audio":
            _local.audio=None
        client.close()
        if mode=="audio":
            return _lookup(vid,"alternate")
        raise
    if mode=="audio":
        _local.audio=client
    else:
        client.close()
    if info["id"] != vid:
        raise ValueError("Video mismatch")
    streams = info.get("requested_formats") or [info]
    # Commas are valid inside an HLS manifest path. loadfile receives one URL.
    if not all(x["url"].startswith("https://") and not re.search(r"[\r\n\x00]",x["url"])
               for x in streams):
        raise ValueError("Bad media URL")
    return Media((
        streams[0]["url"],
        streams[-1]["url"] if len(streams) > 1 else None,
        streams[0]["http_headers"]["User-Agent"],
    ),info)


def player(wid=None,audio_only=False):
    opts = (
        dict(wid=str(wid), hwdec="auto-safe", vo="gpu", gpu_api="d3d11")
        if wid
        else dict(vo="null",vid="no") if audio_only else dict(vo="null", ao="null")
    )
    return mpv.MPV(
        config=False,
        ytdl=False,
        osc=False,
        input_default_bindings=False,
        keep_open=True,
        idle=True,
        cache=True,
        cache_on_disk=False,
        demuxer_readahead_secs=8,
        cache_pause_initial=False,
        cache_pause_wait=0.45,
        network_timeout=6,
        demuxer_max_bytes="32MiB",
        **opts,
    )


def play(p, media, offset=0, paused=False):
    video, audio, agent = media
    p.user_agent = agent
    options = {"audio_file": audio} if audio else {}
    if offset:
        options["start"] = str(offset)
    p.pause = paused
    p.loadfile(video, **options)
