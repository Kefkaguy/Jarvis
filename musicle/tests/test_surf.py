"""Websites: what counts as read, what may be pressed, which one is the cheapest. Without a browser and without a model."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import page
import reading
import surf


def shown(*lines, title="A page", url="https://shop.test/list", links=()):
    things = [page.Thing(n, kind, text, (0, 0, 9, 9), False, None, "", to) for n, (kind, text, to) in enumerate(links, 1)]
    return page.Page(1, title, url, things, list(lines))


class Reading(unittest.TestCase):
    def test_look_alikes_are_no_russian(self):
        for text in ("ИГО Иго IN Tgg•v. robtox", "Иго IN", "HOME", "CO3ДATЬ"):
            self.assertFalse(reading.is_russian(text), text)
        for text in ("Настройки", "Привет, как дела", "Войти через Google"):
            self.assertTrue(reading.is_russian(text), text)

    def test_what_stands_side_by_side_is_one_line(self):
        rows = page._lines([((0, 0, 50, 20), "Flask", 1), ((60, 0, 90, 20), "74k", 1), ((0, 40, 50, 60), "Click", 1), ((60, 41, 90, 60), "18k", 1)])
        self.assertEqual(rows, ["Flask | 74k", "Click | 18k"])

    def test_signs_of_icon_fonts_are_no_words(self):
        self.assertEqual(page.clean("\uf00c In stock\u200b "), "In stock")

    def test_long_pages_come_in_parts(self):
        p = shown(*[f"line {n} " + "x" * 90 for n in range(300)])
        self.assertGreater(len(p.parts(9000)), 2)
        self.assertEqual("\n".join(p.parts(9000)), "\n".join(p.lines))


class Numbers(unittest.TestCase):
    def test_amounts(self):
        for text, want in (("£45.17", 45.17), ("1.2K", 1200), ("12,345 visits", 12345), ("1.234,50 €", 1234.5), ("1,234.50", 1234.5), ("3 тыс", 3000), ("2.5M", 2.5e6), ("19 available", 19)):
            self.assertAlmostEqual(surf.amount(text), want, msg=text)
        self.assertIsNone(surf.amount("sold out"))

    def test_made_up_figures_are_seen(self):
        self.assertEqual(surf.invented("It has 81 issues and 12 stars", "81 issues"), ["12"])
        self.assertEqual(surf.invented("1,234 visits", "1234 visits"), [])


class Table(unittest.TestCase):
    def trip(self, *things, **facts):
        t = surf.Trip("tell them about them")
        t.table, t.facts, t.kind = {x: {} for x in things}, facts, "facts"
        return t

    def test_a_value_belongs_to_its_own_thing(self):
        t = self.trip("flask", "click", "jinja", issues="number")
        t.page = shown("flask", "issues | 1", "click", "issues | 78", "jinja", "issues | 81")
        self.assertTrue(t.holds("click", "number", "78", []))
        self.assertFalse(t.holds("jinja", "number", "78", []), "the figure of a neighbour")
        self.assertFalse(t.holds("click", "number", "77", []), "a figure nobody wrote")

    def test_words_are_no_number(self):
        t = self.trip("A book", stock="number")
        t.page = shown("A book", "In stock")
        self.assertFalse(t.holds("A book", "number", "In stock", ["A book"]))

    def test_another_page_tells_nothing_about_it(self):
        t = self.trip("click", "jinja", release="words")
        t.page = shown("Releases", "8.5.1", "needs 3.1.6 of something", title="Releases · pallets/click")
        self.assertFalse(t.holds("jinja", "words", "3.1.6", ["click"]))

    def test_only_what_sets_them_apart_has_to_stand_in_a_table(self):
        t = self.trip("Python 3.14", "Python 3.13", end="date")
        t.page = shown("3.14 | 2025-10-07 | 2030-10", "3.13 | 2024-10-07 | 2029-10")
        self.assertTrue(t.holds("Python 3.14", "date", "2030-10", []))
        self.assertFalse(t.holds("Python 3.14", "date", "2029-10", []))

    def test_the_cheapest_is_reckoned(self):
        t = self.trip("One", "Two", "Three", price="number")
        t.compare, t.table = "lowest", {"One": {"price": "£100.00"}, "Two": {"price": "£9.90"}, "Three": {"price": "£23.21"}}
        t.choose()
        self.assertEqual(t.chosen, "Two")

    def test_several_come_as_a_list_from_the_table(self):
        t = self.trip("One", "Two", price="number", stock="number")
        t.table = {"One": {"price": "£1", "stock": "4"}, "Two": {"price": "£2"}}
        t.left = t.missing()
        said = t.answer({})
        self.assertIn("- One: price £1, stock 4", said)
        self.assertIn("Two: stock", said)


class Pressing(unittest.TestCase):
    def test_the_words_count_and_not_the_number(self):
        t = surf.Trip("open it")
        t.page = shown("x", links=[("link", "Sharp Objects", "https://a.test/1"), ("button", "Add to basket", ""), ("link", "Soumission", "https://a.test/2")])
        self.assertEqual(t.meant(2, "Sharp Objects"), 1)
        self.assertEqual(t.meant(3, "Soumission (was there)"), 3)

    def test_a_guessed_address_is_not_opened(self):
        t = surf.Trip("tell them the price")
        t.page, t.hosts = shown("x"), {"shop.test"}
        with self.assertRaises(ValueError):
            t.go("https://shop.test/books/made-up_982.html", None)

    def test_a_change_nobody_asked_for_is_not_made(self):
        t, before = surf.Trip("open the cheapest book"), surf.quick
        t.page = shown("[1] button Add to basket", links=[("button", "Add to basket", "")])
        surf.quick = lambda *a, **k: dict(after="It is in the basket.", lasting="yes")
        try:
            with self.assertRaises(ValueError):
                t.only_asked(t.page.things[0])
            t.changes = ["the book in the basket"]
            surf.quick = lambda *a, **k: dict(after="It is in the basket.", lasting="yes", which="the book in the basket")
            self.assertEqual(t.only_asked(t.page.things[0]), "the book in the basket")
        finally:
            surf.quick = before

    def test_passwords_and_checks_for_being_human_are_theirs(self):
        for kind, text in (("password field", "Password"), ("checkbox", "I'm not a robot")):
            t = surf.Trip("sign in")
            t.page = shown("x", links=[(kind, text, "")])
            with self.assertRaises(surf.Stop):
                t.press(1, None, {})


if __name__ == "__main__":
    unittest.main()
