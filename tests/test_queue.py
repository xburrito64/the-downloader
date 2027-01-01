import threading
import time
from pathlib import Path

from tests.helpers import FakeProvider, QueueCase, song
from thedownloader import pacing
from thedownloader.errors import CONNECTION, LOGIN_UNREADABLE, NO_MATCH, SIGN_IN, SLOW_DOWN


class Basics(QueueCase):
    def test_downloads_everything_and_one_failure_stops_nothing(self):
        youtube = FakeProvider(answer=lambda item: "Broken" if item.title == "Song 2" else None)
        queue = self.queue(youtube)
        ids = self.add(queue, [song(n) for n in range(5)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["done", "done", "failed", "done", "done"])
        self.assertEqual(youtube.asked.count("Song 2"), 2)  # tried once more before giving up
        self.assertEqual(self.holds(), [])

    def test_never_more_at_once_than_allowed(self):
        youtube = FakeProvider(seconds=0.03)
        queue = self.queue(youtube)
        self.add(queue, [song(n) for n in range(8)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(youtube.most_at_once, 2)

    def test_what_is_already_there_is_skipped(self):
        queue = self.queue(FakeProvider())
        self.add(queue, [song(1)])
        queue.start()
        queue.wait_until_idle(5)
        self.assertEqual([a.result for a in queue.add([song(1), song(2)], "audio", "original", "best")],
                         ["already downloaded", "queued"])

    def test_pause_resume_cancel(self):
        youtube = FakeProvider(seconds=0.4)
        queue = self.queue(youtube)
        ids = self.add(queue, [song(n) for n in range(4)])
        queue.start()
        self.until(lambda: len(youtube.asked) == 2)
        self.assertEqual(queue.pause_all(), 4)
        self.until(lambda: self.statuses(ids) == ["paused"] * 4)
        queue.cancel(ids[3])
        queue.resume_all()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["done", "done", "done", "cancelled"])

    def test_closing_keeps_the_rest_for_next_time(self):
        queue = self.queue(FakeProvider(seconds=1))
        ids = self.add(queue, [song(n) for n in range(3)])
        queue.start()
        self.until(lambda: "running" in self.statuses(ids))
        queue.close()
        self.assertEqual(self.statuses(ids), ["queued"] * 3)

    def test_a_song_without_a_match_is_asked_once(self):
        spotify = FakeProvider("spotify", answer=lambda item: NO_MATCH)
        queue = self.queue(spotify)
        ids = self.add(queue, [song(1, "spotify")])
        queue.start()
        queue.wait_until_idle(5)
        self.assertEqual((self.statuses(ids), len(spotify.asked)), (["failed"], 1))


class Blocked(QueueCase):
    def test_a_block_costs_no_song(self):
        for problem, kind in ((SLOW_DOWN, "slow"), (SIGN_IN, "signin")):
            with self.subTest(kind):
                self.events.clear()
                blocked = threading.Event()
                youtube = FakeProvider(answer=lambda item: problem if blocked.is_set() else None, seconds=0.01)
                queue = self.queue(youtube)
                first = 10 if kind == "slow" else 100
                blocked.set()
                ids = self.add(queue, [song(n) for n in range(first, first + 12)])
                queue.start()
                self.until(lambda: queue.pace()["hold"] == kind and "running" not in self.statuses(ids))
                self.assertLessEqual(len(youtube.asked), 2)  # only what was already on its way
                self.assertEqual(self.statuses(ids), ["queued"] * 12)
                time.sleep(0.5)  # one careful try meanwhile, still blocked
                self.assertLessEqual(len(youtube.asked), 4)
                blocked.clear()
                self.assertTrue(queue.wait_until_idle(5))
                self.assertEqual(self.statuses(ids), ["done"] * 12)
                self.assertEqual(queue.pace()["hold"], "")
                queue.close()

    def test_try_now_does_not_wait(self):
        pacing.BLOCK_WAITS = (60, 60)
        answers = iter([SLOW_DOWN])
        queue = self.queue(FakeProvider(answer=lambda item: next(answers, None)))
        ids = self.add(queue, [song(n) for n in range(4)])
        queue.start()
        self.until(lambda: queue.pace()["hold"] == "slow" and "running" not in self.statuses(ids))
        self.assertGreater(queue.pace()["until"], time.time() + 50)
        queue.try_now()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["done"] * 4)

    def test_one_video_that_always_wants_a_login_does_not_hold_up_the_others(self):
        queue = self.queue(FakeProvider(answer=lambda item: SIGN_IN if item.title == "Song 0" else None))
        ids = self.add(queue, [song(n) for n in range(6)])
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["failed"] + ["done"] * 5)
        self.assertEqual(self.store.get(ids[0]).error, SIGN_IN)
        self.assertEqual(self.holds(), ["signin"])

    def test_after_hours_the_rest_is_paused_not_lost(self):
        pacing.BLOCK_WAITS = (0.02, 0.02)
        queue = self.queue(FakeProvider(answer=lambda item: SLOW_DOWN))
        ids = self.add(queue, [song(n) for n in range(5)])
        queue.start()
        self.until(lambda: self.statuses(ids) == ["paused"] * 5)
        self.assertTrue(any(e["type"] == "notice" and "for hours" in e["text"] for e in self.events))
        self.assertEqual(queue.pace()["hold"], "")

    def test_an_unreadable_login_pauses_the_rest(self):
        self.settings.max_parallel_downloads = 1
        queue = self.queue(FakeProvider(answer=lambda item: LOGIN_UNREADABLE))
        ids = self.add(queue, [song(n) for n in range(3)])
        queue.start()
        self.until(lambda: self.statuses(ids) == ["failed", "paused", "paused"])

    def test_clearing_the_queue_ends_the_hold(self):
        pacing.BLOCK_WAITS = (60, 60)
        queue = self.queue(FakeProvider(answer=lambda item: SLOW_DOWN))
        self.add(queue, [song(n) for n in range(5)])
        queue.start()
        self.until(lambda: queue.pace()["hold"] == "slow")
        queue.cancel_all()
        self.until(lambda: self.events[-1]["type"] == "pace" and self.events[-1]["hold"] == "")

    def test_pressing_cancel_on_a_blocked_download_counts(self):
        pacing.BLOCK_WAITS = (60, 60)
        gate = threading.Event()
        queue = self.queue(FakeProvider(answer=lambda item: gate.wait(5) and SLOW_DOWN))
        ids = self.add(queue, [song(1)])
        queue.start()
        self.until(lambda: self.statuses(ids) == ["running"])
        queue.cancel(ids[0])
        gate.set()
        self.until(lambda: self.statuses(ids) == ["cancelled"])


