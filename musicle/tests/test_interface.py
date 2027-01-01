"""What stands behind the interface: keys, charts from files, folders as an answer, and that no two functions of the page share a name. No window, no model."""
import collections
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RUN = Path(__file__).resolve().parents[1] / "runtime"
sys.path.insert(0, str(RUN))
import access
import cards
import chats
import companion
import finder
import numbers_


class Keys(unittest.TestCase):
    def test_what_windows_gets(self):
        self.assertEqual(companion.keys_of("Ctrl+Alt+J"), (0x4003, 0x4A))
        self.assertEqual(companion.keys_of("Win+F5"), (0x4008, 0x74))
        for typed in ("J", "Shift+A", "", "Ctrl", "Ctrl+Alt+J+K"):       # these would go off while somebody writes
            self.assertIsNone(companion.keys_of(typed), typed)

    def test_page_and_desktop_know_the_same_ones(self):
        page = re.findall(r"id: '(\w+)', name: '[^']*', keys: '([^']*)', everywhere: true", (RUN.parents[1] / "ui/src/keys.ts").read_text(encoding="utf8"))
        self.assertEqual(dict(page), {k: v[0] for k, v in companion.GLOBAL.items()})


class Names(unittest.TestCase):
    def test_no_function_of_the_page_hides_another(self):
        seen = collections.Counter(re.findall(r"^    def (\w+)", (RUN / "desk.py").read_text(encoding="utf8"), re.M))
        self.assertEqual([n for n, c in seen.items() if c > 1], [])


class Package(unittest.TestCase):
    def test_every_font_of_the_page_is_in_the_setup(self):
        import view
        setup = (RUN.parents[1] / "packaging/windows/Jarvis.iss").read_text(encoding="utf-8-sig")
        for file in [*view.FACES.values(), *view.SERIF.values()]:       # without one of them no window opens
            self.assertTrue((view.FONTS / file).exists(), file)
            self.assertIn("fonts\\" + file, setup)


class Numbers(unittest.TestCase):
    def chart(self, text, name="a.csv", code="utf8"):
        with tempfile.TemporaryDirectory() as t:
            Path(t, name).write_bytes(text.encode(code))
            return numbers_.chart(Path(t, name))

    def test_ways_to_write_a_number(self):
        for text, value in (("1,234.5", 1234.5), ("1.234,5", 1234.5), ("12,5", 12.5), ("1,234", 1234), ("7 %", 7), ("-3", -3), ("2026-01", None), ("abc", None), ("", None)):
            self.assertEqual(numbers_.number(text), value, text)

    def test_columns_are_told_apart(self):
        c = self.chart("Month;Shoes;Note;Hats\nJan;1,5;x;3\nFeb;2,5;y;4\nMar;3;z;5\n", code="cp1251")
        self.assertEqual(([s["name"] for s in c["series"]], c["labels"], c["series"][0]["values"]), (["Shoes", "Hats"], ["Jan", "Feb", "Mar"], [1.5, 2.5, 3]))

    def test_years_name_the_rows(self):
        c = self.chart("year,people\n2000,10\n2010,12\n2020,15\n")
        self.assertEqual((c["labels"], [s["name"] for s in c["series"]], c["kind"]), (["2000", "2010", "2020"], ["people"], "line"))

    def test_many_rows_become_averages_and_say_so(self):
        c = self.chart("n,v\n" + "\n".join(f"a{i},{i}" for i in range(600)))
        self.assertLessEqual(len(c["labels"]), 60)
        self.assertIn("average", c["note"])

    def test_another_form_keeps_the_numbers(self):
        card = dict(type="chart", title="Sales", kind="line", labels=["a", "b"], unit="", series=[dict(name="Shoes", values=[1, 2]), dict(name="Hats", values=[3, 4])])
        with patch.object(cards.conversation, "turn", lambda *a, **k: '{"about":"this chart","form":"bar","rows":["Hats"],"title":"Hats"}'):
            new = cards.changed(card, "only the hats as bars")
        self.assertEqual((new["kind"], new["series"]), ("bar", [dict(name="Hats", values=[3, 4])]))


class Folders(unittest.TestCase):
    def test_answer_names_what_is_in_it(self):
        items = [dict(name=n, kind="folder") for n in ("A", "B", "C", "D", "E", "F", "G")]
        said = cards.lead("files", dict(type="files", inside="C:/x", title="Desktop", items=items, count=7))
        self.assertEqual(said, "7 folders in Desktop, sir: A, B, C, D, E, and 2 more.")

    def test_own_folders_of_windows_in_any_way(self):
        self.assertEqual(finder.folder_called("Desktop"), access.pc.known_folder("desktop"))
        self.assertEqual(finder.folder_called("my downloads".split()[-1]), access.pc.known_folder("downloads"))


class Shown(unittest.TestCase):
    def test_what_he_showed_is_told_for_every_sort(self):
        self.assertIn("3D models: BMW 430i", chats.shown(dict(type="sketch", items=[dict(name="BMW 430i")])))
        self.assertIn("a chart: Sales", chats.shown(dict(type="chart", title="Sales")))
        self.assertEqual(chats.shown(dict(type="questions")), "")
        self.assertLessEqual(set(chats.MADE_BY), set(chats.WORDS))


if __name__ == "__main__":
    unittest.main()
