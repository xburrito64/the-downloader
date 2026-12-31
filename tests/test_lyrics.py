"""Lyrics beside the songs, and covers in the folders of playlists. The collection of lyrics is a stand-in."""
import os
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.test_collection import FFMPEG, SECONDS, Songs
from tests.test_playlists import Living as _Living
from tests.test_tophone import PhoneCase
from thedownloader import covers, lyrics, tagging
from thedownloader.lyrics import Away, Lyrics, beside
from thedownloader.providers.base import Item

TIMED = "[00:01.00] La la\n[00:02.00] la"


class Collection:
    """Answers like lrclib.net."""

    def __init__(self):
        self.known: dict[str, dict] = {}
        self.asked: list[tuple] = []
        self.away = False

    def add(self, title, artist="Someone", seconds=SECONDS, **more):
        self.known[title] = {"trackName": title, "artistName": artist, "duration": float(seconds), "instrumental": False,
                             "plainLyrics": "La la\nla", "syncedLyrics": TIMED, **more}

    def get(self, what, wanted):
        if self.away:
            raise Away("not now")
        self.asked.append((what, wanted["track_name"]))
        if what == "search":
            return [entry for entry in self.known.values() if wanted["track_name"].casefold() in entry["trackName"].casefold()]
        found = self.known.get(wanted["track_name"])
        return found if found and found["artistName"] == wanted["artist_name"] and abs(found["duration"] - wanted.get("duration", found["duration"])) <= 2 else None


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class Words(_Living):
    locals().update({name: None for name in dir(_Living) if name.startswith("test")})  # its own checks run where they are

    def setUp(self):
        super().setUp()
        self.words = self.state.lyrics
        self.words.pause, self.words.delay = 0, 0.02
        self.source = Collection()
        self.words._get = self.source.get
        self.addCleanup(self.words.close)
        self.jam = self.spotify.put("Jam", 1, 2, 3, cover=1)
        self.home = self.music / "Jam [Nov 2026]"
        self.home.mkdir()
        for number in (1, 2):
            self.song(self.home, number)
        self.look()

    def song(self, folder: Path, number: int) -> Path:
        file = folder / f"Someone - Song {number}.opus"
        folder.mkdir(parents=True, exist_ok=True)
        file.write_bytes(Songs.made)
        tagging.tag(file, Item("spotify", "", "", f"Song {number}", "Someone", isrc=f"QZTEST{number:05d}"), None)
        return file

    def switch(self, **on):
        self.assertEqual(self.call("PUT", "/api/settings", on)[0], 200)

    def rest(self):
        self.until(lambda: not self.words.now["busy"] and (self.words._thread is None or not self.words._thread.is_alive()))

    def lrcs(self, folder=None) -> list[str]:
        return sorted(file.name for file in (folder or self.home).glob("*.lrc"))

    def test_off_until_it_is_wanted(self):
        self.source.add("Song 1")
        self.words.soon()
        time.sleep(0.1)
        self.assertEqual((self.source.asked, self.lrcs()), ([], []))
        before = {file.name: file.read_bytes() for file in self.home.iterdir()}
        self.switch(lyrics=True)
        self.rest()
        self.assertEqual(self.lrcs(), ["Someone - Song 1.lrc"])
        self.assertEqual((self.home / "Someone - Song 1.lrc").read_text("utf-8"), TIMED + "\n")
        self.assertEqual({name: (self.home / name).read_bytes() for name in before}, before)  # no song is changed
        now = self.call("GET", "/api/lyrics")[1]
        self.assertEqual((now["on"], now["have"], now["songs"], now["busy"]), (True, 1, 2, False))
        self.assertEqual(self.call("GET", f"/api/playlists/one?id={self.jam}")[1]["place"]["lyrics"], 1)

    def test_a_song_is_asked_for_once(self):
        self.source.add("Song 1")
        self.switch(lyrics=True)
        self.rest()
        asked = len(self.source.asked)
        self.song(self.music / "Other", 1)  # the same song in another playlist gets the same words
        self.state.collection.refresh(force=True)
        self.until(lambda: not self.state.collection.reading)
        self.words.look()
        self.assertEqual((self.lrcs(self.music / "Other"), len(self.source.asked)), (["Someone - Song 1.lrc"], asked))
        with mock.patch.object(time, "time", lambda now=time.time() + lyrics.AGAIN_AFTER + 9: now):
            self.source.add("Song 2")
            self.words.look()
        self.assertEqual(self.lrcs(), ["Someone - Song 1.lrc", "Someone - Song 2.lrc"])

    def test_what_is_there_stays(self):
        (self.home / "Someone - Song 1.lrc").write_text("mine", "utf-8")
        self.source.add("Song 1")
        self.switch(lyrics=True)
        self.rest()
        self.assertEqual((self.home / "Someone - Song 1.lrc").read_text("utf-8"), "mine")

    def test_no_internet_is_no_answer(self):
        self.source.add("Song 1")
        self.source.away = True
        self.switch(lyrics=True)
        self.rest()
        self.assertEqual((self.words.now["problem"], self.lrcs()), ("not now", []))
        self.source.away = False
        self.words.look()  # nothing was remembered as "has none"
        self.assertEqual((self.words.now["problem"], self.lrcs()), ("", ["Someone - Song 1.lrc"]))

    def test_the_right_words(self):
        def ask(title, artist="Someone", seconds=200):
            return self.words._ask(Item("spotify", "", "", title, artist, duration_seconds=seconds))

        self.source.add("Rain", seconds=200)
        self.source.add("Rain (Live)", seconds=200, syncedLyrics="[00:01.00] live")
        self.source.add("Snow", seconds=120)
        self.source.add("Wind", seconds=200, instrumental=True, plainLyrics=None, syncedLyrics=None)
        self.source.add("Sun", seconds=200, syncedLyrics=None)
        self.source.add("Moon", artist="Nobody Else", seconds=200)
        self.assertEqual(ask("Rain"), TIMED + "\n")
        self.assertEqual(ask("Rain - Remastered 2011", "Someone, Another"), TIMED + "\n")
        self.assertEqual(ask("Snow"), "")  # another length is another recording
        self.assertEqual(ask("Wind"), "")
        self.assertEqual(ask("Sun"), "La la\nla\n")
        self.assertEqual(ask("Moon"), "")  # the same title by somebody else

    def test_nothing_strange_gets_into_a_file(self):
        self.assertEqual(lyrics._clean("a\r\nb\x00\x07\u202ec"), "a\nbc\n")
        for wrong in (None, 5, "", "  \n", "x" * 200_000, {"a": 1}):
            self.assertEqual(lyrics._clean(wrong), "")

    def test_put_away_and_back(self):
        self.source.add("Song 3")
        self.switch(lyrics=True)
        self.call("POST", "/api/playlists/get", {"ids": [self.jam]})
        self.assertTrue(self.state.queue.wait_until_idle(8))
        there = self.downloads / "Jam"
        self.until(lambda: self.lrcs(there) == ["Someone - Song 3.lrc"])
        self.rest()
        place = self.call("GET", f"/api/playlists/one?id={self.jam}")[1]["place"]
        self.assertEqual(self.call("POST", "/api/put-away", {"folders": [place["shelf"]]})[1]["moved"], 1)
        home = next(self.music.glob("Jam*"))
        self.assertEqual((self.lrcs(home), there.exists()), (["Someone - Song 3.lrc"], False))
        self.rest()
        self.call("POST", "/api/put-away/undo")
        self.assertEqual((self.lrcs(next(self.music.glob("Jam*"))), self.lrcs(there)), ([], ["Someone - Song 3.lrc"]))

    @staticmethod
    def answer(data: bytes):
        return mock.Mock(status_code=200, raw=mock.Mock(read=lambda most, decode_content: data[:most]))

    def test_an_odd_answer_does_not_hold_it_up(self):
        self.source.add("Rain", seconds=200, syncedLyrics="\n" * 90_000 + "x", plainLyrics=" \n" * 45_000 + "x")
        self.source.add("Rain ", artist=["odd"], seconds=200, duration="long", syncedLyrics={"a": 1})
        started = time.monotonic()
        self.assertEqual(self.words._ask(Item("spotify", "", "", "Rain", "Someone", duration_seconds=200)), "x\n")
        lyrics._TIMED.search("\n" * 90_000)
        lyrics._TIMED.search(" " * 90_000)
        self.assertLess(time.monotonic() - started, 1)

    def test_it_waits_when_it_is_asked_to(self):
        real = Lyrics(self.state, lambda _: None)
        answers = [mock.Mock(status_code=429, headers={"Retry-After": "0"}), self.answer(b'{"a": 1}')]
        real._session = mock.Mock(get=mock.Mock(side_effect=answers))
        self.assertEqual(real._get("get", {}), {"a": 1})
        for odd in (b"no json", b"x" * (lyrics._MOST_ANSWER + 1), b"[" * 200_000):
            real._session = mock.Mock(get=mock.Mock(return_value=self.answer(odd)))
            self.assertIsNone(real._get("get", {}))
        real._session = mock.Mock(get=mock.Mock(return_value=mock.Mock(status_code=503)))
        with self.assertRaises(Away):
            real._get("get", {})
        real._session = mock.Mock(get=mock.Mock(return_value=mock.Mock(status_code=404)))
        self.assertIsNone(real._get("get", {}))

    # ---- covers

    def cover(self, address: str, data: bytes | None):
        """Spotify has this cover now."""
        self.spotify.lists[self.jam.partition(":")[2]]["version"] = address
        self.store._db.execute("UPDATE lists SET cover_url = ?", (address,))
        with mock.patch.object(covers, "picture", lambda url: data):
            self.state.playlists.write_files()

    def test_a_cover_in_the_folder(self):
        one, two = b"\xff\xd8\xff" + b"1" * 50, b"\xff\xd8\xff" + b"2" * 50
        file = self.home / "folder.jpg"
        self.cover("https://i.scdn.co/image/1", one)
        self.assertFalse(file.exists())  # off until it is wanted
        self.settings.folder_covers = True
        self.cover("https://i.scdn.co/image/1", one)
        self.assertEqual(file.read_bytes(), one)
        self.assertFalse(list(self.home.glob("*.m3u")))  # that is another switch
        self.cover("https://i.scdn.co/image/2", two)
        self.assertEqual(file.read_bytes(), two)
        self.cover("https://i.scdn.co/image/3", None)  # it could not be fetched
        self.assertEqual(file.read_bytes(), two)
        file.write_bytes(b"\xff\xd8\xffmine")
        self.cover("https://i.scdn.co/image/4", one)
        self.assertEqual(file.read_bytes(), b"\xff\xd8\xffmine")

    def test_a_folder_with_its_own_picture(self):
        (self.home / "My drawing.png").write_bytes(b"x")
        self.settings.folder_covers = True
        self.cover("https://i.scdn.co/image/1", b"\xff\xd8\xff1")
        self.assertFalse((self.home / "folder.jpg").exists())


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class OnThePhone(PhoneCase):
    def test_lyrics_go_along(self):
        self.save(self.music / "Jammies", 1, 2, 3)
        self.save(self.phone / "Jammies", 1)
        for number in (1, 2):
            beside(self.music / "Jammies" / f"Someone - Song {number}.opus").write_text(f"words {number}", "utf-8")
        (self.music / "Jammies" / "folder.jpg").write_bytes(b"x")
        sender = self.sender()
        self.assertEqual(sender.missing(self.phone)[0]["words"], 0)  # not wanted
        sender.lyrics = lambda: True
        shelf = sender.missing(self.phone)[0]
        self.assertEqual((shelf["count"], shelf["words"]), (2, 2))  # one of a song that is there, one of a new song
        now = self.send(sender, "Jammies")
        self.assertEqual((now["sent"], now["total"], now["words"], now["problem"], now["late"], now["stayed"]), (2, 2, [2, 2], "", 0, []))
        self.assertEqual(now["folders"], {"Jammies": [2, 2]})
        self.assertEqual(sorted(os.listdir(self.phone / "Jammies")), ["Someone - Song 1.lrc", "Someone - Song 1.opus", "Someone - Song 2.lrc",
                                                                     "Someone - Song 2.opus", "Someone - Song 3.opus"])  # and no cover
        self.assertEqual({song.path for song in sender._collection.songs("phone") if song.path.endswith(".lrc")}, set())
        shelf = sender.missing(self.phone)[0]
        self.assertEqual((shelf["count"], shelf["words"]), (0, 0))

    def test_the_cover_goes_along_if_wanted(self):
        self.save(self.music / "Jammies [Nov 2026]", 1)
        self.save(self.music / "Calm", 2)
        self.save(self.phone / "Calm", 2)
        here, there = self.music / "Jammies [Nov 2026]" / "folder.jpg", self.phone / "Jammies [Nov 2026]" / "folder.jpg"
        here.write_bytes(b"one")
        (self.music / "Calm" / "folder.jpg").write_bytes(b"from the app")
        (self.phone / "Calm" / "folder.jpg").write_bytes(b"the owner's")
        sender = self.sender()
        cover = lambda: {shelf["title"]: shelf["cover"] for shelf in sender.missing(self.phone)}
        self.assertEqual(cover(), {"Jammies [Nov 2026]": False, "Calm": False})
        sender.covers = lambda: True
        self.assertEqual(cover(), {"Jammies [Nov 2026]": True, "Calm": False})
        now = self.send(sender, "Jammies [Nov 2026]", "Calm")
        self.assertEqual((now["sent"], now["covers"], there.read_bytes()), (1, 1, b"one"))
        self.assertEqual((self.phone / "Calm" / "folder.jpg").read_bytes(), b"the owner's")
        self.assertFalse(any(cover().values()))
        # Another cover, in a folder that has another month since: the same file is written over.
        os.rename(here.parent, self.music / "Jammies [Dec 2026]")
        (self.music / "Jammies [Dec 2026]" / "folder.jpg").write_bytes(b"2")
        now = self.send(sender, "Jammies [Dec 2026]")
        there = self.phone / "Jammies [Dec 2026]" / "folder.jpg"
        self.assertEqual((now["sent"], now["covers"], there.read_bytes(), len(now["renamed"])), (0, 1, b"2", 1))
        self.assertFalse(any(cover().values()))
        there.write_bytes(b"put there by hand")
        (self.music / "Jammies [Dec 2026]" / "folder.jpg").write_bytes(b"three")
        self.assertFalse(any(cover().values()))

    def test_only_the_lyrics_are_new(self):
        self.save(self.music / "Jammies [Dec 2026]", 1)
        self.save(self.phone / "Jammies [Dec 2026]", 1)
        os.rename(self.phone / "Jammies [Dec 2026]" / "Someone - Song 1.opus", self.phone / "Jammies [Dec 2026]" / "Other name.opus")
        beside(self.music / "Jammies [Dec 2026]" / "Someone - Song 1.opus").write_text("words", "utf-8")
        sender = self.sender()
        sender.lyrics = lambda: True
        self.until(lambda: not sender._collection.reading)
        for song in sender._collection.songs("phone"):
            sender._collection._songs[os.path.normcase(song.path)] = type(song)(**{**song.__dict__, "isrc": sender._collection.songs("music")[0].isrc})
        with mock.patch.object(sender, "_numbers", lambda: {os.path.normcase(song.path): sender._collection.songs("music")[0].isrc for song in sender._collection.songs("phone")}):
            now = self.send(sender, "Jammies [Dec 2026]")
        self.assertEqual((now["sent"], now["words"]), (0, [1, 1]))
        self.assertTrue((self.phone / "Jammies [Dec 2026]" / "Other name.lrc").is_file())  # beside the song as it is called there
