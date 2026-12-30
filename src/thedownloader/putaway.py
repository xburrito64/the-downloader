"""Put away: moves finished songs from the download folder into the music folder, when asked.

It moves and nothing else. A file is never replaced: if the music folder already has one with the
same name, the new one stays in the download folder (unless both are the same to the last byte; then
the one in the download folder is not needed any more). The last time can be taken back.
"""

import errno
import filecmp
import os
import shutil
import threading
from collections.abc import Callable
from pathlib import Path

from .collection import UNFINISHED, Collection
from .config import Settings
from .providers.base import Item

LOOSE = "Songs"  # the folder in the music folder for songs that belong to no playlist
_SAME = "same"
_NOT_THE_SAME_DRIVE = 17  # Windows' error number


class NoMusicFolder(Exception):
    def __init__(self) -> None:
        super().__init__("Choose your music folder in Settings first.")


class PutAway:
    def __init__(self, store, settings: Settings, collection: Collection, tell: Callable[[dict], None] | None = None) -> None:
        self._store = store
        self._settings = settings
        self._collection = collection
        self._tell = tell or (lambda event: None)
        self._lock = threading.Lock()
        self._last: list[tuple[str, str]] = []  # the latest moves (from, to), for taking them back

    def waiting(self, look: bool = True) -> list[dict]:
        """What could be put away, by folder: {"id", "title", "to", "new", "files", "count", "stuck"}.
        stuck: how many have to stay, because the music folder has another file with that name."""
        music = self._collection.music
        if music is None or not music.is_dir():
            return []
        self._collection.refresh(force=look)
        busy = {os.path.normcase(path) for path in self._store.busy_files()}
        groups: dict[str, dict] = {}
        for provider in ("spotify", "youtube"):
            root = self._settings.output_path(provider)
            for song in self._collection.songs("downloads"):
                if os.path.normcase(song.path) in busy or os.path.normcase(os.path.splitext(song.path)[0]) in busy:
                    continue
                inside = Path(os.path.relpath(song.path, root)).parts
                if inside[0] == "..":
                    continue
                folder = inside[0] if len(inside) > 1 else ""
                key = f"{provider}/{folder}"
                if key not in groups:
                    groups[key] = {"id": key, "files": [], "stuck": 0, **self._destination(provider, folder)}
                new = str(Path(groups[key]["path"], *inside[1 if folder else 0:]))
                if os.path.exists(new) and os.path.getsize(new) != song.size:
                    groups[key]["stuck"] += 1
                else:
                    groups[key]["files"].append((song.path, new))
            if self._settings.output_path("youtube") == root:
                break
        return sorted(({**group, "count": len(group["files"])} for group in groups.values()),
                      key=lambda group: group["title"].casefold())

    def _destination(self, provider: str, folder: str) -> dict:
        music = self._collection.music
        if not folder:
            path = music / LOOSE
            return {"title": f"Single songs from {'Spotify' if provider == 'spotify' else 'YouTube'}", "path": str(path),
                    "to": LOOSE, "new": not path.is_dir(), "playlist": None}
        playlist = self._store.playlist_in(provider, folder)
        items = [Item(provider, entry["id"], "", entry["title"], entry["artist"], duration_seconds=entry["seconds"],
                      isrc=entry["isrc"]) for entry in playlist["items"]] if playlist else []
        home = self._collection.home_for(playlist["title"] if playlist else folder, items, playlist["home"] if playlist else "")
        path = home or music / folder
        return {"title": folder, "path": str(path), "to": path.name, "new": not path.is_dir(),
                "playlist": playlist["source_id"] if playlist else None}

    def go(self, chosen: list[str]) -> dict:
        """Move the chosen folders. {"moved": number, "stayed": [{"title", "why"}]}"""
        if self._collection.music is None or not self._collection.music.is_dir():
            raise NoMusicFolder()
        with self._lock:
            moves, stayed, ours = [], [], []
            for group in self.waiting():
                if group["id"] not in chosen:
                    continue
                done = []
                for old, new in group["files"]:
                    why = _move(old, new)
                    if why and why != _SAME:
                        stayed.append({"title": Path(old).stem, "why": why})
                        continue
                    done.append((old, new))
                    if why != _SAME:  # the one that was in the music folder before is not ours to take back
                        ours.append((old, new))
                if done and group["playlist"]:
                    self._store.set_home(group["id"].split("/")[0], group["playlist"], group["path"])
                moves += done
                _tidy({str(Path(old).parent) for old, _new in done}, self._settings)
            if moves:
                self._last = ours
                self._note(moves)
            return {"moved": len(moves), "stayed": stayed}

    @property
    def can_undo(self) -> int:
        return len(self._last)

    def undo(self) -> dict:
        """Take the latest putting away back."""
        with self._lock:
            back, stayed = [], []
            for old, new in self._last:
                why = _move(new, old)
                if why and why != _SAME:
                    stayed.append({"title": Path(new).stem, "why": why})
                else:
                    back.append((new, old))
            self._last = []
            for folder in {str(Path(new).parent) for new, _old in back}:
                _remove_empty(folder)
            if back:
                self._note(back)
            return {"moved": len(back), "stayed": stayed}

    def _note(self, moves: list[tuple[str, str]]) -> None:
        self._store.move_files(moves)
        self._collection.moved(moves)
        self._tell({"type": "library"})


def _move(old: str, new: str) -> str:
    """Move one file without ever replacing another. "" when it worked, _SAME when the very same file was
    there already (then the old one is taken away), else why it stayed."""
    try:
        os.makedirs(os.path.dirname(new), exist_ok=True)
        if os.path.exists(new):
            if not filecmp.cmp(old, new, shallow=False):
                return "There is already another file with this name."
            os.unlink(old)
            return _SAME
        try:
            os.rename(old, new)  # refuses when something appeared there in this very moment
        except OSError as exc:
            if exc.errno != errno.EXDEV and getattr(exc, "winerror", 0) != _NOT_THE_SAME_DRIVE:
                raise
            # Another drive: copy it whole first, and take the old one away only then.
            half = f"{new}{UNFINISHED}"
            try:
                shutil.copy2(old, half)
                os.rename(half, new)
            except OSError:
                if os.path.exists(half):
                    os.unlink(half)
                raise
            os.unlink(old)
        return ""
    except PermissionError:
        return "It is open in another program."
    except FileNotFoundError:
        return "It is not there any more."
    except OSError as exc:
        return f"It could not be moved ({exc.strerror or exc})."


def _remove_empty(folder: str) -> None:
    try:
        os.rmdir(folder)  # only ever removes an empty folder
    except OSError:
        pass


def _tidy(folders: set[str], settings: Settings) -> None:
    """Take away the folders in the download folder that are empty now."""
    keep = {os.path.normcase(str(settings.output_path(provider))) for provider in ("spotify", "youtube")}
    for folder in folders:
        if os.path.normcase(folder) not in keep:
            _remove_empty(folder)
