"""Where the songs are: the download folder, the music folder they are moved to, and the phone.

The download folder is often only a stop on the way. This module looks through all three places, so
a song that was moved is still known. It only ever reads:

- A song is recognised by its ISRC, the number of the recording, which the app writes into every
  Spotify song. Without one: by its file name, and its length where that is known.
- Files that exist only in the cloud (OneDrive frees up space that way) are never opened, because
  opening one downloads it. They are recognised by name, or by the number noted before they left.
- The phone is the folder Windows shows for it in the Explorer. Only names are read there, always in
  the background: a phone that is out of reach can take long to answer.
"""

import os
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from . import naming, tagging
from .config import Settings
from .providers.base import Item

AUDIO = {".opus", ".ogg", ".m4a", ".mp3", ".flac", ".wav", ".aac", ".wma"}
PRESENTS = "Presents"  # in the download folder: copies to give away (presents.py), not songs that are here twice
UNFINISHED = ".thedownloader-new"  # in the name of a file that is not complete yet
_CLOUD = 0x1000 | 0x40000 | 0x400000  # Windows' marks for a file whose content is not on this PC
_MOST_FILES = 200_000  # a wrong choice of folder must not keep the app busy for ever
_SAME_LENGTH = 3  # seconds two files of the same recording may differ


@dataclass(frozen=True)
class Song:
    path: str
    place: str  # "downloads", "music" or "phone"
    size: int
    mtime: float
    read: bool = False  # its tags were read, or are known from a twin
    isrc: str = ""
    seconds: int = 0
    source: str = ""  # "spotify:<id>", known for songs the app itself put there
    cloud: bool = False


def phone_folders() -> list[Path]:
    """The Music folders of phones that Windows shows in the Explorer."""
    try:
        return [phone / "storage" / "Music" for phone in (Path.home() / "CrossDevice").iterdir() if phone.is_dir()]
    except OSError:
        return []


