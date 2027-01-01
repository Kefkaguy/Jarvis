"""The galaxy: what stands in it, taking things back, connections, and that Jarvis changes what was meant and nothing else. Without a window and without a model."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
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
        """What the small model would say, in this order."""
        rest = list(replies)
        return patch.object(galaxy_talk.conversation, "turn", lambda *a, **k: json.dumps(rest.pop(0)))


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
        with self.answers(dict(they_want="remove", wish="remove"), dict(about="this", which="School week"), dict(say="Done, sir.")):
            self.t.say("remove this", [self.wood])
        self.assertIsNone(self.one(self.wood))
        self.assertIsNotNone(self.one(self.week))

    def test_an_entry_goes_and_not_the_list(self):
        with self.answers(dict(they_want="remove", wish="remove"), dict(about="the essay", which="School week"), dict(say="Done, sir.")):
            self.t.say("remove the essay from it")
        self.assertEqual([i["text"] for i in self.one(self.week)["data"]["items"]], ["Maths homework"])

    def test_ticking_off_keeps_the_others(self):
        with self.answers(dict(they_want="tick off", wish="change"), dict(about="maths homework", which="School week"), dict(changes=["done points"]), dict(done_points=["Maths homework"]), dict(say="Done, sir.")):
            self.t.say("I finished the maths homework")
        self.assertEqual([(i["text"], bool(i.get("done"))) for i in self.one(self.week)["data"]["items"]], [("Maths homework", True), ("Essay about Rome", False)])

    def test_something_new_does_not_land_in_what_nobody_named(self):
        new = dict(kind="idea", title="Night bakery", words="", search="", points=[], says_belongs="in my galaxy", belongs_to="School week")
        with self.answers(dict(they_want="add", wish="add"), dict(it_is="more about a thing", where="School week"), new, dict(say="Done, sir.")):
            out = self.t.say("put this in my galaxy: a bakery that opens at night", here=[1, 2, 3])
        self.assertEqual(self.one(self.week)["body"], "")
        self.assertEqual((self.one(out["focus"][0])["title"], self.one(out["focus"][0])["at"][:3], self.g.links()), ("Night bakery", [1, 2, 3], []))

    def test_what_is_not_there_is_not_replaced(self):
        with self.answers(dict(they_want="show", wish="show"), dict(about="the trip", which="not there"), dict(say="It is not there, sir.")):
            self.assertEqual(self.t.say("show me the trip to Japan")["focus"], [])

    def test_left_is_for_the_page_to_know(self):
        with self.answers(dict(they_want="move", wish="change"), dict(about="it", which="selected"), dict(changes=["place"]), dict(place="left"), dict(say="Done, sir.")):
            self.assertEqual(self.t.say("a bit to the left", [self.shop])["choose"], dict(move=[dict(id=self.shop, step="left")]))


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
