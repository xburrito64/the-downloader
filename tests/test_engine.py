"""The exchangeable engine, with little made-up libraries in place of yt-dlp and ytmusicapi."""
import hashlib
import importlib
import io
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.helpers import FakeProvider, QueueCase, song
from thedownloader import engine, pacing, trial
from thedownloader.config import Settings
from thedownloader.errors import NO_MATCH, PRIVATE, REFUSED, REMOVED, SEARCH_FAILED, SLOW_DOWN, suspicious
from thedownloader.mechanic import DAY, Mechanic, Release, Shelf, Trouble

YT, MUSIC = "yt-dlp", "ytmusicapi"


def put(folder: Path, module: str, part: str, version: str) -> None:
    (folder / module).mkdir(parents=True)
    (folder / module / "__init__.py").write_text(f"VERSION = '{version}'\n")
    info = folder / f"{part.replace('-', '_')}-{version}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {part}\nVersion: {version}\n")


class FakeShelf:
    def __init__(self) -> None:
        self.stock: dict[str, list[Release]] = {YT: [], MUSIC: []}
        self.reachable = True

    def add(self, version, days_old=10.0, part=YT, test=False):
        self.stock[part].append(Release(part, version, time.time() - days_old * DAY, test))
        self.stock[part].sort(key=lambda release: engine.order(release.version), reverse=True)

    def releases(self, part):
        if not self.reachable:
            raise Trouble("no internet")
        return list(self.stock[part])

    def fetch(self, part, version):
        folder = engine.folder_of(part, version)
        if not folder.is_dir():
            put(folder, engine.PARTS[part][0], part, version)
        return folder