def _key(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def is_folder_of(folder: str, title: str) -> bool:
    """True for a playlist's own folder: its name, with or without something in brackets behind it."""
    wanted = _key(naming.safe_name(title))
    return _key(folder) == wanted or _key(folder).startswith(wanted + " [")


def _is_in(path: str | Path, folder: str | Path) -> bool:
    inside, outside = os.path.normcase(str(path)), os.path.normcase(str(folder)).rstrip("\\/")
    return inside.startswith(outside + os.sep)


def _first_folder(path: str, root: str | Path) -> str:
    """The folder right inside root that a file is in. "" when it is not in one."""
    if not _is_in(path, root):
        return ""
    first, more, _name = path[len(str(root).rstrip("\\/")) + 1:].partition(os.sep)
    return first if more else ""


def _list(folder: Path, place: str, without: Path | None = None, words: set[str] | None = None) -> dict[str, Song] | None:
    """Every song in a folder and the folders in it. None when the folder is not there.
    words: takes in where lyrics are."""
    found: dict[str, Song] = {}
    todo = [str(folder)]
    first = True
    while todo and len(found) < _MOST_FILES:
        try:
            with os.scandir(todo.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink() or entry.is_junction():
                            continue
                        if entry.is_dir():
                            if without is None or os.path.normcase(entry.path) != os.path.normcase(str(without)):
                                todo.append(entry.path)
                        elif words is not None and entry.name.lower().endswith(".lrc"):
                            words.add(os.path.normcase(entry.path))
                        elif Path(entry.name).suffix.lower() in AUDIO and UNFINISHED not in entry.name:
                            info = entry.stat()
                            found[os.path.normcase(entry.path)] = Song(
                                entry.path, place, info.st_size, info.st_mtime,
                                cloud=bool(getattr(info, "st_file_attributes", 0) & _CLOUD))
                    except OSError:
                        continue
        except OSError:
            if first:
                return None
        first = False
    return found


class _Index:
    """Songs by what they can be recognised by."""

    def __init__(self, songs) -> None:
        self._isrc: dict[str, list[Song]] = {}
        self._name: dict[str, list[Song]] = {}
        self._source: dict[str, list[Song]] = {}
        for song in songs:
            if song.isrc:
                self._isrc.setdefault(song.isrc.upper(), []).append(song)
            if song.source:
                self._source.setdefault(song.source, []).append(song)
            self._name.setdefault(_key(Path(song.path).stem), []).append(song)

    def find(self, item: Item, names: list[str]) -> list[Song]:
        found = {}
        for song in self._source.get(f"{item.provider}:{item.source_id}", []):
            found[song.path] = song
        if item.isrc:
            for song in self._isrc.get(item.isrc.upper(), []):
                found[song.path] = song
        for name in names:
            for song in self._name.get(name, []):
                # The same name with another length is another recording: a live version, a remake.
                if not (item.duration_seconds and song.seconds) or abs(item.duration_seconds - song.seconds) <= _SAME_LENGTH:
                    found[song.path] = song
        return list(found.values())


class Collection:
    fresh_for = 5.0  # seconds a look through the folders on this PC stays good
    phone_fresh_for = 30.0

    def __init__(self, store, settings: Settings, tell: Callable[[dict], None] | None = None) -> None:
        self.store = store
        self._settings = settings
        self._tell = tell or (lambda event: None)
        self.phones: Callable[[], list[Path]] = lambda: []  # set by the app; tests must not see a real phone
        self._lock = threading.RLock()
        self._songs: dict[str, Song] = {os.path.normcase(row[0]): Song(row[0], row[1], row[2], row[3], bool(row[4]), *row[5:])
                                        for row in store.files()}
        self._before: dict[tuple, Song] = {}  # what was known before the latest look: songs that left this PC
        self._looked = -1e9
        self._phone_looked = -1e9
        self._reader: threading.Thread | None = None
        self._phone_reader: threading.Thread | None = None
        self._closing = threading.Event()
        self._sort()

    # ---- looking through the folders ---------------------------------------

    @property
    def music(self) -> Path | None:
        return Path(self._settings.music_dir) if self._settings.music_dir else None

    def start(self) -> None:
        threading.Thread(target=self.refresh, name="collection", daemon=True).start()

    def close(self) -> None:
        self._closing.set()
        for thread in (self._reader, self._phone_reader):
            if thread is not None and thread.is_alive():
                thread.join(2)

    def refresh(self, force: bool = False) -> None:
        """Look again at what is where. Quick: names and sizes only. New files are read in the background."""
        with self._lock:
            now = time.monotonic()
            if not force and now - self._looked < self.fresh_for:
                return
            before = len([song for song in self._songs.values() if song.place != "phone"])
            downloads = Path(self._settings.output_dir)
            twins = self._before = self._twins()  # before anything is taken over: a song may have moved from one to the other
            self._replace("downloads", _list(downloads, "downloads", without=downloads / PRESENTS), twins)
            self._replace("music", _list(self.music, "music", without=downloads) if self.music else {}, twins)
            self._looked = time.monotonic()
            fewer = len([song for song in self._songs.values() if song.place != "phone"]) < before  # onto the phone?
            if (fewer or now - self._phone_looked > self.phone_fresh_for) and not self._closing.is_set() \
                    and (self._phone_reader is None or not self._phone_reader.is_alive()):
                self._phone_looked = now
                self._phone_reader = threading.Thread(target=self._look_at_phones, name="phone", daemon=True)
                self._phone_reader.start()
            if any(not song.read and not song.cloud and song.place != "phone" for song in self._songs.values()) \
                    and (self._reader is None or not self._reader.is_alive()) and not self._closing.is_set():
                self._reader = threading.Thread(target=self._read_tags, name="read-tags", daemon=True)
                self._reader.start()

    def _look_at_phones(self) -> None:
        found: dict[str, Song] = {}
        for folder in self.phones():
            # A phone that is away answers with nothing. Then what was seen last time still counts.
            songs = _list(folder, "phone") or {key: song for key, song in self._songs.copy().items() if _is_in(song.path, folder)}
            found.update(songs)
        with self._lock:
            self._replace("phone", found, {**self._before, **self._twins()})
        threading.Timer(0.05, self._tell, ({"type": "library"},)).start()  # once this thread is over, see reading

    def _twins(self) -> dict[tuple, Song]:
        """What is known about files, by what stays the same when one is moved, renamed or copied: its size, and
        its name or its time to the last fraction of a second. What is known about one is true for its twin.
        This is how files in the cloud and on the phone get their number without being opened. What fits two
        different songs is left out: then the file is read instead."""
        twins: dict[tuple, Song | None] = {}
        for song in self._songs.values():
            if song.read:
                for mark in _marks(song):
                    other = twins.setdefault(mark, song)
                    if other is not None and (other.isrc, other.source) != (song.isrc, song.source) \
                            and not (other.isrc and other.isrc == song.isrc):
                        twins[mark] = None
        return {mark: song for mark, song in twins.items() if song is not None}

    def _replace(self, place: str, found: dict[str, Song] | None, twins: dict[tuple, Song]) -> bool:
        """Take over a new listing of one place. True when something changed."""
        if found is None:
            return False  # a drive that is unplugged: keep what is known
        before = {key: song for key, song in self._songs.items() if song.place == place}
        news, gone = [], [song.path for key, song in before.items() if key not in found]
        for key, song in found.items():
            old = before.get(key)
            if old is not None and old.size == song.size and abs(old.mtime - song.mtime) < 2:
                known = old if old.read else next((twins[mark] for mark in _marks(song) if mark in twins), old)
            else:
                known = next((twins[mark] for mark in _marks(song) if mark in twins), None)
            if known is not None:
                song = replace(song, read=known.read, isrc=known.isrc, seconds=known.seconds, source=known.source)
            found[key] = song
            if old is None or replace(old, cloud=song.cloud) != song:
                news.append(song)
        for key in before:
            self._songs.pop(key)
        self._songs.update(found)
        if news or gone:
            self.store.change_files(gone, [_row(song) for song in news])
            self._sort()
        return bool(news or gone)

    def _read_tags(self) -> None:
        with self._lock:
            unread = [song for song in self._songs.values() if not song.read and not song.cloud and song.place != "phone"]
        for start in range(0, len(unread), 50):
            batch = []
            for song in unread[start:start + 50]:
                if self._closing.is_set():
                    return
                isrc, seconds = tagging.read_identity(Path(song.path))
                batch.append(replace(song, read=True, isrc=isrc, seconds=seconds))
            with self._lock:
                batch = [song for song in batch if os.path.normcase(song.path) in self._songs]  # not moved meanwhile
                for song in batch:
                    self._songs[os.path.normcase(song.path)] = song
                self.store.change_files([], [_row(song) for song in batch])
        with self._lock:
            self._sort()
        threading.Timer(0.05, self._tell, ({"type": "library"},)).start()

    def _sort(self) -> None:
        songs = list(self._songs.values())
        self._here = _Index(song for song in songs if song.place != "phone")
        self._phone = _Index(song for song in songs if song.place == "phone")
        self._folders: dict[tuple[str, str], dict[str, list[Song]]] = {}

    @property
    def reading(self) -> bool:
        """New files are still being read, or the phone is asked: not finding a song does not mean it is gone."""
        return any(thread is not None and thread.is_alive() for thread in (self._reader, self._phone_reader))

    # ---- asking --------------------------------------------------------------

    def songs(self, place: str) -> list[Song]:
        with self._lock:
            return [song for song in self._songs.values() if song.place == place]

    def folders(self, place: str, root: Path) -> dict[str, list[Song]]:
        """The folders right inside root, each with all songs in it. Remembered until something changes."""
        with self._lock:
            known = self._folders.get((place, str(root)))
            if known is None:
                known = self._folders[place, str(root)] = {}
                for song in self._songs.values():
                    name = _first_folder(song.path, root) if song.place == place else ""
                    if name:
                        known.setdefault(name, []).append(song)
            return known

    def _names(self, item: Item) -> list[str]:
        template = self._settings.spotify_template if item.provider == "spotify" else self._settings.youtube_template
        name = naming.render(template, item).name
        return [_key(name), _key(f"{name} [{naming.safe_name(item.source_id)}]")]

    def find(self, item: Item) -> list[Song]:
        """The files of a song on this PC, those that can be opened right away first."""
        found = [song for song in self._here.find(item, self._names(item)) if os.path.isfile(song.path)]
        return sorted(found, key=lambda song: song.cloud)

    def on_phone(self, item: Item) -> Song | None:
        found = self._phone.find(item, self._names(item))
        return found[0] if found else None

    def home_for(self, title: str, items: list[Item], remembered: str = "") -> Path | None:
        """The folder in the music folder that already holds this playlist, or None.

        By its name, with or without something in brackets behind it ("Jammies [Nov 2026]"). If it was
        renamed altogether: the folder that holds mostly the same songs."""
        if self.music is None:
            return None
        if remembered and _is_in(remembered, self.music) and os.path.isdir(remembered):
            return Path(remembered)
        folders = self.folders("music", self.music)
        named = [name for name in folders if is_folder_of(name, title)]
        if named:
            return self.music / max(named, key=lambda name: max(song.mtime for song in folders[name]))
        if len(items) >= 5:
            shared: dict[str, int] = {}
            for item in items:
                for name in {_first_folder(song.path, self.music) for song in self.find(item) if song.place == "music"}:
                    shared[name] = shared.get(name, 0) + 1
            for name, count in sorted(shared.items(), key=lambda pair: -pair[1]):
                if name in folders and count / max(len(items), len(folders[name])) >= 0.6:
                    return self.music / name
        return None

    # ---- telling ---------------------------------------------------------------

    def _place_of(self, path: Path) -> str:
        if _is_in(path, self._settings.output_dir):
            return "downloads"
        return "music" if self.music and _is_in(path, self.music) else ""

    def added(self, path: Path, item: Item) -> None:
        """The app itself saved a song: it is known at once, without reading it."""
        place = self._place_of(path)
        if path.suffix.lower() not in AUDIO or not place:
            return
        try:
            info = path.stat()
        except OSError:
            return
        song = Song(str(path), place, info.st_size, info.st_mtime, True, item.isrc, item.duration_seconds,
                    f"{item.provider}:{item.source_id}")
        with self._lock:
            self._songs[os.path.normcase(song.path)] = song
            self.store.change_files([], [_row(song)])
            self._sort()

    def on_the_phone(self, song: Song, path: Path) -> None:
        """A song from this PC has arrived on the phone. What is known about it is true there too."""
        with self._lock:
            copy = replace(song, path=str(path), place="phone", cloud=False)
            self._songs[os.path.normcase(copy.path)] = copy
            self.store.change_files([], [_row(copy)])
            self._sort()

    def moved(self, moves: list[tuple[str, str]], place: str = "") -> None:
        """Files have another path now. place: where they are, when it is not a folder on this PC."""
        with self._lock:
            news = []
            for old, new in moves:
                song = self._songs.pop(os.path.normcase(old), None)
                if song is not None:
                    song = replace(song, path=new, place=place or self._place_of(Path(new)))
                    self._songs[os.path.normcase(new)] = song
                    news.append(song)
            self.store.change_files([old for old, _new in moves], [_row(song) for song in news])
            self._sort()


def _marks(song: Song) -> tuple:
    return (_key(Path(song.path).name), song.size), (song.mtime, song.size)


def _row(song: Song) -> tuple:
    return (song.path, song.place, song.size, song.mtime, int(song.read), song.isrc, song.seconds, song.source)
