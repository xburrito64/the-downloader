"""Songs that were moved, playlists that share songs, and putting away. The songs are real, tiny opus files."""
import json
import os
import shutil
import subprocess
import time
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest import mock

from tests.helpers import FakeProvider, QueueCase
from tests.test_api import Api
from thedownloader import collection, putaway, startup, tagging
from thedownloader.collection import Collection
from thedownloader.providers.base import Item, Resolved
from thedownloader.providers.spotify import SpotifyProvider
from thedownloader.putaway import PutAway

FFMPEG = startup.find_program("ffmpeg")
SECONDS = 2


def track(number: int, **more) -> Item:
    values = {"duration_seconds": SECONDS, "isrc": f"QZTEST{number:05d}", **more}
    return Item("spotify", f"id{number:04d}", "", f"Song {number}", "Someone", **values)


class Songs(FakeProvider):
    """Stands in for Spotify and saves real audio, so the tags can be read back."""

    made: bytes = b""

    def __init__(self):
        super().__init__("spotify")
        self.refuse_copies = False

    def download(self, item, options, on_progress, should_stop):
        path = super().download(item, options, on_progress, should_stop)
        path.write_bytes(Songs.made)
        tagging.tag(path, item, None)
        return path


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class CollectionCase(QueueCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not Songs.made:
            Songs.made = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"sine=duration={SECONDS}", "-c:a", "libopus",
                                         "-b:a", "16k", "-f", "opus", "-"], capture_output=True, check=True).stdout

    def setUp(self):
        super().setUp()
        self.music = self.folder / "OneDrive" / "My Music"
        self.music.mkdir(parents=True)
        self.settings.music_dir = str(self.music)
        self.downloads = Path(self.settings.output_dir) / "Spotify"
        self.songs = Songs()

    def today(self, year: int, month: int) -> None:
        patch = mock.patch.object(putaway.time, "localtime", lambda *a: time.strptime(f"{year}-{month}", "%Y-%m"))
        patch.start()
        self.addCleanup(patch.stop)

    def know(self) -> Collection:
        known = Collection(self.store, self.settings, self.events.append)
        known.fresh_for = 0
        self.addCleanup(known.close)
        return known

    def ready(self):
        """A running queue that knows the folders, and Put away."""
        queue = self.queue(self.songs)
        queue.collection = self.know()
        queue.start()
        return queue, PutAway(self.store, self.settings, queue.collection, self.events.append)

    def get(self, queue, items, group="", **more):
        added = queue.add(items, "audio", "original", "best", group, **more)
        self.assertTrue(queue.wait_until_idle(8))
        return added

    def read(self, known):
        known.refresh(force=True)
        if known._reader:
            known._reader.join(5)

    def names(self, folder: Path) -> list[str]:
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