class EngineCase(unittest.TestCase):
    """Built in: engine 2026.1.10 and song search 1.0.0, in a folder of their own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        put(root / "built-in", "fake_ytdlp", YT, "2026.1.10")
        put(root / "built-in", "fake_music", MUSIC, "1.0.0")
        for target, name, value in ((engine, "FOLDER", root / ".engine"),
                                    (engine, "PARTS", {YT: ("fake_ytdlp",), MUSIC: ("fake_music",)})):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        before = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before))
        self.addCleanup(lambda: [sys.modules.pop(name, None) for name in ("fake_ytdlp", "fake_music")])
        sys.path.insert(0, str(root / "built-in"))
        importlib.invalidate_caches()
        self.shelf = FakeShelf()
        self.bad: set[str] = set()     # versions that fail their trial
        self.unsure = False
        self.tried: list[str] = []
        self.told: list[dict] = []
        self.mechanic = Mechanic(Settings(), None, self.told.append, self.shelf, self.try_out)

    def try_out(self, part, folder, deno):
        version = folder.name[len(part) + 1:] if folder else engine.built_in(part)
        self.tried.append(version)
        return ("unsure", "") if self.unsure else ("bad", "") if version in self.bad else ("ok", "")

    def loaded(self) -> str:
        return importlib.import_module("fake_ytdlp").VERSION


class Routine(EngineCase):
    def test_a_settled_version_is_used_without_a_restart_and_after_one(self):
        self.assertEqual(self.loaded(), "2026.1.10")
        self.shelf.add("2026.2.1")
        self.assertIn("2026.2.1", self.mechanic.look())
        self.assertEqual((self.loaded(), engine.version(YT)), ("2026.2.1", "2026.2.1"))
        engine._point_at(YT, "")   # as after closing the app
        engine._forget_modules(YT)
        self.assertEqual(self.loaded(), "2026.1.10")
        engine._forget_modules(YT)
        engine.activate()
        self.assertEqual(self.loaded(), "2026.2.1")
        self.assertEqual(self.told, [{"type": "engine"}])

    def test_a_brand_new_version_waits_some_days_unless_asked_for(self):
        self.shelf.add("2026.2.1", days_old=1)
        self.shelf.add("2026.1.20", days_old=6)
        self.mechanic.look()
        self.assertEqual(engine.version(YT), "2026.1.20")
        self.mechanic.look(asked=True)
        self.assertEqual(engine.version(YT), "2026.2.1")

    def test_test_versions_are_never_routine(self):
        self.shelf.add("2026.2.1.100.dev0", test=True)
        self.assertEqual(self.mechanic.look(asked=True), "You have the newest version.")

    def test_a_version_that_fails_its_trial_is_not_used_nor_tried_every_day(self):
        self.shelf.add("2026.2.1")
        self.bad.add("2026.2.1")
        self.assertIn("didn't pass its test", self.mechanic.look())
        self.mechanic.look()
        self.assertEqual((engine.version(YT), self.tried), ("2026.1.10", ["2026.2.1"]))

    def test_no_answer_from_youtube_is_no_verdict(self):
        self.shelf.add("2026.2.1")
        self.unsure = True
        self.mechanic.look()
        self.assertEqual((engine.version(YT), engine.load().bad, engine.load().looked), ("2026.1.10", {}, 0.0))
        self.unsure = False
        self.mechanic.look()
        self.assertEqual(engine.version(YT), "2026.2.1")

    def test_running_downloads_are_left_alone(self):
        self.shelf.add("2026.2.1")
        busy, inside = threading.Event(), threading.Event()

        @engine.using
        def download():
            inside.set()
            busy.wait(5)
            return self.loaded()

        thread = threading.Thread(target=download)
        thread.start()
        inside.wait(5)
        self.assertFalse(engine.exchange(YT, "2026.2.1", 0.05, urgent=True))
        self.assertEqual(engine.version(YT), "2026.1.10")
        busy.set()
        thread.join()
        self.mechanic.look()
        self.assertEqual(self.loaded(), "2026.2.1")

    def test_the_app_update_brings_something_newer(self):
        self.shelf.add("2026.2.1")
        self.mechanic.look()
        with mock.patch.object(engine, "built_in", lambda part: "2026.3.1" if part == YT else "1.0.0"):
            engine.activate()
            self.assertEqual(engine.load().active, {})
        self.assertFalse(engine.folder_of(YT, "2026.2.1").exists())

    def test_both_parts_are_renewed(self):
        self.shelf.add("2026.2.1")
        self.shelf.add("1.0.1", part=MUSIC)
        self.mechanic.look()
        self.assertEqual((engine.version(YT), engine.version(MUSIC)), ("2026.2.1", "1.0.1"))

    def test_a_damaged_memory_means_the_built_in_engine(self):
        engine.FOLDER.mkdir()
        (engine.FOLDER / "state.json").write_text("{half")
        engine.activate()
        self.assertEqual(engine.version(YT), "2026.1.10")


class Repair(EngineCase):
    def test_a_working_engine_is_left_alone(self):
        self.shelf.add("2026.2.1", days_old=0)
        self.assertEqual(self.mechanic.examine(YT), "fine")
        self.assertEqual(engine.version(YT), "2026.1.10")

    def test_a_broken_one_is_replaced_by_the_newest_at_once(self):
        self.shelf.add("2026.2.1", days_old=0)
        self.bad.add("2026.1.10")
        self.assertEqual(self.mechanic.examine(YT), "repaired")
        self.assertEqual(self.loaded(), "2026.2.1")

    def test_a_bad_new_one_is_given_back(self):
        self.shelf.add("2026.2.1")
        self.mechanic.look()
        self.bad.add("2026.2.1")
        self.assertEqual(self.mechanic.examine(YT), "repaired")
        self.assertEqual(self.loaded(), "2026.1.10")
        self.mechanic.look()   # and it is not taken again the same day
        self.assertEqual(engine.version(YT), "2026.1.10")

    def test_what_is_on_this_pc_goes_before_a_brand_new_version(self):
        self.shelf.add("2026.2.1")
        self.mechanic.look()
        self.shelf.add("2026.2.2", days_old=0)
        self.bad.add("2026.2.1")
        self.assertEqual(self.mechanic.examine(YT), "repaired")
        self.assertEqual(engine.version(YT), "2026.1.10")
        self.assertNotIn("2026.2.2", self.tried)

    def test_the_trial_ignores_files_where_the_app_was_started(self):
        with mock.patch.object(trial.subprocess, "run") as run:
            run.return_value.stdout = '{"verdict": "ok", "why": ""}'
            self.assertEqual(trial.run(YT, None, None), ("ok", ""))
        self.assertIn("-P", run.call_args.args[0])
        self.assertTrue((run.call_args.kwargs["cwd"] / "pyproject.toml").is_file())

    def test_test_versions_are_the_last_hope(self):
        self.shelf.add("2026.2.1.100.dev0", days_old=0, test=True)
        self.shelf.add("2026.2.1", days_old=3)
        self.bad.update(("2026.1.10", "2026.2.1"))
        self.assertEqual(self.mechanic.examine(YT), "repaired")
        self.assertEqual(engine.version(YT), "2026.2.1.100.dev0")
        self.assertEqual(self.tried, ["2026.1.10", "2026.2.1", "2026.2.1.100.dev0"])

    def test_nothing_helps_yet(self):
        self.bad.add("2026.1.10")
        self.assertEqual(self.mechanic.examine(YT), "broken")
        self.shelf.reachable = False
        self.assertEqual(self.mechanic.examine(YT), "broken")

    def test_the_user_goes_back(self):
        self.shelf.add("2026.2.1")
        self.assertEqual(self.mechanic.report()["back_to"], "")
        self.mechanic.look()
        self.assertIn("2026.1.10", self.mechanic.report()["back_to"])
        self.mechanic.back()
        self.assertEqual(self.loaded(), "2026.1.10")
        self.mechanic.look(asked=True)
        self.assertEqual(engine.version(YT), "2026.1.10")  # not taken again
        self.shelf.add("2026.3.1")
        self.mechanic.look()
        self.assertEqual(engine.version(YT), "2026.3.1")   # but the next one is


class RealShelf(EngineCase):
    """The real Shelf, reading a pretend PyPI."""

    def answer(self, tamper=False):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("fake_ytdlp/__init__.py", "VERSION = '2026.2.1'")
        data = content.getvalue()
        wheel = {"filename": "yt_dlp-2026.2.1-py3-none-any.whl", "url": "file", "yanked": False,
                 "upload_time_iso_8601": "2026-02-01T10:00:00.000000Z", "digests": {"sha256": hashlib.sha256(data).hexdigest()}}
        gone = {**wheel, "yanked": True}

        def get(address):
            if address == "file":
                return mock.Mock(content=data + b"x" if tamper else data)
            return mock.Mock(json=lambda: {"releases": {"2026.2.1": [wheel], "2026.2.2": [gone], "2026.2.1.5.dev0": [wheel]},
                                           "urls": [wheel], "info": {"requires_dist": ["requests"]}})
        return mock.patch.object(Shelf, "_get", staticmethod(get))

    def test_reading_and_fetching(self):
        with self.answer():
            self.assertEqual([(r.version, r.test) for r in Shelf().releases(YT)], [("2026.2.1.5.dev0", True), ("2026.2.1", False)])
            folder = Shelf().fetch(YT, "2026.2.1")
        self.assertTrue((folder / "fake_ytdlp" / "__init__.py").is_file())

    def test_a_file_that_was_changed_on_the_way_is_refused(self):
        with self.answer(tamper=True), self.assertRaises(Trouble):
            Shelf().fetch(YT, "2026.2.1")
        self.assertFalse(engine.folder_of(YT, "2026.2.1").exists())


class QueueAsks(QueueCase):
    """What the queue does with the mechanic's answer."""

    def repair_shop(self, verdict, on_call=lambda: None, seconds=0.05):
        shop = mock.Mock()

        def examine(part):
            time.sleep(seconds)
            on_call()
            return verdict() if callable(verdict) else verdict
        shop.examine.side_effect = examine
        return shop

    def test_a_repair_costs_no_song(self):
        for reason, part in ((REFUSED, YT), ("Some new error nobody knows", YT), (SEARCH_FAILED + "'NoneType'", MUSIC)):
            with self.subTest(reason):
                self.events.clear()
                fixed = threading.Event()
                youtube = FakeProvider(answer=lambda item: None if fixed.is_set() else reason)
                queue = self.queue(youtube)
                queue.mechanic = self.repair_shop("repaired", fixed.set)
                ids = self.add(queue, [song(hash(reason) % 10_000_000 + n) for n in range(6)])
                queue.start()
                self.assertTrue(queue.wait_until_idle(5))
                self.assertEqual(self.statuses(ids), ["done"] * 6)
                queue.mechanic.examine.assert_called_once_with(part)
                self.assertEqual(self.holds(), ["repair"])
                self.assertTrue(any("repaired itself" in e.get("text", "") for e in self.events))
                queue.close()

    def test_one_odd_video_fails_alone_and_is_looked_into_once(self):
        queue = self.queue(FakeProvider(answer=lambda item: REFUSED if item.title in ("Song 0", "Song 3") else None))
        queue.mechanic = self.repair_shop("fine")
        ids = self.add(queue, [song(n) for n in range(6)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["failed", "done", "done", "failed", "done", "done"])
        self.assertEqual(queue.mechanic.examine.call_count, 1)

    def test_without_a_repair_the_queue_waits_and_looks_again(self):
        self.addCleanup(setattr, pacing, "NO_REPAIR_WAIT", pacing.NO_REPAIR_WAIT)
        pacing.NO_REPAIR_WAIT = 0.3
        fixed = threading.Event()
        verdicts = iter(["broken", "repaired"])
        queue = self.queue(FakeProvider(answer=lambda item: None if fixed.is_set() else REFUSED))

        def verdict():
            answer = next(verdicts)
            if answer == "repaired":
                fixed.set()
            return answer
        queue.mechanic = self.repair_shop(verdict)
        ids = self.add(queue, [song(n) for n in range(4)])
        queue.start()
        self.until(lambda: queue.pace()["hold"] == "broken")
        self.assertGreater(queue.pace()["until"], time.time())
        self.assertEqual(self.statuses(ids), ["queued"] * 4)
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["done"] * 4)
        self.assertEqual(self.holds(), ["repair", "broken", "repair"])

    def test_three_removed_videos_in_a_row_are_a_pattern(self):
        self.settings.max_parallel_downloads = 1
        fixed = threading.Event()
        queue = self.queue(FakeProvider(answer=lambda item: None if fixed.is_set() else REMOVED))
        queue.mechanic = self.repair_shop("repaired", fixed.set)
        ids = self.add(queue, [song(n) for n in range(6)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["failed", "failed", "done", "done", "done", "done"])

    def test_a_mechanic_that_fails_changes_nothing(self):
        queue = self.queue(FakeProvider(answer=lambda item: REFUSED))
        queue.mechanic = mock.Mock()
        queue.mechanic.examine.side_effect = OSError("disk full")
        ids = self.add(queue, [song(1), song(2)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["failed", "failed"])

    def test_clear_all_during_a_repair(self):
        queue = self.queue(FakeProvider(answer=lambda item: REFUSED))
        queue.mechanic = self.repair_shop("repaired", seconds=0.3)
        ids = self.add(queue, [song(n) for n in range(4)])
        queue.start()
        self.until(lambda: queue.pace()["hold"] == "repair")
        queue.cancel_all()
        self.until(lambda: queue._pace.hold == "")
        self.assertEqual(self.statuses(ids), ["cancelled"] * 4)

    def test_what_is_suspicious(self):
        for message in (REFUSED, "Something new", SEARCH_FAILED + "x"):
            self.assertTrue(suspicious(message), message)
        for message in (PRIVATE, REMOVED, SLOW_DOWN, NO_MATCH, "Downloaded, but tagging failed: x"):
            self.assertFalse(suspicious(message), message)
