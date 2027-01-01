"""Conversations, backups and the bridge, with a pretend model and throwaway folders."""
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
import io
import base64
import subprocess
import json
import os
import re
import struct
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import wave
import zipfile
from contextlib import nullcontext
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import numpy as np
import agenda
import cards
import chats
import clock
import conversation
import ears
import hearing
import library
import localai
import look
import mail
import models3d
from rpc import Problem
import research
import rpc
import taste
import updates


from assets import PROGRAM


class Answer:
    status_code = 200

    def __init__(self, words, wait=0):
        self.words, self.wait = words, wait

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def iter_lines(self, chunk_size=None):
        for w in self.words:
            time.sleep(self.wait)
            yield b"data: " + json.dumps(dict(choices=[dict(delta=dict(content=w))])).encode()
        yield b"data: " + json.dumps(dict(choices=[], timings=dict(predicted_n=30, predicted_per_second=50, prompt_ms=80))).encode()
        yield b"data: [DONE]"


class Conversations(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        for target, name, value in ((chats, "HOME", self.root), (chats, "DB", self.root / "c.sqlite"),
                                    (localai, "enabled", lambda: True), (localai, "current", lambda: dict(name="test", eyes="")),
                                    (conversation, "session", nullcontext), (conversation, "boot", dict)):
            self.enterContext(patch.object(target, name, value))
        self.events, self.deeds, self.finished = [], [], threading.Event()
        self.chats = chats.Chats(self.heard, lambda text, chat: self.deeds.append(text), lambda about="", chat="": dict(name="Ero", notes=["likes tea"]))
        self.addCleanup(self.chats.close)

    def heard(self, kind, data):
        self.events.append(data)
        if data["kind"] == "done":
            self.finished.set()

    def say(self, text, words=("Good ", "evening."), wait=0, deed=False, kind="answer", **more):
        self.finished.clear()
        with patch.object(conversation.local, "post", lambda *a, **k: self.sent.append(k["json"]) or Answer(words, wait)), \
             patch.object(conversation, "turn", lambda *a, **k: json.dumps(dict(
                 kind="deed" if deed else kind, about="world", about_picture=False, show="none", request=text, queries=["query"] if kind == "search" else []))):
            self.sent = []
            done = self.chats.send(text, **more)
            if not deed:
                self.assertTrue(self.finished.wait(5))
            else:
                time.sleep(.2)
        return done["chat"]

    def test_answer_is_streamed_and_kept(self):
        chat = self.say("Hello")
        self.assertEqual([e["text"] for e in self.events if e["kind"] == "words"], ["Good ", "evening."])
        whole = self.chats.open(chat)
        self.assertEqual([m["body"] for m in whole["messages"]], ["Hello", "Good evening."])
        self.assertEqual(whole["messages"][1]["facts"]["rate"], 50)
        self.assertIn("Ero", self.sent[0]["messages"][0]["content"])
        self.say("And you?", chat=chat)
        self.assertEqual([m["role"] for m in self.sent[0]["messages"]], ["system", "user", "assistant", "user"])

    def test_stop_keeps_what_was_said(self):
        threading.Timer(.25, self.chats.stop).start()
        chat = self.say("Tell me a story", ["word "] * 60, .02)
        last = self.chats.open(chat)["messages"][-1]
        self.assertTrue(last["facts"]["stopped"])
        self.assertLess(len(last["body"]), 300)

    def test_again_replaces_the_answer(self):
        chat = self.say("Hello")
        self.finished.clear()
        with patch.object(conversation.local, "post", lambda *a, **k: Answer(["Hello again."])):
            self.chats.again(chat)
            self.assertTrue(self.finished.wait(5))
        self.assertEqual([m["body"] for m in self.chats.open(chat)["messages"]], ["Hello", "Hello again."])

    def test_deeds_go_to_the_spoken_path(self):
        chat = self.say("Open Steam", deed=True)
        self.assertEqual(self.deeds, ["Open Steam"])
        self.chats.outcome(chat, "Done, sir.")
        self.assertEqual(self.chats.open(chat)["messages"][-1]["body"], "Done, sir.")

    def test_habits_come_before_the_large_question(self):
        import learned
        rows = [dict(id="h1", when="they want to code", cases=[], uses=[], opens=["Claude"], besides="", varies="which project it is today")]
        with patch.object(learned, "load", lambda: rows), patch.object(learned, "purpose", lambda t: "question" if "what do you" in t else "other"), \
             patch.object(learned, "meant", lambda t: "h1" if "code" in t else ""), patch.object(learned, "answered", lambda q, t: "answer" if t == "the game" else "other"):
            self.say("I want to code", deed=True)
            self.assertEqual(self.deeds, ["I want to code"])
            self.chats.waits = lambda: "Which project is it?"
            self.say("the game", deed=True)
            self.assertEqual(self.deeds[1:], ["the game"])
            chat = self.say("what do you do when I want to code")
            self.assertEqual(self.chats.open(chat)["messages"][-1]["body"], "I open Claude, sir. First I ask which project it is today.")
            self.say("Hello")
            self.assertEqual(len(self.deeds), 2)

    def test_search_rename_export_delete(self):
        one = self.say("How do volcanoes work?")
        self.say("Рецепт борща")
        self.assertEqual([c["id"] for c in self.chats.list("volcano")], [one])
        self.assertEqual(self.chats.list("100%"), [])
        self.chats.rename(one, "Fire: mountains?")
        out = self.chats.markdown(one)
        self.assertEqual(out["name"], "Fire mountains")
        self.assertIn("volcanoes", out["text"])
        self.chats.delete(one)
        self.assertEqual(len(self.chats.list()), 1)
        self.assertEqual(self.chats.rows("select count(*) from messages")[0][0], 2)

    def test_files(self):
        note = self.root / "note.txt"
        note.write_text("the code is 4711", encoding="utf8")
        self.say("What is the code?", files=[str(note)])
        self.assertIn("4711", self.sent[0]["messages"][-1]["content"])
        for name, content in (("a.exe", b"MZ"), ("b.png", b"x")):
            (self.root / name).write_bytes(content)
            with self.assertRaises(rpc.Problem):
                self.chats.send("Look", files=[str(self.root / name)])

    def test_long_conversations_fit(self):
        chat = self.say("start")
        for i in range(30):
            self.chats.add(chat, "user", f"{i} " + "word " * 700)
        prompt = self.chats.prompt(chat)
        self.assertLess(sum(chats.tokens(m["content"]) for m in prompt), chats.ROOM - chats.ANSWER + 50)
        self.assertTrue(prompt[-1]["content"].startswith("29 "))

    def test_found_pages_stand_beside_the_question(self):
        page = research.Source("Best anime", "https://a.example/x", text="Frieren was the best anime of 2026.", number=1, used=[(0, "Frieren was the best anime of 2026.")])
        with patch.object(research, "look", lambda question, queries, step, stop: step("Searching") or [page]):
            chat = self.say("search the best anime", ["Frieren [1]. ", "Naruto Shippuden [1]."], kind="search")
        self.assertIn("Frieren was the best", self.sent[0]["messages"][-1]["content"])
        last = self.chats.open(chat)["messages"][-1]
        self.assertEqual(last["body"], "Frieren[1]. Naruto Shippuden.")      # the page says nothing about the second name
        self.assertEqual(last["facts"]["sources"][0]["site"], "a.example")
        self.assertIn("step", [e["kind"] for e in self.events])

    def test_the_screen_is_never_searched(self):
        self.chats.sight = Mock(allowed=lambda: True)
        picture = dict(kind="picture", name="Editor", data="data:image/jpeg;base64,AA")
        with patch.object(self.chats, "view", lambda: (picture, "doing: writing SecretProject")), \
             patch.object(research, "look", side_effect=AssertionError("searched")), patch.object(research, "find", side_effect=AssertionError):
            chat = self.say("what am i doing", kind="screen")
        self.assertEqual(self.chats.open(chat)["messages"][-1]["body"], "Good evening.")
        self.assertEqual(self.sent[0]["messages"][-1]["content"][1]["type"], "image_url")

    def test_spoken_words_are_the_same_conversation(self):
        chat = self.chats.begin_thread("open steam")
        self.chats.outcome(chat, "Good evening, sir. Is there anything you need?", deed=False, checkin=True)
        self.chats.heard(chat, "open steam")
        self.chats.outcome(chat, "One moment.")
        self.chats.annotate(self.chats.outcome(chat, "Done, sir.", more=True), did="opened Steam")
        said = self.chats.exchanges(chat)
        self.assertTrue(said[0]["checkin"])
        self.assertEqual((said[1]["user"], said[1]["assistant"], said[1]["did"]), ("open steam", "One moment. Done, sir.", "opened Steam"))
        self.say("thanks", chat=chat)
        self.assertIn("Done, sir.", [m["content"] for m in self.sent[0]["messages"]])
        self.chats.spoken = lambda: False
        self.chats.tidy()
        self.assertEqual(self.chats.list(), [])


class Time(unittest.TestCase):
    now = datetime(2026, 12, 31, 11, 30)        # a Thursday

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(patch.object(agenda, "DB", self.root / "calendar.sqlite"))
        self.book = agenda.Agenda()
        self.addCleanup(self.book.close)

    def day(self, day="not_said", number=0, month=0, of_next_week=False, start=None):
        return agenda.which_day(dict(day=day, number=number, month=month, of_next_week=of_next_week), self.now, start).isoformat()

    def test_days_as_people_name_them(self):
        self.assertEqual(self.day("monday"), "2027-01-04")
        self.assertEqual(self.day("thursday"), "2027-01-07")
        self.assertEqual(self.day("wednesday", of_next_week=True), "2027-01-06")
        self.assertEqual(self.day("day_after_tomorrow"), "2027-01-02")
        self.assertEqual(self.day("date", 14, 2), "2027-02-14")
        self.assertEqual(self.day("date", 31), "2026-12-31")
        self.assertEqual(self.day("in_days", 3), "2027-01-03")
        self.assertEqual(self.day(start=18 * 60), "2026-12-31")
        self.assertEqual(self.day(start=20 * 60), "2026-12-31")

    def test_repeating_and_leaving_out(self):
        key = self.book.save("Gym", "2027-01-01", "19:00", 90, repeat="weekly")
        first, last = date(2027, 1, 1), date(2027, 1, 31)
        self.assertEqual([e["on"] for e in self.book.between(first, last)], ["2027-01-01", "2027-01-08", "2027-01-15", "2027-01-22", "2027-01-29"])
        self.book.remove(key, "2027-01-08")
        self.assertEqual(len(self.book.between(first, last)), 4)
        with self.assertRaises(rpc.Problem):
            self.book.save("Nothing", "2027-02-30")

    def test_a_plan_never_covers_an_appointment(self):
        tomorrow = date.today() + timedelta(1)
        self.book.save("Dentist", tomorrow.isoformat(), "11:00", 60)
        blocks = [dict(start="10:30", minutes=60, title="Write the script", kind="focus", task=0), dict(start="11:00", minutes=60, title="Dentist visit", kind="errand", task=0),
                  dict(start="12:00", minutes=60, title="Lunch", kind="meal", task=99)]
        with patch.object(conversation, "turn", lambda *a, **k: json.dumps(dict(begins="10:00", blocks=blocks))):
            out = self.book.plan(tomorrow.isoformat(), "work")
        self.assertEqual([(b["start"], b["title"]) for b in out["blocks"]], [("12:00", "Write the script"), ("13:00", "Lunch")])
        taken = sorted((e["start"], e["start"] + e["minutes"]) for e in self.book.between(tomorrow, tomorrow))
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(taken, taken[1:])))

    def test_clearing_and_bringing_back(self):
        day = date(2027, 1, 4)
        self.book.save("Dentist", day.isoformat(), "15:00")
        self.book.save("Focus", day.isoformat(), "10:00", planned=True)
        self.book.save("Gym", "2026-12-28", "19:00", repeat="weekly")
        self.book.task("Milk")
        self.assertEqual(self.book.clear("the plan Jarvis made", day), 1)
        self.assertEqual(self.book.undo(), 1)
        self.assertEqual(self.book.clear("everything", day), 3)
        self.assertEqual(self.book.between(day, day), [])
        self.assertEqual(len(self.book.open_tasks()), 1)       # the list has no day
        self.assertTrue(self.book.between(date(2027, 1, 11), date(2027, 1, 11)))        # next week's gym stays
        self.assertEqual(self.book.undo(), 3)
        self.assertEqual([e["title"] for e in self.book.between(day, day)], ["Focus", "Dentist", "Gym"])
        self.assertEqual(self.book.undo(), 0)

    def test_reminds_once(self):
        soon = datetime.now() + timedelta(minutes=10)
        self.book.save("Call", soon.date().isoformat(), soon.hour * 60 + soon.minute, 30)
        self.assertEqual(self.book.due()["title"], "Call")
        self.assertIsNone(self.book.due())

    def test_time_in_words(self):
        self.assertEqual(clock.span(65 * 60), "1 hour 5 minutes")
        self.assertIn("later", clock.gap(0.0, 7200.0))
        self.assertEqual(clock.gap(0.0, 60.0), "")
        self.assertIn("new_year", clock.facts(self.now))
        words = agenda.Words(False, self.now)
        self.assertEqual((words.time(15 * 60), words.time(11 * 60 + 30), words.day(date(2027, 1, 4))), ("3 pm", "11:30 am", "on Monday"))


