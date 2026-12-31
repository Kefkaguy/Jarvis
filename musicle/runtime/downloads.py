"""Installs parts: a queue of downloads that can pause, resume, retry and survive a restart.

Every number that leaves this file was measured. Half-finished files stay as .part and are continued with an
HTTP range request, then the whole file is checked against its checksum before it gets its real name.
"""
from collections import deque
from pathlib import Path
import json
import logging
import os
import shutil
import threading
import time
import requests
import components
from assets import HOME

STATE = HOME / "install-state.json"
LOG = HOME / "install.log"
ACTIVE = {"downloading", "verifying", "extracting", "configuring", "testing"}
WAITING = {"queued", "paused"}
RESERVE = 3 * 2 ** 30      # never fill the drive to the last byte
log = logging.getLogger("jarvis.install")


def open_log():
    if not log.handlers:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG, encoding="utf8")
        handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False


class Paused(Exception):
    pass


class Failure(Exception):
    """A problem in words the owner can act on."""
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.message, self.hint = message, hint


class Speed:
    """Bytes per second over the last few seconds."""
    def __init__(self, window=5.):
        self.window, self.marks, self.lock = window, deque(), threading.Lock()

    def add(self, count):
        with self.lock:
            self.marks.append((time.monotonic(), count))

    def rate(self):
        now = time.monotonic()
        with self.lock:
            while self.marks and now - self.marks[0][0] > self.window:
                self.marks.popleft()
            if not self.marks:
                return 0.
            return sum(c for _, c in self.marks) / max(.5, now - self.marks[0][0])


class Job:
    def __init__(self, part):
        self.part, self.state = part, "pending"
        self.done = self.checked = 0     # bytes
        self.steps = None                # (finished, all) while a part is set up in countable pieces
        self.error = self.hint = self.detail = ""
        self.speed = Speed()
        self.stop = threading.Event()
        self.attempts = self.damaged = 0
        self.working = False    # one worker per part, from its first byte until it is finished, failed or paused

    def row(self):
        rate = self.speed.rate() if self.state == "downloading" else 0
        left = self.part.size - self.done
        return dict(id=self.part.id, state=self.state, done=self.done, size=self.part.size, speed=round(rate),
                    left=round(left / rate) if rate > 1000 and left > 0 else None, checked=self.checked, steps=self.steps,
                    error=self.error, hint=self.hint, detail=self.detail)


def sources():
    """Local copies of models other programs already downloaded, by exact size."""
    try:
        import localai
        return {r["size"]: Path(r["path"]) for r in localai.scan() if r["path"].lower().endswith(".gguf")}
    except Exception:       # only an optimisation, a download works without it
        return {}


