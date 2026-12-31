"""Song lists: writing them, reading those of others, and getting songs without Spotify."""
import base64
import csv
import os
import tempfile
import time
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest import mock

from tests.test_collection import FFMPEG, Songs
from tests.test_playlists import Living as _Living
from thedownloader import engine, songlists, tagging
from thedownloader.matching import Candidate, Matcher
from thedownloader.providers.base import Item, ProviderError

GONE = "The Spotify login is no longer valid. Please log in again."


def read(text, name="My list.csv"):
    resolved, sure = songlists.read(name, text if isinstance(text, bytes) else text.encode())
    return resolved, sure


def names(resolved) -> list[tuple]:
    return [(item.artist, item.title, item.duration_seconds) for item in resolved.items]


class Reading(unittest.TestCase):
    def test_tables_of_other_tools(self):
        found, sure = read("\ufeffTrack URI,Track Name,Artist Name(s),Album Name,Track Duration (ms),ISRC,Album Image URL\n"
                           "spotify:track:0VjIjW4GlUZAMYd2vXMi3b,\"Hello, You\",A;B,The Album,200040,usug11904206,https://evil.example/x.jpg\n")
        item = found.items[0]
        self.assertTrue(sure)
        self.assertEqual((item.source_id, item.title, item.artist, item.duration_seconds, item.isrc, item.cover_url),
                         ("0VjIjW4GlUZAMYd2vXMi3b", "Hello, You", "A, B", 200, "USUG11904206", ""))
        for text in ("Titel;Interpret;Dauer\nTorn;Natalie Imbruglia;4:04\n", "sep=;\r\nTitle;Artist;Time\r\nTorn;Natalie Imbruglia;244\r\n",
                     "Title\tArtist\tDuration\nTorn\tNatalie Imbruglia\t244000\n"):
            self.assertEqual(names(read(text)[0]), [("Natalie Imbruglia", "Torn", 244)])
            self.assertEqual(names(read(text.encode("utf-16"))[0]), [("Natalie Imbruglia", "Torn", 244)])

    def test_plain_text_and_m3u(self):
        found, sure = read("1. Natalie Imbruglia - Torn\n\n2) Björk \u2013 Jóga\nhttps://youtu.be/x\nNatalie Imbruglia - Torn\n".encode("cp1252"), "Mix.txt")
        self.assertEqual((names(found), sure, found.title), ([("Natalie Imbruglia", "Torn", 0), ("Björk", "Jóga", 0)], False, "Mix"))
        self.assertEqual(found.left_out, [{"title": "https://youtu.be/x", "why": "only a link"}])
        found, sure = read("#EXTM3U\n#EXTINF:244,Natalie Imbruglia - Torn\nC:\\Music\\torn.mp3\n", "x.m3u")
        self.assertEqual((names(found), sure), ([("Natalie Imbruglia", "Torn", 244)], True))
        self.assertEqual(names(read("C:\\Music\\Natalie Imbruglia - Torn.mp3\n", "x.m3u")[0]), [("Natalie Imbruglia", "Torn", 0)])

    def test_a_title_is_never_a_formula(self):
        titles = ["=1+1", "+44", "-", "@home", "'Til I Collapse", "=HYPERLINK(\"x\")", "a;=1+1", "a; \"=1+1", "a, b;+1", "'=1", "a;'=1", "Don't; stop"]
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.csv"
            songlists.write(file, "=List", "id", [{"item": asdict(Item("spotify", f"{n:022d}", "", title, "@me"))} for n, title in enumerate(titles)])
            for comma in ",;\t":   # Excel splits at another sign in other countries
                for cell in (cell for row in csv.reader(file.read_text("utf-8-sig").splitlines(), delimiter=comma) for cell in row):
                    self.assertNotIn(cell.strip()[:1], ("=", "+", "-", "@"), cell)
            found = songlists.read("x.csv", file.read_bytes())[0]
        self.assertEqual(([item.title for item in found.items], found.items[0].artist, found.title), (titles, "@me", "=List"))

    def test_an_endless_run_of_signs_costs_no_time(self):
        began = time.perf_counter()
        for sign in ("\t", ";", "'", '"', " ", "\n", ";'", "; ", "='", ";="):
            text = sign * 100_000
            self.assertEqual(songlists._told(songlists._inert(text)), text)
        self.assertLess(time.perf_counter() - began, 3)

    def test_covers_only_come_from_picture_servers(self):
        for wrong in ("http://i.scdn.co/a", "https://127.0.0.1/a", "https://evil.example/a", "https://i.scdn.co.evil.example/a",
                      "https://sites.googleusercontent.com/a", "https://evil.example\\.scdn.co/a", "https://evil.example\\@i.scdn.co/a",
                      "https://x@i.scdn.co/a", "https://i.scdn.co:81/a", "https://i.scdn.co/a b", "https://i.scdn.co\n/a", "file:///c:/a"):
            with mock.patch("requests.get", side_effect=AssertionError("asked")):
                self.assertIsNone(tagging.fetch_cover(wrong))

    def test_an_id_is_only_ever_an_id(self):
        table = "Title,Artist,Playlist id\nTorn,Natalie Imbruglia,\"{}\"\n"
        self.assertEqual(read(table.format("37i9dQZF1DX_-a"))[0].source_id, "37i9dQZF1DX_-a")
        for wrong in ("x\n\\\\server\\share\\a.opus", "../x", "a b", "x" * 101, "é"):
            self.assertTrue(read(table.format(wrong))[0].source_id.startswith("file-"), wrong)

    def test_what_is_no_list(self):
        for wrong in (b"", b"\n\n", b"PK\x03\x04\x00\x00\x00", Songs.made if FFMPEG and Songs.made else b"\0\0"):
            with self.assertRaises(ProviderError):
                read(wrong)

    def test_the_same_song_has_the_same_id(self):
        self.assertEqual(songlists.own_id("Björk", "Jóga!"), songlists.own_id("BJORK", "joga"))
        self.assertNotEqual(songlists.own_id("初音ミク", "千本桜"), songlists.own_id("初音ミク", "マトリョシカ"))
        self.assertNotEqual(songlists.own_id("!!!", "?"), songlists.own_id("", ""))


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class Lists(_Living):
    def setUp(self):
        super().setUp()
        self.folder_of_lists = self.music / "Song lists"

    def keep(self):
        self.assertEqual(self.call("POST", "/api/song-lists/keep")[0], 200)
        self.done()

    def done(self):
        self.until(lambda: self.state.playlists._looker is None)

    def look(self):
        found = super().look()
        self.done()
        return found

    def load(self, data: bytes, where="load", name="Mix.csv"):
        return self.call("POST", f"/api/song-lists/{where}", {"name": name, "data": base64.b64encode(data).decode()})

    def test_every_playlist_is_kept(self):
        self.spotify.put("Jam", *range(1, 61))
        self.spotify.put("AB", 1, 2)
        self.spotify.lists["AB".ljust(22, "x")]["name"] = "A/B?"  # no file can be called that
        self.spotify.put("Twin", 1)
        self.spotify.put("twin", 2, 3)
        self.spotify.put("Empty")
        self.spotify.likes = [7, 8]
        self.look()
        self.assertFalse(self.folder_of_lists.exists())  # never without being asked
        self.keep()
        self.assertEqual(len(self.names(self.folder_of_lists)), 5)
        kept = self.call("GET", "/api/playlists")[1]["kept"]
        self.assertEqual((kept["on"], kept["busy"], kept["done"], kept["total"], kept["songs"], kept["files"]), (True, False, 5, 5, 67, 5))
        resolved, _sure = songlists.read("x.csv", (self.folder_of_lists / "Jam.csv").read_bytes())
        self.assertEqual((resolved.title, len(resolved.items), resolved.items[0].isrc), ("Jam", 60, "QZTEST00001"))
        # From now on every look brings them up to date, and reads only what changed.
        self.spotify.lists["Jam".ljust(22, "x")] |= {"numbers": range(1, 63), "version": "2"}
        self.spotify.asked.clear()
        self.look()
        self.assertEqual(sum(path.startswith("/playlists/") and "/items" in path and "#" not in path for path in self.spotify.asked), 1)
        self.assertEqual(len(songlists.read("x", (self.folder_of_lists / "Jam.csv").read_bytes())[0].items), 62)
        # A playlist that comes back empty does not take its list along.
        self.spotify.lists["Jam".ljust(22, "x")] |= {"numbers": (), "version": "3"}
        self.look()
        self.assertEqual(len(songlists.read("x", (self.folder_of_lists / "Jam.csv").read_bytes())[0].items), 62)

    def test_a_playlist_whose_songs_are_all_gone_is_no_failure(self):
        entry = self.spotify._entry
        self.spotify._entry = lambda number, key="item": {key: None} if number > 900 else entry(number, key)
        self.spotify.put("Jam", 1, 2, 901)
        self.spotify.put("Old", 902, 903, 904)
        self.keep()
        kept = self.call("GET", "/api/playlists")[1]["kept"]
        self.assertEqual((kept["files"], kept["missed"], kept["hollow"], kept["problem"]), (1, 0, ["Old"], ""))

    def test_when_spotify_is_gone(self):
        jam = self.spotify.put("Jam", 1, 2, 3)
        self.spotify.put("Other", 4)
        self.keep()
        self.spotify.broken = GONE
        os.unlink(self.folder_of_lists / "Other.csv")
        self.look()
        self.assertEqual(self.names(self.folder_of_lists), ["Jam.csv", "Other.csv"])  # from memory
        self.state.store._db.execute("UPDATE lists SET snapshot = 'newer'")
        self.assertEqual(len(self.one(jam)["songs"]), 3)  # still there to look at
        self.assertEqual(self.get(jam)["queued"], 3)  # and to download
        self.assertEqual(len(self.names(self.downloads / "Jam")), 3)

    def test_a_list_on_a_new_pc(self):
        self.spotify.put("Jam", 1, 2, 3)
        self.keep()
        data = (self.folder_of_lists / "Jam.csv").read_bytes()
        self.assertTrue(self.load(data)[1]["already"])  # it hangs there already
        self.state.store._db.execute("DELETE FROM lists")
        self.spotify.broken = GONE
        card = self.load(data)[1]
        self.assertEqual((card["provider"], card["title"], card["new"], card["up"]), ("list", "Jam", 3, True))
        self.assertEqual(self.get(card["id"])["queued"], 3)
        self.assertEqual(len(self.names(self.downloads / "Jam")), 3)
        # Put away it finds its folder again, and Spotify's own playlist takes over once it is back.
        self.call("POST", "/api/put-away", {"folders": ["spotify/Jam"]})
        self.assertEqual(self.names(self.music / "Jam"), [f"Someone - Song {n}.opus" for n in (1, 2, 3)])
        self.assertEqual(self.one(card["id"])["have"], 3)
        self.spotify.broken = ""
        self.look()
        self.assertEqual([entry["provider"] for entry in self.call("GET", "/api/playlists")[1]["lists"] if entry["title"] == "Jam"], ["spotify"])

    def test_picked_on_home(self):
        self.spotify._matcher = Known()
        found = self.load("Torn - Natalie Imbruglia\nShiver - Natalie Imbruglia\n".encode(), "read", "Mix.txt")[1]
        self.assertEqual([(item["artist"], item["title"]) for item in found["items"]],
                         [("Natalie Imbruglia", "Torn"), ("Natalie Imbruglia", "Shiver")])  # it was the other way round
        self.assertEqual((found["provider"], found["kind"], found["title"]), ("list", "playlist", "Mix"))
        added = self.call("POST", "/api/queue", {"resolve_id": found["resolve_id"], "indexes": [0]})[1]
        self.assertEqual(added["queued"], 1)
        self.assertTrue(self.state.queue.wait_until_idle(8))
        self.assertEqual(self.names(self.downloads / "Mix"), ["Natalie Imbruglia - Torn.opus"])
        card = next(entry for entry in self.call("GET", "/api/playlists")[1]["lists"] if entry["title"] == "Mix")
        self.assertEqual((card["up"], card["have"], card["new"]), (True, 1, 0))

    def test_words_instead_of_a_link(self):
        self.spotify._matcher = Known()
        found = self.call("POST", "/api/resolve", {"link": "torn imbruglia"})[1]
        self.assertEqual((found["provider"], found["kind"], found["items"][0]["album"]), ("search", "search", "Left of the Middle"))
        self.assertEqual(self.call("POST", "/api/resolve", {"link": "https://example.com/x"})[0], 422)
        self.assertEqual(self.call("POST", "/api/resolve", {"link": "example.com/x"})[0], 422)
        self.call("POST", "/api/queue", {"resolve_id": found["resolve_id"], "indexes": [0]})
        self.assertTrue(self.state.queue.wait_until_idle(8))
        self.assertEqual(self.state.store.list(("done",))[0].item.match_id, "torn4567890")  # this very recording
        self.assertEqual(self.names(self.downloads), ["Natalie Imbruglia - Torn.opus"])
        self.assertEqual(self.call("POST", "/api/resolve", {"link": "torn imbruglia"})[1]["items"][0]["already"], "downloaded")


