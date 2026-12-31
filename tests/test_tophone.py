"""Sending songs to the phone. The phone is a folder here; the songs are real, tiny opus files."""
import os
import shutil
import threading
from pathlib import Path
from unittest import mock

from tests.test_collection import CollectionCase, Songs, Together, track
from thedownloader import tagging, tophone
from thedownloader.putaway import NoMusicFolder, without_month
from thedownloader.tophone import NoPhone, ToPhone

NAME = "My Phone"


class PhoneCase(CollectionCase):
    def setUp(self):
        super().setUp()
        self.phone = self.folder / "CrossDevice" / NAME / "storage" / "Music"
        self.phone.mkdir(parents=True)
        for name, value in (("PATIENCE", 0.6), ("_LOOK", 0.02)):
            patch = mock.patch.object(tophone, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def save(self, folder: Path, *numbers: int) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        for number in numbers:
            path = folder / f"Someone - Song {number}.opus"
            path.write_bytes(Songs.made)
            tagging.tag(path, track(number), None)

    def sender(self) -> ToPhone:
        known = self.know()
        known.phones = lambda: [self.phone, self.folder / "CrossDevice" / "an old one" / "storage" / "Music"]
        sender = ToPhone(known, self.events.append)
        sender.connected = lambda folder: folder == self.phone
        sender.arrived = lambda path: path.is_file()
        self.addCleanup(sender.close)
        self.read(known)
        return sender

    def send(self, sender: ToPhone, *folders: str) -> dict:
        sender.send(NAME, list(folders))
        sender._thread.join(8)
        self.assertFalse(sender.sending)
        return sender.now

    def missing(self, sender: ToPhone) -> list[tuple]:
        return [(shelf["title"], shelf["to"], shelf["new"], shelf["count"], shelf["there"]) for shelf in sender.missing(self.phone)]


class Sending(PhoneCase):
    def test_only_what_is_missing_is_sent(self):
        self.save(self.music / "Jammies", 1, 2, 3)
        self.save(self.music / "Calm", 1, 4)
        self.save(self.phone / "Jammies", 1)
        self.save(self.phone / "Her own", 9)
        sender = self.sender()
        self.assertEqual(self.missing(sender), [("Jammies", "Jammies", False, 2, 1), ("Calm", "Calm", True, 2, 0)])
        now = self.send(sender, "Jammies", "nowhere", "..")
        self.assertEqual((now["state"], now["sent"], now["total"], now["late"], now["problem"], now["stayed"]), ("done", 2, 2, 0, "", []))
        self.assertEqual(self.names(self.phone), ["Her own", "Jammies"])
        self.assertEqual(self.names(self.phone / "Jammies"), [f"Someone - Song {n}.opus" for n in (1, 2, 3)])
        for number in (2, 3):
            name = f"Someone - Song {number}.opus"
            self.assertEqual((self.phone / "Jammies" / name).read_bytes(), (self.music / "Jammies" / name).read_bytes())
        self.assertEqual(self.missing(sender)[0], ("Jammies", "Jammies", False, 0, 3))
        self.assertTrue(sender._collection.on_phone(track(3)))
        self.assertEqual(self.send(sender, "Jammies")["total"], 0)

    def test_a_folder_with_another_month_is_the_same_one(self):
        for name, plain in (("Calm 1.1 [Nov 2026]", "Calm 1.1"), ("Live [2022]", "Live [2022]"), ("Calm", "Calm")):
            self.assertEqual(without_month(name), plain)
        self.save(self.music / "Jammies [Jan 2027]", 1, 2)
        self.save(self.phone / "Jammies [Nov 2026]", 1)
        self.save(self.phone / "Jammies V2 [Nov 2026]", 2)
        sender = self.sender()
        self.assertEqual(self.missing(sender), [("Jammies [Jan 2027]", "Jammies [Nov 2026]", False, 1, 1)])
        now = self.send(sender, "Jammies [Jan 2027]")
        self.assertEqual((now["renamed"], now["kept"]), ([{"was": "Jammies [Nov 2026]", "is": "Jammies [Jan 2027]"}], []))
        self.assertEqual(self.names(self.phone), ["Jammies V2 [Nov 2026]", "Jammies [Jan 2027]"])
        self.assertEqual(len(self.names(self.phone / "Jammies [Jan 2027]")), 2)
        for number in (1, 2):  # and the Library knows where they are now, without asking the phone
            self.assertTrue(os.path.isfile(sender._collection.on_phone(track(number)).path))
        self.assertEqual(self.missing(sender), [("Jammies [Jan 2027]", "Jammies [Jan 2027]", False, 0, 2)])

    def becomes(self, sender: ToPhone) -> dict:
        return {shelf["title"]: shelf["becomes"] for shelf in sender.missing(self.phone)}

    def test_a_month_that_is_all_that_is_old(self):
        self.save(self.music / "Jammies [Dec 2026]", 1)
        self.save(self.phone / "Jammies [Nov 2026]", 1, 5)
        self.save(self.music / "Calm [Dec 2026]", 2)      # no month on the phone: that is how it is wanted there
        self.save(self.phone / "Calm", 2)
        self.save(self.music / "Comfi [Nov 2026]", 3)     # a newer month on the phone: updated by hand
        self.save(self.phone / "Comfi [Dec 2026]", 3)
        sender = self.sender()
        self.assertEqual(self.becomes(sender), {"Jammies [Dec 2026]": "Jammies [Dec 2026]", "Calm [Dec 2026]": "", "Comfi [Nov 2026]": ""})
        now = self.send(sender, "Jammies [Dec 2026]", "Calm [Dec 2026]", "Comfi [Nov 2026]")
        self.assertEqual((now["state"], now["total"], len(now["renamed"])), ("done", 0, 1))
        self.assertEqual(self.names(self.phone), ["Calm", "Comfi [Dec 2026]", "Jammies [Dec 2026]"])
        self.assertEqual(len(self.names(self.phone / "Jammies [Dec 2026]")), 2)   # also a song this PC does not have

    def test_a_month_only_changes_when_everything_arrived(self):
        self.save(self.music / "Jammies [Dec 2026]", 1, 2)
        self.save(self.phone / "Jammies [Nov 2026]", 1)
        sender = self.sender()
        with mock.patch.object(Path, "read_bytes", side_effect=OSError("the cloud does not answer")):
            self.assertEqual(self.send(sender, "Jammies [Dec 2026]")["renamed"], [])   # nothing new went in
        first = self.phone / "Jammies [Nov 2026]" / "Someone - Song 1.opus"
        sender.arrived = lambda path: path == first
        now = self.send(sender, "Jammies [Dec 2026]")
        self.assertEqual((now["problem"], now["late"], now["renamed"], now["kept"]), ("away", 1, [], []))
        self.assertEqual(self.becomes(sender), {"Jammies [Dec 2026]": ""})   # not while a song is on its way into it
        sender.arrived = lambda path: path.is_file()
        self.assertEqual(self.becomes(sender), {"Jammies [Dec 2026]": "Jammies [Dec 2026]"})

    def test_a_phone_that_keeps_its_names(self):
        self.save(self.music / "Jammies [Dec 2026]", 1, 2)
        self.save(self.phone / "Jammies [Nov 2026]", 1)
        sender = self.sender()
        with mock.patch.object(tophone.os, "rename", side_effect=PermissionError(13, "access to the cloud file is denied")):
            now = self.send(sender, "Jammies [Dec 2026]")
        self.assertEqual((now["sent"], now["problem"], now["renamed"], now["kept"]), (1, "", [], ["Jammies [Nov 2026]"]))
        self.assertEqual(self.becomes(sender), {"Jammies [Dec 2026]": ""})   # it is not tried again and again
        self.assertEqual(self.missing(sender), [("Jammies [Dec 2026]", "Jammies [Nov 2026]", False, 0, 2)])

    def test_nothing_on_the_phone_is_replaced(self):
        self.save(self.music / "Jammies", 1, 2)
        (self.phone / "Jammies").mkdir()
        (self.phone / "Jammies" / "Someone - Song 1.opus").write_bytes(b"the older version")
        sender = self.sender()
        self.assertEqual(self.missing(sender)[0][3:], (1, 1))
        with mock.patch.object(sender, "missing", lambda phone, found=sender.missing(self.phone): [
                {**found[0], "files": [(song, self.phone / "Jammies" / "Someone - Song 1.opus") for song, _new in found[0]["files"]]}]):
            now = self.send(sender, "Jammies")   # it appeared there in the last moment
        self.assertEqual([entry["why"] for entry in now["stayed"]], ["The phone already has a file with this name."])
        self.assertEqual((self.phone / "Jammies" / "Someone - Song 1.opus").read_bytes(), b"the older version")

    def test_a_phone_that_goes_quiet(self):
        self.save(self.music / "Jammies", *range(1, 10))
        sender = self.sender()
        there = []
        sender.arrived = lambda path: path in there or (len(there) < 2 and not there.append(path))
        now = self.send(sender, "Jammies")
        self.assertEqual((now["sent"], now["late"], now["total"], now["problem"]), (2, 3, 9, "away"))
        self.assertEqual(len(self.names(self.phone / "Jammies")), 5)   # the other four were never handed over
        self.assertEqual([(shelf["count"], shelf["late"]) for shelf in sender.missing(self.phone)], [(4, 3)])
        sender.arrived = lambda path: path.is_file()
        self.assertEqual([(shelf["count"], shelf["late"]) for shelf in sender.missing(self.phone)], [(4, 0)])
        now = self.send(sender, "Jammies")
        self.assertEqual((now["sent"], now["total"], now["problem"]), (4, 4, ""))
        self.assertEqual(len(self.names(self.phone / "Jammies")), 9)

    def test_a_phone_that_refuses(self):
        self.save(self.music / "Jammies", 1, 2)
        sender = self.sender()
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError(13, "access to the cloud file is denied")):
            now = self.send(sender, "Jammies")
        self.assertEqual((now["sent"], now["late"], now["problem"]), (0, 0, "away"))

    def test_stopping(self):
        self.save(self.music / "Jammies", *range(1, 9))
        sender = self.sender()
        gate = threading.Event()
        sender.arrived = lambda path: gate.is_set()
        sender.send(NAME, ["Jammies"])
        self.until(lambda: len(self.names(self.phone / "Jammies")) == 3)
        sender.stop()
        gate.set()
        sender._thread.join(6)
        self.assertEqual((sender.now["state"], sender.now["sent"], sender.now["late"], sender.now["problem"]), ("done", 3, 0, ""))
        self.assertEqual(len(self.names(self.phone / "Jammies")), 3)

    def test_a_song_that_cannot_be_read_does_not_stop_the_others(self):
        self.save(self.music / "Jammies", 1, 2)
        sender = self.sender()
        read = Path.read_bytes
        def refuse(path):
            if "Song 1" in path.name:
                raise OSError("the cloud does not answer")
            return read(path)
        with mock.patch.object(Path, "read_bytes", refuse):
            now = self.send(sender, "Jammies")
        self.assertEqual((now["sent"], [entry["title"] for entry in now["stayed"]]), (1, ["Someone - Song 1"]))
        self.assertEqual(self.names(self.phone / "Jammies"), ["Someone - Song 2.opus"])   # and no empty file

    def test_no_phone_and_no_music_folder(self):
        self.save(self.music / "Jammies", 1)
        sender = self.sender()
        self.assertEqual(list(sender.phones()), [NAME])
        with self.assertRaises(NoPhone):
            sender.send("an old one", ["Jammies"])
        sender.connected = lambda folder: False
        self.assertEqual(sender.phones(), {})
        self.settings.music_dir = ""
        with self.assertRaises(NoMusicFolder):
            sender.send(NAME, ["Jammies"])
        self.assertEqual(self.names(self.phone), [])

    def test_more_can_be_added_while_it_is_sending(self):
        self.save(self.music / "Jammies", 1, 2)
        self.save(self.music / "Calm", 3, 4)
        sender = self.sender()
        gate = threading.Event()
        sender.arrived = lambda path: path.is_file() and gate.is_set()
        with mock.patch.object(tophone, "PATIENCE", 5):
            sender.send(NAME, ["Jammies"])
            sender.send(NAME, ["Jammies", "Calm"])  # Jammies was asked for already
            self.assertEqual((sender.now["total"], sender.now["folders"]), (4, {"Jammies": [0, 2], "Calm": [0, 2]}))
            gate.set()
            sender._thread.join(8)
        now = sender.now
        self.assertEqual((now["state"], now["sent"], now["stayed"], now["folders"]), ("done", 4, [], {"Jammies": [2, 2], "Calm": [2, 2]}))
        self.assertEqual([len(self.names(self.phone / name)) for name in ("Jammies", "Calm")], [2, 2])

    def test_an_ordinary_folder_is_no_phone(self):
        self.assertFalse(tophone.is_connected(self.phone))
        self.assertFalse(tophone.has_arrived(self.phone / "nothing.opus"))


