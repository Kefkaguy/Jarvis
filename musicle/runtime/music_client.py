"""One local Music session shared by catalog searches and the radio queue."""
import atexit
import itertools
import json
import subprocess
import threading
from concurrent.futures import Future
from pathlib import Path
from assets import PACKAGED, PROGRAM

_script=Path(__file__).resolve().parents[1]/"radio.mjs"
_guard=threading.RLock()
_process=None
_ids=itertools.count()
_pending={}


def _read(process):
    try:
        for line in process.stdout:
            try:
                packet=json.loads(line)
                if not isinstance(packet,dict) or "id" not in packet:
                    continue
            except ValueError:
                continue
            with _guard:
                job=_pending.pop((process,packet["id"]),None)
            if job:
                if packet.get("error"):
                    job.set_exception(RuntimeError("Music catalog unavailable"))
                else:
                    job.set_result(packet["rows"])
    finally:
        with _guard:
            for key in list(_pending):
                if key[0] is process:
                    _pending.pop(key).set_exception(RuntimeError("Music session closed"))


def warm():
    global _process
    with _guard:
        if _process is None or _process.poll() is not None:
            node = PROGRAM / "musicle/node.exe" if PACKAGED else "node"
            _process=subprocess.Popen([node,str(_script)],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,encoding="utf8",
                creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=_read,args=(_process,),daemon=True).start()
        return _process


def request(op,value,timeout):
    job=Future()
    with _guard:
        process=warm()
        key=(process,next(_ids))
        _pending[key]=job
    try:
        with _guard:
            process.stdin.write(json.dumps(dict(id=key[1],op=op,value=value))+"\n")
            process.stdin.flush()
        return job.result(timeout)
    finally:
        with _guard:
            _pending.pop(key,None)


@atexit.register
def close():
    with _guard:
        if _process and _process.poll() is None:
            _process.terminate()