class Cards(unittest.TestCase):
    def test_nonsense_is_not_shown(self):
        v = dict(name="v", label="Speed", min=0, max=50, value=90, unit="m/s")
        good = dict(title="Braking", variables=[v], results=[dict(label="d", formula="v^2/(2*9.81)", unit="m"), dict(label="x", formula="alert(1)", unit="")], plot=dict(x="v", y="v^2"))
        self.assertTrue(cards.sound("sliders", good))
        self.assertEqual((len(good["results"]), good["variables"][0]["value"]), (1, 50))
        self.assertFalse(cards.formula_ok("fetch('x')", {"v"}))
        chart = dict(title="t", kind="bar", labels=["a", "b"], series=[dict(name="s", values=[1])], unit="")
        self.assertFalse(cards.sound("chart", chart))

    def test_pictures_are_put_together(self):
        import pictures
        self.assertEqual([pictures.match(w, o) for w, o in (("fox", ""), ("deciduous tree", ""), ("tree", ""), ("car", "automobile"), ("houses", ""), ("xyzzy", "qwfp"))],
                         ["fox", "deciduous-tree", "deciduous-tree", "automobile", "houses", None])
        svg, missing, things = pictures.compose(pictures.read("picture\nsky snow\nground snow\nfox / fox, front, large\nevergreen tree / tree, middle, medium\nxyzzy / qwfp, sky, small"))
        self.assertEqual((missing, len(things)), (["xyzzy"], 2))
        ids = re.findall(r'\bid="([^"]+)"', svg)
        self.assertEqual(len(ids), len(set(ids)))       # two pieces must not take each other's colours
        self.assertTrue(set(re.findall(r"url\(#([^)]+)\)", svg)) <= set(ids))
        svg, _, _ = pictures.compose(pictures.read("cycle\nsun / sun = Sun & heat\n> warms\ncloud / fog = Cloud\n> rains\nwater wave / droplet = Sea\n> rises"))
        self.assertIn("Sun &amp; heat", svg)
        self.assertEqual(svg.count("marker-end"), 3)

    def test_a_model_becomes_one_small_file(self):
        flat = struct.pack("<9f", *range(9))
        g = dict(asset=dict(version="2.0"), buffers=[dict(uri="a b.bin", byteLength=36)], bufferViews=[dict(buffer=0, byteLength=36)],
                 images=[dict(uri="col.png"), dict(uri="nor.png")], textures=[dict(source=0), dict(source=1)],
                 materials=[dict(normalTexture=dict(index=1), pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))])
        asked = []

        def fetch(url):
            asked.append(url)
            return json.dumps(g).encode() if url.endswith(".gltf") else flat if ".bin" in url else b"\x89PNGxx"
        base = "https://cdn.jsdelivr.net/m/x.gltf"
        with patch.object(models3d, "fetch", fetch), patch.object(models3d, "smaller", lambda raw: (raw, "image/png")):
            data = models3d.packed(base, {"a b.bin": base + ".bin", "col.png": base + ".png"})
        self.assertEqual(data[:4], b"glTF")
        self.assertEqual(struct.unpack("<I", data[8:12])[0], len(data))
        inside = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])
        self.assertNotIn("normalTexture", inside["materials"][0])
        self.assertEqual(len(asked), 3)
        with self.assertRaises(rpc.Problem):
            models3d.fetch("https://evil.example/x.glb")

    def test_models_leave_after_an_hour(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        with patch.object(models3d, "KEEP", root):
            for name, age in (("old.glb", 4000), ("new.glb", 60)):
                (root / name).write_bytes(b"x")
                os.utime(root / name, (time.time() - age,) * 2)
            self.assertEqual(models3d.tidy(), 1)
            self.assertEqual([p.name for p in root.iterdir()], ["new.glb"])
        self.assertGreaterEqual(len(models3d.catalogue()), 300)

    def test_he_does_not_stop_after_the_first_part(self):
        import agent
        work = agent.Agent()
        job = dict(calls=[1], task="open Steam and Discord", words="", done=["open_app: Opened Steam"], target=None, items=[])
        parts = dict(parts=[dict(part="open Steam", state="done"), dict(part="open Discord", state="still to do")])
        with patch.object(conversation, "turn", lambda *a, **k: json.dumps(parts)):
            self.assertIn("open Discord", work.left(job, "Done"))
            for _ in range(5):
                last = work.left(job, "Done")
        self.assertEqual(last, "")      # and he does not go on for ever


class Letters(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(patch.object(mail, "FILE", self.root / "mail.json"))
        self.post = mail.Mail(lambda *a: None)

    def test_the_password_is_locked(self):
        with patch.object(mail.Mail, "login", staticmethod(lambda a, p: Mock())):
            self.post.connect("me@gmail.com", "abcd efgh ijkl mnop")
        self.assertNotIn("abcdefgh", (self.root / "mail.json").read_text())
        self.assertEqual(self.post.account(), ("me@gmail.com", "abcdefghijklmnop"))
        with self.assertRaises(rpc.Problem):
            self.post.connect("me@gmail.com", "my normal password 1")

    def test_nothing_is_sent_in_doubt(self):
        self.post.connected = lambda: True
        self.post.pending = dict(to="a@b.c", subject="Hi", body="Hello", answers=None)
        self.post.send = Mock(return_value="a@b.c")
        self.post.rewrite = Mock(return_value=dict(reply="Changed."))
        want = dict(understood="", op="send", query="", count=1, to="", reply=False, again=False)
        for decision, sent in (("change it first", 0), ("talks about something else", 0), ("send it now", 1)):
            with patch.object(conversation, "turn", lambda task, *a, d=decision, **k: json.dumps(want if task is mail.WANT else dict(in_other_words="", decision=d))):
                self.post.handle("make it shorter")
            self.assertEqual(self.post.send.call_count, sent)

    def test_only_the_words_of_a_mail(self):
        m = EmailMessage()
        m.set_content("<style>p{}</style><p>Your order</p><img src='https://track.example/x.png'><script>x()</script>", subtype="html")
        self.assertEqual(mail.plain(m), "Your order")


class Ears(unittest.TestCase):
    def test_what_does_not_count(self):
        names = "Jarvis, Steam, SEREBRO, IOWA"
        self.assertTrue(ears.parroted("Jarvis, Steam, SEREBRO, IOWA", names))
        self.assertFalse(ears.parroted("Jarvis, open Steam.", names))
        self.assertFalse(ears.usable("難しく言い出せ。"))
        self.assertTrue(ears.usable("Включи Steam, please"))

    def test_whom_to_believe(self):
        settle = hearing.settle
        # Two different kinds of Russian nonsense mean accented English.
        self.assertEqual(settle("Вот изон майкелендер. Tomorrow.", "What is on my calendar tomorrow?", "What is on my calendar tomorrow?")[0], "What is on my calendar tomorrow?")
        self.assertEqual(settle("Джарвис, выключи музыку.", "Джарвис, выключи музыку", "Jarvis, we could see muzzy go."), ("Джарвис, выключи музыку.", "Jarvis, we could see muzzy go."))
        self.assertEqual(settle("Remind me to call Artyom at six.", "", "Remind me to call RTM at 6.")[0], "Remind me to call Artyom at six.")
        self.assertEqual(settle("", "Jarvis stopped the music.", "Jarvis, stop the music.")[0], "Jarvis, stop the music.")
        self.assertEqual(settle("", "Выключи музыку.", "We could see muzzy go.")[0], "Выключи музыку.")
        self.assertEqual(settle("Play a song.", "Play song.", ""), ("Play a song.", "Play song."))

    def test_the_accent_engine_is_unpacked(self):
        import setup_steps
        root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        with tarfile.open(root / "e.tgz", "w:gz") as t:
            for name in ("x/transcribe.dll", "x/ggml.dll", "x/../../evil.dll", "x/readme.txt"):
                info = tarfile.TarInfo(name)
                info.size = 2
                t.addfile(info, io.BytesIO(b"MZ"))
        with zipfile.ZipFile(root / "w.whl", "w") as z:
            z.writestr("transcribe_cpp/__init__.py", ""), z.writestr("../bad.py", "")
        part = Mock(files=[Mock(keep=True), Mock(keep=False, dest=root / "e.tgz"), Mock(keep=False, dest=root / "w.whl")])
        with patch.object(setup_steps, "HOME", root):
            setup_steps.do_accents(part, lambda *a: None)
        self.assertEqual(sorted(p.name for p in (root / "hearing/cohere/engine").iterdir()), ["evil.dll", "ggml.dll", "transcribe.dll", "transcribe_cpp"])
        self.assertFalse((root.parent / "evil.dll").exists() or (root / "bad.py").exists())

    def test_the_small_models_stand_in(self):
        x = np.sin(np.arange(16000) / 9) * 9000
        out = io.BytesIO()
        with wave.open(out, "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", "NONE")), f.writeframes(x.astype("<i2").tobytes())
        with patch.object(hearing, "available", lambda: True), patch.object(hearing, "small", lambda x: ("Jarvis stopped the music.", "")), patch.object(ears, "ready", lambda: True), \
             patch.object(hearing.accents, "ready", lambda: False):
            with patch.object(ears, "hear", lambda raw, names: "Jarvis, stop the music."):
                self.assertEqual(hearing.hear(out.getvalue()), ("Jarvis, stop the music.", "Jarvis stopped the music."))
            with patch.object(ears, "hear", side_effect=ValueError("no room")):
                self.assertEqual(hearing.hear(out.getvalue()), ("Jarvis stopped the music.", ""))


class Research(unittest.TestCase):
    def test_reading_and_choosing(self):
        page = b"<html><nav>menu menu</nav><main><h1>Whales</h1><p>" + b"The blue whale is the largest animal that ever lived on this planet. " * 8 + b"</p><script>bad()</script></main></html>"
        text = research.extract(page)
        self.assertIn("largest animal", text)
        self.assertNotIn("bad()", text)
        self.assertNotIn("menu", text)
        whales, cars = research.Source("Whales", "https://a.example", text=text), research.Source("Cars", "https://b.example", text="Cars have wheels. " * 40)
        used = research.gather([cars, whales], "largest whale", room=200)
        self.assertEqual([s.title for s in used], ["Whales"])
        self.assertGreater(research.fitting(research.Source("Best anime of 2026", "https://a"), "best anime 2026"), .9)
        self.assertEqual(research.fitting(research.Source("Best Buy", "https://bestbuy.com"), "best anime 2026"), 0)

    def test_the_home_network_stays_closed(self):
        for url in ("http://127.0.0.1:8778/v1", "http://192.168.0.1/", "file:///C:/x"):
            with self.assertRaises(ValueError):
                research.fetch(url)

    def test_citations_are_checked(self):
        a, b = (research.Source(t, "https://x.example", text=t, number=n) for n, t in ((1, "Tokyo hosts the Olympics"), (2, "Paris won in 1998")))
        self.assertEqual(research.checked("Paris won in 1998 [1], they say.", [a, b]), "Paris won in 1998[2], they say.")
        self.assertEqual(research.checked("Berlin and Hamburg won [2].", [a, b]), "Berlin and Hamburg won.")

    def test_names_in_pictures_need_evidence(self):
        seen = dict(visible_text="+1  +9,999", shows="", style="", name="Camera Life", name_from="written", asks_identity=True, searches=[])
        self.assertEqual(look.grounded(dict(seen))["name"], "")
        self.assertEqual(look.grounded(dict(seen), "CAMERA LIFE")["name"], "Camera Life")


class Taste(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(patch.object(library, "HOME", self.root))

    def test_exports_as_they_come(self):
        path = self.root / "my_spotify_data.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Spotify Account Data/YourLibrary.json", json.dumps(dict(tracks=[dict(artist="Burial", album="Untrue", track="Archangel")])))
            z.writestr("Spotify Account Data/StreamingHistory_music_0.json", json.dumps([dict(artistName="Boards of Canada", trackName="Roygbiv", msPlayed=90000)] * 3))
            z.writestr("Spotify Account Data/Payments.json", json.dumps(dict(card="none")))
            z.writestr("Spotify Account Data/Identity.json", json.dumps([1, 2]))
        self.assertEqual(library.import_exports([path], "me")[0], 2)
        self.assertEqual(taste.plays("me")["Boards of Canada", "Roygbiv"], 3)
        with zipfile.ZipFile(self.root / "other.zip", "w") as z:
            z.writestr("a.json", "{}")
        with self.assertRaises(ValueError):
            library.import_exports([self.root / "other.zip"])

    def test_from_scratch(self):
        library.save([("A", "1"), ("B", "2")])
        self.assertEqual(library.size()["songs"], 2)
        library.wipe()
        self.assertEqual(library.size(), dict(songs=0, lists=0))

    def test_own_songs_for_a_mood(self):
        library.save([("Brian Eno", "An Ending"), ("Scooter", "Fire"), ("A", "1"), ("B", "2"), ("C", "3")])
        library.save([("Signed In", "Song")], account=True)
        facts = {"An Ending": ("ambient", ["ambient", "calm"], 1), "Fire": ("hardcore", ["party", "energetic"], 5)}
        judged = lambda rows, genres: {r: dict(zip(("genre", "moods", "energy"), facts.get(r[1], ("pop", ["happy"], 3))), sure=True) for r in rows}
        with patch.object(taste, "wikidata", lambda names: {}), patch.object(taste, "judge", judged):
            self.assertTrue(taste.analyse(rest=0))
        self.assertEqual(taste.missing(), [])
        self.assertNotIn("Signed In", [s["artist"] for s in taste.songs()])      # what a sign-in showed is never studied
        calm = dict(moods=["calm"], low=1, high=2, genres=[], never=["party"])
        with patch.object(taste, "wish", lambda request: calm):
            self.assertEqual([s["title"] for s in taste.suggest("something calm")[0]], ["An Ending"])
        self.assertIn("ambient", [g["name"] for g in taste.profile()["genres"]])


class Backups(unittest.TestCase):
    def test_there_and_back(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        home, app = root / "data", root / "app"
        home.mkdir(), app.mkdir()
        (app / "x.py").write_text("one")
        import sqlite3

        def value(new=None):
            db = sqlite3.connect(home / "m.sqlite")
            with db:
                db.execute("create table if not exists t(v)")
                if new:
                    db.execute("delete from t"), db.execute("insert into t values(?)", (new,))
                out = db.execute("select v from t").fetchall()
            db.close()
            return out
        with patch.multiple(updates, HOME=home, APP=app, BACKUPS=root / "backups"):
            service = updates.Updates(lambda *_: None)
            value("before")
            name = service.back_up()
            value("after")
            self.assertEqual(len(service.about()["backups"]), 1)
            service.restore(name)
            self.assertEqual(value(), [("before",)])
            self.assertEqual(len(service.about()["backups"]), 2)     # the state before going back is kept too
            with self.assertRaises(rpc.Problem):
                service.restore("..")
            for _ in range(8):
                service.back_up()
            self.assertEqual(len(service.about()["backups"]), updates.KEEP)
            setup = root / "Jarvis-Setup.exe"
            setup.write_bytes(b"MZ")
            with self.assertRaises(rpc.Problem):
                service.install_file(str(setup))
            Path(str(setup) + ".sha256").write_text("0" * 64)
            with self.assertRaises(rpc.Problem):
                service.install_file(str(setup))


class TheBridge(unittest.TestCase):
    def test_answers_and_problems(self):
        from PySide6.QtCore import QCoreApplication
        app = QCoreApplication.instance() or QCoreApplication([])
        bridge, got = rpc.Bridge(), []
        bridge.event.connect(lambda s: got.append(json.loads(s)))
        bridge.add("add", lambda a, b: a + b)
        bridge.add("bad", lambda: (_ for _ in ()).throw(rpc.Problem("No.", "Try this.")))
        bridge.call(1, "add", '{"a":2,"b":3}')
        bridge.call(2, "bad", "")
        bridge.call(3, "nothing", "")
        end = time.monotonic() + 3
        while len(got) < 3 and time.monotonic() < end:
            app.processEvents()
        by = {g["id"]: g for g in got}
        self.assertEqual(by[1]["result"], 5)
        self.assertEqual((by[2]["problem"]["message"], by[2]["problem"]["hint"]), ("No.", "Try this."))
        self.assertEqual(by[3]["problem"]["code"], "unknown")


class Speech(unittest.TestCase):
    def test_pieces_keep_every_word(self):
        import sound
        for text in ("Done, sir.", "One. Two. Three.", "Mr. Smith called at 5.30. He wants the report by Friday, sir, and he sounded tense. Shall I write back?",
                     "Тепловой насос переносит тепло, а не создаёт его, сэр. Хладагент забирает тепло даже в мороз. Затем компрессор сжимает его.", "word, " * 200):
            pieces = sound.sentences(text)
            self.assertEqual(" ".join(" ".join(pieces).split()), " ".join(text.split()))
            self.assertTrue(all(len(p) <= 440 for p in pieces))
        self.assertEqual(sound.sentences("Done, sir."), ["Done, sir."])
        self.assertEqual(sound.sentences("  "), [])

    def test_bands_follow_the_pitch(self):
        import numpy as np
        import sound
        tone = lambda hz: sound.bands(8000 * np.sin(np.arange(800) * 2 * np.pi * hz / 24000), 24000)
        low, high = tone(150), tone(4000)
        self.assertLess(low.index(max(low)), 4)
        self.assertGreater(high.index(max(high)), 8)
        self.assertEqual(sound.bands(np.zeros(800), 24000), [0] * 12)
        self.assertTrue(all(0 <= v <= 1 for v in low + high))

    def test_markdown_becomes_speech(self):
        import sound
        self.assertEqual(sound.readable("# Hi\n- **one** [link](http://x.y)\n```py\nx=1\n```\nDone"), "Hi. one link. Done")


class Permissions(unittest.TestCase):
    def setUp(self):
        import permissions
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(permissions, "FILE", folder / "p.json"))
        self.p = permissions

    def test_every_tool_belongs_to_a_group_or_is_harmless(self):
        import agent
        tools = {s["properties"]["tool"]["const"] for s in agent.STEP["anyOf"]}
        self.assertEqual(tools - set(self.p.OF), {"music", "ask", "finish"})
        self.assertLessEqual(set(self.p.OF) - {"calendar", "mail"}, tools)      # those two have their own service

    def test_never_and_ask_are_enforced(self):
        import agent
        from pc import Confirm
        work, step = agent.Agent(), dict(tool="delete", path="C:/x.txt")
        job = lambda: dict(asked={"delete_something"}, online=False, read=False, active=lambda: True, done=[], results=[], calls=[])
        with patch("agent.pc.recycle", return_value="Deleted") as gone:
            self.assertEqual(work.do(job(), step, None), "Deleted")
            self.p.choose("files", "off")
            with self.assertRaisesRegex(ValueError, "switched off"):
                work.do(job(), step, None)
            self.p.choose("files", "ask")
            with self.assertRaises(Confirm) as need:
                work.do(job(), step, None)
            self.assertIn(need.exception.kind, agent.QUESTIONS["en"])
            self.assertIn(need.exception.kind, agent.QUESTIONS["ru"])
            self.assertEqual(gone.call_count, 1)
            self.assertEqual(work.do(job(), step, "allowed"), "Deleted")
        with self.assertRaises(ValueError):
            self.p.choose("files", "maybe")


class A2uiTest(unittest.TestCase):
    """Tools the model builds. What it writes is read strictly, and nothing in it can run, load or open anything."""

    def built(self, text):
        import a2ui
        made = a2ui.read("<a2ui>\n" + text + "\n</a2ui>")["createSurface"]
        return {p["id"]: p for p in made["components"]}, made["dataModel"]

    def test_sums_stay_alive(self):
        parts, data = self.built("""$/a = 5
$/b = 2
$/both = $/a + $/b * 3
root = Column([Slider("A", 0, 10, $/a, 10), Number("Sum", $/both, "€", 2)])""")
        self.assertEqual(data, dict(a=5, b=2))
        total = parts["root_children_1"]["value"]
        self.assertEqual((total["@call"], total["args"]["op"], total["args"]["a"]), ("math", "+", {"@path": "/a"}))
        self.assertEqual(total["args"]["b"]["args"]["op"], "*")

    def test_order_of_sums(self):
        import a2ui
        def reckon(v):
            if not isinstance(v, dict):
                return v
            a, b = reckon(v["args"]["a"]), reckon(v["args"]["b"])
            return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "/": lambda: a / b, "^": lambda: a ** b}[v["args"]["op"]]()
        for text, want in (("2 + 3 * 4", 14), ("(2 + 3) * 4", 20), ("20 - 5 - 3", 12), ("2 ^ 3 ^ 2", 512), ("-2 ^ 2", -4), ("100 / 5 / 2", 10), ("2 * -3", -6)):
            builder = a2ui.Builder("root = Button(\"x\", set($/x, 1))")
            self.assertEqual(reckon(builder.value(a2ui.Reader(text).value())), want, text)

    def test_words_with_values(self):
        parts, _ = self.built("""$/n = 1
root = Column([Button("More", "primary", set($/n, $/n + 1)), Text("You have ${$/n * 2} and ${/n}")])""")
        pieces = parts["root_children_1"]["text"]["args"]["parts"]
        self.assertEqual((pieces[0], pieces[2], pieces[3]), ("You have ", " and ", {"@path": "/n"}))
        self.assertEqual(parts["root_children_0"]["action"]["functionCall"]["args"]["changes"][0]["path"], "/n")

    def test_what_is_wrong_is_said(self):
        import a2ui
        for text, word in (("root = Column([Number(\"A\", $/gone), Button(\"x\", set($/y, 1))])", "never set"), ("a = Text(\"x\")", "root"), ("root = Card(root)", "itself"),
                           ("root = Text(\"only words\")", "can be used"), ("root = Button(\"x\", openUrl(\"https://x.y\"))", "not an action"),
                           ("root = Quiz([{question: \"q\", options: [\"a\", \"b\"], answer: \"c\"}])", "one of the options"), ("root = Image(\"https://x.y/z.png\")", "no function"),
                           ("root = Column([", "the end"), ("$/a = $/b\n$/b = $/a\nroot = Column([Number(\"A\", $/a), CheckList([\"x\"])])", "itself")):
            with self.assertRaises(a2ui.Wrong, msg=text) as e:
                self.built(text)
            self.assertIn(word, str(e.exception), text)

    def test_small_slips_are_forgiven(self):
        parts, data = self.built("""root = Card([Slider("A", 0, 10, $/a, 10), Button("Reset", "default", set($/a, 0), set($/b, 1))])
lost = Text("made and not placed")""")
        self.assertEqual(data, dict(a=0, b=0))
        self.assertEqual(parts["root"]["children"], ["main", "lost"])
        self.assertEqual(len(parts["root_child_children_1"]["action"]["functionCall"]["args"]["changes"]), 2)
        parts, _ = self.built("""root = Chart("pie", ["A", "B"], [{name: "A", values: [1]}, {name: "B", values: [2]}])
more = CheckList(["x"])""")
        self.assertEqual(parts["main"]["series"], [dict(name="", values=[1, 2])])

    def test_second_try_hears_the_reason(self):
        import a2ui
        asked, tries = [], ["<a2ui>\nroot = Text(\"no\")\n</a2ui>", "<a2ui>\nroot = Timer(\"Tea\", 3)\n</a2ui>"]
        card = a2ui.make("a tea timer", write=lambda task, request, **more: asked.append(request) or tries[len(asked) - 1])
        self.assertEqual((card["type"], len(asked)), ("tool", 2))
        self.assertIn("does not work", asked[1])
        self.assertIsNone(a2ui.make("x", write=lambda *a, **k: "nothing"))

    def test_the_grammar_knows_every_part(self):
        import a2ui
        rules = a2ui.grammar()
        for part in a2ui.PARTS:
            self.assertIn(f'"{part}(', rules)
        self.assertNotIn("openUrl", rules)


