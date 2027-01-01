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


class Meant(unittest.TestCase):
    """“Inside can you write…” is about the note from before, and the place of it is looked up."""
    last = ""

    def ask(self, name, rows, it_is="there already", did="write_file: Wrote desktop/b/Kefka.md."):
        import chores
        from types import SimpleNamespace as N
        talk = [dict(role="assistant", body="Done, sir.", facts=dict(did=did)), dict(role="user", body="Inside can you write 10 names", facts={})]
        c = chores.Chores.__new__(chores.Chores)
        c.app, c.small = N(thread="t", chats=N(messages=lambda t: talk)), lambda *a, **k: dict(name=name, it_is=it_is)
        desk = os.path.realpath(access.pc.known_folder("desktop"))
        rows = [dict(name=n, folder=os.path.join(desk, f), kind=k, at=at) for n, f, k, at in rows]
        with patch.object(access, "given", lambda: [Path("C:/")]), patch.object(chores.Chores, "touched", lambda s: self.last), patch.object(finder, "called", lambda n, *a, **k: rows):
            return c.file_meant("Inside can you write 10 names")[0]

    def test_the_one_they_spoke_of_and_never_the_folder(self):
        rows = [("Kefka", ".", "folder", 9), ("Kefka.md", "a", "document", 8), ("Kefka.md", "b", "document", 1)]
        self.assertIn("desktop/b/Kefka.md", self.ask("Kefka", rows))
        self.assertIn("desktop/a/Kefka.md", self.ask("Kefka.md", rows, did="open_app: Obsidian is open"))

    def test_without_a_name_it_is_the_one_from_just_now(self):
        self.last = "desktop/b/list12.txt"
        self.assertIn("desktop/b/list12.txt", self.ask("12.txt", [("12.txt", "a", "document", 9)]))

    def test_places_in_reports(self):
        import chores
        for did, place in (("write_file: Added it to desktop/a b/list12.txt.", "desktop/a b/list12.txt"), ("move: Moved desktop/a/K.md to desktop/a/Ideas.md.", "desktop/a/Ideas.md"), ("read_file: desktop/v/K.md says:", "desktop/v/K.md")):
            self.assertEqual(chores.PLACE.findall(did)[-1], place)
        self.assertEqual(chores.PLACE.findall("press: Pressed New note; type: Typed it"), [])

    def test_an_invented_place_is_put_right(self):
        self.assertEqual(agent.real("C:\\Users\\Nobody Here\\Desktop\\a\\x.md"), "desktop/a/x.md")
        self.assertEqual(agent.real("C:\\Users\\Nobody Here\\Desktop\\Kefka.md", "desktop/b/Kefka.md"), "desktop/b/Kefka.md")
        self.assertEqual(agent.real("D:\\work\\x.md"), "D:\\work\\x.md")
        self.assertEqual(agent.real("documents/x.md"), "documents/x.md")

    def test_a_name_that_is_not_there_is_looked_for_and_not_invented(self):
        self.assertIn("find_files", self.ask("Plans", [("Plans old.md", "a", "document", 1)]))
        self.assertEqual(self.ask("", []), "Inside can you write 10 names")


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