class Known(Matcher):
    """Knows one singer."""

    def _search(self, query, kind, limit):
        if kind != "songs" or "torn" not in query.lower() and "shiver" not in query.lower():
            return []
        title = "Torn" if "torn" in query.lower() else "Shiver"
        return [{"videoId": f"{title.lower()}4567890"[:11], "title": title, "artists": [{"name": "Natalie Imbruglia", "id": "UC1"}],
                 "album": {"name": "Left of the Middle"}, "duration": "4:04",
                 "thumbnails": [{"url": "https://yt3.googleusercontent.com/abc=w120-h120-l90-rj", "width": 120}]}]


class Finding(unittest.TestCase):
    def test_a_song_that_is_only_names_gets_the_rest(self):
        from thedownloader.providers.spotify import _complete
        item = Item("spotify", "song:x", "", "Torn", "Natalie Imbruglia")
        found = Known().candidates(item)[0]
        _complete(item, found)
        self.assertEqual((item.album, item.duration_seconds, item.cover_url),
                         ("Left of the Middle", 244, "https://yt3.googleusercontent.com/abc=w544-h544-l90-rj"))
        self.assertIsInstance(found, Candidate)

    def test_a_link_to_any_video_is_a_match(self):
        from thedownloader.providers.base import Resolved
        from thedownloader.providers.spotify import SpotifyProvider
        asked, length = [], [19]

        class YouTube:
            def resolve(self, link):
                asked.append(link)
                return Resolved("video", "Zoo", [Item("youtube", link[-11:], link, "Me at the zoo", "jawed", duration_seconds=length[0])])

        matcher = Matcher()
        matcher._ytm = mock.Mock()
        matcher._made_with = engine.generation
        spotify = SpotifyProvider("", YouTube(), matcher)
        song = Item("spotify", "x", "", "Zoo", "Someone")
        matcher._ytm.get_song.return_value = {"playabilityStatus": {"status": "UNPLAYABLE"}}  # as for every video that is no music
        for link in ("https://www.youtube.com/watch?v=jNQXAC9IVRw&t=3", "https://youtu.be/jNQXAC9IVRw?si=x", "youtube.com/shorts/jNQXAC9IVRw",
                     "https://www.youtube.com/live/jNQXAC9IVRw?feature=share"):
            found = spotify.search_matches(song, link)
            self.assertEqual([(one.video_id, one.title, one.kind, one.duration_seconds) for one in found], [("jNQXAC9IVRw", "Me at the zoo", "youtube", 19)])
        self.assertEqual(set(asked), {"https://www.youtube.com/watch?v=jNQXAC9IVRw"})
        length[0] = 0  # on air, without an end
        for wrong in ("https://youtu.be/jNQXAC9IVRw", "https://www.youtube.com/playlist?list=PLx", "https://www.youtube.com/@jawed"):
            with self.assertRaises(ProviderError):
                spotify.search_matches(song, wrong)
        # What YouTube Music does know is still read there, which costs less.
        asked.clear()
        matcher._ytm.get_song.return_value = {"playabilityStatus": {"status": "OK"}, "videoDetails": {
            "videoId": "jNQXAC9IVRw", "title": "Zoo", "author": "Someone", "lengthSeconds": "200", "musicVideoType": "MUSIC_VIDEO_TYPE_ATV"}}
        self.assertEqual((spotify.search_matches(song, "https://youtu.be/jNQXAC9IVRw")[0].kind, asked), ("song", []))

    def test_a_title_alone_is_never_trusted(self):
        from thedownloader.matching import MIN_SCORE
        self.assertLess(Known().candidates(Item("spotify", "song:x", "", "Torn"))[0].score, MIN_SCORE)


for _name in dir(_Living):  # its own checks run in test_playlists
    if _name.startswith("test"):
        setattr(Lists, _name, None)
del _Living
