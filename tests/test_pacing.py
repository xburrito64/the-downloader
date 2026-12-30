import unittest

from thedownloader import pacing
from thedownloader.config import Settings
from thedownloader.pacing import HOUR, Pace


def run_playlist(pace: Pace, songs: int, seconds_each: float = 4.0) -> list[float]:
    """Start times of a playlist, one after another, on a pretend clock."""
    now, starts = 0.0, []
    for number in range(songs):
        now += pace.wait(now, 0)
        pace.started(now)
        starts.append(now)
        now += seconds_each
        pace.finished(number, seconds_each)
    return starts


class GoingEasy(unittest.TestCase):
    def test_a_normal_playlist_never_waits(self):
        starts = run_playlist(Pace(Settings()), pacing.FREE_PER_HOUR)
        self.assertEqual(starts[-1], 4.0 * (pacing.FREE_PER_HOUR - 1))

    def test_a_huge_playlist_stays_under_youtubes_limit_in_every_hour(self):
        for seconds_each in (0.5, 4.0, 12.0):
            starts = run_playlist(Pace(Settings()), 1500, seconds_each)
            most = max(sum(1 for other in starts if start <= other < start + HOUR) for start in starts)
            self.assertLess(most, 300, f"{seconds_each} s per song")

    def test_the_switch_turns_it_off(self):
        starts = run_playlist(Pace(Settings(easy_on_youtube=False)), 500)
        self.assertEqual(starts[-1], 4.0 * 499)

    def test_downloads_from_before_a_restart_count(self):
        pace = Pace(Settings())
        pace.seed([float(n) for n in range(pacing.FREE_PER_HOUR)])
        self.assertTrue(pace.easy(200.0))
        self.assertFalse(pace.easy(200.0 + HOUR))


class Holds(unittest.TestCase):
    def test_a_block_waits_longer_each_time_and_ends_with_one_careful_try(self):
        pace = Pace(Settings())
        self.assertEqual(pace.blocked(1, "slow", 0.0), "wait")
        self.assertEqual(pace.wait(0.0, 0), pacing.BLOCK_WAITS[0])
        self.assertEqual(pace.wait(pacing.BLOCK_WAITS[0], 0), 0)
        self.assertTrue(pace.probing)
        self.assertGreater(pace.wait(pacing.BLOCK_WAITS[0], 1), 0)  # a second one does not go along
        pace.blocked(2, "slow", 2000.0)
        self.assertEqual(pace.wait(2000.0, 0), pacing.BLOCK_WAITS[1])

    def test_two_running_downloads_that_meet_the_same_block_count_once(self):
        pace = Pace(Settings())
        pace.blocked(1, "slow", 0.0)
        until = pace.until
        self.assertEqual(pace.blocked(2, "slow", 5.0), "wait")
        self.assertEqual(pace.until, until)

    def test_a_download_that_alone_is_refused_is_its_own_problem(self):
        pace = Pace(Settings())
        pace.blocked(1, "signin", 0.0)
        self.assertEqual(pace.last, (1,))
        pace.try_now()
        pace.got_through()
        self.assertEqual(pace.blocked(1, "signin", 10.0), "own")
        self.assertEqual(pace.hold, "")

    def test_it_gives_up_after_hours(self):
        pace = Pace(Settings())
        now, answers = 0.0, []
        while not answers or answers[-1] == "wait":
            answers.append(pace.blocked(len(answers), "slow", now))
            now = pace.until
            pace.wait(now, 0)
        self.assertEqual(answers[-1], "give up")
        self.assertEqual(len(answers), pacing.GIVE_UP_AFTER + 1)
        self.assertEqual(pace.hold, "")

    def test_only_one_looks_whether_the_internet_is_back(self):
        pace = Pace(Settings())
        pace.offline(0.0)
        self.assertEqual(pace.wait(pacing.OFFLINE_CHECK, 0), -1)
        self.assertGreater(pace.wait(pacing.OFFLINE_CHECK, 0), 0)


class TimeLeft(unittest.TestCase):
    def test_no_guess_before_three_downloads(self):
        pace = Pace(Settings())
        pace.finished(1, 5.0)
        self.assertEqual(pace.seconds_left(50, 2, 2, 0.0), 0)

    def test_the_breaks_are_part_of_it(self):
        pace = Pace(Settings())
        for number in range(3):
            pace.finished(number, 6.0)
        self.assertEqual(pace.seconds_left(100, 0, 2, 0.0), 300)
        self.assertEqual(pace.seconds_left(200, 0, 2, 0.0), 300 + 100 * pacing.GAP)
        self.assertEqual(pace.seconds_left(0, 0, 2, 0.0), 0)
