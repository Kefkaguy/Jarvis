"""Tasks, automations and taking back. No model: what it would answer is given."""
import json
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import arrivals
import flows
import jobs
import pc
import undo


def wait(check, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not check():
        time.sleep(.02)
    return check()


class Engine(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.file = Path(self.folder.name, "jobs.sqlite")
        self.ran, self.open = [], []
        for p in (patch.object(jobs, "TRIES", 2), patch.object(jobs.presence, "available", lambda: True), patch.object(jobs.time, "sleep", lambda s: None), patch.object(jobs.Jobs, "finish", self.finish), patch.object(undo, "DB", Path(self.folder.name, "undo.sqlite"))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.folder.cleanup)

    def finish(self, job):
        job["state"] = "done" if all(s["state"] == "done" for s in job["steps"]) else "failed"

    def engine(self, carry):
        e = jobs.Jobs(file=self.file)
        e.carry = lambda job, step: carry(e, job, step)
        self.addCleanup(e.db.close)
        self.addCleanup(e.close)
        return e

    def test_independent_steps_run_together_and_dependent_ones_wait(self):
        running, most = [], []

        def carry(e, job, step):
            running.append(step["n"]); most.append(len(running))
            if step["n"] < 3:       # as long as it takes, a busy PC is no fault of his
                end = time.monotonic() + 5
                while len(running) < 2 and len(self.ran) < 1 and time.monotonic() < end:
                    threading.Event().wait(.01)
            self.ran.append(step["n"]); running.remove(step["n"])
            step["state"] = "done"
        e = self.engine(carry)
        id = e.add("x", steps=[dict(do="one", where="online"), dict(do="two", where="online"), dict(do="three", where="words", after=[1, 2])])
        self.assertTrue(wait(lambda: e.get(id)["state"] == "done"))
        self.assertEqual(self.ran[-1], 3)
        self.assertEqual(max(most), 2)

    def test_a_failed_step_is_tried_again_then_planned_anew_then_given_up(self):
        plans = []
        with patch.object(jobs.Jobs, "plan", lambda s, job, failed=None: (plans.append(failed), job.update(steps=[s.step(1, "other way")]))):
            def carry(e, job, step):
                self.ran.append(step["do"]); step["tries"] += 1
                e.failed(job, step, "no")
            e = self.engine(carry)
            id = e.add("x", steps=[dict(do="first way")])
            self.assertTrue(wait(lambda: e.get(id)["state"] == "failed"))
        self.assertEqual(self.ran, ["first way"] * 2 + ["other way"] * 2)
        self.assertEqual(len(plans), 1)

    def test_pause_resume_cancel(self):
        e = self.engine(lambda e, job, step: step.update(state="done"))
        e.free = lambda: False
        a, b = e.add("x", steps=[dict(do="one")]), e.add("y", steps=[dict(do="one")])
        e.pause(a); e.cancel(b)
        e.free = lambda: True; e.wake.set()
        self.assertFalse(wait(lambda: e.get(a)["state"] == "done", .6))
        e.resume(a)
        self.assertTrue(wait(lambda: e.get(a)["state"] == "done"))
        self.assertEqual(e.get(b)["state"], "cancelled")

    def test_goes_on_after_a_restart_without_repeating(self):
        e = self.engine(lambda *_: None)
        e.free = lambda: False
        id = e.add("x", steps=[dict(do="one"), dict(do="two", after=[1])])
        job = e.get(id)
        job["steps"][0].update(state="done"); job["steps"][1].update(state="running")
        e.changed(job)
        e.close()
        later = self.engine(lambda e, job, step: (self.ran.append((step["n"], bool(step["note"]))), step.update(state="done")))
        later.wake.set()
        self.assertTrue(wait(lambda: later.get(id)["state"] == "done"))
        self.assertEqual(self.ran, [(2, True)])

    def test_writing_a_copy_is_no_proof_of_moving(self):
        e = self.engine(lambda *_: None)
        e.free = lambda: False
        job = e.get(e.add("x", steps=[dict(do="Move a.txt", where="files")]))
        with patch.object(jobs.agent, "wanted", lambda s: ["moved or renamed"]), patch.object(jobs, "ask", lambda *a, **k: dict(it_is="done", missing="")):
            with undo.batch(job["id"], "t"):
                undo.note("made", "Wrote old/a.txt")
            self.assertFalse(e.check(job, job["steps"][0], 0)[0])
            with undo.batch(job["id"], "t"):
                undo.note("moved", "Moved a.txt to old/a.txt")
            self.assertTrue(e.check(job, job["steps"][0], 0)[0])


class Back(unittest.TestCase):
    def test_everything_of_a_task_comes_back_but_nothing_newer_is_lost(self):
        with tempfile.TemporaryDirectory(dir=Path.home() / "Documents", ignore_cleanup_errors=True) as t, patch.object(undo, "DB", Path(tempfile.mkdtemp(), "undo.sqlite")):
            t = Path(t)
            (t / "a.txt").write_text("a"); (t / "list.txt").write_text("one"); (t / "gone.txt").write_text("keep me")
            with undo.batch(1, "task 1"):
                pc.create_folder(str(t / "old")); pc.move(str(t / "a.txt"), str(t / "old")); pc.add_to_file(str(t / "list.txt"), "two"); pc.recycle(str(t / "gone.txt"))
            self.assertEqual(len(undo.listed(5)), 1)
            done, stays = undo.undo()
            self.assertEqual((len(done), stays), (4, []))
            self.assertEqual(sorted(p.name for p in t.iterdir()), ["a.txt", "gone.txt", "list.txt"])
            self.assertEqual((t / "gone.txt").read_text(), "keep me")
            self.assertEqual((t / "list.txt").read_text(), "one")
            pc.write_file(str(t / "list.txt"), "all new")      # replaced, and then the old one is wanted back
            self.assertEqual((t / "list.txt").read_text(), "all new")
            undo.undo()
            self.assertEqual((t / "list.txt").read_text(), "one")
            pc.write_file(str(t / "new.txt"), "his")
            (t / "new.txt").write_text("changed by the person")
            done, stays = undo.undo()
            self.assertEqual(done, [])
            self.assertTrue((t / "new.txt").exists())
            undo.db().close()


class Automations(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        p = patch.object(flows, "FILE", Path(self.folder.name, "flows.json")); p.start(); self.addCleanup(p.stop)
        self.did = []
        self.flows = flows.Flows(lambda f, request: self.did.append(request))

    def test_next_time(self):
        friday = flows.sound(dict(when="time", at="18:00", days=[4], do="copy it"))
        at = lambda f, now: datetime.fromtimestamp(flows.upcoming(f, now))
        self.assertEqual(at(friday, datetime(2026, 12, 30, 9)), datetime(2027, 1, 1, 18))       # over the new year
        self.assertEqual(at(friday, datetime(2027, 1, 1, 18, 0, 1)), datetime(2027, 1, 8, 18))
        self.assertEqual(at(dict(friday, days=[]), datetime(2026, 12, 30, 9)), datetime(2026, 12, 30, 18))

    def test_conditions(self):
        f = flows.sound(dict(when="start", do="do it", only_from="22:00", only_until="06:00", days=[0]))
        self.assertTrue(self.flows.allowed(f, datetime(2026, 12, 28, 23)))      # a Monday
        self.assertTrue(self.flows.allowed(f, datetime(2026, 12, 28, 5)))
        self.assertFalse(self.flows.allowed(f, datetime(2026, 12, 28, 12)))
        self.assertFalse(self.flows.allowed(f, datetime(2026, 12, 29, 23)))

    def test_a_download_starts_only_what_it_fits(self):
        flows.put(dict(when="downloaded", like=".pdf", do="move the file"))
        self.flows.happened("downloaded", file="C:/x/photo.png", name="photo.png")
        self.assertEqual(self.did, [])
        self.flows.happened("downloaded", file="C:/x/bill.PDF", name="bill.PDF")
        self.assertEqual(self.did, ["move the file\nThe file is C:/x/bill.PDF"])
        self.assertEqual(flows.load()[0]["count"], 1)

    def test_what_sets_itself_off_is_stopped(self):
        flows.put(dict(when="downloaded", do="make a file"))
        for i in range(40):
            self.flows.happened("downloaded", file=f"C:/x/{i}", name=str(i))
        self.assertLess(len(self.did), 20)
        self.assertFalse(flows.load()[0]["on"])

    def test_missed_while_off_runs_once(self):
        now = datetime.now()
        if now.hour < 1:
            self.skipTest("just after midnight")
        flows.put(dict(when="time", at=f"{now.hour - 1:02d}:00", do="read the news", made=time.time() - 90000))
        self.flows.caught_up(); self.flows.caught_up()
        self.assertEqual(len(self.did), 1)


class Downloads(unittest.TestCase):
    def test_partial_then_finished_and_installed(self):
        with tempfile.TemporaryDirectory() as t:
            t, news, programs = Path(t), [], {"a": "Old"}
            (t / "before.zip").write_bytes(b"1")
            a = arrivals.Arrivals(lambda k, d: news.append((k, d)), folder=t, programs=lambda: dict(programs))
            a.round()
            part = t / "game.zip.crdownload"
            part.write_bytes(b"12"); a.downloads()
            self.assertEqual(news[-1][1][0]["name"], "game.zip")
            part.rename(t / "game.zip"); a.downloads(); a.downloads(); a.downloads()
            programs["b"] = "New"; a.programs_()
            self.assertEqual([(k, d["name"]) for k, d in news if k != "progress"], [("downloaded", "game.zip"), ("installed", "New")])


if __name__ == "__main__":
    unittest.main()