class Offline(QueueCase):
    def test_no_internet_costs_no_song(self):
        there = threading.Event()
        youtube = FakeProvider(answer=lambda item: None if there.is_set() else CONNECTION)
        queue = self.queue(youtube)
        queue.online = there.is_set
        ids = self.add(queue, [song(n) for n in range(10)])
        queue.start()
        self.until(lambda: queue.pace()["hold"] == "offline")
        time.sleep(0.3)
        self.assertLessEqual(len(youtube.asked), 2)
        self.assertEqual(self.statuses(ids), ["queued"] * 10)
        there.set()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertEqual(self.statuses(ids), ["done"] * 10)
        self.assertEqual(self.holds(), ["offline"])

    def test_a_dropped_download_with_working_internet_fails_as_before(self):
        youtube = FakeProvider(answer=lambda item: CONNECTION)
        queue = self.queue(youtube)
        ids = self.add(queue, [song(1)])
        queue.start()
        queue.wait_until_idle(5)
        self.assertEqual((self.statuses(ids), len(youtube.asked)), (["failed"], 2))


class GoingEasy(QueueCase):
    def test_breaks_begin_after_the_free_ones_and_the_window_is_told(self):
        self.addCleanup(setattr, pacing, "FREE_PER_HOUR", pacing.FREE_PER_HOUR)
        pacing.FREE_PER_HOUR = 5
        queue = self.queue(FakeProvider())
        ids = self.add(queue, [song(n) for n in range(8)])
        began = time.monotonic()
        queue.start()
        self.assertTrue(queue.wait_until_idle(5))
        self.assertGreaterEqual(time.monotonic() - began, 0.55)  # three breaks of 0.2
        self.assertEqual(self.statuses(ids), ["done"] * 8)
        paces = [e for e in self.events if e["type"] == "pace"]
        self.assertFalse(paces[0]["easy"])
        self.assertTrue(any(e["easy"] and e["seconds_left"] for e in paces))


