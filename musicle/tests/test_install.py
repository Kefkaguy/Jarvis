"""The download manager against a small, deliberately unreliable web server. No internet, no real model."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hashlib
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import components
import downloads
import hardware
import recommend

DATA = os.urandom(3_000_000)
SUM = hashlib.sha256(DATA).hexdigest()


class Server(BaseHTTPRequestHandler):
    ranges, cuts, slow = [], 0, 0

    def do_GET(self):
        cls = type(self)
        start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
        cls.ranges.append(start)
        if self.path == "/gone":
            return self.send_error(404)
        body = DATA[start:] if self.path != "/bad" else b"x" * (len(DATA) - start)
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.path == "/cut" and cls.cuts > 0:
            cls.cuts -= 1
            self.wfile.write(body[:900_000])
            self.wfile.flush()
            self.connection.close()
            return
        try:
            for i in range(0, len(body), 100_000):
                self.wfile.write(body[i:i + 100_000])
                time.sleep(cls.slow)
        except OSError:
            pass

    def log_message(self, *_):
        pass


class Install(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        Server.ranges, Server.cuts, Server.slow = [], 0, 0
        self.enterContext(patch.object(components, "NOTES", self.root / "components.json"))
        self.enterContext(patch.object(downloads, "STATE", self.root / "state.json"))
        self.enterContext(patch.object(downloads, "sources", dict))
        self.enterContext(patch.object(downloads, "RESERVE", 0))
        self.events = []
        self.manager = downloads.Manager(lambda kind, data: self.events.append(data), 2, types.SimpleNamespace())
        self.addCleanup(self.manager.close)

    def part(self, path="/ok", name="a", size=len(DATA), digest=SUM, **more):
        return components.Component(name, name, "Foundation", "", "1", [
            components.File(self.url + path, size, self.root / (name + ".bin"), digest)], **more)

    def until(self, *states, name="a", limit=20):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if self.manager.jobs[name].state in states:
                return self.manager.jobs[name]
            time.sleep(.01)
        self.fail(f"{name} stayed {self.manager.jobs[name].state} {self.manager.jobs[name].error}")

    def test_download_is_checked_and_noted(self):
        self.manager.install([self.part()])
        self.until("installed")
        self.assertEqual((self.root / "a.bin").read_bytes(), DATA)
        self.assertIn("a", components.notes())
        last = self.manager.snapshot()
        self.assertEqual((last["progress"], last["busy"], last["failed"]), (1, False, []))
        self.assertFalse((self.root / "state.json").exists())

    def test_pause_keeps_the_bytes_and_resume_continues(self):
        Server.slow = .03
        self.manager.install([self.part()])
        while self.manager.jobs["a"].done < 600_000:
            time.sleep(.01)
        self.manager.pause("a")
        time.sleep(.3)
        kept = (self.root / "a.bin.part").stat().st_size
        self.assertGreaterEqual(kept, 600_000)
        self.assertEqual(self.manager.unfinished(), ["a"])
        Server.slow = 0
        self.manager.resume("a")
        self.until("installed")
        self.assertEqual(Server.ranges, [0, kept])
        self.assertEqual((self.root / "a.bin").read_bytes(), DATA)

    def test_restart_continues_a_partial_file(self):
        (self.root / "a.bin.part").write_bytes(DATA[:1_000_000])
        self.manager.install([self.part()])
        self.until("installed")
        self.assertEqual(Server.ranges, [1_000_000])

    def test_dropped_connection_is_retried_from_where_it_stopped(self):
        Server.cuts = 1
        with patch.object(threading.Event, "wait", lambda self, timeout=None: self.is_set()):
            self.manager.install([self.part("/cut")])
            self.until("installed")
        self.assertEqual(Server.ranges[0], 0)
        self.assertGreater(Server.ranges[1], 0)

    def test_wrong_content_never_gets_the_real_name(self):
        real = threading.Event.wait
        with patch.object(threading.Event, "wait", lambda self, timeout=None: real(self, min(timeout or .01, .01))):
            self.manager.install([self.part("/bad")])
            job = self.until("failed")
        self.assertFalse((self.root / "a.bin").exists())
        self.assertTrue(job.error and job.hint)

    def test_missing_file_fails_at_once_and_blocks_what_needs_it(self):
        self.manager.install([self.part("/gone"), self.part(name="b", after=("a",))])
        self.assertIn("404", self.until("failed").error)
        self.assertIn("first", self.until("failed", name="b").error)
        self.assertEqual(sorted(self.manager.snapshot()["failed"]), ["a", "b"])

    def test_a_waiting_part_is_fetched_only_once(self):
        """A finished download that waits for a slow foundation must not be taken for new work."""
        def slow(part, report):
            time.sleep(3.5)
        order = []

        def note(part, report):
            order.append(part.id)
            time.sleep(.6)      # the other one is ready by now and must simply wait its turn
        self.manager.steps = types.SimpleNamespace(do_slow=slow, do_note=note)
        base = components.Component("base", "Base", "Foundation", "", "1", step="slow")
        self.manager.install([base, self.part(after=("base",), step="note"), self.part(name="b", after=("base",), step="note")])
        self.until("installed", name="a")
        self.until("installed", name="b")
        time.sleep(1.2)
        self.assertFalse(self.manager.busy())
        self.assertEqual(Server.ranges, [0, 0])
        self.assertEqual(sorted(order), ["a", "b"])

    def test_pausing_a_waiting_part(self):
        self.manager.steps = types.SimpleNamespace(do_slow=lambda part, report: time.sleep(2.5))
        base = components.Component("base", "Base", "Foundation", "", "1", step="slow")
        self.manager.install([base, self.part(after=("base",))])
        end = time.monotonic() + 5
        while not self.manager.jobs["a"].detail.startswith("Waiting") and time.monotonic() < end:
            time.sleep(.02)
        self.manager.pause("a")
        self.until("installed", name="base")
        time.sleep(1.2)
        self.assertEqual(self.manager.jobs["a"].state, "paused")
        self.manager.resume("a")
        self.until("installed")
        self.assertEqual(Server.ranges, [0])

    def test_continue_right_after_pause(self):
        Server.slow = .02
        self.manager.install([self.part()])
        while self.manager.jobs["a"].done < 300_000:
            time.sleep(.005)
        for _ in range(5):
            self.manager.pause("a")
            self.manager.resume("a")
        self.until("installed")
        self.assertEqual((self.root / "a.bin").read_bytes(), DATA)

    def test_same_model_elsewhere_is_reused(self):
        other = self.root / "other.gguf"
        other.write_bytes(DATA)
        job = downloads.Job(self.part())
        self.manager.local = {len(DATA): other}
        with patch.object(downloads.Manager, "reuse", downloads.Manager.reuse):
            big = components.File(self.url, len(DATA), self.root / "a.bin", SUM)
            self.assertFalse(self.manager.reuse(job, big, threading.Event()))      # too small to bother
            with patch("downloads.components.verify", return_value=True):
                huge = components.File(self.url, 60_000_000, self.root / "a.bin", SUM)
                self.manager.local = {60_000_000: other}
                self.assertTrue(self.manager.reuse(job, huge, threading.Event()))
        self.assertEqual((self.root / "a.bin").read_bytes(), DATA)

    def test_full_drive_is_refused_before_anything_starts(self):
        with self.assertRaises(downloads.Failure) as caught:
            self.manager.install([self.part(size=10 ** 16)])
        self.assertIn("short", caught.exception.message)
        self.assertEqual(self.manager.jobs, {})

    def test_steps_and_tests_run_and_a_bad_part_is_not_called_installed(self):
        said = []
        self.manager.steps = types.SimpleNamespace(
            do_unpack=lambda part, report: (report("extracting", 1, 2), said.append("unpacked")),
            test_works=lambda part: "It does not start")
        self.manager.install([self.part(step="unpack", test="works")])
        self.assertEqual(self.until("failed").error, "It does not start")
        self.assertEqual(said, ["unpacked"])
        self.assertNotIn("a", components.notes())

    def test_catalogue_is_complete(self):
        import setup_steps
        for engine in components.ENGINES:
            parts = components.catalogue(engine)
            for part in parts.values():
                self.assertIn(part.category, components.CATEGORIES)
                self.assertTrue(set(part.after) <= set(parts), part.id)
                self.assertTrue(not part.step or hasattr(setup_steps, "do_" + part.step), part.id)
                self.assertTrue(not part.test or hasattr(setup_steps, "test_" + part.test), part.id)
                for f in part.files:
                    self.assertTrue(f.url.startswith("https://") and f.size > 0 and (f.sha256 or f.git), f.dest)


class Recommend(unittest.TestCase):
    def model(self, name, natint, size, params="9B", **more):
        return dict(dict(name=name, author="x", maker="x", params=params, thinking=False, vision=False, natint=natint, ugi=20, w10=2,
                         gguf="x/" + name, kind="original", date="", good="", sizes={"Q4_K_M": size}), **more)

    def rank(self, rows, vram, ram=32, profile="balanced", speeds=None):
        found = dict(graphics=[dict(vendor="nvidia", vram=vram * 2 ** 30)] if vram else [], engine="cuda",
                     memory=dict(total=ram * 2 ** 30), disk=dict(free=5e11))
        facts = dict(kind="x", context=100000, licence="mit", tools=True, quiet=True, languages=[], at=0)
        with patch.object(recommend, "models", lambda refresh=False: (rows, "live", 0)), \
             patch.object(recommend, "look_up", lambda repo: facts), patch.object(recommend, "load", lambda path: speeds or {}), \
             patch("setup_steps.engine_knows", lambda kind: True), \
             patch.object(recommend, "owned", set):
            return recommend.recommend(profile, found)

    def test_profiles_pull_in_different_directions(self):
        rows = [self.model("small", 20, 2.5, "4B"), self.model("middle", 31, 7), self.model("large", 45, 20, "35B · 3B active")]
        names = {p: self.rank(rows, 16, profile=p)["pick"]["name"] for p in recommend.PROFILES}
        self.assertEqual(names, dict(performance="small", balanced="middle", maximum="large"))

    def test_nothing_bigger_than_the_pc(self):
        rows = [self.model("small", 20, 2.5), self.model("huge", 60, 90)]
        result = self.rank(rows, 8, 16, "maximum")
        self.assertEqual(result["pick"]["name"], "small")
        self.assertEqual(result["others"], [])

    def test_no_graphics_card(self):
        pick = self.rank([self.model("small", 20, 2.5)], 0, 16)["pick"]
        self.assertEqual(pick["fit"], "split")

    def test_speed_is_only_given_after_a_measurement(self):
        rows = [self.model("small", 20, 5)]
        self.assertIsNone(self.rank(rows, 16)["pick"]["tokens"])
        speeds = {"a": dict(rate=50, active=5e9, on_card=True)}
        self.assertEqual(self.rank(rows, 16, speeds=speeds)["pick"]["tokens"], 50)

    def test_active_parameters(self):
        self.assertEqual(recommend.weights("35B · 3B active"), (35, 3))
        self.assertEqual(recommend.weights("9B"), (9, 9))


class Hardware(unittest.TestCase):
    def test_checks_on_a_weak_pc(self):
        found = dict(windows=dict(build=18000, name="Windows 10"), cpu=dict(avx2=False), memory=dict(total=4 * 2 ** 30),
                     graphics=[], disk=dict(free=2 ** 30, drive="C:\\"), microphones=[])
        self.assertEqual({r["id"]: r["state"] for r in hardware.checks(found)},
                         dict(windows="fail", cpu="fail", memory="fail", graphics="warn", disk="fail", microphone="warn"))


if __name__ == "__main__":
    unittest.main()