class Manager:
    def __init__(self, emit, parallel=2, steps=None):
        """emit(kind, data) is called from worker threads. steps is the module that finishes parts."""
        open_log()
        self.emit, self.parallel, self.steps = emit, parallel, steps
        self.jobs, self.lock = {}, threading.RLock()
        self.wake = threading.Condition(self.lock)
        self.closing = False
        self.finishing = threading.Lock()      # unpacking and testing one at a time keeps the PC usable
        self.last = 0.
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "Jarvis-installer"
        self.local = None
        threading.Thread(target=self.pulse, daemon=True).start()

    # --- what the interface asks for

    def install(self, parts):
        """Queue parts. The disk is checked for all of them together first."""
        with self.lock:
            fresh = [p for p in parts if not (p.id in self.jobs and self.jobs[p.id].state in ACTIVE | WAITING)]
            self.room([*fresh, *(j.part for j in self.jobs.values() if j.state in ACTIVE | WAITING)])
            for part in fresh:
                job = self.jobs[part.id] = Job(part)
                job.done = self.present(part)
                job.state = "queued"
                log.info("queued %s %s", part.id, part.version)
        self.save()
        self.start()

    def pause(self, which=None):
        with self.lock:
            for job in self.pick(which):
                if job.state in ("queued", "downloading"):
                    job.stop.set()
                    job.state = "paused"
                    log.info("paused %s", job.part.id)
        self.save()
        self.tell(True)

    def resume(self, which=None):
        with self.lock:
            for job in self.pick(which):
                if job.state in ("paused", "failed"):
                    job.state, job.error, job.hint, job.attempts, job.damaged = "queued", "", "", 0, 0
                    job.done = self.present(job.part)
        self.save()
        self.start()

    def cancel(self, which):
        with self.lock:
            job = self.jobs.get(which)
            if not job or job.state in ACTIVE - {"downloading"}:
                return
            job.stop.set()
            del self.jobs[which]
        for f in job.part.files:
            self.discard(self.partial(f))
        log.info("cancelled %s", which)
        self.save()
        self.tell(True)

    def limit(self, parallel):
        with self.lock:
            self.parallel = max(1, min(6, int(parallel)))
        self.start()

    def close(self):
        with self.lock:
            self.closing = True
            for job in self.jobs.values():
                job.stop.set()
        self.save()

    def busy(self):
        with self.lock:
            return any(j.state in ACTIVE | {"queued"} for j in self.jobs.values())

    # --- recovery after a crash, a restart or a power cut

    def unfinished(self):
        try:
            return json.loads(STATE.read_text(encoding="utf8")).get("wanted", [])
        except (OSError, ValueError, AttributeError):
            return []

    def save(self):
        with self.lock:
            wanted = [j.part.id for j in self.jobs.values() if j.state not in ("installed", "pending")]
        try:
            components.write(STATE, dict(wanted=wanted, at=time.time())) if wanted else STATE.unlink(missing_ok=True)
        except OSError as problem:
            log.warning("could not save progress: %s", problem)

    # --- inner workings

    def pick(self, which):
        return [self.jobs[which]] if which in self.jobs else [] if which else list(self.jobs.values())

    @staticmethod
    def partial(f):
        return f.dest.with_name(f.dest.name + ".part")

    @staticmethod
    def discard(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    def present(self, part):
        total = 0
        for f in part.files:
            for path in (f.dest, self.partial(f)):
                if path.is_file():
                    total += min(f.size, path.stat().st_size)
                    break
        return total

    def room(self, parts):
        need = {}
        for part in parts:
            for f in part.files:
                need[f.dest.drive or "C:"] = need.get(f.dest.drive or "C:", 0) + f.size
            if part.space:
                need[str(HOME.drive)] = need.get(str(HOME.drive), 0) + part.space
            for f in part.files:
                have = f.dest if f.dest.is_file() else self.partial(f)
                if have.is_file():
                    need[f.dest.drive or "C:"] -= min(f.size, have.stat().st_size)
        for drive, count in need.items():
            free = shutil.disk_usage(drive + "\\").free
            if count and count + RESERVE > free:
                short = (count + RESERVE - free) / 1e9
                raise Failure(f"Drive {drive} is {short:.1f} GB short.", "Free some space, choose another folder or a smaller profile.")

    def start(self):
        """Give every free place to the next part whose foundations are ready."""
        with self.lock:
            if self.closing:
                return
            running = sum(j.state in ACTIVE for j in self.jobs.values())
            for job in self.jobs.values():
                if running >= self.parallel:
                    break
                if job.state == "queued" and not job.working and self.fetchable(job):
                    job.state, job.stop, job.working = "downloading" if job.part.files else "configuring", threading.Event(), True
                    threading.Thread(target=self.work, args=(job, job.stop), daemon=True).start()
                    running += 1
        self.tell(True)

    def fetchable(self, job):
        """Parts without a download wait for what they build on. Downloads can begin at once."""
        return bool(job.part.files) or not self.blockers(job)

    def blockers(self, job):
        return [self.jobs[i] for i in job.part.after if i in self.jobs and self.jobs[i].state != "installed"]

    def work(self, job, stop):
        part = job.part
        try:
            for f in part.files:
                self.fetch(job, f, stop)
            with self.wake:
                while blocked := self.blockers(job):
                    broken = next((b for b in blocked if b.state == "failed"), None)
                    if broken:
                        raise Failure(f"{broken.part.name} has to finish first.", "Retry that part, then this one.")
                    if stop.is_set() or self.closing:
                        raise Paused
                    job.state, job.detail = "queued", "Waiting for " + blocked[0].part.name
                    self.let_others_in()
                    self.wake.wait(1)
                    if stop.is_set():
                        raise Paused
                job.state = "configuring"
            job.detail = ""
            with self.finishing:
                if stop.is_set():
                    raise Paused
                self.finish(job)
            with self.wake:
                job.state, job.steps, job.done = "installed", None, part.size
                components.note(part, done=True)
                self.wake.notify_all()
            log.info("installed %s %s", part.id, part.version)
        except Paused:
            with self.lock:
                # Someone may have pressed continue while this worker was still letting go.
                if job.state not in ("paused", "queued"):
                    job.state = "paused"
        except Failure as problem:
            self.fail(job, problem.message, problem.hint)
        except Exception as problem:
            log.exception("%s", part.id)
            self.fail(job, f"{type(problem).__name__}: {str(problem)[:220]}", "The installation log has the details.")
        finally:
            with self.lock:
                job.working = False
        self.save()
        self.start()

    def let_others_in(self):
        threading.Thread(target=self.start, daemon=True).start()

    def fail(self, job, message, hint):
        with self.wake:
            job.state, job.error, job.hint, job.steps, job.detail = "failed", message, hint, None, ""
            self.wake.notify_all()
        log.error("%s failed: %s", job.part.id, message)

    def set(self, job, state, detail=""):
        with self.lock:
            job.state, job.detail = state, detail
        self.tell(True)

    def finish(self, job):
        """Unpack, set up and prove that the part really works."""
        part = job.part

        def report(state, done=None, total=None, detail=""):
            job.steps = (done, total) if total else None
            self.set(job, state, detail)

        if part.step:
            getattr(self.steps, "do_" + part.step)(part, report)
        if part.test:
            report("testing")
            problem = getattr(self.steps, "test_" + part.test)(part)
            if problem:
                raise Failure(problem, "Repair this part to download a clean copy.")
        for f in part.files:
            if not f.keep:
                self.discard(f.dest)

    def reuse(self, job, f, stop):
        """The same model may already be on this PC from another program."""
        if f.size < 50_000_000 or not f.sha256:
            return False
        if self.local is None:
            self.local = sources()
        there = self.local.get(f.size)
        if not there or not there.is_file() or there == f.dest:
            return False
        copy = components.File(f.url, f.size, there, f.sha256)
        self.set(job, "verifying", "Found on this PC")
        if not components.verify(copy, stop):
            return False
        try:
            os.link(there.resolve(), f.dest)
        except OSError:
            shutil.copyfile(there, f.dest)
        log.info("%s taken from %s", f.dest.name, there)
        return True

    def fetch(self, job, f, stop):
        if f.dest.is_file() and f.dest.stat().st_size == f.size:
            self.recount(job)
            if job.state == "downloading" and self.trusted(job, f, stop):
                return
        f.dest.parent.mkdir(parents=True, exist_ok=True)
        partial = self.partial(f)
        try:
            if not partial.exists() and self.reuse(job, f, stop):
                return self.recount(job)
        except InterruptedError:
            raise Paused
        while True:
            try:
                self.set(job, "downloading", f.dest.name)
                self.stream(job, f, partial, stop)
                self.check(job, f, partial, stop)
                partial.replace(f.dest)
                return self.recount(job)
            except InterruptedError:
                raise Paused
            except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as problem:
                self.again(job, stop, "The connection dropped.", "Check the internet connection, then retry.", problem)
            except requests.HTTPError as problem:
                code = problem.response.status_code
                if code in (401, 403, 404, 410):
                    raise Failure(f"The server refused {f.dest.name} (error {code}).", "The source may have moved. Try again later.")
                self.again(job, stop, f"The server answered with error {code}.", "Try again in a few minutes.", problem)
            except OSError as problem:
                if getattr(problem, "errno", None) == 28 or getattr(problem, "winerror", None) == 112:
                    raise Failure("The drive is full.", "Free some space, then retry. Finished parts are kept.")
                raise

    def trusted(self, job, f, stop):
        """Files from an earlier install are read once in full. After that the note is enough."""
        if components.notes().get(job.part.id):
            return True
        self.set(job, "verifying", f.dest.name)
        job.checked = 0
        try:
            good = components.verify(f, stop, lambda n: self.count(job, n))
        except InterruptedError:
            raise Paused
        if not good:
            log.warning("%s is damaged, downloading it again", f.dest.name)
            self.discard(f.dest)
            self.recount(job)
        return good

    def count(self, job, n):
        job.checked += n
        self.tell()

    def again(self, job, stop, message, hint, problem):
        job.attempts += 1
        log.warning("%s attempt %d: %s", job.part.id, job.attempts, str(problem)[:200])
        if job.attempts >= 5:
            raise Failure(message, hint)
        self.set(job, "downloading", f"{message} Trying again")
        if stop.wait(min(30, 2 ** job.attempts)):
            raise Paused

    def recount(self, job):
        job.done = self.present(job.part)

    def stream(self, job, f, partial, stop):
        have = partial.stat().st_size if partial.exists() else 0
        if have >= f.size:
            if have > f.size:
                self.discard(partial)
                have = 0
            else:
                return
        headers = {"Range": f"bytes={have}-"} if have else {}
        with self.session.get(f.url, headers=headers, stream=True, timeout=(15, 45)) as r:
            if have and r.status_code != 206:     # this server starts over
                r.raise_for_status()
                have = 0
            r.raise_for_status()
            before = job.done = self.present(job.part) if have else self.present(job.part) - (partial.stat().st_size if partial.exists() else 0)
            written = 0
            with partial.open("ab" if have else "wb") as out:
                for block in r.iter_content(1 << 18):
                    if stop.is_set():
                        raise InterruptedError
                    out.write(block)
                    written += len(block)
                    job.done = before + written
                    job.speed.add(len(block))
                    job.attempts = 0
                    self.tell()
        if partial.stat().st_size < f.size:
            raise requests.ConnectionError("The download ended early")

    def check(self, job, f, partial, stop):
        self.set(job, "verifying", f.dest.name)
        job.checked = 0
        if not components.verify(components.File(f.url, f.size, partial, f.sha256, f.git), stop, lambda n: self.count(job, n)):
            self.discard(partial)
            self.recount(job)
            job.damaged += 1
            if job.damaged > 1:     # twice is no accident, and big files are not worth a third time
                raise Failure(f"{f.dest.name} arrived damaged twice.", "Something on the way changes the file. Try another network, or try later.")
            log.warning("%s did not match its checksum, once more", f.dest.name)
            raise requests.ConnectionError("The file did not match its checksum")

    # --- telling the interface

    def snapshot(self):
        with self.lock:
            rows = [j.row() for j in self.jobs.values()]
        # Bytes are most of the way, finished parts the rest, so the total also moves while parts are set up.
        size, done = sum(r["size"] for r in rows), sum(r["done"] for r in rows)
        speed = sum(r["speed"] for r in rows)
        finished = sum(r["state"] == "installed" for r in rows)
        bytes_part = done / size if size else 1.
        steps_part = finished / len(rows) if rows else 0.
        return dict(jobs=rows, size=size, done=done, speed=speed, finished=finished, count=len(rows),
                    left=round((size - done) / speed) if speed > 1000 and size > done else None,
                    progress=round(.85 * bytes_part + .15 * steps_part, 4) if rows else 0.,
                    busy=any(r["state"] in ACTIVE | {"queued"} for r in rows),
                    failed=[r["id"] for r in rows if r["state"] == "failed"],
                    paused=bool(rows) and any(r["state"] == "paused" for r in rows)
                    and not any(r["state"] in ACTIVE for r in rows))

    def tell(self, now=False):
        moment = time.monotonic()
        if now or moment - self.last > .2:
            self.last = moment
            self.emit("install", self.snapshot())

    def pulse(self):
        """Speed and time left have to fall when nothing arrives any more."""
        while not self.closing:
            time.sleep(1)
            if self.busy():
                self.tell(True)
