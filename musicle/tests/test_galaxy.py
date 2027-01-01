"""The galaxy: what stands in it, taking things back, connections, and that Jarvis changes what was meant and nothing else. Without a window and without a model."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import assets3d
import galaxy
import galaxy_talk
import view
from rpc import Problem


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.g = galaxy.Galaxy(file=Path(self.folder.name) / "g.sqlite")
        self.shop, self.game, self.week, self.wood = [r["id"] for r in self.g.add([
            dict(kind="idea", title="Keyboard shop", body="Wood cases.", at=[0, 0, 0]), dict(kind="goal", title="Finish the egg game", data=dict(progress=40), at=[5, 0, 0]),
            dict(kind="tasks", title="School week", data=dict(items=[dict(text="Maths homework"), dict(text="Essay about Rome")]), at=[9, 0, 0]), dict(kind="note", title="Wood supplier", at=[3, 3, 0])])]
        self.t = galaxy_talk.Talk(self.g)

    def tearDown(self):
        self.g.close()
        self.folder.cleanup()

    def one(self, id):
        return next(iter(self.g.rows([id])), None)

    def answers(self, *replies):
        """What the small model would say. Each reply belongs to the question that has the same fields, because two are asked at once."""
        rest = list(replies)

        def turn(task, data, schema, *a, **k):
            for r in rest:
                if set(r) == set(schema["required"]):
                    rest.remove(r)
                    return json.dumps(r)
            raise ValueError("nobody asked for that: " + ", ".join(schema["required"]))
        return patch.multiple(galaxy_talk.conversation, turn=turn, write=lambda *a, **k: "Indeed, sir.")


def means(*which, sort="any", about="", many="one"):
    return dict(sort=sort, about=about, how_many=many, which=list(which))


class Keeping(Base):
    def test_every_change_can_be_taken_back(self):
        self.g.link(self.shop, self.wood, "wood")
        self.g.change([dict(id=self.shop, title="Other", at=[1, 1, 1])])
        self.g.remove([self.shop])
        self.assertIsNone(self.one(self.shop))
        self.assertEqual(self.g.links(), [])
        self.g.undo()
        self.assertEqual((self.one(self.shop)["title"], len(self.g.links())), ("Other", 1))
        self.g.undo()
        self.assertEqual(self.one(self.shop)["title"], "Keyboard shop")
        self.g.undo()
        self.assertEqual(self.g.links(), [])

    def test_a_new_thing_goes_with_undo(self):
        made = self.g.add([dict(kind="idea", title="A"), dict(kind="idea", title="B")], [[0, 1, "both"]])
        self.assertEqual(len(self.g.links()), 1)
        self.g.undo()
        self.assertEqual(self.g.rows([m["id"] for m in made]) + self.g.links(), [])

    def test_a_place_keeps_turn_and_size(self):
        self.g.change([dict(id=self.shop, at=[0, 0, 0, 1, 2, 3, 4])])
        self.g.change([dict(id=self.shop, at=[7, 8, 9])])
        self.assertEqual(self.one(self.shop)["at"], [7, 8, 9, 1, 2, 3, 4])

    def test_it_stays_after_a_restart(self):
        self.g.close()
        self.g = galaxy.Galaxy(file=Path(self.folder.name) / "g.sqlite")
        self.assertEqual(len(self.g.rows()), 4)

    def test_only_kinds_that_exist(self):
        with self.assertRaises(Problem):
            self.g.add([dict(kind="virus", title="x")])

    def test_he_remembers_it_with_its_connections(self):
        self.g.link(self.shop, self.wood, "delivers")
        found = self.g.recall("how is my keyboard shop going")["in_their_galaxy"][0]
        self.assertIn("Wood cases", found["says"])
        self.assertEqual(found["connected_with"], ["Wood supplier (delivers)"])


class Talking(Base):
    def test_this_is_always_what_is_chosen(self):
        with self.answers(dict(they_want="remove", wish="remove"), means("School week"), dict(say="Done, sir.")):
            self.t.say("remove this", [self.wood])
        self.assertIsNone(self.one(self.wood))
        self.assertIsNotNone(self.one(self.week))

    def test_an_entry_goes_and_not_the_list(self):
        with self.answers(dict(they_want="remove", wish="remove"), means("School week", about="essay"), dict(say="Done, sir.")):
            self.t.say("remove the essay from it")
        self.assertEqual([i["text"] for i in self.one(self.week)["data"]["items"]], ["Maths homework"])

    def test_ticking_off_keeps_the_others(self):
        with self.answers(dict(they_want="tick off", wish="change"), means("School week", about="maths homework"), dict(changes=["done points"]), dict(done_points=["Maths homework"]), dict(say="Done, sir.")):
            self.t.say("I finished the maths homework")
        self.assertEqual([(i["text"], bool(i.get("done"))) for i in self.one(self.week)["data"]["items"]], [("Maths homework", True), ("Essay about Rome", False)])

    def test_something_new_does_not_land_in_what_nobody_named(self):
        new = dict(kind="idea", title="Night bakery", words="", search="", points=[], says_belongs="in my galaxy", belongs_to="School week")
        with self.answers(dict(they_want="add", wish="add"), means(), dict(it_is="more about a thing", where="School week"), new, dict(say="Done, sir.")):
            out = self.t.say("put this in my galaxy: a bakery that opens at night", here=[1, 2, 3])
        self.assertEqual(self.one(self.week)["body"], "")
        self.assertEqual((self.one(out["focus"][0])["title"], self.one(out["focus"][0])["at"][:3], self.g.links()), ("Night bakery", [1, 2, 3], []))

    def test_what_is_not_there_is_not_replaced(self):
        with self.answers(dict(they_want="show", wish="show"), means(about="trip"), dict(say="It is not there, sir.")):
            self.assertEqual(self.t.say("show me the trip to Japan")["focus"], [])

    def test_left_is_for_the_page_to_know(self):
        with self.answers(dict(they_want="move", wish="change"), means("selected"), dict(changes=["place"]), dict(place="left"), dict(say="Done, sir.")):
            self.assertEqual(self.t.say("a bit to the left", [self.shop])["choose"], dict(move=[dict(id=self.shop, step="left")]))


class Mind:
    """What he remembers, without the real memory."""
    def projects(self, all=False):
        return [dict(id=1, name="Snap-an-Egg", about="A Roblox game about eggs", last=9), dict(id=2, name="Vokino", about="A streaming app", last=8)]

    def memories(self, all=False, project=0):
        return [dict(id=7, kind="open", body="Draw the egg skins", state="", project=1, at=5), dict(id=8, kind="learned", body="They like calm music", state="", project=0, at=4), dict(id=9, kind="goal", body="Release five apps", state="", project=0, at=3)]

    def sync(self, *a):
        pass

    def reflect(self, *a, **k):
        pass


class Finding(Base):
    def setUp(self):
        super().setUp()
        self.g.mind = Mind()

    def shown(self, message, reply, chosen=()):
        with self.answers(dict(they_want="see it", wish="show"), reply, dict(say="Here, sir.")):
            return self.t.say(message, chosen)["focus"]

    def test_a_project_is_found_as_well(self):
        self.assertEqual(self.shown("where is my game", means("Snap-an-Egg", sort="project", about="game")), ["project 1"])

    def test_nothing_is_better_than_the_wrong_one(self):
        self.assertEqual(self.shown("where is my bakery", means(sort="idea", about="bakery")), [])

    def test_a_name_said_outright_wins(self):
        self.assertEqual(self.shown("go to snap an egg", means("Vokino", sort="task", about="x")), ["project 1"])

    def test_a_whole_sort_is_taken_from_the_space(self):
        self.assertEqual(set(self.shown("what are my goals", means("Keyboard shop", sort="goal", many="several"))), {self.game, "memory 9"})

    def test_what_he_remembers_is_hidden_and_not_forgotten(self):
        self.g.hide(["memory 8"])
        self.assertNotIn("memory 8", [r["id"] for r in self.g.others()])
        self.assertEqual(len(self.g.mind.memories()), 3)
        self.g.hide(["memory 8"], back=True)
        self.assertIn("memory 8", [r["id"] for r in self.g.others()])

    def test_it_never_changes_what_nobody_spoke_of(self):
        before = [m["body"] for m in self.g.mind.memories()]
        self.g.mind.call = lambda *a, **k: self.fail("he changed something he remembers")
        with self.answers(dict(they_want="red", wish="change"), means("Draw the egg skins", sort="task"), dict(say="Which one, sir?")):
            self.t.say("make it red")
        self.assertEqual(before, [m["body"] for m in self.g.mind.memories()])
        self.assertEqual({r["colour"] for r in self.g.rows()}, {""})

    def test_a_memory_is_corrected_when_it_is_named(self):
        calls = []
        self.g.mind.call, self.g.mind.notify = lambda *a, **k: calls.append((a, k)) or dict(id=99), lambda: None
        with self.answers(dict(they_want="done", wish="change"), means("Draw the egg skins", sort="task", about="egg skins"), dict(becomes="finished", words=""), dict(say="Done, sir.")):
            self.t.say("the egg skins are finished")
        self.assertEqual(calls, [(("mend",), dict(id=7, how="done"))])

    def test_several_do_not_go_at_once_unasked(self):
        with self.answers(dict(they_want="remove", wish="remove"), means("Keyboard shop", "Wood supplier", about="wood", many="several"), dict(say="Two fit, sir.")):
            self.t.say("remove the wood thing")
        self.assertEqual(len(self.g.rows()), 4)


class Models(unittest.TestCase):
    """Real models: what can be had is known, and files come light and whole."""
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.before = assets3d.KEEP, assets3d.INDEX, assets3d._table
        assets3d.KEEP, assets3d._table = Path(self.folder.name), None
        assets3d.INDEX = assets3d.KEEP / "objaverse.index"

    def tearDown(self):
        assets3d.KEEP, assets3d.INDEX, assets3d._table = self.before
        self.folder.cleanup()

    def test_the_list_of_free_models(self):
        import gzip
        uids = [f"{n * 7919:032x}" for n in range(1, 400)]
        raw = gzip.compress(json.dumps({u: f"glbs/000-{n % 160:03d}/{u}.glb" for n, u in enumerate(uids)} | {"bad": "../../x"}).encode())
        with patch.object(assets3d, "download", lambda *a: raw):
            assets3d.prepare()
        self.assertEqual([assets3d.folder_of(u) for u in uids[:5]], [0, 1, 2, 3, 4])
        self.assertIsNone(assets3d.folder_of("f" * 32))
        self.assertIsNone(assets3d.folder_of("../../windows"))

    def test_only_names_that_are_none_of_a_path(self):
        for asset in ("sf:../../x", "xx:abc", "ph:a/b", "sf:"):
            with self.assertRaises(Problem):
                assets3d.file_of(asset)

    def test_a_model_keeps_its_shape(self):
        import struct
        shape = bytes(range(200))
        text = json.dumps(dict(asset=dict(version="2.0"), buffers=[dict(byteLength=200)], bufferViews=[dict(buffer=0, byteOffset=0, byteLength=120), dict(buffer=0, byteOffset=120, byteLength=80)])).encode()
        text += b" " * (-len(text) % 4)
        raw = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + 200) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", 200, b"BIN\0") + shape
        out = assets3d.light(raw)
        size = struct.unpack("<I", out[12:16])[0]
        g, blob = json.loads(out[20:20 + size]), out[28 + size:]
        self.assertEqual(struct.unpack("<I", out[8:12])[0], len(out))
        self.assertEqual(b"".join(blob[v["byteOffset"]:v["byteOffset"] + v["byteLength"]] for v in g["bufferViews"]), shape)
        with self.assertRaises(Problem):
            assets3d.light(b"<html>not a model</html>")

    def test_what_stands_somewhere_stays(self):
        for name in ("sf-a", "sf-b"):
            (assets3d.KEEP / f"{name}.glb").write_bytes(b"x" * 100)
        with patch.object(assets3d, "ROOM", 50):
            self.assertEqual(assets3d.tidy({"sf:a"}), 1)
        self.assertTrue((assets3d.KEEP / "sf-a.glb").exists())


class Outside(unittest.TestCase):
    def test_videos_by_their_address(self):
        for address in ("https://www.youtube.com/watch?v=jNQXAC9IVRw&t=3", "https://youtu.be/jNQXAC9IVRw", "https://youtube.com/shorts/jNQXAC9IVRw"):
            self.assertEqual(galaxy.youtube(address), "jNQXAC9IVRw")
        self.assertEqual(galaxy.youtube("https://evil.test/watch?v=jNQXAC9IVRw"), "")

    def test_only_two_players_may_come_from_outside(self):
        good = ("https://sketchfab.com/models/" + "a" * 32 + "/embed?autospin=0.15&dnt=1", "https://www.youtube-nocookie.com/embed/jNQXAC9IVRw?autoplay=1&rel=0")
        for address in good:
            self.assertTrue(view.PLAYER.match(address), address)
        for address in ("https://www.youtube-nocookie.com/embed/jNQXAC9IVRw/../../x", "https://sketchfab.com.evil.test/models/" + "a" * 32 + "/embed", "https://example.com/", "javascript:alert(1)"):
            self.assertFalse(view.PLAYER.match(address), address)


if __name__ == "__main__":
    unittest.main()