class Recognising(CollectionCase):
    def save(self, path: Path, item: Item) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Songs.made)
        tagging.tag(path, item, None)
        return path

    def test_an_artist_with_a_comma_is_one_artist(self):
        from mutagen import File
        from thedownloader.providers.spotify import _to_item
        names = ["Tyler, The Creator", "Kali Uchis"]
        from_spotify = _to_item({"id": "x", "name": "See You Again", "artists": [{"name": name} for name in names]})
        kept = Item(**json.loads(json.dumps(asdict(from_spotify))))  # as it waits in the queue
        unknown = Item("spotify", "y", "", "Title", "One, Two")  # a list that does not tell them apart
        for ending, codec in ((".opus", None), (".mp3", "libmp3lame"), (".m4a", "aac")):
            path = self.music / f"song{ending}"
            if not codec:
                self.save(path, kept)
            else:
                subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(self.music / "song.opus"), "-map", "0:a", "-c:a", codec, str(path)], check=True)
            for item, want in ((kept, names), (unknown, ["One", "Two"])):
                tagging.tag(path, item, None)
                self.assertEqual(File(path, easy=True)["artist"], [item.artist] if ending == ".m4a" else want, ending)
            tagging.tag(path, kept, None)
            words = tagging.read(path)
            self.assertEqual((words["artist"], words["artists"]), (", ".join(names), [] if ending == ".m4a" else names))
            self.assertTrue(tagging.retag(path, Item("", "", "", "New", words["artist"], artists=words["artists"]), None))
            if ending != ".m4a":
                self.assertEqual(File(path, easy=True)["artist"], names)

    def test_a_song_is_known_after_it_was_moved_and_renamed(self):
        path = self.save(self.music / "Jammies [Nov 2026]" / "totally different.opus", track(1))
        known = self.know()
        self.read(known)
        self.assertEqual([song.path for song in known.find(track(1))], [str(path)])
        self.assertEqual(known.find(track(2)), [])

    def test_all_formats_carry_the_number(self):
        for suffix, codec in ((".m4a", "aac"), (".mp3", "libmp3lame")):
            path = self.music / f"x{suffix}"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", codec, str(path)], check=True)
            tagging.tag(path, track(7), None)
            self.assertEqual(tagging.read_identity(path), ("QZTEST00007", 2), suffix)

    def test_by_name_when_there_is_no_number(self):
        self.save(self.music / "A" / "Someone - Song 1.opus", track(1, isrc=""))
        known = self.know()
        self.read(known)
        self.assertEqual(len(known.find(track(1))), 1)
        self.assertEqual(known.find(track(1, duration_seconds=200)), [])   # same name, another recording

    def test_a_file_in_the_cloud_is_never_opened(self):
        self.save(self.music / "A" / "Someone - Song 1.opus", track(1))
        with mock.patch.object(collection, "_CLOUD", 0xFFFFFFFF), mock.patch.object(tagging, "read_identity") as read:
            known = self.know()
            self.read(known)
            self.assertEqual(len(known.find(track(1, isrc=""))), 1)
        read.assert_not_called()

    def test_what_was_read_is_remembered_also_when_it_leaves_for_the_cloud(self):
        self.save(self.music / "A" / "x.opus", track(1))
        self.read(self.know())
        with mock.patch.object(collection, "_CLOUD", 0xFFFFFFFF), mock.patch.object(tagging, "read_identity") as read:
            known = self.know()
            (self.music / "B").mkdir()
            os.rename(self.music / "A" / "x.opus", self.music / "B" / "x.opus")
            self.read(known)
            self.assertEqual([Path(song.path).parent.name for song in known.find(track(1))], ["B"])
        read.assert_not_called()

    def test_two_files_that_look_alike_are_read_instead_of_guessed(self):
        for number in (1, 2):
            path = self.save(self.music / "A" / f"{number}.opus", track(number))
            os.utime(path, (1e9, 1e9))
        known = self.know()
        self.read(known)
        os.rename(self.music / "A" / "1.opus", self.music / "A" / "x.opus")
        os.unlink(self.music / "A" / "2.opus")
        self.read(known)
        self.assertEqual((len(known.find(track(1))), known.find(track(2))), (1, []))

    def test_the_phone(self):
        phone = self.folder / "phone" / "storage" / "Music"
        self.save(phone / "A" / "Someone - Song 1.opus", track(1))
        known = self.know()
        known.phones = lambda: [phone]
        self.assertFalse(known.on_phone(track(1)))
        self.read(known)
        self.until(lambda: known.on_phone(track(1)))
        self.assertEqual(known.find(track(1)), [])      # it is not on this PC
        shutil.rmtree(phone)                             # the phone is out of reach
        known._phone_looked = -1e9
        self.read(known)
        known._phone_reader.join(5)
        self.assertTrue(known.on_phone(track(1)))

    def test_a_song_moved_onto_the_phone_is_found_there_at_once(self):
        phone = self.folder / "phone" / "Music"
        phone.mkdir(parents=True)
        path = self.save(self.music / "A" / "Someone - Song 1.opus", track(1))
        known = self.know()
        known.phones = lambda: [phone]
        self.read(known)
        self.until(lambda: not known.reading)
        shutil.move(path, phone / "another name.opus")
        known.refresh(force=True)
        self.until(lambda: not known.reading)
        self.assertTrue(known.on_phone(track(1)))

    def test_a_music_folder_that_is_not_there_keeps_what_is_known(self):
        self.save(self.music / "A" / "x.opus", track(1))
        known = self.know()
        self.read(known)
        os.rename(self.music, self.folder / "unplugged")
        self.read(known)
        self.assertEqual(known.find(track(1)), [])
        os.rename(self.folder / "unplugged", self.music)
        self.assertEqual(len(known.find(track(1))), 1)

    def test_finding_a_playlists_folder(self):
        for name, numbers in (("Calm [Nov 2026]", range(3)), ("Calm 1.1 [Nov 2026]", range(3, 9)), ("Old name", range(20, 30))):
            for number in numbers:
                self.save(self.music / name / f"Someone - Song {number}.opus", track(number))
        known = self.know()
        self.read(known)
        home = lambda title, items=(), remembered="": getattr(known.home_for(title, list(items), remembered), "name", None)
        self.assertEqual((home("Calm"), home("Calm 1.1"), home("Cal")), ("Calm [Nov 2026]", "Calm 1.1 [Nov 2026]", None))
        self.assertEqual(home("New name", [track(n) for n in range(20, 31)]), "Old name")
        self.assertIsNone(home("A mix of everything", [track(n) for n in range(0, 30)]))
        self.assertEqual(home("Whatever", (), str(self.music / "Old name")), "Old name")


