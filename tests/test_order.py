"""The order of the songs: playing a playlist from its lantern, and the playlist files on the PC and on the phone."""
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests.test_playlists import Living as _Living
from tests.test_collection import Songs
from thedownloader import orderfiles, songlists


def entries(path: Path) -> list[str]:
    return [line for line in path.read_text("utf-8").splitlines() if not line.startswith("#")]


def files(*numbers) -> list[str]:
    return [f"Someone - Song {number}.opus" for number in numbers]


class Order(_Living):
    def setUp(self):
        super().setUp()
        self.state.playlists.write_delay = 0.02
        self.played = []
        self.state.playlists.player = lambda songs, playlist: self.played.append(([song.name for song in songs], playlist))

    def written(self) -> None:
        self.until(lambda: self.state.playlists._writer is None)

    def put(self, folder: str, *numbers) -> Path:
        (self.music / folder).mkdir(exist_ok=True)
        for name in files(*numbers):
            (self.music / folder / name).write_bytes(Songs.made)
        return self.music / folder

    def at_home(self, list_id: str, home: Path) -> None:
        """As after songs of it were put away: the app knows its folder, whatever the playlist is called later."""
        self.state.keep_playlist("spotify", self.state.playlists._resolved(self.state.playlists._row(list_id)), "Jam")
        self.state.store.set_home("spotify", list_id[8:], str(home))

    def test_played_in_the_order_of_the_playlist(self):
        jam = self.spotify.put("Jam", 3, 1, 5, 2)
        self.look()
        self.assertEqual(self.call("POST", "/api/playlists/play", {"id": jam})[0], 422)  # nothing is here yet
        self.get(jam, songs=["id0003", "id0001", "id0002"])
        self.assertEqual(self.call("POST", "/api/playlists/play", {"id": jam})[1], {"songs": 3})
        names, playlist = self.played[0]
        self.assertEqual(names, files(3, 1, 2))
        self.assertTrue(all(os.path.isabs(path) for path in entries(playlist)))  # for a player that takes a file
        self.assertFalse(list(self.downloads.rglob("*.m3u")))  # that file is the app's own business
        self.assertEqual(self.call("POST", "/api/playlists/play", {"id": 5})[0], 422)

    def test_a_file_in_each_folder_once_it_is_wanted(self):
        home = self.put("Jam [Nov 2026]", 1, 2, 3, 9)
        jam = self.spotify.put("Jam", 3, 1, 2)
        self.look()
        self.written()
        self.assertFalse(list(self.music.rglob("*.m3u")))
        self.call("PUT", "/api/settings", {"playlist_files": True})
        self.until(lambda: (home / "Jam.m3u").exists())
        self.assertEqual(entries(home / "Jam.m3u"), files(3, 1, 2, 9))  # 9 was put there by hand: it is not lost
        self.assertEqual([item.title for item in songlists.read("Jam.m3u", (home / "Jam.m3u").read_bytes())[0].items],
                         ["Song 3", "Song 1", "Song 2", "Song 9"])
        # One leaves the playlist, the order changes, and so does the name.
        self.at_home(jam, home)
        self.spotify.lists[jam[8:]] |= {"name": "Jam!", "numbers": (2, 3), "version": "2"}
        self.look()
        self.until(lambda: self.state.playlists._writer is None and (home / "Jam!.m3u").exists())
        self.assertEqual(entries(home / "Jam!.m3u"), files(2, 3, 9))
        self.assertEqual(len(list(home.glob("*.m3u"))), 1)
        self.assertEqual(len(list(home.glob("*.opus"))), 4)  # the songs all stay
        # Once the length of every song is known, nothing to do is nothing done.
        self.until(lambda: self.state.playlists._writer is None and self.state.playlists.write_files() == 0)
        self.assertEqual(self.state.playlists.write_files(), 0)

    def test_a_file_of_somebody_else_is_left_alone(self):
        home = self.put("Jam", 1, 2)
        (home / "Jam.m3u").write_text("my own mix\n")
        self.spotify.put("Jam", 2, 1)
        self.state.settings.playlist_files = True
        self.look()
        self.written()
        self.assertEqual((home / "Jam.m3u").read_text(), "my own mix\n")

    def test_along_to_the_phone(self):
        phone = self.folder / "CrossDevice" / "My Phone" / "storage" / "Music"
        (phone / "Jam [Nov 2026]").mkdir(parents=True)
        for name in files(1, 2):
            (phone / "Jam [Nov 2026]" / name).write_bytes(Songs.made)
        self.state.collection.phones = lambda: [phone]
        self.state.to_phone.connected = lambda folder: True
        self.state.to_phone.arrived = lambda path: path.is_file()
        self.put("Jam [Nov 2026]", 1, 2)
        jam = self.spotify.put("Jam", 2, 1)
        self.look()
        shelf = lambda: self.call("GET", "/api/to-phone")[1]["shelves"][0]

        def send() -> dict:
            self.call("POST", "/api/to-phone", {"phone": "My Phone", "folders": ["Jam [Nov 2026]"]})
            self.until(lambda: not self.state.to_phone.sending)
            return self.state.to_phone.now

        self.assertFalse(shelf()["order"])
        self.state.settings.playlist_files = True
        self.assertEqual((shelf()["order"], shelf()["count"]), (True, 0))  # the songs are there, only the file is not
        self.assertEqual((send()["listed"], shelf()["order"]), (1, False))
        there = phone / "Jam [Nov 2026]" / "Jam.m3u"
        self.assertEqual(entries(there), files(2, 1))
        # A new song, another order and another name: nothing on the phone is deleted or replaced for that.
        self.at_home(jam, self.put("Jam [Nov 2026]", 3))
        self.spotify.lists[jam[8:]] |= {"name": "Jam 2", "numbers": (3, 1, 2), "version": "2"}
        self.look()
        with mock.patch("os.replace", side_effect=AssertionError("replaced")), mock.patch("os.unlink", side_effect=AssertionError("deleted")):
            now = send()
        self.assertEqual((now["sent"], now["listed"], now["problem"], shelf()["order"]), (1, 1, "", False))
        self.assertEqual((sorted(path.name for path in there.parent.glob("*.m3u")), entries(there.with_name("Jam 2.m3u"))), (["Jam 2.m3u"], files(3, 1, 2)))
        # A song that is on Spotify but not here: the PC's file names it, and it goes along the next time something does.
        self.spotify.lists[jam[8:]] |= {"numbers": (3, 9, 1, 2), "version": "2b"}
        self.look()
        self.assertFalse(shelf()["order"])
        self.assertNotIn(b"MISSING", there.with_name("Jam 2.m3u").read_bytes())
        self.at_home(jam, self.put("Jam [Nov 2026]", 4))
        self.assertEqual((send()["sent"], send()["listed"]), (1, 0))
        self.assertRegex(there.with_name("Jam 2.m3u").read_text("utf-8"), r"Song 3.opus\n#THE-DOWNLOADER-MISSING:\d+,\w*,Someone - Song 9\n")
        os.remove(self.music / "Jam [Nov 2026]" / "Someone - Song 4.opus")
        os.remove(phone / "Jam [Nov 2026]" / "Someone - Song 4.opus")
        # From the lantern too, and a phone that refuses is not asked again and again.
        self.spotify.lists[jam[8:]] |= {"numbers": (1, 2, 3), "version": "3"}
        self.look()
        one = lambda: self.call("GET", f"/api/playlists/phone?id={jam}")[1]["phones"][0]
        self.assertTrue(one()["order"])
        with mock.patch.object(orderfiles, "save_on_phone", side_effect=OSError):
            self.assertEqual(send()["listed"], 0)
        self.assertFalse(one()["order"])
        self.assertEqual(entries(there.with_name("Jam 2.m3u")), files(3, 1, 2, 4))


