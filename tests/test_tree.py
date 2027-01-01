"""Two playlists with one name: only one of them hangs in the tree, and the folder is that one's."""
import unittest
from unittest import mock

from tests.test_collection import Songs
from tests.test_order import entries
from tests.test_playlists import Living as _Living
from thedownloader import covers, orderfiles


class Twins(_Living):
    def setUp(self):
        super().setUp()
        self.state.playlists.write_delay = 0.02
        self.home = self.music / "Jam [Nov 2026]"
        self.home.mkdir()
        for number in (1, 2, 3, 4):
            (self.home / f"Someone - Song {number}.opus").write_bytes(Songs.made)

    def twin(self, mark: str, *numbers, name="Jam") -> str:
        list_id = mark.ljust(22, "x")
        self.spotify.lists[list_id] = {"name": name, "numbers": numbers, "owner": "me", "version": "1"}
        return f"spotify:{list_id}"

    def up(self) -> list[str]:
        """Which hang, after a look."""
        self.look()
        self.until(lambda: self.state.playlists._writer is None)
        return [card["id"] for card in self.call("GET", "/api/playlists")[1]["lists"] if card["up"]]

    def hang(self, list_id: str, up: bool) -> list[str]:
        self.assertEqual(self.call("POST", "/api/playlists/hang", {"id": list_id, "up": up})[0], 200)
        return self.up()

    def owner(self) -> tuple[str, int]:
        file = self.home / "Jam.m3u"
        return orderfiles.whose(file.read_bytes()), len(entries(file))

    def test_the_one_that_fits_the_folder(self):
        old, full = self.twin("old", 1, 2, 9), self.twin("full", 1, 2, 3, 4)
        self.assertEqual(self.up(), [full])
        self.assertEqual(self.numbers(self.one(old)), (2, 1, 0))  # the other one can still be looked at
        # It stays that one, also when the other fits better later.
        self.spotify.lists[full[8:]] |= {"numbers": (1, 7), "version": "2"}
        self.assertEqual(self.up(), [full])

    def test_by_hand(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 1, 2, 3, 4)
        self.assertEqual(self.up(), [one])  # both the same: the first
        self.assertEqual(self.hang(two, True), [one, two])
        self.assertEqual(self.hang(one, False), [two])
        self.assertEqual(self.hang(two, False), [])

    def test_hung_up_by_hand_before(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 1)
        self.state.store.save_lists("spotify", self.spotify.my_lists())
        self.state.store.set_list("spotify", two[8:], shown=1)
        self.assertEqual(self.up(), [two])
        self.assertEqual(self.hang(one, True), [one, two])

    def test_each_with_a_folder_of_its_own(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 5, 6)
        self.up()
        self.get(two)
        self.assertEqual(self.up(), [one, two])
        other = self.twin("other", 1, name="Jam 2")  # no twin, only a similar name
        (self.music / "Jam 2").mkdir()
        (self.music / "Jam 2" / "Someone - Song 1.opus").write_bytes(Songs.made)
        self.assertEqual(self.up(), [one, two, other])

    def test_its_own_picture_decides_between_equals(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 1, 2, 3, 4)
        mine = self.spotify.my_lists
        pictures = {one[8:]: "https://mosaic.scdn.co/640/a", two[8:]: "https://i.scdn.co/image/b"}
        self.spotify.my_lists = lambda: [{**entry, "cover_url": pictures.get(entry["source_id"], "")} for entry in mine()]
        self.assertEqual(self.up(), [two])

    def test_the_folder_goes_over_to_the_twin(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 4, 3, 2)
        self.state.settings.playlist_files = self.state.settings.folder_covers = True
        mine = self.spotify.my_lists
        self.spotify.my_lists = lambda: [{**entry, "cover_url": f"https://i.scdn.co/image/{entry['source_id'][:3]}"} for entry in mine()]
        with mock.patch.object(covers, "picture", lambda url: b"\xff\xd8\xff" + url[-3:].encode()), mock.patch.object(covers, "kind", lambda data: "jpeg_pipe"):
            self.assertEqual(self.up(), [one])
            self.assertEqual((self.owner(), (self.home / "folder.jpg").read_bytes()[3:]), ((one, 4), b"one"))
            del self.spotify.lists[one[8:]]
            self.assertEqual(self.up(), [two])
            self.assertEqual((self.owner()[0], (self.home / "folder.jpg").read_bytes()[3:]), (two, b"two"))
            self.assertEqual(entries(self.home / "Jam.m3u")[:3], [f"Someone - Song {number}.opus" for number in (4, 3, 2)])
            # A file and a picture of somebody else still stay as they are.
            (self.home / "Jam.m3u").write_bytes(orderfiles.make("Jam", "spotify:somebody", []))
            (self.home / "folder.jpg").write_bytes(b"\xff\xd8\xffmine")
            self.spotify.lists[two[8:]] |= {"numbers": (2, 3), "version": "2"}
            self.up()
            self.assertEqual((self.owner()[0], (self.home / "folder.jpg").read_bytes()[3:]), ("spotify:somebody", b"mine"))

    def test_the_twin_gets_another_name(self):
        one, two = self.twin("one", 1, 2, 3, 4), self.twin("two", 4, 3, 2, 1)
        self.state.settings.playlist_files = True
        self.assertEqual((self.up(), self.owner()), ([one], (one, 4)))
        self.spotify.lists[one[8:]] |= {"name": "Old snapshot", "version": "2"}
        self.assertEqual((self.up(), self.owner()), ([two], (two, 4)))
        self.assertEqual(entries(self.home / "Jam.m3u")[0], "Someone - Song 4.opus")

    def test_on_the_phone_too(self):
        phone = self.folder / "CrossDevice" / "My Phone" / "storage" / "Music"
        (phone / self.home.name).mkdir(parents=True)
        for song in self.home.iterdir():
            (phone / self.home.name / song.name).write_bytes(Songs.made)
        self.state.collection.phones = lambda: [phone]
        self.state.to_phone.connected = lambda folder: True
        self.state.to_phone.arrived = lambda path: path.is_file()
        small, full = self.twin("small", 4, 3), self.twin("full", 3, 1, 2, 4)
        self.state.settings.playlist_files = True
        there = phone / self.home.name / "Jam.m3u"

        def send() -> str:
            self.up()
            self.call("POST", "/api/to-phone", {"phone": "My Phone", "folders": [self.home.name]})
            self.until(lambda: not self.state.to_phone.sending)
            return orderfiles.whose(there.read_bytes())

        self.assertEqual((send(), entries(there)), (full, [f"Someone - Song {number}.opus" for number in (3, 1, 2, 4)]))
        del self.spotify.lists[full[8:]]
        self.assertEqual((send(), entries(there)[:2]), (small, [f"Someone - Song {number}.opus" for number in (4, 3)]))


for _name in dir(_Living):  # its own checks run in test_playlists
    if _name.startswith("test"):
        setattr(Twins, _name, None)
del _Living