class AboutYou(unittest.TestCase):
    """The first questions become notes and calendar entries, and a second round replaces only its own."""

    def test_from_answers_to_memory(self):
        from datetime import date
        import agenda
        import you
        folder = Path(tempfile.mkdtemp())
        notes = [dict(id=1, kind="note", body="They have a boat.")]

        def brain(op, **v):
            if op == "library":
                return dict(records=list(notes))
            if op == "context":
                return dict(name="", interests=None, apps={"code.exe": "coding"})
            if op == "save":
                notes.append(dict(id=len(notes) + 100, kind=v["kind"], body=v["body"]))
            if op == "forget":
                notes[:] = [n for n in notes if n["id"] != v["id"]]
            if op == "profile":
                brain.profile = v
        answers = dict(name="Mia", birthday=dict(day=29, month=2), days="university", what="Physics", when=dict(days=[0, 1, 2, 3, 4], start="09:00", end="15:30"), way="30",
                       wake="07:30", sleep="", meals=3, mealtimes=["08:00", "13:00", "19:00"], food=["Cake"], food_more="pizza, sushi", likes=["Space"], people="Anna, my sister.")
        with patch.object(you, "FILE", folder / "about.json"), patch.object(agenda, "DB", folder / "calendar.sqlite"):
            book = agenda.Agenda()
            you.store(dict(answers=answers, done=False))
            self.assertFalse(you.apply(brain, book))        # not finished yet
            you.store(dict(answers=answers, done=True, dropped=["people"]))
            self.assertTrue(you.apply(brain, book, date(2027, 1, 2)))       # a Saturday
            self.assertFalse(you.apply(brain, book))        # only once
            texts = [n["body"] for n in notes]
            for text in ("They study at university: Physics.", "They are at university Monday to Friday, 09:00 to 15:30.", "They get up around 07:30.", "They eat 3 times a day, around 08:00, 13:00 and 19:00.",
                         "They like to eat cake, pizza and sushi.", "Their birthday is on 29 February.", "They have a boat."):
                self.assertIn(text, texts)
            self.assertFalse([t for t in texts if "Anna" in t])
            self.assertEqual((brain.profile["name"], brain.profile["interests"], brain.profile["apps"]), ("Mia", "space", {"code.exe": "coding"}))
            events = {e["title"]: e for e in book.rows("select * from events")}
            self.assertEqual({k: (e["day"], e["repeat"], e["start"], e["minutes"], e["remind"]) for k, e in events.items()},
                             {"University": ("2027-01-04", "weekdays", 540, 390, 35), "Birthday": ("2028-02-29", "yearly", None, 60, 0)})
            you.store(dict(you.load(), answers=dict(name="Mia", days="work", when=dict(days=[1, 5], start="22:00", end="06:00")), applied=False))
            you.apply(brain, book, date(2027, 1, 2))
            self.assertEqual([n["body"] for n in notes if n["body"] != "They have a boat."], ["They are at work Tuesday and Saturday, 22:00 to 06:00.", "They work."])
            self.assertEqual([(e["title"], e["day"], e["minutes"], e["repeat"]) for e in book.rows("select * from events order by day")], [("Work", "2027-01-02", 480, "weekly"), ("Work", "2027-01-05", 480, "weekly")])

    def test_nonsense_is_left_out(self):
        import you
        self.assertEqual(you.about(dict(birthday=dict(day=31, month=2), days="work", when=dict(days=[], start="25:00", end="x"), meals="", wake="7", likes=["", " "], style="rude")), [dict(id="days", text="They work.", event=None)])
        self.assertEqual(you.second_person("They work for themselves. People that matter to them: Anna."), "You work for yourself. People that matter to you: Anna.")


