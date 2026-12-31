"""Hearing a possible match in the window before picking it."""
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tests.test_api import Api as _Api
from thedownloader import hearing

ONE, TWO = "aaaaaaaaaa1", "aaaaaaaaaa2"


class Listening(_Api):
    locals().update({name: None for name in dir(_Api) if name.startswith("test")})  # its own checks run where they are

    def setUp(self):
        super().setUp()
        self.temp = self.folder / "temp"
        self.temp.mkdir()
        patch = mock.patch.object(tempfile, "tempdir", str(self.temp))
        patch.start()
        self.addCleanup(patch.stop)
        self.youtube.content = lambda item: f"sound of {item.source_id}"

    def hear(self, match_id):
        return self.call("POST", "/api/hear", {"video_id": match_id})

    def sound(self, match_id, token="secret", **headers):
        request = urllib.request.Request(f"{self.address}/api/hear/sound?id={match_id}&token={token}", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, answer.read().decode(), answer.headers["Content-Type"]
        except urllib.error.HTTPError as exc:
            return exc.code, "", ""

    def test_heard_and_gone_again(self):
        self.assertEqual(self.hear(ONE), (200, {"ready": True}))
        self.assertEqual(self.sound(ONE), (200, f"sound of {ONE}", "audio/ogg"))
        self.assertEqual(self.sound(ONE, Range="bytes=9-")[:2], (206, ONE))  # this is how the player jumps
        self.assertEqual(self.sound(ONE, token="wrong")[0], 401)
        self.assertEqual(self.sound(TWO)[0], 404)  # only what was fetched to be heard
        self.hear(ONE)
        self.assertEqual(len(self.youtube.asked), 1)  # fetched once, heard as often as wanted
        self.assertEqual(self.call("GET", "/api/queue")[1], [])  # it is no download
        self.assertEqual(self.call("POST", "/api/hear/stop")[0], 200)
        self.assertEqual((self.sound(ONE)[0], list(self.temp.iterdir())), (404, []))

    def test_only_the_newest_wish_counts(self):
        self.youtube.seconds = 3
        answers = {}
        first = threading.Thread(target=lambda: answers.update(one=self.hear(ONE)))
        first.start()
        self.until(lambda: self.youtube.asked)
        self.youtube.seconds = 0
        self.assertEqual(self.hear(TWO)[1], {"ready": True})
        first.join(5)
        self.assertEqual(answers["one"], (200, {"ready": False}))
        self.assertEqual((self.sound(ONE)[0], self.sound(TWO)[0]), (404, 200))

    def test_closed_while_it_was_coming(self):
        self.youtube.seconds = 3
        answers = {}
        first = threading.Thread(target=lambda: answers.update(one=self.hear(ONE)))
        first.start()
        self.until(lambda: self.youtube.asked)
        self.call("POST", "/api/hear/stop")
        first.join(5)
        self.assertEqual((answers["one"][1], list(self.temp.iterdir())), ({"ready": False}, []))

    def test_trouble_is_said(self):
        self.youtube.answer = lambda item: "This video is private."
        self.assertEqual(self.hear(ONE), (422, {"detail": "This video is private."}))
        for wrong in ("", "../x", "https://example.com/a/b", 5, None):
            self.assertEqual(self.hear(wrong)[0], 422, wrong)
        self.assertEqual(self.youtube.most_at_once, 1)

    def test_not_too_many_are_kept(self):
        for number in range(hearing.KEPT + 2):
            self.hear(f"bbbbbbbbb{number:02d}")
        self.assertEqual((self.sound("bbbbbbbbb01")[0], self.sound("bbbbbbbbb02")[0]), (404, 200))
        self.assertEqual(len(list(next(self.temp.iterdir()).iterdir())), hearing.KEPT)

    def test_leftovers_of_a_sudden_end(self):
        old, new = self.temp / "thedownloader-hearing-old", self.temp / "thedownloader-hearing-new"
        old.mkdir(), new.mkdir()
        import os
        os.utime(old, (time.time() - 200000,) * 2)
        self.hear(ONE)
        self.assertEqual((old.exists(), new.exists()), (False, True))  # the newer one may belong to another open app
