"""Finds things that have no words on them, such as a gear or a heart, with a small model made for pointing.

Holo 3.1 0.8B (Hcompany, Apache 2.0), the model Dexter-1 is built on. It runs beside the thinking model and
answers in under half a second. It always points somewhere, so what it found is checked before use.
"""
import json
import subprocess
import time
import requests
from assets import HOME, POINTER, POINTER_EYES
import conversation

PORT = 18782
URL = f"http://127.0.0.1:{PORT}"
session = requests.Session()
PLACE = dict(type="object", required=["x", "y"], additionalProperties=False, properties={
    axis: dict(type="integer", minimum=0, maximum=1000) for axis in "xy"})
ASK = """Localize an element on the GUI image according to the provided target and output a click position.
 * You must output a valid JSON following the format: {"x": <int>, "y": <int>} with coordinates from 0 to 1000 relative to the image.
 Your target is:
"""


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
                            "--alias", "pointer", "--reasoning", "off", "-c", "6144", "-np", "1", "-t", "4",
                            "-ngl", "99" if free is None or free > 2300 else "0", "--log-disable",
                            "--sleep-idle-seconds", "600"]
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
    """(x, y) from 0 to 1 across the picture."""
    reply = session.post(URL + "/v1/chat/completions", headers=boot(), timeout=20, json=dict(
        model="pointer", temperature=0, max_tokens=30,
        messages=[dict(role="user", content=[message, dict(type="text", text=ASK + what)])],
        response_format=dict(type="json_schema", json_schema=dict(name="place", strict=True, schema=PLACE))))
    reply.raise_for_status()
    place = json.loads(reply.json()["choices"][0]["message"]["content"])
    return place["x"] / 1000, place["y"] / 1000


def shut():
    try:
        conversation.stop_server(json.loads((HOME / "pointer.json").read_text())["pid"])
    except (OSError, ValueError, KeyError):
        pass
