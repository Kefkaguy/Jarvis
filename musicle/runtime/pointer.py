"""Finds things that have no words on them, such as a gear or a heart, with a small model made for pointing.

UI-Venus 1.5 2B (Apache 2.0). Of 40 real buttons and links on eight websites it hit 35, Holo 3.1 0.8B 29, MolmoWeb2 4B 28 and the 9B
language model 33. It answers in a fifth of a second. It often points somewhere even when the thing is absent, so what it found is checked before use.
"""
import json
import re
import subprocess
import time
import requests
from assets import HOME, POINTER, POINTER_EYES
import conversation
import memory

PORT = 18782
URL = f"http://127.0.0.1:{PORT}"
session = requests.Session()
ASK = """Output the center point of the position corresponding to the following instruction: 
{}. 

The output should just be the coordinates of a point, in the format [x,y]. Additionally, if the target does not exist, the output should be [-1,-1]."""


def available():
    return (HOME / POINTER).exists() and (HOME / POINTER_EYES).exists()


def boot():
    headers = {"Authorization": "Bearer " + (HOME / "front.key").read_text().strip()}
    starting, proc = conversation.Starting("pointer.lock"), None
    deadline = time.monotonic() + 40
    try:
        while time.monotonic() < deadline:
            try:
                if session.get(URL + "/v1/models", headers=headers, timeout=2).ok:
                    return headers
            except requests.ConnectionError:
                if proc is None and starting.file:
                    free = conversation.free_vram()
                    args = [conversation.engine(), "--offline", "-m", str(HOME / POINTER), "--mmproj", str(HOME / POINTER_EYES),
                            "--host", "127.0.0.1", "--port", str(PORT), "--api-key", headers["Authorization"][7:],
                            "--alias", "pointer", "--reasoning", "off", "-c", "4096", "-np", "1", "-t", "4",
                            "-ngl", "99" if free is None or free > 2900 else "0", "--log-disable",
                            "--cache-ram", "0", "--ctx-checkpoints", "0", "-ub", "256", "-b", "1024",
                            "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", *memory.lean()]
                    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                            creationflags=subprocess.CREATE_NO_WINDOW)
                    (HOME / "pointer.json").write_text(json.dumps(dict(pid=proc.pid)))
                elif proc is None and starting.claim():
                    continue
            except requests.Timeout:
                pass
            if proc and proc.poll() is not None:
                raise ValueError("The pointing model did not start.")
            time.sleep(.15)
        raise TimeoutError()
    finally:
        starting.release()


def point(message, what):
    """(x, y) from 0 to 1 across the picture, or None when the model says it is not there."""
    reply = session.post(URL + "/v1/chat/completions", headers=boot(), timeout=20, json=dict(
        model="pointer", temperature=0, max_tokens=24,
        messages=[dict(role="user", content=[message, dict(type="text", text=ASK.format(what))])]))
    reply.raise_for_status()
    found = re.findall(r"-?\d+(?:\.\d+)?", reply.json()["choices"][0]["message"]["content"])
    x, y = (float(n) / 1000 for n in found[:2]) if len(found) > 1 else (-1, -1)
    return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None


def shut():
    try:
        conversation.stop_server(json.loads((HOME / "pointer.json").read_text())["pid"])
    except (OSError, ValueError, KeyError):
        pass
