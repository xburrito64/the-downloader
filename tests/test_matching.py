"""Which recordings may be picked without asking. A wrong song is worse than a missing one."""
import unittest

from thedownloader.matching import MIN_SCORE, score, video_id_in
from thedownloader.providers.base import Item


def fits(title, artist, seconds, found_title, found_artists, found_seconds, kind="song") -> bool:
    item = Item("spotify", "x", "", title, artist, duration_seconds=seconds)
    return score(item, found_title, found_artists, found_seconds, kind) >= MIN_SCORE


class Matching(unittest.TestCase):
    def test_the_right_song_is_trusted(self):
        self.assertTrue(fits("Torn", "Natalie Imbruglia", 244, "Torn", ["Natalie Imbruglia"], 245))
        self.assertTrue(fits("Bohemian Rhapsody - Remastered 2011", "Queen", 354, "Bohemian Rhapsody", ["Queen"], 355))
        self.assertTrue(fits("無職転生", "藤澤慶昌", 95, "無職転生", ["藤澤慶昌"], 96))

    def test_a_name_with_a_comma_is_one_name(self):
        self.assertTrue(fits("See You Again", "Tyler, The Creator, Kali Uchis", 180, "See You Again (feat. Kali Uchis)", ["Tyler, The Creator", "Kali Uchis"], 181))
        self.assertTrue(fits("September", "Earth, Wind & Fire", 215, "September", ["Earth, Wind & Fire"], 215))
        self.assertFalse(fits("See You Again", "Tyler, The Creator", 180, "See You Again", ["Tyler Ward"], 180))
        self.assertFalse(fits("See You Again", "Wiz Khalifa, Charlie Puth", 230, "See You Again", ["Charlie Puth"], 230))

    def test_anything_else_is_left_to_the_user(self):
        for name, wrong in {
            "live version": ("Torn (Live)", ["Natalie Imbruglia"], 244, "song"),
            "karaoke": ("Torn (Karaoke Version)", ["Natalie Imbruglia"], 244, "song"),
            "cover": ("Torn", ["Somebody Else"], 244, "song"),
            "wrong length": ("Torn", ["Natalie Imbruglia"], 270, "song"),
            "another song": ("Shiver", ["Natalie Imbruglia"], 244, "song"),
            "upload with the artist only in its title": ("Natalie Imbruglia - Torn", ["randomuser"], 244, "video"),
        }.items():
            title, artists, seconds, kind = wrong
            self.assertFalse(fits("Torn", "Natalie Imbruglia", 244, title, artists, seconds, kind), name)

    def test_links_typed_into_other_match(self):
        for text in ("https://music.youtube.com/watch?v=dQw4w9WgXcQ&si=1", "https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"):
            self.assertEqual(video_id_in(text), "dQw4w9WgXcQ")
