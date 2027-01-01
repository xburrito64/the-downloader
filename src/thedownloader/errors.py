"""Turns technical error text into a sentence that says what happened and what to do.

yt-dlp and Windows report problems in their own words. This file is the one place
that translates them. Anything it does not recognise is passed through, shortened.
"""

import re

AGE_RESTRICTED = ("This video is age-restricted. YouTube only gives it to a signed-in account: "
                  "add your YouTube login in Settings, then try again.")
# YouTube blocks this internet connection for a while, for every video, until it signs in.
SIGN_IN = "YouTube wants a signed-in account for this right now. Wait a while and try again, or add your YouTube login in Settings."
# YouTube's limit on how much one connection may ask for. It passes by itself, usually within an hour.
SLOW_DOWN = "YouTube is slowing this PC down after many downloads. This passes by itself, usually within an hour."
# These two can be one odd video, or the first sign that YouTube changed something and the engine is behind.
REFUSED = "YouTube refused the download. This usually passes by itself. If it keeps happening, the app looks for a newer engine."
NO_FORMAT = "YouTube does not offer this video in the chosen quality. Pick Best and try again."
CONNECTION = "The connection dropped. Check your internet, then try again."
NO_MATCH = "No sure match on YouTube Music. Use Other match to pick one or search for it yourself."
# The YouTube login chosen in Settings could not be read (Chrome-based browsers lock it while they are open).
LOGIN_UNREADABLE = ("The YouTube login from your browser could not be read: Chrome-based browsers such as Opera GX lock it "
                    "while they are open. Close the browser completely, or switch the login under Settings > YouTube to Firefox or Nobody.")
PRIVATE = "This video is private."
MEMBERS_ONLY = "This video is for channel members only."
WRONG_COUNTRY = "This video is not available in your country."
REMOVED = "This video is no longer available on YouTube."
# Problems with one particular video. For a Spotify song, another recording of the same song may work.
VIDEO_BLOCKED = {AGE_RESTRICTED, PRIVATE, MEMBERS_ONLY, WRONG_COUNTRY, REMOVED}

# (pattern, message). The first pattern that matches wins, so specific ones come first.
_KNOWN: list[tuple[re.Pattern, str]] = [(re.compile(pattern, re.IGNORECASE), message) for pattern, message in [
    # YouTube words its limit like a removed video ("Video unavailable. This content isn't available, try
    # again later"), so this comes before everything that looks for "unavailable".
    (r"content isn.?t available,? (please )?try again later|rate.?limited|HTTP (Error )?429|too many requests",
     SLOW_DOWN),
    (r"cookie database|failed to decrypt|cookies? (could not|cannot) be (read|loaded)|could not find .*cookies",
     LOGIN_UNREADABLE),
    (r"confirm you.?re not a bot|please sign in|protect our community",
     SIGN_IN),
    (r"confirm your age|age.restricted|inappropriate for some users",
     AGE_RESTRICTED),
    (r"private video", PRIVATE),
    (r"members.only|join this channel", MEMBERS_ONLY),
    (r"available in your country|geo.?restrict|blocked it in your country|not available from your location",
     WRONG_COUNTRY),
    (r"premieres in|live event will begin|is not yet available|offline\.$",
     "This video has not started yet. Try again once it is out."),
    (r"copyright (claim|grounds)|terminated|has been removed|video (is )?unavailable|no longer available|does not exist",
     REMOVED),
    (r"requested format is not available",
     NO_FORMAT),
    (r"HTTP Error 403|forbidden",
     REFUSED),
    (r"no space left|Errno 28|not enough space|disk.*full", "The disk is full. Free some space, then try again."),
    (r"permission denied|WinError 5\b|WinError 32\b|being used by another process|access is denied",
     "The file could not be written. It may be open in another program, or the folder is protected."),
    (r"WinError 3\b|cannot find the path|No such file or directory",
     "The output folder could not be reached. Check it in Settings."),
    (r"ffmpeg.*not (found|installed)|ffprobe.*not found",
     "ffmpeg is missing. Open Settings to see how to install it."),
    (r"connection (aborted|reset|refused)|forcibly closed|timed out|timeout|getaddrinfo|name resolution|"
     r"network is unreachable|WinError 100\d\d|incompleteread|connection broken|remote end closed|ssl",
     CONNECTION),
    (r"no match|could not find a match", "No matching song was found on YouTube Music."),
]]

_MAX_LENGTH = 200


SEARCH_FAILED = "Searching YouTube Music failed: "  # in front of a problem nobody has a sentence for


def suspicious(message: str) -> bool:
    """Could this failure mean that the engine itself is broken? True for a refused download and for
    everything the app has no words for; a private video or a full disk says nothing about the engine."""
    if message in (REFUSED, NO_FORMAT) or message.startswith(SEARCH_FAILED):
        return True
    explained = {sentence for _pattern, sentence in _KNOWN} | {NO_MATCH}
    return message not in explained and not message.startswith(("Downloaded, but", "SoundCloud"))


def known(raw: str) -> str:
    """The plain sentence for a problem this file recognises, or ""."""
    text = " ".join(str(raw).split())
    return next((message for pattern, message in _KNOWN if pattern.search(text)), "")


def explain(raw: str) -> str:
    message = known(raw)
    if message:
        return message
    text = " ".join(str(raw).split())
    text = re.sub(r"^\[[\w:+ ]+\]\s*", "", text)  # "[download] " and similar labels
    text = re.sub(r"^Got error:\s*", "", text)
    if len(text) > _MAX_LENGTH:
        text = text[: _MAX_LENGTH - 1].rstrip() + "…"
    return text or "Unknown error"
