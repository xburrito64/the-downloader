"""Lyrics: a small .lrc file beside each song, with the same name. Music players read it and light up the line being sung.

The words come from lrclib.net, a free collection that needs no account. It is told the title, the artist and the
length of a song, one song after the other and never in a hurry. Off until the owner turns it on: Spotify's rules for
apps name lyrics as something not to combine with its songs.

- A song itself is never changed, and neither is an .lrc file that is there already.
- What was found, or not found, is remembered. So a song is only asked for once, and one that lies in two playlists
  gets its words in both. What was not found is asked for again after two months: the collection grows.
"""

import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path

from . import orderfiles, tagging
from .collection import Song, _key
from .matching import _core_title, score
from .providers.base import Item

ENDING = ".lrc"
SOURCE = "https://lrclib.net/api/"
AGAIN_AFTER = 60 * 86400.0
_LONGEST = 20 * 60  # seconds: longer ones are mixes and stories
_MOST = 100_000  # characters
_GOOD = 0.8  # how well a found song has to fit
_MOST_ANSWER = 5_000_000  # bytes
_TIMED = re.compile(r"^[ \t]{0,20}\[\d{1,4}:\d", re.MULTILINE)  # never looks further than its own line


class Away(Exception):
    """The collection does not answer right now."""


def beside(path: str | Path) -> Path:
    """Where the words of a song are."""
    return Path(path).with_suffix(ENDING)


def _clean(text) -> str:
    """Words as they go into a file: plain lines, nothing invisible. "" when there are none."""
    if not isinstance(text, str) or len(text) > _MOST:
        return ""
    text = "".join(sign for sign in text.replace("\r\n", "\n").replace("\r", "\n") if sign == "\n" or sign.isprintable())
    return text.strip() + "\n" if text.strip() else ""


