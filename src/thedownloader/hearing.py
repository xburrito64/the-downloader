"""Hearing a possible match inside the app, before picking it.

The sound is fetched nearly the same way a download is, only sooner and not in the best quality, into a folder of its own among Windows' temporary files.
Nothing of it reaches the music: it is taken away when the window with the matches closes.
"""

import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .providers.base import DownloadOptions, Item, Progress, ProviderError, Stopped

KEPT = 8  # so many stay ready, for going back and forth between two of them
TYPES = {".opus": "audio/ogg", ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".webm": "audio/webm",
         ".mp3": "audio/mpeg", ".aac": "audio/aac", ".flac": "audio/flac", ".wav": "audio/wav"}
_NAME = "thedownloader-hearing-"


def _sweep() -> None:
    """Take away what is left from a time when the app was ended all of a sudden."""
    for old in Path(tempfile.gettempdir()).glob(f"{_NAME}*"):
        try:
            if time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


class Hearing:
    def __init__(self, youtube: Callable[[], object], tell: Callable[[dict], None]) -> None:
        self._youtube = youtube
        self._tell = tell
        self._lock = threading.Lock()
        self._folder: Path | None = None
        self._ready: dict[str, Path] = {}  # by match, the one heard longest ago first
        self._stop = threading.Event()  # of the one that is being fetched

    def get(self, match_id: str, url: str) -> bool:
        """Have this one ready to be heard. False when another one was asked for meanwhile, or the window closed."""
        with self._lock:
            self._stop.set()  # only the newest wish counts
            path = self._ready.pop(match_id, None)
            if path is not None and path.is_file():
                self._ready[match_id] = path
                return True
            self._stop = stop = threading.Event()
            if self._folder is None or not self._folder.is_dir():  # Windows may tidy its temporary files up
                _sweep()
                self._folder = Path(tempfile.mkdtemp(prefix=_NAME))
            folder = self._folder
            place = Path(tempfile.mkdtemp(dir=folder))
        last = 0.0

        def on_progress(now: Progress) -> None:
            nonlocal last
            # Sound that comes in pieces begins with a "100 %" of its own, for the list of the pieces.
            if now.fraction < 1 and time.monotonic() - last > 0.15 and not stop.is_set():
                last = time.monotonic()
                self._tell({"type": "hearing", "id": match_id, "part": round(now.fraction, 2)})

        try:
            path = self._youtube().download(Item("youtube", match_id, url, "", ""), DownloadOptions("audio", "original", "best", place / "sound", quick=True),
                                            on_progress, stop.is_set)
        except (Stopped, ProviderError) as exc:
            self._drop(place, folder)
            if stop.is_set() or isinstance(exc, Stopped):
                return False
            raise
        with self._lock:
            late = stop.is_set()
            if not late:
                self._ready[match_id] = path
        if late:
            self._drop(place, folder)
            return False
        with self._lock:
            while len(self._ready) > KEPT:
                shutil.rmtree(self._ready.pop(next(iter(self._ready))).parent, ignore_errors=True)
        return True

    def _drop(self, place: Path, folder: Path) -> None:
        shutil.rmtree(place, ignore_errors=True)
        if folder != self._folder:  # the window closed while this one was still coming
            shutil.rmtree(folder, ignore_errors=True)

    def file(self, match_id: str) -> tuple[Path, str] | None:
        """The sound that is ready, and what kind it is."""
        path = self._ready.get(match_id)
        return (path, TYPES.get(path.suffix.lower(), "application/octet-stream")) if path and path.is_file() else None

    def close(self) -> None:
        """Nobody listens any more: stop fetching, and take away what was heard."""
        with self._lock:
            self._stop.set()
            folder, self._folder = self._folder, None
            self._ready = {}
        # A file that is just being handed over stays locked for a moment.
        for _ in range(10):
            if folder is None or not folder.exists():
                return
            shutil.rmtree(folder, ignore_errors=True)
            if folder.exists():
                time.sleep(0.1)
