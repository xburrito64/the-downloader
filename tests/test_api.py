import json
import os
import threading
import time
import urllib.error
import urllib.request
from unittest import mock

from tests.helpers import FakeProvider, QueueCase, song
from thedownloader import config, pacing, server, spotify_auth
from thedownloader.api import AppState
from thedownloader.errors import SLOW_DOWN
from thedownloader.providers.base import Resolved
from thedownloader.store import Store


class Api(QueueCase):
    """The real local server, with a stand-in for YouTube."""

    def setUp(self):
        super().setUp()
        for name in ("APPDATA", "LOCALAPPDATA"):
            patch = mock.patch.dict(os.environ, {name: str(self.folder)})
            patch.start()
            self.addCleanup(patch.stop)
        self.youtube = FakeProvider()
        self.youtube.handles = lambda link: "youtube" in link
        self.youtube.resolve = lambda link: Resolved("playlist", "Mix", [song(n) for n in range(3)])
        self.state = AppState(self.settings, self.store, [self.youtube], "secret", self.folder / "config.json")
        self.state.queue.online = lambda: True
        sock = server.open_socket()
        self.address = f"http://127.0.0.1:{sock.getsockname()[1]}"
        engine = server.make_server(self.state)
        thread = threading.Thread(target=engine.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 8)
        self.addCleanup(server.stop, engine, self.state)
        self.until(lambda: engine.started)

    def call(self, method, path, body=None, token="secret"):
        request = urllib.request.Request(self.address + path, method=method, headers={"X-Token": token},
                                         data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_from_link_to_library(self):
        self.assertEqual(self.call("GET", "/api/queue", token="wrong")[0], 401)
        status, found = self.call("POST", "/api/resolve", {"link": "youtube.com/x"})
        self.assertEqual((status, found["count"]), (200, 3))
        added = self.call("POST", "/api/queue", {"resolve_id": found["resolve_id"], "indexes": [0, 2]})[1]
        self.assertEqual(added["queued"], 2)
        self.until(lambda: len(self.call("GET", "/api/history")[1]) == 2)
        again = self.call("POST", "/api/resolve", {"link": "youtube.com/x"})[1]
        self.assertEqual([item["already"] for item in again["items"]], ["downloaded", "", "downloaded"])
        self.assertEqual(self.call("GET", "/api/history/failed")[1], {"count": 0, "gone": 0})

    def test_waiting_and_trying_now(self):
        pacing.BLOCK_WAITS = (60, 60)
        answers = iter([SLOW_DOWN])
        self.youtube.answer = lambda item: next(answers, None)
        found = self.call("POST", "/api/resolve", {"link": "youtube.com/x"})[1]
        self.call("POST", "/api/queue", {"resolve_id": found["resolve_id"]})
        self.until(lambda: self.call("GET", "/api/queue/pace")[1]["hold"] == "slow")
        self.assertGreater(self.call("GET", "/api/queue/pace")[1]["until"], time.time())
        self.assertEqual(self.call("POST", "/api/queue/try-now")[0], 200)
        self.until(lambda: len(self.call("GET", "/api/history")[1]) == 3)

    def test_settings(self):
        self.assertTrue(self.call("GET", "/api/settings")[1]["easy_on_youtube"])
        self.assertFalse(self.call("PUT", "/api/settings", {"easy_on_youtube": False})[1]["easy_on_youtube"])
        self.assertFalse(json.loads((self.folder / "config.json").read_text())["easy_on_youtube"])
        self.assertEqual(self.call("PUT", "/api/settings", {"max_parallel_downloads": 99})[0], 422)

    def test_the_welcome_is_only_for_somebody_new(self):
        file = self.folder / "new.json"
        self.assertFalse(config.load(file).welcomed)
        config.save(config.load(file), file)
        self.assertFalse(config.load(file).welcomed, "closed half way: it comes again")
        file.write_text('{"mode": "video"}')
        self.assertTrue(config.load(file).welcomed, "somebody from before the welcome existed")
        self.assertFalse(self.call("PUT", "/api/settings", {"welcomed": False})[1]["welcomed"])

    def test_a_login_that_got_stuck_can_be_started_again(self):
        opened = []
        port = mock.patch.object(spotify_auth, "REDIRECT_PORT", 0)   # any free one, so a real login is never in the way
        port.start()
        self.addCleanup(port.stop)
        self.state.open_page = lambda address: opened.append(address) or True
        self.assertEqual(self.call("POST", "/api/spotify/dashboard")[0], 200)
        self.call("PUT", "/api/settings", {"spotify_client_id": "a" * 32})
        for count in (2, 3):
            self.assertEqual(self.call("POST", "/api/spotify/login")[1]["state"], "waiting")
            self.until(lambda: len(opened) == count)
            self.assertEqual(self.call("POST", "/api/spotify/stop")[1]["state"], "idle")
        self.assertEqual([address.split("?")[0] for address in opened],
                         [spotify_auth.DASHBOARD, *[spotify_auth.AUTHORIZE_URL] * 2])

    def test_a_file_name_has_to_tell_songs_apart(self):
        for wrong in ("{nonsense}", "{artist}", "My song", "{title} {nonsense}", " "):
            self.assertEqual(self.call("PUT", "/api/settings", {"spotify_template": wrong})[0], 422, wrong)
        for right in ("{track} - {title}", "{artist}/{album}/{title}", "{id}"):
            self.assertEqual(self.call("PUT", "/api/settings", {"spotify_template": right})[1]["spotify_template"], right)


class Library(QueueCase):
    def test_a_library_from_before_opens_as_it_was(self):
        self.store.add(song(1), "audio", "original", "best", "x", status="done", file_path="x.opus")
        self.store.close()
        again = Store(self.folder / "library.sqlite")
        self.addCleanup(again.close)
        self.assertEqual((again.health, [job.title for job in again.list(("done",))]), ("", ["Song 1"]))