class Learned(unittest.TestCase):
    """Habits and facts. The model is played by fixed answers, what is checked is what becomes of them."""

    def setUp(self):
        import learned
        self.learned = learned
        self.folder = Path(tempfile.mkdtemp())
        self.patches = [patch.object(learned, "FILE", self.folder / "habits.json"), patch.object(learned.conversation, "turn", self.turn)]
        [p.start() for p in self.patches]
        self.answers, self.asked = [], []

    def tearDown(self):
        [p.stop() for p in self.patches]

    def turn(self, task, data, schema, **more):
        self.asked.append((task, data))
        return json.dumps(self.answers.pop(0))

    def rule(self, when, opens=(), besides="", added=False, ask="", never=False):
        return dict(when=when, opens=list(opens), besides=besides, added=added, ask=ask, never=never)

    def test_a_habit_asks_and_fits_the_day(self):
        L = self.learned
        self.answers = [self.rule("they want to code", ["Claude", "Roblox Studio"]), dict(always_same=False, varies="which project it is today")]
        h = L.teach("when I say I want to code open Claude and Roblox Studio", (), ["Claude", "Roblox Studio"])
        self.assertEqual((h["does"], h["varies"], h["fresh"]), ("Open Claude and Roblox Studio.", "which project it is today", True))
        self.assertEqual(L.confirm(h), "Noted, sir. When you want to code, I open Claude and Roblox Studio. I shall ask each time which project it is today.")
        self.answers = [self.rule("they want to code a website", ["VS Code"], added=True), dict(h1="kind")]
        h = L.teach("for a website VS Code too", (), ["VS Code"])
        self.assertEqual((len(L.load()), h["fresh"], h["opens"], h["varies"]), (1, False, ["Claude", "Roblox Studio"], "which project it is today"))
        self.answers = [dict(belongs={"Claude": True, "Roblox Studio": False}, cases=dict(c1=True))]
        self.assertEqual(L.today("h1", "a website"), "Open Claude and VS Code.")
        self.answers = [dict(belongs={"Claude": True, "Roblox Studio": True}, cases=dict(c1=False))]
        self.assertEqual(L.today("h1", "my game"), "Open Claude and Roblox Studio.")

    def test_habits_do_not_eat_each_other(self):
        L = self.learned
        self.answers = [self.rule("they want to code", ["Claude"], never=True)]
        L.teach("x", (), ["Claude"])
        self.answers = [self.rule("they say good night", besides="lock the PC"), dict(h1="other"), dict(always_same=True, varies="what they cook today")]
        h = L.teach("y")
        self.assertEqual(([r["id"] for r in L.load()], h["varies"]), (["h1", "h2"], ""))
        self.answers = [self.rule("they want to code", ["VS Code"]), dict(h1="same", h2="other"), dict(still_wanted="no")]
        L.teach("no, open VS Code instead", (), ["VS Code"])
        self.assertEqual([r["opens"] for r in L.load()], [["VS Code"], []])
        self.answers = [self.rule("they want to dance"), dict(h1="other", h2="other")]
        with self.assertRaises(Problem):        # a rule without a deed is none
            L.teach("z")
        self.answers = [self.rule("they want to go on with the game", besides="play music"), dict(h1="same", h2="other"), dict(still_wanted="yes")]
        L.teach("play music too when I go on with the game")
        self.assertEqual((L.load()[0]["opens"], L.load()[0]["besides"], L.load()[0]["also"]), (["VS Code"], "play music", ["they want to go on with the game"]))
        self.answers = [self.rule("they want to code"), dict(h1="same", h2="other")]
        with self.assertRaises(Problem):        # nothing came of it, so he may not say that it did
            L.teach("x")
        L.drop("h1")
        L.change("h2", "they say good night", "Dim the screen.", "")
        self.assertEqual([L.order(r) for r in L.load()], ["Dim the screen."])

    def test_a_question_is_answered_from_what_is_written(self):
        L = self.learned
        L.store([dict(id="h1", when="they want to code", cases=[], uses=[], opens=["Claude"], besides="play music", varies="which project it is today")])
        self.assertEqual(L.tell("h1"), "I open Claude and play music, sir. First I ask which project it is today.")
        self.assertEqual(L.tell(""), "You have not taught me that yet, sir.")
        self.answers = [dict(message_is="question about a rule"), dict(message_is="question about a rule"), dict(message_is="rule"), dict(set_off_by="their words"), dict(message_is="remark")]
        self.assertEqual([L.purpose(m) for m in ("what do you do when I want to code", "what do you do", "when I code open Claude", "I want to code")], ["question", "other", "rule", "other"])
        self.assertEqual(L.purpose("good night"), "other")       # too short to be a rule, the model is not even asked
        self.answers = [dict(message_is_about="coding", same_as="want to code"), dict(message_is_about="eating", same_as="none")]
        self.assertEqual([L.meant("let's code"), L.meant("I am hungry")], ["h1", ""])

    def test_teaching_is_only_possible_when_a_rule_is_set(self):
        import assistant
        kinds = lambda s: [a["properties"]["action"]["const"] for a in s["anyOf"]]
        self.assertNotIn("teach", kinds(assistant.schema({}, False)))
        self.assertIn("teach", kinds(assistant.schema({}, True)))
        self.assertEqual(kinds(assistant.schema({"h1": "x"}, False))[0], "routine")


