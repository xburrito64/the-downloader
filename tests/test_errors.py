import unittest

from thedownloader import errors
from thedownloader.errors import explain, known


class Errors(unittest.TestCase):
    def test_youtubes_limit_is_not_a_removed_video(self):
        for text in (
            "Video unavailable. This content isn't available, try again later. The current session has been "
            "rate-limited by YouTube for up to an hour. It is recommended to use `-t sleep`",
            "Video unavailable. This content isn\u2019t available, try again later.",
            "HTTP Error 429: Too Many Requests",
            "Server returned HTTP 429: Too Many Requests.",
        ):
            self.assertEqual(explain(text), errors.SLOW_DOWN, text)
        self.assertNotIn(errors.SLOW_DOWN, errors.VIDEO_BLOCKED)

    def test_messages_that_must_stay_as_they_are(self):
        for text, message in (
            ("Video unavailable", errors.REMOVED),
            ("This video is unavailable", errors.REMOVED),
            ("Video unavailable. This video has been removed by the uploader", errors.REMOVED),
            ("Private video. Sign in if you've been granted access to this video", errors.PRIVATE),
            ("Sign in to confirm you\u2019re not a bot. Use --cookies-from-browser", errors.SIGN_IN),
            ("Please sign in. This helps protect our community", errors.SIGN_IN),
            ("Sign in to confirm your age. This video may be inappropriate for some users", errors.AGE_RESTRICTED),
            ("The uploader has not made this video available in your country", errors.WRONG_COUNTRY),
            ("Join this channel to get access to members-only content", errors.MEMBERS_ONLY),
            ("ERROR: Could not copy Chrome cookie database", errors.LOGIN_UNREADABLE),
            ("Failed to resolve 'www.youtube.com' ([Errno 11001] getaddrinfo failed)", errors.CONNECTION),
        ):
            self.assertEqual(explain(text), message, text)

    def test_unknown_text_is_passed_on_shortened(self):
        self.assertEqual(known("Something odd"), "")
        self.assertEqual(explain("[download] Something odd"), "Something odd")
        self.assertLessEqual(len(explain("x" * 1000)), 200)

    def test_every_message_is_recognised_as_itself(self):
        # Messages are explained again on their way through the app; that must not change them.
        for message in (errors.SLOW_DOWN, errors.CONNECTION, errors.REMOVED, errors.PRIVATE, errors.NO_MATCH):
            self.assertIn(explain(message), (message, "No matching song was found on YouTube Music."), message)
