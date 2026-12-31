"""A playlist as a present: a folder of copies that works anywhere. And where a playlist's songs are, seen from its lantern."""
import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from tests.test_collection import FFMPEG, Songs
from tests.test_playlists import Living as _Living
from thedownloader import covers, presents, tagging
from thedownloader.providers.base import Item

PAGE = '<html><head><title>A present</title><script type="application/json" id="card">"the present"</script></head></html>'
PICTURE = b"\xff\xd8\xff" + b"0" * 40


def card(file: Path) -> dict:
    return json.loads(re.search(r'id="card">(.*?)</script>', file.read_text("utf-8")).group(1))


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class Giving(_Living):
    locals().update({name: None for name in dir(_Living) if name.startswith("test")})  # its own checks run where they are

    def setUp(self):
        super().setUp()
        self.state.ffmpeg_path = FFMPEG
        self.state.ui_dir = self.folder / "ui"
        self.state.ui_dir.mkdir()
        (self.state.ui_dir / "present.html").write_text(PAGE, "utf-8")
        self.opened = []
        self.state.presents.opener = self.opened.append
        for name in ("picture", "shrunk"):
            patch = mock.patch.object(covers, name, lambda *_: PICTURE)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.state.presents.close)
        self.jam = self.spotify.put("Jam", 3, 1, 2)
        self.home = self.music / "Jam [Nov 2026]"
        self.home.mkdir()
        for number in (1, 2, 3):
            file = self.home / f"Someone - Song {number}.opus"
            file.write_bytes(Songs.made)
            tagging.tag(file, Item("spotify", "", "", f"Song {number}", "Someone", album="Old", track_number=9), PICTURE)
            tagging.stamp_date(file, "2026-12-01")
        self.look()
        self.call("GET", f"/api/playlists/one?id={self.jam}")

    def wrap(self, **more) -> dict:
        status, answer = self.call("POST", "/api/present", {"id": self.jam, "to": "Mia", "from": "Joe", "message": "Hi", "paper": "night", "format": "original", **more})
        self.assertEqual(status, 200, answer)
        self.until(lambda: not self.state.presents.wrapping, 20)
        return self.state.presents.now

    def test_a_folder_that_works_anywhere(self):
        before = {file.name: file.read_bytes() for file in self.home.iterdir()}
        now = self.wrap()
        folder = Path(now["folder"])
        self.assertEqual((now["state"], folder.name, now["failed"]), ("done", "Jam for Mia", []))
        self.assertEqual(sorted(os.listdir(folder)), ["Cover.jpg", "Open me.html", "Song list.html", "Songs"])
        self.assertEqual(sorted(os.listdir(folder / "Songs")), ["01 Someone - Song 3.opus", "02 Someone - Song 1.opus", "03 Someone - Song 2.opus"])
        self.assertEqual({file.name: file.read_bytes() for file in self.home.iterdir()}, before)  # the originals are only read
        words = card(folder / "Open me.html")
        self.assertEqual([(song["title"], song["file"], song["art"]) for song in words["songs"]],
                         [("Song 3", "Songs/01 Someone - Song 3.opus", 0), ("Song 1", "Songs/02 Someone - Song 1.opus", 0), ("Song 2", "Songs/03 Someone - Song 2.opus", 0)])
        self.assertEqual((words["title"], words["to"], words["from"], words["message"], words["sheet"], len(words["art"])), ("Jam", "Mia", "Joe", "Hi", False, 1))
        self.assertTrue(card(folder / "Song list.html")["sheet"])
        from mutagen.oggopus import OggOpus
        song = OggOpus(folder / "Songs" / "01 Someone - Song 3.opus")
        self.assertEqual((song["album"], song["tracknumber"], "downloaded" in song, "comment" in song), (["Jam"], ["1"], False, False))
        self.assertNotIn(str(self.folder), (folder / "Open me.html").read_text("utf-8"))  # nothing about this PC
        # The copies are no songs of the owner's: nothing waits to be put away, nothing is there twice.
        self.assertEqual(self.call("GET", "/api/put-away")[1]["count"], 0)
        self.assertEqual({song.place for song in self.state.collection.songs("downloads")}, set())
        # The next one for the same person does not replace it.
        self.assertEqual(self.wrap()["name"], "Jam for Mia (2)")
        self.assertEqual(self.call("GET", f"/api/present?id={self.jam}")[1]["from"], "Joe")

    def test_as_mp3(self):
        folder = Path(self.wrap(format="mp3", to="")["folder"])
        self.assertEqual((folder.name, sorted(os.listdir(folder / "Songs"))[0]), ("Jam", "01 Someone - Song 3.mp3"))
        words = tagging.read(folder / "Songs" / "01 Someone - Song 3.mp3")
        self.assertEqual((words["title"], words["artist"], words["cover"]), ("Song 3", "Someone", PICTURE))

    def test_it_lies_under_the_tree_until_it_is_given(self):
        folder = Path(self.wrap()["folder"])
        given = self.call("GET", "/api/presents")[1]["presents"]
        self.assertEqual([(one["title"], one["to"], one["paper"], one["songs"]) for one in given], [("Jam", "Mia", "night", 3)])
        for what, name in (("page", "Open me.html"), ("list", "Song list.html"), ("folder", "")):
            self.assertEqual(self.call("POST", "/api/present/open", {"folder": str(folder), "what": what})[0], 200)
            self.assertEqual(self.opened[-1], folder / name)
        self.assertEqual(self.call("POST", "/api/present/open", {"folder": str(self.home), "what": "folder"})[0], 404)  # only its own
        os.rename(folder, self.folder / "stick")
        self.assertEqual(self.call("GET", "/api/presents")[1]["presents"], [])

    def test_stopped_nothing_is_left(self):
        real = tagging.retag

        def slow(*args):
            self.state.presents.stop()
            return real(*args)

        with mock.patch.object(tagging, "retag", slow):
            now = self.wrap()
        self.assertEqual((now["state"], now["problem"]), ("stopped", ""))
        self.assertEqual(os.listdir(Path(self.settings.output_dir) / "Presents"), [])

    def test_a_song_that_cannot_be_read_leaves_no_gap(self):
        real = tagging.read

        def read(path):
            if "Song 1" in path.name:
                raise OSError("locked")
            return real(path)

        with mock.patch.object(tagging, "read", read):
            now = self.wrap()
        self.assertEqual([song["title"] for song in now["failed"]], ["Someone - Song 1"])
        self.assertEqual(sorted(os.listdir(Path(now["folder"]) / "Songs")), ["01 Someone - Song 3.opus", "02 Someone - Song 2.opus"])

    def test_words_of_strangers_stay_words(self):
        page = presents.fill(PAGE, {"to": '<b>"the present"', "title": "</script><script>alert(1)</script>\u2028&"})
        self.assertEqual(page.count("<script"), 1)
        self.assertIn("<title>A present for &lt;b&gt;", page)
        self.assertEqual(json.loads(re.search(r'id="card">(.*?)</script>', page).group(1))["title"], "</script><script>alert(1)</script>\u2028&")
        for wrong in ({"to": "x" * 41}, {"message": "x" * 1001}, {"paper": "../x"}, {"format": "exe"}, {"to": 5}):
            self.assertEqual(self.call("POST", "/api/present", {"id": self.jam, **wrong})[0], 422, wrong)

    # ---- where the songs are

    def place(self) -> dict:
        return self.call("GET", f"/api/playlists/one?id={self.jam}")[1]["place"]

    def test_are_they_all_home(self):
        self.assertEqual({key: self.place()[key] for key in ("folder", "home", "waiting", "phone")}, {"folder": "Jam [Nov 2026]", "home": 3, "waiting": 0, "phone": 0})
        self.assertEqual(self.state.playlists.folder(self.jam), self.home)
        self.spotify.put("Jam", 3, 1, 2, 4, version="2")
        self.look()
        self.call("POST", "/api/playlists/get", {"ids": [self.jam]})
        self.assertTrue(self.state.queue.wait_until_idle(8))
        self.call("POST", "/api/queue/cancel-all")  # an empty queue changes nothing about it
        place = self.place()
        self.assertEqual((place["home"], place["waiting"], place["ready"], place["stuck"], place["songs"]), (3, 1, 1, 0, ["Someone - Song 4"]))
        self.assertEqual(self.look()["Jam"]["waiting"], 1)
        self.assertEqual(self.call("POST", "/api/put-away", {"folders": [place["shelf"]]})[1]["moved"], 1)
        place = self.place()
        self.assertEqual((place["home"], place["waiting"], self.look()["Jam"]["waiting"]), (4, 0, 0))

    def test_without_a_music_folder_there_is_no_other_place(self):
        self.settings.music_dir = ""
        self.assertIsNone(self.place())
