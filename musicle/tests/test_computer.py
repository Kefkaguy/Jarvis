"""Access, finding by name, backups, order in folders and reading what Windows says. No model, and only own folders are touched."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import access
import agent
import atlas
import backups
import computer
import finder
import health
import storage
import undo


class Own(unittest.TestCase):
    """A folder in the home of whoever runs this, because Jarvis works nowhere else."""
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(dir=Path.home() / "Documents", ignore_cleanup_errors=True)
        self.addCleanup(self.box.cleanup)
        self.top = Path(os.path.realpath(self.box.name))


class Access(Own):
    def test_only_what_is_not_given_is_asked_for(self):
        with patch.object(atlas.atlas, "kept", lambda: [str(self.top / "a")]):
            (self.top / "a").mkdir()
            self.assertEqual(access.wanting(dict(path=str(self.top / "a/x.txt"))), [])
            asked = access.wanting(dict(source=str(self.top / "a/x.txt"), target=str(self.top / "b.txt")))
            self.assertEqual(len(asked), 1)       # Documents as a whole, so that one answer is enough
            self.assertEqual(access.wanting(dict(path=str(self.top / "b.txt")), asked), [])

    def test_the_three_buttons(self):
        for words, how in (("Allow once", "once"), ("Always allow", "always"), ("Не разрешать", "no"), ("always", "")):
            self.assertEqual(access.pressed(words), how)
        job = dict(places=[])
        with patch.object(atlas.atlas, "kept", lambda: []), patch.object(agent.permissions, "rule", lambda t: "on"):
            step = dict(tool="write_file", path=str(self.top / "b.txt"), text="x")
            with self.assertRaises(agent.Confirm):
                agent.Agent.allow(job, step, None)
            agent.Agent.allow(job, step, "place")
            agent.Agent.allow(job, step, None)       # once means for this task

    def test_windows_is_never_part_of_everything(self):
        with patch.object(atlas.atlas, "kept", lambda: ["C:\\"]):
            self.assertRaises(ValueError, access.pc.place, "C:/Windows/notes.txt")
            self.assertRaises(ValueError, access.pc.place, "C:/Program Files/x/notes.txt")
            self.assertEqual(access.pc.place("C:/Spiele/notes.txt"), Path("C:/Spiele/notes.txt"))


class Names(unittest.TestCase):
    def test_other_keyboard_and_alphabet(self):
        self.assertIn("asd", finder.written("фыв"))
        self.assertIn("фыв", finder.written("asd"))
        self.assertEqual(finder.written("12.txt")[0], "12.txt")

    def test_a_name_alone_is_the_file_that_is_there(self):
        here = [dict(name="Kefka.md", folder="C:\\x", kind="document", match="name", at=1)]
        with patch.object(access, "given", lambda: [Path("C:/")]), patch.object(finder, "called", lambda n, *a, **k: here if "kefka" in n.lower() else []):
            self.assertEqual(agent.known_by("Kefka.md", "write_file"), "C:\\x\\Kefka.md")
            self.assertEqual(agent.known_by("new.md", "write_file"), "desktop/new.md")
            self.assertEqual(agent.known_by("desktop/Kefka.md", "write_file"), "desktop/Kefka.md")
            here.append(dict(here[0], folder="C:\\y"))
            self.assertEqual(agent.known_by("Kefka.md", "delete"), "Kefka.md")       # two of them, so nothing is chosen


class Links(unittest.TestCase):
    def test_invented_addresses_are_not_written(self):
        job = dict(results=["Results: Best anime <https://www.esquire.com/anime/a1/>"], words="add two links", asked=set(), online=True, read=False)
        step = lambda url: dict(tool="add_to_file", path="C:/Windows/none.txt", text=f"- [One]({url})")
        with patch.object(agent.pc, "add_to_file", lambda p, t: "Added"), patch.object(agent.permissions, "rule", lambda t: "on"):
            self.assertRaisesRegex(ValueError, "invented", agent.Agent().do, job, step("https://example.com/anime1"), None)
            self.assertEqual(agent.Agent().do(job, step("https://www.esquire.com/anime/a1/"), None), "Added")


class Backup(Own):
    def test_earlier_versions_stay_and_the_second_time_copies_nothing(self):
        source, disk = self.top / "work", self.top / "disk"
        source.mkdir(); disk.mkdir(); (source / "a.txt").write_text("one"); (source / "b.txt").write_text("b")
        with patch.object(backups, "FILE", self.top / "b.json"):
            id = backups.put(dict(sources=[str(source)], target=str(disk), name="w"))["id"]
            self.assertTrue(backups.run(id).startswith("2 new"))
            self.assertTrue(backups.run(id).startswith("0 new"))
            (source / "a.txt").write_text("two, longer"); (source / "b.txt").unlink()
            backups.run(id)
            top = backups.base(backups.load()[0])
            self.assertEqual((top / "work/a.txt").read_text(), "two, longer")
            self.assertEqual(sorted(p.read_text() for p in (top / "Earlier").rglob("*.txt")), ["b", "one"])
            source.rename(self.top / "gone")        # a folder that is not there must not empty its copy
            backups.run(id)
            self.assertTrue((top / "work/a.txt").exists())
            self.assertRaises(backups.Problem, backups.put, dict(sources=[str(self.top)], target=str(disk)))


class Order(Own):
    def test_tidy_is_one_act_and_overwrites_nothing(self):
        for n in ("a.pdf", "b.png", "x.lnk"):
            (self.top / n).write_text(n); os.utime(self.top / n, (time.time() - 999,) * 2)
        (self.top / "Documents").mkdir(); (self.top / "Documents/a.pdf").write_text("other")
        with patch.object(undo, "DB", self.top / "u.sqlite"):
            storage.tidy(str(self.top))
            self.assertEqual(sorted(p.name for p in (self.top / "Documents").iterdir()), ["a (2).pdf", "a.pdf"])
            self.assertEqual((self.top / "Documents/a.pdf").read_text(), "other")
            undo.undo()
            self.assertTrue((self.top / "a.pdf").exists() and (self.top / "b.png").exists())
            undo.db().close()

    def test_one_of_the_same_always_stays(self):
        c, gone = computer.Computer(lambda *a: None, lambda *a: None), []
        files = [dict(id=i, path=str(self.top / f"{i}.bin"), at=i) for i in (1, 2)]
        for f in files:
            Path(f["path"]).write_bytes(b"x")
        c.looked["twins"] = dict(groups=[dict(size=1, files=files)])
        with patch.object(storage, "clean", lambda id, paths: gone.extend(paths)):
            c.twins_clean([1, 2])
        self.assertEqual(gone, [files[1]["path"]])


class Reading(unittest.TestCase):
    def test_winget_in_another_language(self):
        text = "\r   - \r\nИмя            ИД           Версия  Доступно  Источник\r\n" + "-" * 60 + "\r\nSome Program   Some.Program 1.0     1.2       winget\r\nFoo            Foo.Bar      2       3         winget\r\n2 обновления доступны.\r\n"
        self.assertEqual([(r["name"], r["id"], r["new"]) for r in health.table(text)], [("Some Program", "Some.Program", "1.2"), ("Foo", "Foo.Bar", "3")])

    def test_crash_from_the_log(self):
        event = ("<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='Application Error'/><EventID>1000</EventID><TimeCreated SystemTime='2026-12-30T10:00:00.000Z'/></System><EventData>"
                 + "".join(f"<Data>{d}</Data>" for d in ("game.exe", "1", "2", "bad.dll", "1", "2", "c0000005")) + "</EventData></Event>")
        with patch.object(health.shellrun, "run", lambda words, *a: (True, event if "Application" in words else "")):
            row = health.crashes()[0]
        self.assertEqual((row["name"], row["kind"], row["part"]), ("game", "crash", "bad.dll"))


if __name__ == "__main__":
    unittest.main()