class Files(unittest.TestCase):
    def test_a_file_that_is_being_read_is_written_a_moment_later(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "Jam.m3u"
            file.write_bytes(b"old")
            reader = open(file, "rb")
            threading.Timer(0.15, reader.close).start()
            orderfiles.put(file, b"new")
            self.assertEqual((file.read_bytes(), os.listdir(folder)), (b"new", ["Jam.m3u"]))
            with open(file, "rb"), mock.patch.object(orderfiles.time, "sleep"):  # somebody never lets go
                with self.assertRaises(PermissionError):
                    orderfiles.put(file, b"newer")
            self.assertEqual((file.read_bytes(), os.listdir(folder)), (b"new", ["Jam.m3u"]))

    def test_what_is_in_it(self):
        data = orderfiles.make("Two\nlines", "spotify:x", [("a\\#1.opus", 61, "A - 1"), ("#2.opus", 0, "夜\n- 2"), ("ヨルシカ.opus", 5, "C")])
        self.assertEqual(data.decode(), "#EXTM3U\n#THE-DOWNLOADER:spotify:x\n#PLAYLIST:Two lines\n#EXTINF:61,A - 1\na/#1.opus\n"
                                        "#EXTINF:-1,夜 - 2\n./#2.opus\n#EXTINF:5,C\nヨルシカ.opus\n#THE-DOWNLOADER-END\n")
        # Whatever a name or an ID holds, it never becomes a line of its own.
        data = orderfiles.make("a\n\\\\x\\1", "id\r\n\\\\x\\2", [("a.opus", 1, "b\n\\\\x\\3"), ("c\n\\\\x\\4.opus", 1, "c")])
        self.assertEqual([line for line in data.decode().splitlines() if not line.startswith("#")], ["a.opus"])
        # Songs that are missing, and days, for a player that knows these lines. Others read what they always read.
        songs = [("a.opus", 1, "A"), ("b.opus", 2, "B")]
        full = orderfiles.make("x", "spotify:x", songs, [(0, 9, "QZ1", "Not, here\nx"), (2, 0, "", "Last"), (2, 3, "", "Very last")], {"b.opus": "2026-11-03"})
        self.assertEqual(full.decode().splitlines()[3:], ["#THE-DOWNLOADER-MISSING:9,QZ1,Not, here x", "#EXTINF:1,A", "a.opus", "#THE-DOWNLOADER-ADDED:2026-11-03",
                                                          "#EXTINF:2,B", "b.opus", "#THE-DOWNLOADER-MISSING:-1,,Last", "#THE-DOWNLOADER-MISSING:3,,Very last", "#THE-DOWNLOADER-END"])
        self.assertEqual(orderfiles.order_of(full), orderfiles.order_of(orderfiles.make("x", "spotify:x", songs)))
        data = orderfiles.make("x", "spotify:x", [])
        self.assertEqual((orderfiles.whose(data), orderfiles.whose(b"#EXTM3U\nx.mp3\n"), orderfiles.whose(b"\xff\xfe\x00")), ("spotify:x", "", ""))


for _name in dir(_Living):  # its own checks run in test_playlists
    if _name.startswith("test"):
        setattr(Order, _name, None)
del _Living