class Asking(Together):
    def test_through_the_window(self):
        phone = self.folder / "CrossDevice" / NAME / "storage" / "Music"
        (phone / "Jammies").mkdir(parents=True)
        self.state.collection.phones = lambda: [phone]
        self.state.to_phone.connected = lambda folder: True
        self.state.to_phone.arrived = lambda path: path.is_file()
        self.download()
        shutil.move(self.downloads / "Jammies", self.music / "Jammies [Nov 2026]")
        found = self.call("GET", "/api/to-phone")[1]
        self.assertEqual((found["phones"], found["phone"], found["count"]), ([NAME], NAME, 2))
        self.assertEqual(found["shelves"], [{"title": "Jammies [Nov 2026]", "to": "Jammies", "new": False, "count": 2, "there": 0, "cloud": 0, "late": 0, "becomes": "", "order": False, "words": 0, "cover": False}])
        self.assertEqual(self.call("POST", "/api/to-phone", {"phone": NAME, "folders": "Jammies"})[0], 422)
        self.assertEqual(self.call("POST", "/api/to-phone", {"phone": "another", "folders": []})[0], 422)
        self.assertEqual(self.call("POST", "/api/to-phone", {"phone": NAME, "folders": ["Jammies [Nov 2026]"]})[1]["total"], 2)
        self.until(lambda: self.call("GET", "/api/to-phone")[1]["now"]["state"] == "done")
        self.assertEqual(len(os.listdir(phone / "Jammies")), 2)
        self.assertEqual(self.call("GET", "/api/to-phone")[1]["count"], 0)
        self.assertEqual(self.call("POST", "/api/to-phone/stop")[0], 200)


for inherited in [name for name in dir(Together) if name.startswith("test_")]:
    setattr(Asking, inherited, None)  # those run in test_collection already
del CollectionCase, Together