class OtherMatch(QueueCase):
    def setUp(self):
        super().setUp()
        self.problem = None
        self.spotify = FakeProvider("spotify", answer=lambda item: self.problem)
        self.q = self.queue(self.spotify)
        self.id = self.add(self.q, [song(1, "spotify")])[0]
        self.q.start()
        self.assertTrue(self.q.wait_until_idle(5))
        self.old = self.store.get(self.id)
        self.file = Path(self.old.file_path)

    def files(self):
        return sorted(p.name for p in self.file.parent.iterdir())

    def test_the_new_recording_takes_the_old_ones_place(self):
        self.assertTrue(self.q.rematch(self.id, "newrecording"))
        self.assertTrue(self.q.wait_until_idle(5))
        job = self.store.get(self.id)
        self.assertEqual((job.status, job.file_path), ("done", str(self.file)))
        self.assertIn("newrecording", self.file.read_text(encoding="utf-8"))
        self.assertEqual(self.files(), [self.file.name])

    def test_another_file_format_leaves_no_second_file(self):
        self.spotify.suffix = ".m4a"
        self.q.rematch(self.id, "newrecording")
        self.assertTrue(self.q.wait_until_idle(5))
        self.assertEqual(self.files(), [self.file.with_suffix(".m4a").name])

    def test_when_the_new_one_fails_the_old_song_is_still_there(self):
        self.problem = "This video is private."
        self.q.rematch(self.id, "newrecording")
        self.assertTrue(self.q.wait_until_idle(5))
        job = self.store.get(self.id)
        self.assertEqual((job.status, job.item.match_id, job.finished_at, job.file_path),
                         ("done", "", self.old.finished_at, str(self.file)))
        self.assertTrue(self.file.is_file())
        self.assertEqual(self.files(), [self.file.name])
        self.assertTrue(any(e["type"] == "notice" and "still have the old one" in e["text"] for e in self.events))
        self.assertTrue(any(e.get("kept") for e in self.events))

    def test_cancelling_the_new_one_keeps_the_old_song(self):
        self.spotify.seconds = 2
        self.q.rematch(self.id, "newrecording")
        self.until(lambda: self.store.get(self.id).status == "running")
        self.q.cancel(self.id)
        self.until(lambda: self.store.get(self.id).status == "done")
        self.assertIn("audio of Song 1 ", self.file.read_text(encoding="utf-8"))
        self.assertEqual(self.files(), [self.file.name])

    def test_get_it_again_replaces_the_file_and_a_failure_does_not(self):
        self.spotify.content = lambda item: "fresh copy"
        again = self.add(self.q, [song(1, "spotify")], force=True)[0]
        self.assertTrue(self.q.wait_until_idle(5))
        self.assertEqual(self.file.read_text(encoding="utf-8"), "fresh copy")
        self.assertEqual(self.statuses([self.id, again]), ["done", "done"])
        self.problem = "Broken"
        failed = self.add(self.q, [song(1, "spotify")], force=True)[0]
        self.assertTrue(self.q.wait_until_idle(5))
        self.assertEqual(self.statuses([self.id, failed]), ["done", "failed"])
        self.assertEqual(self.files(), [self.file.name])

    def test_get_it_again_as_another_format_keeps_both(self):
        self.spotify.suffix = ".mp3"
        self.add(self.q, [song(1, "spotify")], force=True)
        self.assertTrue(self.q.wait_until_idle(5))
        self.assertEqual(self.files(), [self.file.with_suffix(".mp3").name, self.file.name])