class OneDayIsDifferent(unittest.TestCase):
    """What repeats stays, when only one day of it changes."""

    def setUp(self):
        self.patch = patch.object(agenda, "DB", Path(tempfile.mkdtemp()) / "calendar.sqlite")
        self.patch.start()
        self.book = agenda.Agenda()
        self.now = datetime(2026, 12, 31, 15, 0)        # a Thursday
        self.key = self.book.save("School", "2026-12-31", 420, 360, repeat="weekdays", remind=25)
        self.events = {f"e{self.key}": self.book.between(date(2026, 12, 31), date(2026, 12, 31))[0]}
        self.words = agenda.Words(False, self.now)

    def tearDown(self):
        self.book.db.close()
        self.patch.stop()

    def day(self, day, words="tomorrow", number=0, month=0):
        return dict(words=words, day=day, number=number, month=month, of_next_week=False)

    def on(self, day):
        return [(e["title"], e["start"]) for e in self.book.between(date.fromisoformat(day), date.fromisoformat(day))]

    def test_no_school_tomorrow(self):
        self.book.step(dict(op="remove", id=f"e{self.key}", day=self.day("tomorrow"), for_good=False), self.events, {}, self.words, (), "")
        self.assertEqual([self.on(d) for d in ("2026-12-31", "2027-01-01", "2027-01-04")], [[("School", 420)], [], [("School", 420)]])
        self.assertEqual((self.book.freed["on"], self.book.freed["start"], self.book.freed["minutes"]), ("2027-01-01", 420, 360))

    def test_a_named_day_never_costs_the_series(self):
        self.book.step(dict(op="remove", id=f"e{self.key}", day=self.day("tomorrow"), for_good=True), self.events, {}, self.words, (), "")
        self.assertEqual([self.on(d) for d in ("2027-01-01", "2027-01-04")], [[], [("School", 420)]])
        self.book.step(dict(op="remove", id=f"e{self.key}", day=self.day("tomorrow"), for_good=False), self.events, {}, self.words, (), "")       # said twice
        self.assertEqual([self.on(d) for d in ("2026-12-31", "2027-01-04")], [[("School", 420)], [("School", 420)]])
        self.book.step(dict(op="remove", id=f"e{self.key}", day=self.day("not_said", ""), for_good=True), self.events, {}, self.words, (), "")
        self.assertEqual(self.on("2027-01-04"), [])

    def test_later_tomorrow(self):
        self.book.step(dict(op="change", id=f"e{self.key}", title="", day=self.day("tomorrow"), time="09:00", minutes=0, only_once=True), self.events, {}, self.words, (), "")
        self.assertEqual([self.on(d) for d in ("2027-01-01", "2027-01-04")], [[("School", 540)], [("School", 420)]])

    def test_a_whole_month(self):
        self.assertEqual(agenda.stretch(self.day("whole_month", "January", 0, 1), self.now), (date(2027, 1, 1), date(2027, 1, 31)))
        self.assertEqual(agenda.stretch(self.day("date", "january", 1, 1), self.now), (date(2027, 1, 1), date(2027, 1, 31)))
        self.assertEqual(agenda.stretch(self.day("date", "the 5th of January", 5, 1), self.now), (date(2027, 1, 5), date(2027, 1, 5)))
        self.assertEqual(agenda.stretch(self.day("this_month", "this month"), self.now), (date(2026, 12, 31), date(2026, 12, 31)))