class SharedSongs(CollectionCase):
    def test_each_playlist_gets_its_own_copy_and_youtube_is_asked_once(self):
        queue, _away = self.ready()
        self.get(queue, [track(1), track(2)], "Jammies")
        added = self.get(queue, [track(2), track(3)], "Calm")
        self.assertEqual([bool(entry.job.copy_of) for entry in added], [True, False])
        self.assertEqual(self.names(self.downloads / "Calm"), ["Someone - Song 2.opus", "Someone - Song 3.opus"])
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus", "Someone - Song 2.opus"])
        self.assertEqual(sorted(self.songs.asked), ["Song 1", "Song 2", "Song 3"])
        self.assertEqual([entry.result for entry in self.get(queue, [track(2), track(3)], "Calm")], ["already downloaded"] * 2)

    def test_two_playlists_added_right_after_each_other(self):
        self.settings.max_parallel_downloads = 1
        queue = self.queue(self.songs)
        queue.collection = self.know()
        queue.add([track(1), track(2)], "audio", "original", "best", "Jammies")
        queue.add([track(2)], "audio", "original", "best", "Calm")
        queue.start()
        self.assertTrue(queue.wait_until_idle(8))
        self.assertEqual(self.songs.asked, ["Song 1", "Song 2"])
        self.assertEqual(self.names(self.downloads / "Calm"), ["Someone - Song 2.opus"])

    def test_a_song_in_the_music_folder_counts(self):
        queue, _away = self.ready()
        self.get(queue, [track(1), track(2)], "Jammies")
        shutil.move(self.downloads / "Jammies", self.music / "Jammies [Nov 2026]")   # by hand, in the Explorer
        self.read(queue.collection)
        home = queue.collection.home_for("Jammies", [])
        again = self.get(queue, [track(1), track(2), track(3)], "Jammies", home=home)
        self.assertEqual([entry.result for entry in again], ["already downloaded", "already downloaded", "queued"])
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 3.opus"])
        self.get(queue, [track(1)], "Calm")
        self.assertEqual(self.names(self.downloads / "Calm"), ["Someone - Song 1.opus"])
        self.assertEqual(sorted(self.songs.asked), ["Song 1", "Song 2", "Song 3"])

    def test_a_copy_whose_original_vanished_is_downloaded(self):
        queue = self.queue(self.songs)
        queue.collection = self.know()
        queue.start()
        self.get(queue, [track(1)], "Jammies")
        queue.pause_all()
        with mock.patch.object(shutil, "copy2", side_effect=OSError("cloud not reachable")):
            self.get(queue, [track(1)], "Calm")
        self.assertEqual(self.songs.asked, ["Song 1", "Song 1"])
        self.assertEqual(self.names(self.downloads / "Calm"), ["Someone - Song 1.opus"])

    def test_copies_do_not_wait_for_youtube(self):
        queue, _away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        queue._pace.hold, queue._pace.until = "slow", 9e9
        self.assertEqual(self.get(queue, [track(1)], "Calm")[0].result, "queued")
        self.assertEqual(self.names(self.downloads / "Calm"), ["Someone - Song 1.opus"])

    def test_mp3_is_not_filled_up_with_opus(self):
        queue, _away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        added = queue.add([track(1)], "audio", "mp3", "best", "Calm")
        self.assertEqual(added[0].job.copy_of, "")
        queue.wait_until_idle(5)

    def test_a_single_song_that_is_somewhere_is_enough(self):
        queue, _away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        self.assertEqual(self.get(queue, [track(1)])[0].result, "already downloaded")

    def test_getting_a_vanished_song_again(self):
        queue, _away = self.ready()
        job = self.get(queue, [track(1)], "Jammies")[0].job
        self.assertFalse(queue.again(job.id))        # it is there
        os.unlink(self.downloads / "Jammies" / "Someone - Song 1.opus")
        self.assertTrue(queue.again(job.id))
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus"])

    def test_another_match_replaces_the_song_where_it_is_now(self):
        queue, _away = self.ready()
        job = self.get(queue, [track(1)], "Jammies")[0].job
        shutil.move(self.downloads / "Jammies", self.music / "Jammies")
        self.read(queue.collection)
        self.assertTrue(queue.rematch(job.id, "abcdefghijk"))
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.names(self.music / "Jammies"), ["Someone - Song 1.opus"])
        self.assertEqual(self.names(self.downloads / "Jammies"), [])


    def test_the_right_copy_is_replaced(self):
        queue, _away = self.ready()
        self.get(queue, [track(1)], "Aaa")
        job = self.get(queue, [track(1)], "Jammies.")[0].job
        for name in ("Aaa", "Jammies"):
            shutil.move(self.downloads / name, self.music / f"{name} [Nov 2026]")
        self.read(queue.collection)
        self.assertEqual(queue.file_of(self.store.get(job.id)).parent.name, "Jammies [Nov 2026]")
        other = (self.music / "Aaa [Nov 2026]" / "Someone - Song 1.opus").stat().st_mtime_ns
        self.assertTrue(queue.rematch(job.id, "abcdefghijk"))
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.store.get(job.id).file_path, str(self.music / "Jammies [Nov 2026]" / "Someone - Song 1.opus"))
        self.assertEqual((self.music / "Aaa [Nov 2026]" / "Someone - Song 1.opus").stat().st_mtime_ns, other)


