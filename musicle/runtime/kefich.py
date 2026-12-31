"""Local Kefich inference shared across live DJ turns."""

import json, secrets, subprocess, threading, time
import requests
from models import server_args
from models import ROOT

HOME = ROOT.parent.parent / "dj-api"
PORT = 18778
BASE = f"http://127.0.0.1:{PORT}"
mutex = threading.Lock()


def ready():
    HOME.mkdir(exist_ok=True, parents=True)
    token = HOME / "kefich.key"
    if not token.exists():
        with token.open("x") as f:
            f.write(secrets.token_hex(32))
    key = token.read_text().strip()
    headers = {"Authorization": "Bearer " + key}
    proc = None
    for _ in range(180):
        if proc and proc.poll() is not None:
            raise RuntimeError("Local Kefich server exited")
        try:
            r = requests.get(BASE + "/v1/models", headers=headers, timeout=4)
            if r.ok and any(i["id"] == "kefich" for i in r.json()["data"]):
                return headers
            if r.status_code != 503:
                raise RuntimeError("Local Kefich port unavailable")
        except requests.ConnectionError:
            if proc is None:
                args = server_args(PORT, key) + [
                    "--sleep-idle-seconds",
                    "300",
                    "--log-disable",
                ]
                args[args.index("-fitt") + 1] = "3000"
                with (HOME / "kefich.log").open("wb") as log:
                    proc = subprocess.Popen(
                        args,
                        stdout=log,
                        stderr=log,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
        except requests.Timeout:
            pass
        time.sleep(1)
    raise TimeoutError("Kefich startup")


def ask(task, data, properties):
    schema = dict(
        type="object",
        properties=properties,
        required=list(properties),
        additionalProperties=False,
    )
    with mutex:
        headers = ready()
        r = requests.post(
            BASE + "/v1/chat/completions",
            headers=headers,
            json=dict(
                model="kefich",
                messages=[
                    dict(role="system", content=task),
                    dict(role="user", content=json.dumps(data, ensure_ascii=False)),
                ],
                response_format=dict(
                    type="json_schema",
                    json_schema=dict(name="turn", strict=True, schema=schema),
                ),
                temperature=0.35,
                max_tokens=240,
            ),
            timeout=480,
        )
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])
