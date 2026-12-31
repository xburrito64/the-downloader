"""My playlists: listing them, finding what is new, and getting only that. Spotify is a stand-in, the songs are real files."""
import os
import time
import unittest
from unittest import mock

from tests.test_api import Api
from tests.test_collection import FFMPEG, SECONDS, CollectionCase, Songs
from thedownloader import spotify_auth
from thedownloader.providers.base import ProviderError, Resolved
from thedownloader.providers.spotify import API, SpotifyProvider

ALL = "playlist-read-private playlist-read-collaborative user-library-read"


class Spotify(SpotifyProvider):
    """Answers like Spotify's own service, in pages, from the lists it is given."""

    def __init__(self, songs: Songs):
        super().__init__("id", None)
        self.lists: dict[str, dict] = {}
        self.likes: list[int] = []
        self.asked: list[str] = []
        self.broken = ""
        self.download = songs.download

    def put(self, name: str, *numbers: int, owner="me", version="1", **more) -> str:
        list_id = name.replace(" ", "").ljust(22, "x")
        self.lists[list_id] = {"name": name, "numbers": numbers, "owner": owner, "version": version, **more}
        return f"spotify:{list_id}"

    def _entry(self, number: int, key="item") -> dict:
        return {"added_at": f"2026-12-{number % 28 + 1:02d}T10:00:00Z", key: {
            "type": "track", "id": f"id{number:04d}", "name": f"Song {number}", "artists": [{"name": "Someone"}],
            "duration_ms": SECONDS * 1000, "external_ids": {"isrc": f"QZTEST{number:05d}"}}}

    def _get(self, url, params=None):
        self.asked.append(url.removeprefix(API))
        if self.broken:
            raise ProviderError(self.broken)
        path, _, start = url.removeprefix(API).partition("#")
        start, limit = int(start or 0), (params or {}).get("limit", 50)

        def page(entries):
            more = start + limit < len(entries)
            return {"items": entries[start:start + limit], "total": len(entries), "next": f"{API}{path}#{start + limit}" if more else None}

        if path == "/me":
            return {"id": "me"}
        if path == "/me/tracks":
            return page([self._entry(number, "track") for number in self.likes])
        if path == "/me/playlists":
            return page([{"id": list_id, "name": entry["name"], "owner": {"id": entry["owner"]}, "images": [],
                          "collaborative": entry.get("together", False), "snapshot_id": entry["version"],
                          "items": {"total": len(entry["numbers"])}} for list_id, entry in self.lists.items()])
        entry = self.lists[path.split("/")[2]]
        return page([self._entry(number) for number in entry["numbers"]]) if path.endswith("/items") else {"name": entry["name"]}


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class Living(Api, CollectionCase):
    def setUp(self):
        super().setUp()
        self.spotify = Spotify(self.songs)
        self.state.collection.fresh_for = 0
        self.state.playlists.pause = 0
        self.state.providers.append(self.spotify)
        self.state.queue._providers["spotify"] = self.spotify
        self.login(ALL)

    def login(self, scope: str, **more):
        spotify_auth._save_token({"access_token": "a", "refresh_token": "r", "expires_at": time.time() + 999, "scope": scope, **more})

    def look(self) -> dict:
        self.call("POST", "/api/playlists/look")
        self.until(lambda: not self.state.playlists.looking)
        answer = self.call("GET", "/api/playlists")[1]
        return {entry["title"]: entry for entry in answer["lists"]}

    def one(self, list_id: str) -> dict:
        return self.call("GET", f"/api/playlists/one?id={list_id}")[1]

    def get(self, *ids, **more) -> dict:
        answer = self.call("POST", "/api/playlists/get", {"ids": list(ids), **more})[1]
        self.assertTrue(self.state.queue.wait_until_idle(8))
        return answer

    def numbers(self, card: dict) -> tuple:
        return card["have"], card["new"], card["failed"]

    def test_only_mine_and_only_those_on_this_pc_are_read(self):
        self.spotify.put("Theirs", 1, owner="you")
        self.spotify.put("Ours", 1, owner="you", together=True)
        for number in range(60):  # more than one page
            self.spotify.put(f"List {number}", 1, 2)
        (self.music / "List 7 [Nov 2026]").mkdir()
        (self.music / "List 7 [Nov 2026]" / "Someone - Song 1.opus").write_bytes(Songs.made)
        found = self.look()
        self.assertEqual(len(found), 62)  # with Liked Songs
        self.assertNotIn("Theirs", found)
        self.assertEqual([title for title, card in found.items() if card["up"]], ["List 7"])
        self.assertEqual(self.numbers(found["List 7"]), (1, 1, 0))
        self.assertEqual(sum(path.endswith("/items") for path in self.spotify.asked), 1)

    def test_from_the_foot_of_the_tree_to_up_to_date(self):
        jam = self.spotify.put("Jam", *range(1, 5))
        self.assertFalse(self.look()["Jam"]["up"])
        self.assertEqual([song["title"] for song in self.one(jam)["songs"]], ["Song 4", "Song 3", "Song 2", "Song 1"])
        self.assertEqual(self.get(jam)["queued"], 4)
        self.assertEqual(self.names(self.downloads), ["Jam"])
        # Nothing changed: it is not read again.
        self.spotify.asked.clear()
        card = self.look()["Jam"]
        self.assertEqual((card["up"], *self.numbers(card)), (True, 4, 0, 0))
        self.assertFalse(any(path.endswith("/items") for path in self.spotify.asked))
        # Two songs came, one left, and it has another name.
        self.spotify.lists[jam[8:]] |= {"name": "Jam 2", "numbers": (2, 3, 4, 5, 6), "version": "2"}
        self.assertEqual(self.numbers(self.look()["Jam 2"]), (3, 2, 0))
        found = self.one(jam)
        self.assertEqual((found["since"], found["gone"], len(found["last"])), ("2026-12-06", 1, 3))
        self.assertEqual(self.get(jam)["queued"], 2)
        self.assertEqual(self.names(self.downloads), ["Jam"])
        self.assertEqual(len(self.names(self.downloads / "Jam")), 6)  # the song that left is still there

    def test_what_is_not_picked_is_not_new_again(self):
        jam = self.spotify.put("Jam", 1, 2, 3)
        self.look()
        self.assertEqual(self.get(jam, songs=["id0001"])["queued"], 1)
        self.assertEqual(self.numbers(self.look()["Jam"]), (1, 0, 0))
        self.assertEqual([song["id"] for song in self.one(jam)["aside"]], ["id0003", "id0002"])
        self.spotify.lists[jam[8:]] |= {"numbers": (1, 2, 3, 4), "version": "2"}
        self.assertEqual(self.numbers(self.look()["Jam"]), (1, 1, 0))
        self.get(jam, songs=[])  # none of them
        self.assertEqual(len(self.one(jam)["aside"]), 3)
        self.assertEqual(self.get(jam, songs=["id0002"])["queued"], 1)  # changed my mind
        self.assertEqual([song["id"] for song in self.one(jam)["aside"]], ["id0004", "id0003"])

    def test_a_song_that_cannot_be_found_is_not_new_for_ever(self):
        jam = self.spotify.put("Jam", 1, 2)
        self.songs.answer = lambda item: "No good match." if item.title == "Song 2" else None
        self.look()
        self.get(jam)
        self.assertEqual(self.numbers(self.look()["Jam"]), (1, 0, 1))

    def test_put_away_and_shared_songs(self):
        jam, mix = self.spotify.put("Jam", 1, 2), self.spotify.put("Mix", 2, 3)
        self.look()
        self.get(jam)
        self.call("POST", "/api/put-away", {"folders": ["spotify/Jam"]})
        self.assertEqual(self.numbers(self.look()["Jam"]), (2, 0, 0))
        answer = self.get(mix)
        self.assertEqual((answer["queued"], answer["copied"]), (2, 1))

    def test_liked_songs(self):
        self.login("playlist-read-private")
        self.spotify.likes = list(range(120, 0, -1))
        self.assertEqual(self.look()["Liked Songs"]["total"], 0)
        self.assertTrue(self.one("spotify:liked")["locked"])
        self.assertFalse(any("tracks" in path for path in self.spotify.asked))
        self.login(ALL)
        self.assertEqual(self.look()["Liked Songs"]["total"], 120)
        self.assertEqual(len(self.one("spotify:liked")["songs"]), 120)
        # Two more on top: only the top is read.
        self.spotify.likes = [122, 121, *self.spotify.likes]
        self.look()
        self.spotify.asked.clear()
        found = self.one("spotify:liked")
        self.assertEqual((found["new"], found["total"], self.spotify.asked), (122, 122, ["/me/tracks"]))
        # One is no longer liked while another came: all of it is read.
        self.spotify.likes = [123, *[number for number in self.spotify.likes if number != 60]]
        self.look()
        found = self.one("spotify:liked")
        self.assertEqual((found["total"], len(found["songs"])), (122, 122))
        self.assertNotIn("id0060", [song["id"] for song in found["songs"]])

    def test_taking_down_and_hanging_up(self):
        jam = self.spotify.put("Jam", 1)
        self.look()
        self.get(jam)
        self.call("POST", "/api/playlists/hang", {"id": jam, "up": False})
        self.assertFalse(self.look()["Jam"]["up"])
        self.assertEqual(len(self.names(self.downloads / "Jam")), 1)
        self.call("POST", "/api/playlists/hang", {"id": jam, "up": True})
        self.assertEqual(self.numbers(self.look()["Jam"]), (1, 0, 0))

    def test_trouble_keeps_what_is_known(self):
        self.spotify.put("Jam", 1)
        self.look()
        self.spotify.broken = "Could not reach Spotify."
        self.assertIn("Jam", self.look())
        self.assertEqual(self.call("GET", "/api/playlists")[1]["problem"], "Could not reach Spotify.")
        self.spotify.broken = ""
        del self.spotify.lists["Jam".ljust(22, "x")]
        self.assertNotIn("Jam", self.look())
        self.assertEqual(self.call("GET", "/api/playlists/one?id=spotify:nothing")[0], 404)

    def test_onto_the_phone(self):
        phone = self.folder / "CrossDevice" / "My Phone" / "storage" / "Music"
        phone.mkdir(parents=True)
        jam, mix = self.spotify.put("Jam", 1, 2, 3), self.spotify.put("Mix", 4)
        self.look()
        self.get(jam, songs=["id0001", "id0002"])
        ask = lambda list_id: self.call("GET", f"/api/playlists/phone?id={list_id}")[1]
        send = lambda list_id: (self.call("POST", "/api/playlists/phone", {"id": list_id, "phone": "My Phone"})[0],
                                self.until(lambda: not self.state.to_phone.sending))[0]
        self.assertFalse(ask(jam)["known"])
        self.state.collection.phones = lambda: [phone]
        self.assertEqual((ask(jam)["known"], ask(jam)["phones"]), (True, []))  # known, but not connected
        self.assertEqual(send(jam), 422)
        self.state.to_phone.connected = lambda folder: True
        self.state.to_phone.arrived = lambda path: path.is_file()
        # Straight from the download folder into a folder with the playlist's name.
        found = ask(jam)["phones"][0]
        self.assertEqual((found["to"], found["new"], found["count"]), ("Jam", True, 2))
        self.assertFalse(self.look()["Jam"]["phone"])
        self.assertEqual(send(jam), 200)
        self.assertEqual(self.names(phone / "Jam"), ["Someone - Song 1.opus", "Someone - Song 2.opus"])
        self.assertEqual(len(self.names(self.downloads / "Jam")), 2)  # they are copied, not moved
        self.assertTrue(self.look()["Jam"]["phone"])
        # Some are put away, one is still in the download folder; the folder on the phone has a month.
        self.call("POST", "/api/put-away", {"folders": ["spotify/Jam"]})
        os.rename(phone / "Jam", phone / "Jam [Nov 2026]")
        self.get(jam, songs=["id0003"])
        found = ask(jam)["phones"][0]
        self.assertEqual((found["to"], found["new"], found["count"], found["there"]), ("Jam [Nov 2026]", False, 1, 2))
        send(jam)
        self.assertEqual((self.names(phone), len(self.names(phone / "Jam [Nov 2026]"))), (["Jam [Nov 2026]"], 3))
        self.assertEqual(ask(jam)["phones"][0]["count"], 0)
        self.assertEqual(ask(mix)["songs"], 0)  # nothing of it is on this PC

    def test_a_youtube_playlist_moves_in(self):
        self.youtube.resolve = lambda link: Resolved("playlist", "Mix", [], source_id="PL1")
        for wrong in ("https://open.spotify.com/playlist/x", "hello"):
            self.assertEqual(self.call("POST", "/api/playlists/add", {"link": wrong})[0], 422)
        self.assertEqual(self.call("POST", "/api/playlists/add", {"link": "youtube.com/list"})[0], 200)
        self.assertTrue(self.look()["Mix"]["up"])

    def test_a_song_that_left_leaves_the_lantern_too(self):
        jam = self.spotify.put("Jam", 1, 2)
        self.look()
        self.get(jam)
        self.spotify.lists[jam[8:]] |= {"numbers": (1, 2, 3), "version": "2"}
        self.assertEqual(self.numbers(self.look()["Jam"]), (2, 1, 0))
        # The song is taken out again. The new version is known, but the songs were not read yet: a click does it.
        self.spotify.lists[jam[8:]] |= {"numbers": (1, 2), "version": "3"}
        self.store.save_lists("spotify", self.state.provider("spotify").my_lists())
        with mock.patch.object(self.state.hub, "publish") as said:
            self.assertEqual(self.one(jam)["new"], 0)
            told = [call.args[0]["card"] for call in said.call_args_list if call.args[0].get("card")]
            self.assertEqual([(card["id"], *self.numbers(card)) for card in told], [(jam, 2, 0, 0)])
            said.reset_mock()
            self.one(jam)  # nothing new, nothing to tell
            self.assertFalse([call for call in said.call_args_list if call.args[0].get("card")])

    def test_back_in_the_app_it_looks_again(self):
        jam = self.spotify.put("Jam", 1)
        self.look()
        quiet = lambda: self.call("POST", "/api/playlists/look", {"quiet": True})[1]["started"]
        self.assertFalse(quiet())  # it has only just looked
        self.state.playlists._looked -= 61
        self.spotify.lists[jam[8:]] |= {"name": "Jam 2", "version": "2"}
        self.assertTrue(quiet())
        self.until(lambda: not self.state.playlists.looking)
        self.assertEqual([row["title"] for row in self.store.lists() if row["source_id"] == jam[8:]], ["Jam 2"])
        self.state.playlists._looked -= 61
        self.state.playlists.problem = "no internet"
        self.assertFalse(quiet())  # after trouble it leaves Spotify alone for longer
        self.state.playlists._looked -= 600
        self.assertTrue(quiet())
        self.until(lambda: not self.state.playlists.looking)

    def test_it_looks_by_itself_once(self):
        self.spotify.put("Jam", 1)
        self.state.playlists.start_delay = 0
        self.state.playlists.start()
        self.until(lambda: self.store.lists() and not self.state.playlists.looking)
        self.spotify.asked.clear()
        self.state.playlists.start()
        self.assertFalse(self.state.playlists.looking or self.spotify.asked)


class Login(unittest.TestCase):
    def test_the_six_months_count_from_the_login(self):
        first = spotify_auth._stored({"access_token": "a", "refresh_token": "r", "scope": ALL})
        with mock.patch.object(time, "time", lambda: first["logged_in_at"] + 5_000_000):
            later = spotify_auth._stored({"access_token": "b"}, first)
        self.assertEqual((later["logged_in_at"], later["refresh_token"], later["scope"]), (first["logged_in_at"], "r", ALL))
        with mock.patch.object(spotify_auth, "_load_token", lambda: later):
            self.assertTrue(spotify_auth.may("user-library-read"))
            self.assertEqual(spotify_auth.ends_at(), first["logged_in_at"] + spotify_auth.LOGIN_LASTS)
        old = {"access_token": "a", "refresh_token": "r"}  # from before this was noted
        with mock.patch.object(spotify_auth, "_load_token", lambda: old):
            self.assertEqual((spotify_auth.may("user-library-read"), spotify_auth.ends_at()), (False, 0))
        self.assertNotIn("logged_in_at", spotify_auth._stored({"access_token": "b"}, old))


for inherited in [name for name in dir(Api) if name.startswith("test_")]:
    setattr(Living, inherited, None)  # those run in test_api already