class PuttingAway(CollectionCase):
    def test_away_and_back(self):
        self.today(2026, 11)
        queue, away = self.ready()
        (self.music / "Jammies [Nov 2026]").mkdir()
        (self.music / "Jammies [Nov 2026]" / "Someone - Song 9.opus").write_bytes(b"older")
        self.get(queue, [track(1), track(2)], "Jammies")
        self.get(queue, [track(3)])
        groups = away.waiting()
        self.assertEqual([(g["title"], g["to"], g["new"], g["count"]) for g in groups],
                         [("Jammies", "Jammies [Nov 2026]", False, 2), ("Single songs from Spotify", "Songs", True, 1)])
        self.assertEqual(away.go([group["id"] for group in groups]), {"moved": 3, "stayed": [], "renamed": []})
        self.assertEqual(self.names(self.music / "Jammies [Nov 2026]"), [f"Someone - Song {n}.opus" for n in (1, 2, 9)])
        self.assertEqual(self.names(self.downloads), [])         # nothing left, and no empty folder either
        self.assertEqual({Path(job.file_path).is_file() for job in self.store.list(("done",))}, {True})
        self.assertEqual(away.waiting(), [])
        self.assertEqual(away.undo(), {"moved": 3, "stayed": []})
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus", "Someone - Song 2.opus"])
        self.assertEqual(self.names(self.music), ["Jammies [Nov 2026]"])
        self.assertEqual({Path(job.file_path).is_file() for job in self.store.list(("done",))}, {True})
        self.assertEqual(away.can_undo, 0)

    def test_nothing_is_ever_replaced(self):
        queue, away = self.ready()
        self.get(queue, [track(1), track(2)], "Jammies")
        there = self.music / "Jammies"
        there.mkdir()
        (there / "Someone - Song 1.opus").write_bytes(b"something of mine")
        shutil.copy(self.downloads / "Jammies" / "Someone - Song 2.opus", there)
        self.assertEqual([(group["count"], group["stuck"]) for group in away.waiting()], [(1, 1)])
        self.assertEqual(away.go(["spotify/Jammies"]), {"moved": 1, "stayed": [], "renamed": []})
        self.assertEqual((there / "Someone - Song 1.opus").read_bytes(), b"something of mine")
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus"])
        away.undo()                                             # the song that was there before stays there
        self.assertIn("Someone - Song 2.opus", self.names(there))

    def test_an_open_file_stays(self):
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        with open(self.downloads / "Jammies" / "Someone - Song 1.opus", "rb"):
            result = away.go(["spotify/Jammies"])
        self.assertEqual(result, {"moved": 0, "stayed": [{"title": "Someone - Song 1", "why": "It is open in another program."}], "renamed": []})

    def test_another_drive(self):
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        rename, seen = os.rename, []

        def other_drive(old, new):
            seen.append(old)
            if len(seen) == 1:
                raise OSError(18, "Invalid cross-device link")
            rename(old, new)
        with mock.patch.object(putaway.os, "rename", other_drive):
            self.assertEqual(away.go(["spotify/Jammies"])["moved"], 1)
        self.assertEqual((self.names(self.music / "Jammies"), self.names(self.downloads)), (["Someone - Song 1.opus"], []))

    def test_unfinished_downloads_and_made_up_folders_are_left_alone(self):
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        self.store.set_status(1, "paused")
        self.assertEqual(away.waiting(), [])
        self.assertEqual(away.go(["spotify/..", "../x", "spotify/Jammies"]), {"moved": 0, "stayed": [], "renamed": []})


