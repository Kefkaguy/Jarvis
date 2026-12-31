"""Offline desktop checks. No account, microphone, media, or loaded language model needed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import accounts
import assistant
import conversation
import file_search
import library
import picker
import presence
import voice


class Pronunciation(unittest.TestCase):
    def test_sir_has_one_audible_r_even_before_a_pause(self):
        tokenizer = Mock()
        tokenizer.phonemize.return_value = "sˌɜːɹ ɪz hˈiə. jˈɛs, sˌɜː!"
        text = "Sir is here. Yes, SIR!"
        self.assertEqual(voice.english_phonemes(text, tokenizer), "sˌɜːɹ ɪz hˈiə. jˈɛs, sˌɜːɹ!")
        tokenizer.phonemize.assert_called_once_with(text, lang="en-gb")

    def test_similar_sounds_and_longer_words_stay_intact(self):
        tokenizer = Mock()
        tokenizer.phonemize.return_value = "sˈɜːv ðə sˈaɪɹən, sˌɜː."
        self.assertEqual(voice.english_phonemes("Serve the siren, sir.", tokenizer),
                         "sˈɜːv ðə sˈaɪɹən, sˌɜːɹ.")
        tokenizer.phonemize.return_value = "sˌɜː"
        self.assertEqual(voice.english_phonemes("Sur", tokenizer), "sˌɜː")


class Temporary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)


class Search(Temporary):
    def test_files_folders_and_location(self):
        here = self.base / "Projects" / "Мастер"
        here.mkdir(parents=True)
        item = here / "Farside.exe"
        item.touch()
        other = self.base / "Farside"
        other.mkdir()
        def find(name, kind):
            return file_search.search(name, kind, bases=[self.base, here])
        self.assertEqual(find("FARSIDE", "file").paths, [str(item)])
        self.assertEqual(find("farside", "folder").paths, [str(other)])
        self.assertEqual(set(find("Farside", "location").paths), {str(other), str(here)})
        self.assertEqual(find("мастер", "either").paths, [str(here)])
        near = find("Farsde", "folder")
        self.assertFalse(near.exact)
        self.assertEqual(near.paths[0], str(other))
        self.assertIn("closest", near.reply(False))
        self.assertFalse(find("xyzzx", "file").paths)

    def test_cancel_and_limit(self):
        for kwargs in ({"active": lambda: False}, {"seconds": 0}):
            result = file_search.search("text", bases=[self.base], **kwargs)
            self.assertTrue(result.limited)
            self.assertIn("partial", result.describe())

    def test_clipboard_needs_one_exact_result(self):
        from desktop import App
        view = SimpleNamespace(path_version=0, copy_location=Mock(return_value=True), surface=Mock())
        for names, exact in [(["near"], 0), (["one", "two"], 2), ([], 0)]:
            self.assertFalse(App.show_locations(view, file_search.Matches(names, exact, False), True))
        view.copy_location.assert_not_called()
        self.assertTrue(App.show_locations(view, file_search.Matches(["only"], 1, False), True))
        view.copy_location.assert_called_once_with(1)

    def test_browsing_does_not_expand_write_authority(self):
        import pc
        folder = self.base / ".hidden"
        folder.mkdir()
        self.assertEqual(pc.place(str(folder), browse=True), folder.resolve())
        with self.assertRaises(ValueError):
            pc.place(str(folder))


class Activity(unittest.TestCase):
    def test_recency_busy_and_idle(self):
        state = presence.Presence()
        start = state.last
        state.next_at = 1
        for n in range(1, 15):
            state.tick("Editor" if n < 14 else "Designer", 0, True, False, start + n * 15)
        self.assertEqual(state.context()["recent_focus"], ["Designer", "Editor"])
        self.assertFalse(state.due(False, start + 210))
        self.assertTrue(state.due(True, start + 210))
        state.generating = True
        self.assertFalse(state.due(True, start + 210))
        state.postpone("Offer")
        self.assertFalse(state.due(True, start + 225))
        state.tick("Editor", 0, True, True, start + 225)
        self.assertFalse(state.due(False, start + 225))
        self.assertTrue(state.due(False, start + 630))
        state.tick("", 190, True, False, start + 240)
        self.assertEqual(state.context()["recent_focus"], [])
        self.assertFalse(state.pending_break)
        self.assertEqual(state.minutes, 0)

    def test_planner_uses_observations_without_saving_inferences(self):
        brain = object.__new__(assistant.Brain)
        brain.call = Mock(return_value=dict(name="", notes=[], activity="", family=False, known_activities=[]))
        answer = dict(action="locate", name="Farside", kind="location", copy=True, reply="")
        with patch.object(conversation, "turn", return_value=json.dumps(answer)) as turn:
            plan = brain.decide("Where does Farside live?", [], None, False, lambda: True,
                                state=dict(open_apps=["Drawing", "Editor"], recent_focus=["Drawing"]))
            self.assertEqual(turn.call_args.args[1]["recent_focus"], ["Drawing"])
            self.assertEqual(plan["kind"], "location")
            self.assertTrue(plan["copy"])
            brain.call.assert_called_once_with("context", learn=False)

    def test_nudge_only_has_speech_schema(self):
        brain = object.__new__(assistant.Brain)
        brain.call = Mock(return_value=dict(activity="drawing"))
        with patch.object(conversation, "turn", return_value='{"action":"talk","reply":""}') as turn:
            self.assertEqual(brain.offer(dict(open_apps=["Editor"]), True, "", "English"), "")
            self.assertTrue(turn.call_args.args[1]["break_due"])
            self.assertEqual(turn.call_args.args[2]["properties"]["action"]["const"], "talk")
            self.assertTrue(turn.call_args.kwargs["passive"])

    def test_opening_the_browser_is_not_a_search_for_it(self):
        import agent
        work = agent.Agent()
        with patch.object(agent.pc, "start_menu", return_value={"Google Chrome": "x"}), \
             patch.object(agent.pc, "open_app") as program, \
             patch.object(agent.chrome, "open_chrome", return_value="Chrome is open") as opened:
            work.open_now("", "", "chrome", "can you open chrome", "Done, sir.")
            work.open_now("Chrome", "", "", "open chrome", "Done, sir.")
            work.open_now("", "", "mechanical keyboards", "google mechanical keyboards", "Done, sir.")
            work.open_now("", "", "chrome.google.com", "open the chrome web store", "Done, sir.")
        self.assertEqual([c.args[1] for c in opened.call_args_list], ["mechanical keyboards", "chrome.google.com"])
        self.assertEqual([c.args[0] for c in program.call_args_list], ["Google Chrome", "Google Chrome"])

    def test_typed_orders_need_no_voice_service(self):
        from desktop import App
        host = Mock(api=None, joins="", turn=1, locations=[], level=5, user_paused=False)
        host.chat_available.return_value = True
        host.presence.context.return_value = {}
        with patch("desktop.playlists.looks_like", return_value=False):
            App.heard(host, "open chrome", typed=True)
            host.job.assert_called_once()
            host.job.reset_mock()
            App.heard(host, "open chrome", spoken=True)
            host.job.assert_not_called()

    def test_a_slow_voice_service_is_waited_for(self):
        """The first start after an installation can take longer than any single reply is given."""
        import desktop
        import requests
        paths = Mock(json=lambda: {"paths": {"/v1/assistant/speak": {}}})
        session = Mock(headers={})
        session.get.side_effect = [requests.ReadTimeout(), requests.ConnectionError(), Mock(), requests.ReadTimeout(), Mock(), paths]
        session.post.side_effect = requests.ReadTimeout()
        host = SimpleNamespace(api_process=Mock(poll=lambda: None))
        with patch.object(desktop.requests, "Session", return_value=session), patch.object(desktop.time, "sleep"), \
             patch.dict("os.environ", DJK_API_TOKEN="x" * 30), patch.object(desktop.subprocess, "Popen") as started:
            self.assertIs(desktop.App.start_api(host), session)
            started.assert_not_called()     # one is already on its way

    def test_changed_turn_discards_offer(self):
        from desktop import App
        state = presence.Presence()
        state.quiet_since -= 200
        host = SimpleNamespace(turn=1, presence=state, so_far=list, opener=None, say=Mock(), enabled=lambda key: True,
                               can_offer=lambda: True, job=Mock())
        App.offer(host, {})
        host.turn += 1
        host.job.call_args.args[1]("A question")
        host.say.assert_not_called()
        self.assertIsNone(host.opener)
        self.assertFalse(state.generating)


class Memory(Temporary):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(conversation.localai, "CHOICE", self.base / "model.json"))
        self.enterContext(patch.object(conversation.localai, "HOME", self.base))
        (self.base / conversation.localai.MODEL).touch()

    def test_server_arguments_rebalance_after_idle(self):
        model = dict(layers=32, size=5500 * 2**20, path="local.gguf", eyes="", experts=0)
        online = Mock(ok=True)
        online.json.return_value = dict(data=[dict(id="front")])
        offline = conversation.requests.ConnectionError
        proc = Mock(pid=1234)
        proc.poll.return_value = None
        with patch.object(conversation, "HOME", self.base), patch.object(conversation, "process_birth", return_value=77), \
                patch.object(conversation.localai, "current", return_value=model), \
                patch.object(conversation, "free_vram", return_value=13000), \
                patch.object(conversation.local, "get", side_effect=[offline, offline, online] * 3), \
                patch.object(conversation.subprocess, "Popen", return_value=proc) as launch, \
                patch.object(conversation, "stop_server") as stop, patch.object(conversation.time, "sleep"):
            for idle, expected in [(False, 33), (True, 16), (False, 33)]:
                conversation.boot(idle=idle)
                args = launch.call_args.args[0]
                self.assertEqual(args[args.index("-ngl") + 1], str(expected))
                self.assertNotIn("--sleep-idle-seconds", args)
                self.assertEqual(conversation.placement()["idle"], idle)
            self.assertEqual(stop.call_count, 2)

    def test_placement_and_serialization(self):
        model = dict(layers=32, size=5500 * 2**20, eyes="eyes")
        with patch.object(conversation, "free_vram", return_value=14000):
            self.assertEqual(conversation.layers_that_fit(model), 33)
            self.assertEqual(conversation.layers_that_fit(model, True), 16)
        with patch.object(conversation, "free_vram", return_value=4000):
            self.assertLess(conversation.layers_that_fit(model, True), 16)
        with patch.object(conversation, "HOME", self.base), patch.object(conversation, "boot") as boot, \
                patch.object(conversation.localai, "current", return_value=model):
            note = dict(pid=os.getpid(), birth=conversation.process_birth(os.getpid()), layers=33, idle=False)
            (self.base / "front.json").write_text(json.dumps(note))
            with conversation.session():
                conversation.idle_split()
            conversation.idle_split()
            boot.assert_not_called()
            then = time.time() - 601
            os.utime(self.base / "front.used", (then, then))
            conversation.idle_split()
            boot.assert_called_once_with(idle=True)

    def test_rust_usual_and_explicit_preference(self):
        exe = assistant.HOME.parent / "target/release/brain.exe"
        if not exe.exists():
            self.skipTest("Build the Rust brain first")
        calls = [dict(op="plan", learn=True, intent=dict(action=action, activity="art", topic=topic))
                 for action, topic in (("usual", ""), ("preference", "jazz"), ("usual", ""))]
        data = "".join(json.dumps(c) + "\n" for c in calls)
        out = subprocess.run([exe, self.base / "test.sqlite"], input=data, capture_output=True,
                             check=True, text=True, encoding="utf8", timeout=5)
        first, _, last = map(json.loads, out.stdout.splitlines())
        self.assertTrue(first["usual"])
        self.assertFalse(last["usual"])
        self.assertEqual(last["topic"], "jazz")


class Services(unittest.TestCase):
    def test_oauth_loopback_state_and_pkce(self):
        import base64
        import hashlib
        import threading
        import urllib.request
        from urllib.parse import urlsplit, parse_qs
        observed = {}
        def browser(url):
            query = parse_qs(urlsplit(url).query)
            self.assertNotIn("client_secret", query)
            observed.update(query)
            def respond():
                callback = query["redirect_uri"][0]
                for state in ("wrong", query["state"][0]):
                    try:
                        with urllib.request.urlopen(callback + "?state=" + state + "&code=" + state, timeout=2) as r:
                            observed["response"] = r.read()
                    except urllib.error.HTTPError as e:
                        observed["rejected"] = e.code
            threading.Thread(target=respond, daemon=True).start()
            return True
        response = Mock(status_code=200)
        response.json.return_value = dict(access_token="fixture")
        started = time.monotonic()
        with patch.object(accounts.webbrowser, "open", side_effect=browser), \
                patch.object(accounts.requests, "post", return_value=response) as post:
            token = accounts.authorize(accounts.YOUTUBE, dict(client_id="desktop", client_secret="fixture"),
                                       lambda: time.monotonic() > started + 4)
        self.assertEqual(token, "fixture")
        self.assertEqual(observed["rejected"], 400)
        data = post.call_args.kwargs["data"]
        self.assertEqual(data["code"], observed["state"][0])
        digest = hashlib.sha256(data["code_verifier"].encode()).digest()
        self.assertEqual(observed["code_challenge"][0], base64.urlsafe_b64encode(digest).decode().rstrip("="))

    def test_spotify_credits_and_pagination(self):
        song = dict(id="one", name="Tune", artists=[dict(name="Voice")])
        def get(path, **q):
            if path == "me":
                return dict(id="u")
            if path == "me/tracks":
                return dict(items=[dict(track=song)], next="more" if not q["offset"] else None)
            if path == "me/playlists":
                return dict(items=[dict(id="a", name="List", owner=dict(id="u")),
                                   dict(id="b", name="Other", owner=dict(id="v"))])
            if path == "playlists/a/items":
                return dict(items=[dict(item=song), dict(track=None)])
            if path == "me/albums":
                return dict(items=[dict(album=dict(name="Album", tracks=dict(items=[dict(song, id="two")])) )])
            self.fail(path)
        listing = accounts.Listing(accounts.SPOTIFY)
        accounts.spotify(get, listing)
        self.assertEqual(len(listing.rows), 2)
        self.assertEqual(listing.rows["one"]["groups"], ["Liked Songs", "List"])
        self.assertEqual(listing.transferable, {"one"})
        self.assertEqual(listing.missed, 1)

    def test_youtube_music_and_unavailable(self):
        def get(path, **q):
            if path == "playlists":
                return dict(items=[dict(id="a", snippet=dict(title="List"))])
            if path == "playlistItems":
                return dict(items=[dict(contentDetails=dict(videoId=k)) for k in ("1", "2", "3")])
            if path == "videos":
                if "myRating" in q:
                    if "pageToken" not in q:
                        return dict(items=[], nextPageToken="again")
                    key, group = "1", "10"
                else:
                    self.assertEqual(q["id"], "2,3")
                    key, group = "2", "20"
                return dict(items=[dict(id=key, snippet=dict(title="Title", channelTitle="Channel", categoryId=group))])
            self.fail(path)
        listing = accounts.Listing(accounts.YOUTUBE)
        accounts.youtube(get, listing)
        self.assertTrue(listing.rows["1"]["music"])
        self.assertFalse(listing.rows["2"]["music"])
        self.assertEqual(listing.rows["1"]["groups"], ["Liked videos", "List"])
        self.assertEqual(listing.missed, 1)
        self.assertFalse(listing.transferable)

    def test_bad_oauth_configuration(self):
        with self.assertRaises(ValueError):
            accounts.credentials(accounts.SPOTIFY, "bad")
        with self.assertRaises(ValueError):
            accounts.credentials(accounts.YOUTUBE, "missing.config")


class Taste(Temporary):
    def test_exports_private_scoped_repeatable(self):
        path = self.base / "history.json"
        play = dict(master_metadata_album_artist_name="Muse", master_metadata_track_name="Track", ms_played=90000)
        path.write_text(json.dumps([play, play, dict(artistName="Other", trackName="Short", msPlayed=34),
                                    dict(title="Watched Jam", subtitles=[dict(name="Band - Topic")]),
                                    dict(title="Watched News", subtitles=[dict(name="Channel")])]))
        csv = self.base / "my.csv"
        csv.write_text("Artist,Title\nGroup,Song\n")
        with patch.object(library, "HOME", self.base):
            self.assertEqual(library.import_exports([path]), (3, 0))
            self.assertEqual(library.artist_weights("me", ""), {})
            self.assertEqual(library.import_exports([path, csv], "me"), (1, 3))
            self.assertEqual(library.import_exports([path, csv], "me"), (0, 0))
            self.assertFalse(library.favorites_from_history("them"))
            self.assertEqual(library.favorites_from_history("me")[0]["plays"], 2)
            weights = library.artist_weights("me", "")
            self.assertGreater(weights["muse"], weights["band"])
            self.assertNotIn("other", weights)
            library.remember("me", dict(id="v", artist="Muse", title="Track"), -1)
            self.assertNotIn("Muse", [t["artist"] for t in library.favorites_from_history("me")])
            library.clear_learning("me")
            self.assertFalse(library.artist_weights("me", ""))
            self.assertEqual(len(library.imported()), 4)

    def test_usual_respects_learning_switch(self):
        plan = dict(topic="music", context="", usual=True, direct=dict(song="", artist="", game="", similar=False))
        row = dict(id="a", title="Track", channel="Band")
        with patch.object(library, "HOME", self.base), patch.object(picker, "find_song", return_value=row) as song, \
                patch.object(picker, "find_mood", return_value=row):
            csv = self.base / "my.csv"
            csv.write_text("Artist,Title\nBand,Track\n")
            library.import_exports([csv], "me")
            picker.desktop_pick(plan, "me", [], False)
            song.assert_not_called()
            self.assertEqual(picker.desktop_pick(plan, "me", [], True)["source"], "History")


if __name__ == "__main__":
    unittest.main()