class Shapes(unittest.TestCase):
    def test_every_question_has_its_cloud(self):
        import base64
        import you
        page = (Path(you.__file__).parents[2] / "ui/src/meet.tsx").read_text(encoding="utf8")
        wanted = {w for w in re.findall(r"'([a-z0-9]+(?:-[a-z0-9]+)*)'", page) if w in models3d.catalogue()}
        with zipfile.ZipFile(Path(you.__file__).with_name("shapes.zip")) as z:
            self.assertEqual(wanted - set(z.namelist()), set())
        self.assertEqual(len(base64.b64decode(you.Meeting().shape("fox"))), 12000 * 7)
        with self.assertRaises(Problem):
            you.Meeting().shape("../you.py")

class Finds(unittest.TestCase):
    """Pictures and 3D models from the internet."""

    def test_only_what_was_asked_for(self):
        import finds
        rows = dict(results=[dict(id="0" * 36, title=a, creator="x", url="u", foreign_landing_url="p", license="by", thumbnail="https://api.openverse.org/t") for a in ("Anime demonstration", "A red fox", "Red car")])
        with patch.object(finds, "ask", lambda *a, **k: rows):
            self.assertEqual([p["title"] for p in finds.commons("red fox")], ["A red fox"])

    def test_pictures_come_from_known_places_only(self):
        import finds
        with patch.object(finds._net, "get", side_effect=AssertionError("asked")):
            for src in ("http://upload.wikimedia.org/a.jpg", "https://example.com/a.jpg", "file:///c:/a.jpg"):
                self.assertIsNone(finds.fetched(dict(src=src, title="", by="", url="")))

    def test_one_thing_stays_one(self):
        import finds
        answer = dict(separate=1, said=["Ivy", "from Deadlock"], search=["Ivy", "Deadlock"], molecule="")
        with patch.object(conversation, "turn", lambda *a, **k: json.dumps(answer)):
            self.assertEqual(finds.meant("show me Ivy from Deadlock")[:2], (["Ivy from Deadlock"], ["Ivy Deadlock"]))

    def test_a_card_gets_a_short_sentence(self):
        import cards
        self.assertEqual(cards.lead("photo", dict(title="cat")), "Cat, sir.")
        self.assertEqual(cards.lead("photo", None), "I found no picture of that, sir.")
        self.assertEqual(cards.lead("tool", dict(title="x")), "There you are, sir.")

    def test_only_the_player_may_be_framed(self):
        import view
        good = "https://sketchfab.com/models/" + "a1" * 16 + "/embed?autostart=1"
        self.assertTrue(view.PLAYER.match(good))
        for bad in (good.replace("https", "http"), good.replace(".com", ".com.evil.io"), "https://sketchfab.com/login", good + "&u=https://x.io"):
            self.assertFalse(view.PLAYER.match(bad), bad)


class Mouth(unittest.TestCase):
    def test_frames(self):
        import io
        import mouth
        pipe = io.BytesIO()
        mouth.send(pipe, threading.Lock(), dict(op="say", text="Да, сэр"), b"\0\1sound")
        pipe.seek(0)
        self.assertEqual(mouth.receive(pipe), (dict(op="say", text="Да, сэр"), b"\0\1sound"))