class TheMonth(CollectionCase):
    """A month in a folder's name says when it was last updated."""

    def shelf(self, *names):
        for name in names:
            (self.music / name).mkdir()
            shutil.copy(self.example, self.music / name / "Someone - Song 9.opus")

    def setUp(self):
        super().setUp()
        self.example = self.folder / "example.opus"
        self.example.write_bytes(Songs.made)
        tagging.tag(self.example, track(9), None)
        self.today(2027, 1)

    def test_names(self):
        now = time.strptime("2027-01", "%Y-%m")
        for name, new in (("Jammies [Nov 2026]", "Jammies [Jan 2027]"), ("Calm 1.1 [November 2026]", "Calm 1.1 [January 2027]"),
                          ("A [b] [dec 2026]", "A [b] [Jan 2027]"), ("Jammies [Jan 2027]", "Jammies [Jan 2027]"),
                          ("Later [Mar 2027]", "Later [Mar 2027]"), ("Your Top Songs 2022", "Your Top Songs 2022"),
                          ("Live [2022]", "Live [2022]"), ("Mix [Nov 2026] old", "Mix [Nov 2026] old"), ("[Nov 2026]", "[Nov 2026]")):
            self.assertEqual(putaway.with_this_month(name, now), new)

    def test_there_and_back(self):
        self.shelf("Jammies [Nov 2026]", "Calm [Nov 2026]")
        (self.music / "Jammies [Nov 2026]" / "cover.jpg").write_bytes(b"picture")
        queue, away = self.ready()
        self.read(queue.collection)
        old = self.get(queue, [track(9)], "Jammies", home=self.music / "Jammies [Nov 2026]")[0].job
        self.get(queue, [track(1)], "Jammies")
        self.store.save_playlist("spotify", "p1", "playlist", "Jammies", "", "Jammies", [track(1)], [])
        self.store.set_home("spotify", "p1", str(self.music / "Jammies [Nov 2026]"))
        self.assertEqual([(group["to"], group["becomes"]) for group in away.waiting()], [("Jammies [Nov 2026]", "Jammies [Jan 2027]")])
        self.assertEqual(away.go(["spotify/Jammies"]), {"moved": 1, "stayed": [],
                                                       "renamed": [{"was": "Jammies [Nov 2026]", "is": "Jammies [Jan 2027]"}]})
        self.assertEqual(self.names(self.music), ["Calm [Nov 2026]", "Jammies [Jan 2027]"])   # the other one was not updated
        self.assertEqual(self.names(self.music / "Jammies [Jan 2027]"), ["Someone - Song 1.opus", "Someone - Song 9.opus", "cover.jpg"])
        self.assertEqual({Path(job.file_path).is_file() for job in self.store.list(("done", "skipped"))}, {True})
        self.assertEqual(self.store.get(old.id).file_path, str(self.music / "Jammies [Jan 2027]" / "Someone - Song 9.opus"))
        self.assertEqual(self.store.playlist("spotify", "p1")["home"], str(self.music / "Jammies [Jan 2027]"))
        self.assertEqual({Path(song.path).parent.name for song in queue.collection.find(track(9))},
                         {"Calm [Nov 2026]", "Jammies [Jan 2027]"})
        self.assertEqual(away.undo(), {"moved": 1, "stayed": []})
        self.assertEqual(self.names(self.music), ["Calm [Nov 2026]", "Jammies [Nov 2026]"])
        self.assertEqual(self.names(self.music / "Jammies [Nov 2026]"), ["Someone - Song 9.opus", "cover.jpg"])
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus"])
        self.assertEqual({Path(job.file_path).is_file() for job in self.store.list(("done", "skipped"))}, {True})
        self.assertEqual(self.store.playlist("spotify", "p1")["home"], str(self.music / "Jammies [Nov 2026]"))

    def test_a_song_that_is_playing_keeps_the_old_name_until_next_time(self):
        self.shelf("Jammies [Nov 2026]")
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        with open(self.music / "Jammies [Nov 2026]" / "Someone - Song 9.opus", "rb"):
            self.assertEqual(away.go(["spotify/Jammies"]), {"moved": 1, "stayed": [], "renamed": []})
        self.assertEqual(self.names(self.music / "Jammies [Nov 2026]"), ["Someone - Song 1.opus", "Someone - Song 9.opus"])
        self.get(queue, [track(2)], "Jammies")
        self.assertEqual(away.go(["spotify/Jammies"])["renamed"][0]["is"], "Jammies [Jan 2027]")

    def test_taking_back_while_a_song_is_playing(self):
        self.shelf("Jammies [Nov 2026]")
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        away.go(["spotify/Jammies"])
        with open(self.music / "Jammies [Jan 2027]" / "Someone - Song 9.opus", "rb"):
            self.assertEqual(away.undo(), {"moved": 1, "stayed": []})
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 1.opus"])
        self.assertEqual(self.names(self.music / "Jammies [Jan 2027]"), ["Someone - Song 9.opus"])

    def test_a_folder_that_has_the_new_name_already_is_left_alone(self):
        self.shelf("Jammies [Nov 2026]", "Jammies [Jan 2027]")
        os.utime(self.music / "Jammies [Nov 2026]" / "Someone - Song 9.opus", (4e9, 4e9))
        queue, away = self.ready()
        self.get(queue, [track(1)], "Jammies")
        self.assertEqual([(group["to"], group["becomes"]) for group in away.waiting()], [("Jammies [Nov 2026]", "")])
        self.assertEqual(away.go(["spotify/Jammies"])["renamed"], [])
        self.assertEqual(self.names(self.music), ["Jammies [Jan 2027]", "Jammies [Nov 2026]"])

    def test_a_new_folder_gets_no_month(self):
        queue, away = self.ready()
        self.get(queue, [track(1)], "Fresh")
        away.go(["spotify/Fresh"])
        self.assertEqual(self.names(self.music), ["Fresh"])