class Lyrics:
    pause = 0.3  # seconds between two questions; the collection asks for that
    delay = 2.0  # many songs can arrive in one moment

    def __init__(self, state, tell: Callable[[dict], None]) -> None:
        self._state = state
        self._store = state.store
        self._tell = tell
        self._lock = threading.Lock()
        self._closing = threading.Event()
        self._thread: threading.Thread | None = None
        self._wanted = False
        self._session = None
        # busy: looking right now, at "done" of "total" songs. have: songs with words beside them, of all "songs".
        self.now = {"busy": False, "done": 0, "total": 0, "have": 0, "songs": 0, "problem": ""}

    @property
    def on(self) -> bool:
        return self._state.settings.lyrics and not self._closing.is_set()

    def soon(self) -> None:
        """Look for the words of new songs in a moment, in the background."""
        if not self.on:
            return
        with self._lock:
            self._wanted = True
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, name="lyrics", daemon=True)
                self._thread.start()

    def close(self) -> None:
        self._closing.set()
        if self._thread is not None:
            self._thread.join(3)

    def _work(self) -> None:
        while not self._closing.wait(self.delay):
            with self._lock:
                if not self._wanted:
                    self._thread = None
                    return
                self._wanted = False
            self.look()

    # ---- going through the songs ---------------------------------------------

    def _songs(self) -> list[Song]:
        busy = {_key(str(path)) for path in self._store.busy_files()}
        return [song for place in ("music", "downloads") for song in self._state.collection.songs(place)
                if song.seconds <= _LONGEST and _key(song.path) not in busy and _key(str(Path(song.path).with_suffix(""))) not in busy]

    def count(self) -> dict:
        """How it stands, counted anew when nothing is going on."""
        if not self.now["busy"]:
            songs = self._songs()
            self.now = {**self.now, "songs": len(songs), "have": sum(beside(song.path).is_file() for song in songs)}
        return {**self.now, "on": self._state.settings.lyrics}

    def _say(self, **news) -> None:
        self.now = {**self.now, **news}
        self._tell({"type": "lyrics", **self.now, "on": self._state.settings.lyrics})

    def look(self) -> None:
        """Put words beside every song that has none, as far as there are any."""
        songs = self._songs()
        todo = [song for song in songs if not beside(song.path).is_file()]
        have, told, away = len(songs) - len(todo), 0.0, ""
        self._say(busy=True, done=0, total=len(todo), have=have, songs=len(songs), problem="")
        try:
            for number, song in enumerate(todo):
                if not self.on:
                    break
                words = self._known(song)
                if words is None and not away:
                    try:
                        words = self._find(song)
                    except Away as exc:
                        away = str(exc)
                if words and self._write(song, words):
                    have += 1
                if time.monotonic() - told > 0.4:
                    told = time.monotonic()
                    self._say(done=number + 1, have=have)
        finally:
            self._say(busy=False, done=len(todo), have=have, problem=away)

    @staticmethod
    def _name(song: Song) -> str:
        """What a song is remembered by, wherever its file goes."""
        return f"isrc:{song.isrc.upper()}" if song.isrc else f"file:{_key(Path(song.path).stem)}:{song.seconds}"

    def _known(self, song: Song) -> str | None:
        """Words from earlier, "" when there were none. None: not asked yet, or long ago."""
        found = self._store.words(self._name(song))
        if found is None or (not found[0] and time.time() - found[1] > AGAIN_AFTER):
            return None
        return found[0]

    @staticmethod
    def _write(song: Song, words: str) -> bool:
        file = beside(song.path)
        try:
            if file.exists() or not Path(song.path).is_file():  # put there, or moved away, in this very moment
                return False
            orderfiles.put(file, words.encode("utf-8"))
            return True
        except OSError:
            return False  # the folder was renamed right now: the next time does it

    # ---- asking the collection -------------------------------------------------

    def _find(self, song: Song) -> str:
        """Ask for the words of a song, and remember the answer."""
        words = {} if song.cloud else tagging.read(Path(song.path))  # opening a file in the cloud would fetch it
        title, artist = words.get("title", ""), words.get("artist", "")
        if not title or not artist:
            first, _, second = Path(song.path).stem.partition(" - ")
            title, artist = title or second or first, artist or (first if second else "")
        found = _clean(self._ask(Item("spotify", "", "", title, artist, duration_seconds=song.seconds or words.get("seconds", 0)))) if artist else ""
        self._store.set_words(self._name(song), found)
        return found

    def _ask(self, item: Item) -> str:
        first, core = item.artist.split(", ")[0], _core_title(item.title)
        plain = ""
        for title, artist in dict.fromkeys(((item.title, item.artist), (core or item.title, first))):
            wanted = {"track_name": title, "artist_name": artist, **({"duration": item.duration_seconds} if item.duration_seconds else {})}
            found = self._get("get", wanted)
            if isinstance(found, dict):
                if found.get("instrumental"):
                    return ""
                timed = _clean(found.get("syncedLyrics"))
                if timed:
                    return timed
                plain = plain or _clean(found.get("plainLyrics"))
        # Not under exactly this name: look around, and only take what is clearly the same recording.
        best, fit = "", 0.0
        for found in self._get("search", {"track_name": core or item.title, "artist_name": first}) or []:
            if not isinstance(found, dict):
                continue
            timed, length = _clean(found.get("syncedLyrics")), found.get("duration")
            text = timed or _clean(found.get("plainLyrics"))
            if not text:
                continue
            seconds = round(length) if isinstance(length, (int, float)) and 0 <= length < 1e6 else 0
            if item.duration_seconds and abs(seconds - item.duration_seconds) > 3:
                continue
            name = str(found.get("artistName") or "")[:300]
            good = score(item, str(found.get("trackName") or "")[:300], [name, *re.split(r"\s*[,/&;]\s*", name)], seconds, "song")
            if good >= _GOOD and good + bool(timed) > fit:  # words that light up are worth more
                best, fit = text, good + bool(timed)
        return best if best and (_TIMED.search(best) or not plain) else plain or best

    def _get(self, what: str, wanted: dict):
        """One question. None when the collection does not know it."""
        import requests
        from urllib3.exceptions import HTTPError

        if self._session is None:
            self._session = requests.Session()
            self._session.headers["User-Agent"] = "lyrics-client/1.0"  # says nothing about whose it is
        for again in (True, False):
            if self._closing.wait(self.pause):
                raise Away("")
            try:
                answer = self._session.get(SOURCE + what, params=wanted, timeout=15, stream=True, allow_redirects=False)
                data = answer.raw.read(_MOST_ANSWER + 1, decode_content=True) if answer.status_code == 200 else b""
                answer.close()
            except (requests.RequestException, OSError, HTTPError):
                raise Away("lrclib.net does not answer right now. The app tries again later.") from None
            if answer.status_code == 429 and again:
                wait = answer.headers.get("Retry-After", "")
                self._closing.wait(min(120.0, float(wait) * 1.3 if wait.isdigit() else 30.0))
                continue
            break
        if answer.status_code in (400, 404):
            return None
        if answer.status_code != 200:
            raise Away("lrclib.net is asking for a break. The app tries again later.")
        try:
            return json.loads(data) if len(data) <= _MOST_ANSWER else None
        except (ValueError, RecursionError):
            return None
