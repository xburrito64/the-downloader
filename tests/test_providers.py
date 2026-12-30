import tempfile
import unittest
from pathlib import Path
from unittest import mock

from thedownloader import naming, tagging
from thedownloader.errors import CONNECTION, NO_MATCH, PRIVATE, SLOW_DOWN
from thedownloader.matching import Candidate
from thedownloader.providers import soundcloud
from thedownloader.providers.base import DownloadOptions, Item, ProviderError
from thedownloader.providers.spotify import SpotifyProvider, parse_link
from thedownloader.providers.youtube import YouTubeProvider


class Links(unittest.TestCase):
    def test_spotify(self):
        code = "37i9dQZF1DXcBWIGoYBM5M"
        self.assertEqual(parse_link(f"https://open.spotify.com/intl-de/playlist/{code}?si=x"), ("playlist", code))
        self.assertEqual(parse_link(f"spotify:track:{code}"), ("track", code))
        self.assertIsNone(parse_link(f"https://open.spotify.com/artist/{code}"))

    def test_youtube(self):
        kind = YouTubeProvider._link_kind
        self.assertEqual(kind("https://www.youtube.com/watch?v=abc&list=PL1"), "video")
        self.assertEqual(kind("https://www.youtube.com/playlist?list=PL1"), "playlist")
        self.assertIsNone(kind("https://www.youtube.com/@someone"))

    def test_soundcloud(self):
        self.assertEqual(soundcloud.link_in("soundcloud.com/forss/flickermood?utm=1"), "https://soundcloud.com/forss/flickermood")
        self.assertEqual(soundcloud.link_in("https://soundcloud.com/forss/sets/soulhack"), "")
        self.assertTrue(soundcloud.is_track("https://soundcloud.com/forss/flickermood"))
        self.assertFalse(soundcloud.is_track("https://soundcloud.com.evil.example/a/b"))


class Names(unittest.TestCase):
    def test_file_names(self):
        item = Item("spotify", "x", "", 'What? A/B: "C"', "AC/DC", album="Best..", track_number=3)
        self.assertEqual(naming.render("{artist} - {title}", item), Path("AC_DC - What_ A_B_ _C_"))
        self.assertEqual(naming.render("{artist}/{album}/{track} - {title}", item).parts[:2], ("AC_DC", "Best"))
        self.assertEqual(naming.safe_name("CON"), "_CON")
        self.assertEqual(naming.safe_name("../.."), "_")


class Fallback(unittest.TestCase):
    """A Spotify song moves on to the next recording only when YouTube blocks that one video."""

    def run_with(self, answers: dict, match_id: str = "", scores=(0.95, 0.9, 0.3)):
        tried = []

        class YouTube:
            def download(self, source, options, on_progress, should_stop):
                tried.append(source.source_id)
                if answers.get(source.source_id):
                    raise ProviderError(answers[source.source_id])
                return options.target

        matcher = mock.Mock()
        matcher.candidates.return_value = [Candidate(f"video{n}", "", "", "", 0, "song", s) for n, s in enumerate(scores)]
        provider = SpotifyProvider("id", YouTube(), matcher)
        item = Item("spotify", "x", "", "Song", "Artist", match_id=match_id)
        with mock.patch.object(tagging, "tag"), mock.patch.object(tagging, "fetch_cover"), tempfile.TemporaryDirectory() as folder:
            try:
                provider.download(item, DownloadOptions("audio", "original", "best", Path(folder) / "x"), lambda p: None, lambda: False)
                return tried, ""
            except ProviderError as exc:
                return tried, str(exc)

    def test_next_recording(self):
        self.assertEqual(self.run_with({"video0": PRIVATE}), (["video0", "video1"], ""))
        self.assertEqual(self.run_with({"video0": PRIVATE, "video1": PRIVATE}), (["video0", "video1"], PRIVATE))

    def test_never_because_of_the_connection_or_youtubes_limit(self):
        for problem in (SLOW_DOWN, CONNECTION):
            self.assertEqual(self.run_with({"video0": problem}), (["video0"], problem))

    def test_a_match_picked_by_hand_is_never_swapped(self):
        self.assertEqual(self.run_with({"mine": PRIVATE}, match_id="mine"), (["mine"], PRIVATE))

    def test_no_guessing(self):
        self.assertEqual(self.run_with({}, scores=(0.5,)), ([], NO_MATCH))

    def test_a_search_that_meets_the_limit_says_so(self):
        matcher = mock.Mock()
        matcher.candidates.side_effect = Exception("Server returned HTTP 429: Too Many Requests.")
        with self.assertRaises(ProviderError) as caught:
            SpotifyProvider("id", None, matcher).candidates(Item("spotify", "x", "", "Song"))
        self.assertEqual(str(caught.exception), SLOW_DOWN)