class LeftOut(unittest.TestCase):
    def test_a_playlist_says_what_it_cannot_give(self):
        provider = SpotifyProvider("id", None)
        good = {"type": "track", "id": "a", "name": "Good", "artists": [{"name": "Me"}]}
        provider._get = lambda url, params=None: {"name": "Mix"}
        provider._pages = lambda url, params: [{"item": good}, {"item": {**good, "is_local": True, "id": None, "name": "Demo"}},
                                               {"item": {"type": "episode", "id": "b", "name": "Talk 12"}}, {"item": None}]
        found = provider._resolve_playlist("x" * 22)
        self.assertEqual([item.title for item in found.items], ["Good"])
        self.assertEqual(found.left_out, [{"title": "Me - Demo", "why": "own file"}, {"title": "Talk 12", "why": "podcast episode"},
                                          {"title": "", "why": "no longer on Spotify"}])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class Together(Api, CollectionCase):
    """The same through the real local server."""

    def setUp(self):
        super().setUp()
        self.state.collection.fresh_for = 0
        self.state.providers.append(self.songs)
        self.state.queue._providers["spotify"] = self.songs
        self.title, self.items = "Jammies", [track(1), track(2)]
        self.songs.handles = lambda link: "spotify" in link
        self.songs.resolve = lambda link: Resolved("playlist", self.title, self.items, source_id="p1",
                                                   left_out=[{"title": "Talk", "why": "podcast episode"}])

    def paste(self):
        return self.call("POST", "/api/resolve", {"link": "spotify"})[1]

    def download(self, **more):
        found = self.paste()
        answer = self.call("POST", "/api/queue", {"resolve_id": found["resolve_id"], **more})[1]
        self.assertTrue(self.state.queue.wait_until_idle(8))
        return answer

    def test_the_whole_way(self):
        self.assertEqual(self.paste()["left_out"], [{"title": "Talk", "why": "podcast episode"}])
        self.assertEqual(self.download()["queued"], 2)
        waiting = self.call("GET", "/api/put-away")[1]
        self.assertEqual((waiting["count"], waiting["groups"][0]["to"]), (2, "Jammies"))
        self.assertEqual(self.call("POST", "/api/put-away", {"folders": ["spotify/Jammies"]})[1]["moved"], 2)
        self.title, self.items = "Jammies, but renamed", [track(1), track(2), track(3)]
        found = self.paste()
        self.assertEqual(([item["already"] for item in found["items"]], found["folder"], found["home"]),
                         (["downloaded", "downloaded", ""], "Jammies", "Jammies"))
        self.download()
        self.assertEqual(self.names(self.downloads / "Jammies"), ["Someone - Song 3.opus"])
        self.assertEqual(self.names(self.downloads), ["Jammies"])

    def test_the_library_says_where_files_are(self):
        self.download()
        where = lambda: {entry["title"]: (entry["where"], entry["where_name"]) for entry in self.call("GET", "/api/history")[1]}
        self.assertEqual(where(), {"Song 1": ("", ""), "Song 2": ("", "")})
        (self.music / "Elsewhere").mkdir()
        os.rename(self.downloads / "Jammies" / "Someone - Song 1.opus", self.music / "Elsewhere" / "x.opus")
        os.unlink(self.downloads / "Jammies" / "Someone - Song 2.opus")
        self.until(lambda: where() == {"Song 1": ("moved", "Elsewhere"), "Song 2": ("gone", "")})
        self.assertEqual(self.call("GET", "/api/history/failed")[1], {"count": 0, "gone": 1})
        gone = self.call("GET", "/api/history?only=gone")[1]
        self.assertEqual(self.call("POST", f"/api/jobs/{gone[0]['id']}/again")[0], 200)
        self.until(lambda: where().get("Song 2") == ("", ""))
        self.assertEqual(self.call("GET", "/api/history?only=gone")[1], [])

    def test_two_playlists_with_the_same_name(self):
        self.download()
        self.songs.resolve = lambda link: Resolved("playlist", "Jammies", [track(5)], source_id="p2")
        self.assertEqual(self.paste()["folder"], "Jammies (2)")

    def test_again_is_only_for_what_was_picked_again(self):
        self.download()
        self.songs.asked.clear()
        self.download(force=[0])
        self.assertEqual(self.songs.asked, ["Song 1"])

    def test_the_music_folder_is_checked(self):
        for wrong in (str(self.folder / "nowhere"), Path(self.folder).anchor, self.settings.output_dir, str(self.downloads)):
            self.downloads.mkdir(parents=True, exist_ok=True)
            self.assertEqual(self.call("PUT", "/api/settings", {"music_dir": wrong})[0], 422, wrong)
        self.assertEqual(self.call("PUT", "/api/settings", {"music_dir": ""})[0], 200)
        self.assertEqual(self.call("GET", "/api/put-away")[1]["groups"], [])


for inherited in [name for name in dir(Api) if name.startswith("test_")]:
    setattr(Together, inherited, None)  # those run in test_api already