@unittest.skipUnless((BUILT := next((p for p in (Path(os.environ.get("LOCALAPPDATA", "")) / "DJKefka-build/target/release", PROGRAM / "target/release") if (p / "atlas.exe").exists()), None)), "Build the Rust parts first")
class Mind(unittest.TestCase):
    """Memory and the index are the real Rust programs, the model is played by fixed answers."""

    def setUp(self):
        import atlas
        import mind
        self.folder = Path(tempfile.mkdtemp())
        self.brain = subprocess.Popen([BUILT / "brain.exe", self.folder / "b.sqlite"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf8", creationflags=subprocess.CREATE_NO_WINDOW)
        self.atlas = atlas.Atlas(self.folder / "a.sqlite", self.folder / "none.bin", BUILT / "atlas.exe")
        self.mind, self.module, self.answers = mind.Mind(self.call, self.atlas), mind, []
        p = patch.object(mind.conversation, "turn", lambda *a, **k: json.dumps(self.answers.pop(0)))
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.atlas.close()
        self.atlas.proc and self.atlas.proc.wait(5)
        self.brain.stdin.close()
        self.brain.wait(5)
        self.brain.stdout.close()

    def call(self, op, **more):
        self.brain.stdin.write(json.dumps(dict(op=op, **more)) + "\n")
        self.brain.stdin.flush()
        answer = json.loads(self.brain.stdout.readline())
        if "error" in answer:
            raise ValueError(answer["error"])
        return answer

    def bodies(self, state=""):
        return [r["body"] for r in self.mind.memories(all=True) if r["state"] == state]

    def test_newer_replaces_and_stays_readable(self):
        self.mind.keep("They are in class 8")
        self.answers = [dict(matter="their class", which="They are in class 8"), dict(relation="changed")]
        self.assertEqual(self.mind.keep("They are in class 9"), "kept")
        self.assertEqual((self.bodies(), self.bodies("old")), (["They are in class 9"], ["They are in class 8"]))
        self.answers = [dict(matter="their class", which="They are in class 9"), dict(relation="the same")]
        self.assertEqual(self.mind.keep("They go to class 9"), "known")
        r = self.mind.memories()[0]
        self.assertEqual((r["heard"], r["sure"] > .8), (2, True))
        self.answers = [dict(matter="a pet", which="none of them")]
        self.mind.keep("They have a cat")
        self.assertEqual(len(self.bodies()), 2)

    def test_the_page_hears_of_everything_that_is_learned(self):
        told = []
        self.mind = self.module.Mind(self.call, self.atlas, notify=lambda: told.append(1))
        self.mind.keep("They live in Hamburg")
        self.assertEqual(len(told), 1)
        self.answers = [dict(matter="home", which="They live in Hamburg"), dict(relation="the same")]
        self.mind.keep("Hamburg is their home")
        self.mind.keep("Fix the door", "open")
        self.answers = [dict(thing="the door")]
        self.mind.keep("The door is fixed", "finished", proof="the door works now")
        self.assertEqual(len(told), 4)
        with self.assertRaises(TypeError):        # a callback in the wrong place is an error and no silence
            self.module.Mind(self.call, self.atlas, lambda: None, lambda: None)

    def test_what_was_only_seen_does_not_overrule_what_was_said(self):
        self.mind.keep("They live in Hamburg", source="told")
        self.answers = [dict(matter="home", which="They live in Hamburg"), dict(relation="changed")]
        self.mind.keep("They live in Berlin", source="seen")
        self.assertEqual((self.bodies(), self.bodies("doubt")), (["They live in Hamburg"], ["They live in Berlin"]))

    def projects(self, *names):
        return [self.call("project", name=n, source="told")["id"] for n in names]

    def task(self, body, project=0):
        return self.call("save", kind="open", body=body, source="talk", sure=.8, project=project)["id"]

    def states(self):
        return {(r["body"], r["project"]): r["state"] for r in self.mind.memories(all=True)}

    def test_two_projects_with_the_same_parts_are_never_mixed_up(self):
        a, b = self.projects("Vokino", "SnapEgg")
        for p in (a, b):
            self.task("Fix the inventory", p)
        self.answers = [dict(thing="the inventory")]
        self.assertEqual(self.mind.keep("The inventory of SnapEgg works", "finished", project=b, proof="the inventory in snapegg works"), "finished")
        self.assertEqual(self.states(), {("Fix the inventory", a): "", ("Fix the inventory", b): "done"})
        self.task("Draw the inventory icon", b)
        self.answers = [dict(thing="the inventory")]       # which one? Then he does not guess
        self.assertEqual(self.mind.keep("The inventory works", "finished", proof="the inventory works now"), "unclear")
        self.assertEqual(self.states()[("Fix the inventory", a)], "")
        self.assertEqual(self.bodies("doubt"), ["The inventory works"])
        open_ones = [r for r in self.mind.memories() if r["kind"] == "open"]
        self.assertEqual({r["project"] for r in self.mind.can_mean("The inventory works", open_ones)}, {a, b})       # the page offers both
        # A decision for one project is not even shown to the model beside the one of the other.
        self.call("save", kind="decision", body="We use Postgres", source="talk", sure=.8, project=a)
        self.assertEqual(self.mind.keep("We use SQLite", "decision", project=b), "kept")
        self.assertEqual(self.answers, [])
        self.assertIn("We use Postgres", self.bodies())

    def test_the_states_of_a_task(self):
        self.task("Paint the door")
        for kind, state in (("paused", "paused"), ("resumed", ""), ("waiting", "waiting"), ("dropped", "dropped")):
            self.answers = [dict(thing="the door")]
            self.assertEqual(self.mind.keep("The door", kind, proof=f"the door, {kind}"), kind)
            self.assertEqual(self.states()[("Paint the door", 0)], state, kind)
        self.answers = [dict(thing="the roof")]
        self.assertEqual(self.mind.keep("The roof of it", "dropped", proof="forget the roof"), "")       # nothing that could be given up

    def test_rest_is_not_the_end(self):
        old, done = self.task("Translate the app"), self.task("Write the page")
        self.call("mend", id=done, how="done")
        with patch.object(self.module.time, "time", lambda at=time.time() + 50 * 86400: at):
            self.mind.rest()
        self.assertEqual(self.states(), {("Translate the app", 0): "paused", ("Write the page", 0): "done"})
        self.assertEqual([r["body"] for r in self.mind.memories()], ["Translate the app"])       # still on the list
        with patch.object(self.module.time, "time", lambda at=time.time() + 400 * 86400: at):
            self.mind.rest()
        self.assertEqual(self.states(), {("Translate the app", 0): "paused", ("Write the page", 0): "archived"})
        self.call("mend", id=old, how="again")
        self.assertEqual(self.states()[("Translate the app", 0)], "")
        self.call("save", kind="learned", body="They have an exam", until=int(time.time()) - 5)
        self.mind.memories()
        self.assertEqual(self.bodies("over"), ["They have an exam"])

    def test_the_project_in_front_comes_to_an_end(self):
        a, = self.projects("Vokino")
        now = [time.time()]
        look = lambda app, title, minutes: [(now.__setitem__(0, now[0] + 15), self.mind.observe(dict(app=app, title=title))) for _ in range(minutes * 4)]
        with patch.object(self.module.time, "time", lambda: now[0]):
            look("chrome", "Vokino - Google Chrome", 4)
            self.assertEqual(self.mind.now, a)
            look("chrome", "Ten goals - YouTube", 8)
            self.assertEqual(self.mind.now, a)        # a short break is no change
            look("chrome", "Ten goals - YouTube", 6)
            self.assertEqual(self.mind.now, 0)        # the same browser, and still he is no longer on it
            self.assertEqual([p["id"] for p in self.mind.recent()], [a])
            look("chrome", "Vokino - Google Chrome", 4)
            now[0] += 3600      # the PC slept, and nobody looked meanwhile
            self.assertEqual(self.mind.now, 0)

    def test_a_manner_grows_and_their_own_word_stands_above_it(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.execute("create table messages(role,body,chat)")
        for n in range(20):
            db.execute("insert into messages values('user',?,'c')", (f"message {n}",))
        self.mind.chats = lambda: type("C", (), dict(rows=lambda s, q, *a: db.execute(q, a).fetchall()))()
        seen = lambda rule, clear="clearly": dict(shows=[1, 2], they="x", rule=rule, how_clear=clear)
        self.answers = [seen("Answer in one short sentence"), seen("Join in when they joke")]
        self.assertEqual(self.mind.fit_in(["length", "humour"]), 2)
        self.answers = [seen("Answer in one short sentence"), seen("", "not at all")]
        self.mind.fit_in(["length", "humour"])
        sure = {r["chat"]: round(r["sure"], 2) for r in self.mind.memories()}
        self.assertEqual(sure, {"aspect length": .75, "aspect humour": .4})       # one grows, one fades
        self.answers = [dict(they_are="separate"), dict(they_are="opposite"), dict(they_are="opposite")]      # the newest entry is asked about first
        self.mind.keep("Explain everything at length", "manner", "told")
        self.assertEqual(sorted(self.bodies()), ["Explain everything at length", "Join in when they joke"])

    def test_only_what_was_really_said_is_kept(self):
        self.answers = [dict(m1="fact", m2="order"), dict(body="They have 3 dogs"), dict(m1="fact"), dict(body="They have a dog called Rex"), dict(name=""), dict(holds="for good")]
        self.assertEqual(self.mind.reflect(["I have dogs", "open chrome"]), 0)      # three were never mentioned
        self.assertEqual(self.mind.reflect(["I moved house"]), 1)
        self.assertEqual(self.bodies(), ["I moved house"])      # Rex only stands in the question, so their own words are taken
        self.assertEqual(self.answers, [])

    def test_a_damaged_index_is_made_again(self):
        top = self.folder / "files"
        top.mkdir()
        (top / "taxes.txt").write_text("x", encoding="utf8")
        self.atlas.allow([top])
        self.atlas.proc.kill()
        self.atlas.proc.wait(5)
        for f in self.folder.glob("a.sqlite*"):
            if f.suffix != ".folders":
                f.write_bytes(b"no database at all" * 400) if f.name == "a.sqlite" else f.unlink()
        self.assertEqual(self.atlas.ask("state")["error"], "")       # opened anew instead of failing for ever

    def test_sixty_days_and_a_working_day(self):
        done = subprocess.run([sys.executable, "-X", "utf8", Path(__file__).parents[2] / "tools/long_run.py", BUILT], capture_output=True, text=True, encoding="utf8", timeout=90)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-800:])

    def test_projects_are_one_under_every_spelling(self):
        same = self.module.same_name
        egg = dict(name="SnapEgg", about="Snap an Egg. A game about eggs")
        self.assertTrue(same("Snap an Egg", egg) and same("snapegg", egg))
        self.assertFalse(same("Egg", egg) or same("Max", egg) or same("", egg))

    def test_the_index_follows_the_folder(self):
        top = self.folder / "files"
        (top / "node_modules").mkdir(parents=True)
        (top / "taxes 2026.txt").write_text("what the office wants", encoding="utf8")
        (top / "passwords.txt").write_text("hunter2", encoding="utf8")
        (top / "node_modules/x.js").write_text("taxes", encoding="utf8")
        self.atlas.allow([top])
        for _ in range(80):
            time.sleep(.1)
            state = self.atlas.ask("state")
            if state["files"] and not state["left"] and not state["busy"]:
                break
        self.assertEqual([f["name"] for f in self.atlas.search(["taxes"])], ["taxes 2026.txt"])
        self.assertEqual([f["name"] for f in self.atlas.search(["office"])], ["taxes 2026.txt"])
        self.assertEqual(self.atlas.search(["hunter2"]), [])       # such a file is known by name only
        shape = self.atlas.ask("map", hits=[f["id"] for f in self.atlas.search(["taxes"])], wide=2)
        self.assertEqual(len(base64.b64decode(shape["points"])), 12000 * 7)
        self.atlas.allow([])
        self.assertEqual(self.atlas.ask("state")["files"], 0)

    def test_old_memories_survive_the_new_version(self):
        import sqlite3
        db = sqlite3.connect(self.folder / "old.sqlite")
        db.executescript("CREATE TABLE journal(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,body TEXT,at INTEGER); INSERT INTO journal(kind,body,at) VALUES('note','They like tea',5),('learned','They own a boat',6);")
        db.close()
        out = subprocess.run([BUILT / "brain.exe", self.folder / "old.sqlite"], input=json.dumps(dict(op="memories")) + "\n", capture_output=True, text=True, encoding="utf8", timeout=10).stdout
        self.assertEqual([(r["body"], r["source"], r["sure"]) for r in json.loads(out)["memories"]], [("They own a boat", "talk", .8), ("They like tea", "told", 1)])

class Names(unittest.TestCase):
    def setUp(self):
        import called
        self.called = called
        folder = Path(tempfile.mkdtemp())
        for name, value in (("FILE", folder / "names.json"), ("write", lambda *a: None), ("line", lambda text: " ".join(text) + " @X")):
            p = patch.object(called, name, value)
            p.start()
            self.addCleanup(p.stop)
        called.spelled.cache_clear()
        self.addCleanup(called.spelled.cache_clear)

    def test_his_own_name_counts_anywhere_others_only_when_he_is_called(self):
        C = self.called
        self.assertTrue(C.addressed("can you, Jarvis, stop") and C.addressed("джарвис стоп") and C.addressed("Jarvice, stop"))
        C.store([*C.load(), dict(text="Friday", on=True, also=[]), dict(text="Hey Alfred", on=True, also=["hey elfred"])])
        for text, want in (("Friday, play something", True), ("see you on Friday", False), ("what is the time, Friday", True), ("Hey Alfred, stop", True), ("hey elfred stop", True), ("Alfred is a name", False)):
            self.assertEqual(C.addressed(text), want, text)

    def test_a_name_has_to_be_heard(self):
        C = self.called
        with self.assertRaises(Problem):
            C.add("Hey Alfred", lambda t: dict(heard=2, of=8, wrong=0, sounds=[]), None)
        rows = C.add("Hey Alfred", lambda t: dict(heard=7, of=8, wrong=0, sounds=["", ""]), lambda wav: ("Hey Elfred.", ""))
        self.assertEqual((rows[-1]["text"], rows[-1]["also"]), ("Hey Alfred", ["hey elfred"]))
        for bad in ("Jarvis", "one two three four", "R2D2", "Bo"):
            with self.assertRaises(Problem):
                C.fitting(bad)
        C.choose("Jarvis", False)
        with self.assertRaises(Problem):        # one name has to stay
            C.choose("Hey Alfred", False)
        self.assertEqual([r["text"] for r in C.drop("Hey Alfred") if r["on"]], ["Jarvis"])


class Screens(unittest.TestCase):
    def test_screens_have_names_and_windows_a_screen(self):
        import monitors
        rows = monitors.named([dict(left=1920, top=0, right=3840, bottom=1080, main=False), dict(left=0, top=0, right=1920, bottom=1080, main=True)])
        self.assertEqual([m["name"] for m in rows], ["left screen (main)", "right screen"])
        self.assertEqual(monitors.of((1800, 100, 2900, 900), rows)["name"], "right screen")
        self.assertIsNone(monitors.of((9000, 0, 9100, 50), rows))

    def test_a_note_never_covers_what_it_points_at(self):
        import overlay
        from PySide6.QtCore import QRectF
        room = QRectF(0, 0, 1000, 600)
        for box in (QRectF(0, 0, 80, 30), QRectF(900, 560, 90, 30), QRectF(460, 280, 60, 30), QRectF(0, 300, 1000, 20)):
            note = overlay.beside(box, (240, 60), room)
            self.assertTrue(room.contains(note) and not note.intersects(box), box)

    def test_programs_to_keep_out_of(self):
        import monitors
        with patch.object(monitors, "FILE", Path(tempfile.mkdtemp()) / "private.json"):
            monitors.hide("Discord", "discord.exe")
            self.assertTrue(monitors.excluded(None, "discord"))
            self.assertFalse(monitors.excluded(None, "Steam"))
            monitors.hide("Discord", on=False)
            self.assertFalse(monitors.excluded(None, "Discord"))

    def test_what_is_new_and_what_was_really_there(self):
        import eyes
        self.assertEqual(eyes.key("12:04 Download 45%"), eyes.key("12:05 Download 46%"))
        self.assertTrue(eyes.quoted("Build failed", ["Output", "build FAILED with 2 errors"]))
        self.assertFalse(eyes.quoted("Disk full", ["Build failed"]) or eyes.quoted("", ["x"]))

    def test_a_guide_marks_what_was_read_and_ends(self):
        import guide
        import reading
        items = [reading.Item("menu", "File", 30, 15, 40, 20), reading.Item("button", "Export", 200, 300, 90, 30)]
        steps = [dict(action="click", n=1, thing="", say="Click File."), dict(action="click", n=2, thing="", say="Click Export."), dict(action="finished", n=0, thing="", say="It is exported.")]
        shown, ended, done = [], [], threading.Event()

        def show(marks, handle, text, count, busy):
            shown.append((marks[0]["box"], text, count))
            threading.Timer(.4, lambda: g.went()).start()
        g = guide.Guide(lambda h: (items, None, (10, 10), None), None, show, lambda t: None, lambda *a: (ended.append(a), done.set()))
        with patch.object(guide.screen, "front", lambda: (1, "App")), patch.object(guide.screen, "settle", lambda *a: None), patch.object(guide.sight, "private", lambda *a: False), \
             patch.object(guide.screen, "picture", lambda h: (None, (0, 0))), patch.object(guide.screen, "fingerprint", lambda i: bytes(10)), patch.object(guide, "see", lambda *a, **k: steps.pop(0)):
            g.start("export it", 1, "App")
            self.assertTrue(done.wait(8))
        self.assertEqual(shown, [((20, 15, 40, 20), "Click File.", 1), ((165, 295, 90, 30), "Click Export.", 2)])
        self.assertEqual((ended[0][0], ended[0][2]), ("finished", ["Click File.", "Click Export."]))
        self.assertFalse(g.active())


if __name__ == "__main__":
    unittest.main()
