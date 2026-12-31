"""Conversations, backups and the bridge, with a pretend model and throwaway folders."""
from pathlib import Path
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import chats
import conversation
import localai
import rpc
import updates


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
        yield b"data: " + json.dumps(dict(choices=[], timings=dict(predicted_n=3, predicted_per_second=50, prompt_ms=80))).encode()
        yield b"data: [DONE]"


class Conversations(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        for target, name, value in ((chats, "HOME", self.root), (chats, "DB", self.root / "c.sqlite"),
                                    (localai, "enabled", lambda: True), (localai, "current", lambda: dict(name="test", eyes="")),
                                    (conversation, "session", nullcontext), (conversation, "boot", dict)):
            self.enterContext(patch.object(target, name, value))
        self.events, self.deeds, self.finished = [], [], threading.Event()
        self.chats = chats.Chats(self.heard, lambda text, chat: self.deeds.append(text), lambda: dict(name="Ero", notes=["likes tea"]))
        self.addCleanup(self.chats.close)

    def heard(self, kind, data):
        self.events.append(data)
        if data["kind"] == "done":
            self.finished.set()

    def say(self, text, words=("Good ", "evening."), wait=0, deed=False, **more):
        self.finished.clear()
        with patch.object(conversation.local, "post", lambda *a, **k: self.sent.append(k["json"]) or Answer(words, wait)), \
             patch.object(conversation, "turn", lambda *a, **k: json.dumps(dict(deed=deed))):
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


if __name__ == "__main__":
    unittest.main()
