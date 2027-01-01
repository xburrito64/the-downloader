"""To the phone: send the songs that are not there yet from the music folder to the phone, without a cable.

Windows shows the phone as a folder (%USERPROFILE%\\CrossDevice\\<phone>\\storage\\Music). A file written there is
taken over by Windows at once and handed to the phone a moment later. So a file that was written has not
arrived yet; Windows marks it once it has.

No song on the phone is ever changed, replaced or deleted. Deleting is not even possible: Windows lets only the
Explorer do it, and warns the owner when a program tries. So what was sent cannot be taken back by the app:

- What would be sent is shown before, and only that is sent.
- A song is read completely before its file is made on the phone, so no half song is left there.
- Only a few songs are on the way at once. When the phone stops answering, the rest is not sent.

Two things on the phone do change. The month in a folder's name, which says when it was last updated, becomes the
one the folder has in the music folder, after its songs have arrived. And the playlist file (orderfiles.py), when it is
wanted, is brought up to date: the app wrote it itself.
"""

import ctypes
import hashlib
import os
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from . import orderfiles
from .collection import Collection, Song, _is_in, _key, _list, is_folder_of
from .lyrics import beside
from .putaway import NoMusicFolder, month_of, without_month

WORDS = "words"  # instead of a place: not a song, but the lyrics of one
PICTURE = "folder.jpg"  # a playlist's cover in its folder; Windows and most players look for this name
AT_ONCE = 3  # songs that are handed over but have not arrived yet
PATIENCE = 60.0  # seconds without any song arriving before the phone counts as away
_LOOK = 0.25
_ROOM = 200 * 1024 * 1024  # bytes that must stay free on this PC, which every song passes through


class NoPhone(Exception):
    def __init__(self) -> None:
        super().__init__("The phone is not connected. Turn it on, and check that it shows up in the Explorer.")


class ToPhone:
    def __init__(self, collection: Collection, tell: Callable[[dict], None] | None = None) -> None:
        self._collection = collection
        self._tell = tell or (lambda event: None)
        self.connected: Callable[[Path], bool] = is_connected
        self.arrived: Callable[[Path], bool] = has_arrived
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._root = Path()  # the phone's folder that is being sent to
        self._files: list[tuple[Song, Path]] = []  # what still has to be handed over; more can be added meanwhile
        self._names: list[tuple[Path, Path, bool]] = []
        self._ordered: list[tuple[Path, str]] = []  # folders on the phone that get a playlist file, with their name here
        self.orders = lambda: lambda folder, songs: None  # makes playlist files; set by playlists.py
        self.lyrics: Callable[[], bool] = lambda: False  # whether lyrics go along; set by the app
        self._covers: list[tuple[Path, Path]] = []  # folders on the phone that get a cover, with the picture here
        self.covers: Callable[[], bool] = lambda: False  # whether covers go along; set by the app
        self._asked: set[str] = set()  # every file of this round, so nothing is sent twice
        self._open = False  # the round still takes more
        self._saying = threading.RLock()
        self.former = lambda list_id: ()  # playlists whose file another one takes over; the same
        self._refused: set[str] = set()  # folders whose name the phone did not let the app change: not tried again
        # state: "" (nothing was sent yet), "sending" or "done". late: handed over, but not arrived.
        # renamed: folders that got a new month, {"was", "is"}. kept: those that should have, but could not.
        # listed: how many playlist files were written. covers: how many covers. words: how many lyrics have arrived, of how many. folders: how far each folder on the phone is, {name: [arrived, all]}.
        self.now = {"state": "", "phone": "", "sent": 0, "total": 0, "title": "", "late": 0, "problem": "", "stayed": [],
                    "renamed": [], "kept": [], "listed": 0, "covers": 0, "words": [0, 0], "folders": {}}

    # ---- looking -------------------------------------------------------------

    def phones(self) -> dict[str, Path]:
        """The phones that are connected, by name. Windows also keeps the empty folders of earlier ones."""
        return {folder.parent.parent.name: folder for folder in self._collection.phones() if self.connected(folder)}

    def missing(self, phone: Path) -> list[dict]:
        """The playlist folders of the music folder, and what of each is not on the phone:
        {"title", "to", "new", "files", "count", "there", "cloud", "late", "becomes", "order", "lyrics", "words", "cover"}.

        new: the phone has no folder for it yet. cloud: how many have to come out of the cloud first.
        late: how many were handed over but have not arrived; Windows still has them.
        becomes: the name the folder gets on the phone, "" when it keeps the one it has.
        order: its playlist file is missing there, or is not up to date.
        lyrics: those that are beside songs here, but not there; words is how many.
        cover: its cover is missing there, or is another one.
        A folder is the same one when only the month in its name differs."""
        music = self._collection.music
        if music is None or not music.is_dir():
            return []
        self._collection.refresh(force=True)
        shelves: dict[str, list[tuple[Song, str]]] = {}
        for song in self._collection.songs("music"):
            inside = Path(os.path.relpath(song.path, music)).parts
            if len(inside) > 1:
                shelves.setdefault(inside[0], []).append((song, os.path.relpath(song.path, music / inside[0])))
        there = self._look(phone)
        result = [self._shelf(phone, there, title, songs) for title, songs in shelves.items()] if there else []
        return sorted(result, key=lambda shelf: (shelf["new"], shelf["title"].casefold()))

    def one(self, phone: Path, title: str, songs: list[tuple[Song, str]], playlist: str = "") -> dict | None:
        """The same for one playlist, whose songs may be in more than one place on this PC: each with its path
        inside the folder. title: the folder's name when it is new on the phone. None when the phone is away."""
        there = self._look(phone)
        return self._shelf(phone, there, title, songs, playlist) if there else None

    def _look(self, phone: Path) -> tuple | None:
        """What is on the phone: its folders with their songs, and the ISRC of each file. With it the function that
        makes the playlist files. None when it is away."""
        words: set[str] = set()
        there = _list(phone, "phone", words=words)
        if there is None:
            return None
        numbers = self._numbers()
        on_phone: dict[str, list[Song]] = {}
        for song in there.values():
            on_phone.setdefault(Path(os.path.relpath(song.path, phone)).parts[0], []).append(song)
        with os.scandir(phone) as entries:
            for entry in entries:
                if entry.is_dir():
                    on_phone.setdefault(entry.name, [])
        return on_phone, numbers, self.orders(), words

    def _shelf(self, phone: Path, there: tuple, title: str,
               songs: list[tuple[Song, str]], playlist: str = "") -> dict:
        on_phone, numbers, order, words = there
        folders = [name for name in on_phone if (phone / name).is_dir()]
        same = [name for name in folders if _key(without_month(name)) == _key(without_month(title))] \
            or [name for name in folders if playlist and is_folder_of(name, playlist)]
        to = title if title in same else max(same, key=lambda name: len(on_phone[name]), default=title)
        names = {_key(Path(song.path).stem): song.path for song in on_phone.get(to, [])}
        isrcs = {numbers.get(os.path.normcase(song.path), ""): song.path for song in on_phone.get(to, [])}
        files, mine, lyrics = [], set(), []
        for song, inside in sorted(songs, key=lambda pair: pair[1].casefold()):
            name = _key(Path(song.path).stem)
            if name in mine:
                continue  # it is in both places on this PC
            mine.add(name)
            that_one = names.get(name) or (isrcs.get(song.isrc) if song.isrc else None)
            if not that_one:
                files.append((song, phone / to / inside))
            text, new = beside(song.path), beside(that_one or phone / to / inside)
            if self.lyrics() and os.path.normcase(new) not in words and text.is_file():
                lyrics.append((Song(str(text), WORDS, 0, 0.0), new))
        late = sum(not self.arrived(Path(song.path)) for song in on_phone.get(to, []))
        here, that = month_of(title), month_of(to)
        older = bool(here and that and that < here) and not late and str(phone / to) not in self._refused
        then = _inside(phone / to, on_phone.get(to, []), numbers) + [(song, os.path.relpath(new, phone / to)) for song, new in files]
        file = order(title, then) if str(phone / to / "*") not in self._refused else None
        cover = self._cover_here(songs) if self.covers() else None
        if cover and (str(phone / to / PICTURE) in self._refused or self._has_cover(phone / to, cover)):
            cover = None
        return {"title": title, "to": to, "new": not same, "cover": bool(cover), "picture": cover, "filed": bool(file), "order": bool(file) and not self._has(phone / to, file), "files": files, "count": len(files),
                "there": len(mine) - len(files), "cloud": sum(song.cloud for song, _new in files),
                "late": late, "becomes": title if older else "", "lyrics": lyrics, "words": len(lyrics)}

    def _numbers(self) -> dict[str, str]:
        return {os.path.normcase(song.path): song.isrc for song in self._collection.songs("phone")}

    @staticmethod
    def _note_of(folder: Path, list_id: str) -> str:
        return f"on phone {folder.parents[2].name}: {list_id}"

    def _has(self, folder: Path, file: tuple[str, bytes, str]) -> bool:
        """Whether the phone has this playlist file. What is in it is remembered, not read from the phone. Only the
        order counts: a song that is new on Spotify and not here yet is no reason to send the file again."""
        name, data, list_id = file
        noted = self._collection.store.note(self._note_of(folder, list_id))
        return noted == f"{hashlib.sha1(orderfiles.order_of(data)).hexdigest()} {name}" and (folder / name).exists()

    def _put_order(self, folder: Path, title: str, order: Callable) -> None:
        """Write a folder's playlist file, with the songs that are really there."""
        there = _list(folder, "phone")
        file = order(title, _inside(folder, there.values(), self._numbers())) if there else None
        if file is None:
            return
        name, data, list_id = file
        note, whole = self._note_of(folder, list_id), hashlib.sha1(data).hexdigest()
        known = self._has(folder, file)
        if known and self._collection.store.note(f"whole {note}") == whole:
            return
        try:
            done = orderfiles.save_on_phone(folder / name, data, list_id, self._collection.store.note(note).partition(" ")[2], self.former(list_id))
        except OSError:
            done = False
        if not done:  # the phone does not allow it, or somebody else's file has that name
            self._refused.add(str(folder / "*"))
            return
        self._collection.store.set_note(note, f"{hashlib.sha1(orderfiles.order_of(data)).hexdigest()} {name}")
        self._collection.store.set_note(f"whole {note}", whole)
        if not known:
            self._say(listed=self.now["listed"] + 1)

    @staticmethod
    def _cover_here(songs: list[tuple[Song, str]]) -> Path | None:
        """The cover in the folder on this PC that the songs are in."""
        folders = dict.fromkeys(song.path[:-len(inside)] for song, inside in songs)
        return next((Path(folder) / PICTURE for folder in folders if (Path(folder) / PICTURE).is_file()), None)

    @staticmethod
    def _cover_note(folder: Path) -> str:
        return f"cover on phone {folder.parents[2].name}: {_key(without_month(folder.name))}"

    @staticmethod
    def _mark(cover: Path) -> str:
        """Tells one cover from another without opening it: it may be only in the cloud."""
        about = cover.stat()
        return f"{about.st_size} {about.st_mtime_ns}"

    def _has_cover(self, folder: Path, cover: Path) -> bool:
        """Whether nothing is to do: the phone has this cover, or a picture of somebody else's."""
        try:
            size, mark = (folder / PICTURE).stat().st_size, self._mark(cover)
        except OSError:
            return False
        noted = self._collection.store.note(self._cover_note(folder))
        return noted == mark or str(size) != noted.partition(" ")[0]

    def _put_cover(self, folder: Path, cover: Path) -> None:
        """Put a cover into a folder on the phone. One from the app that is there is written over."""
        try:
            if self._has_cover(folder, cover):
                return
            data, mark = cover.read_bytes(), self._mark(cover)
            with open(folder / PICTURE, "r+b" if (folder / PICTURE).exists() else "xb") as file:
                file.write(data)
                file.truncate()
        except OSError:
            self._refused.add(str(folder / PICTURE))
            return
        self._collection.store.set_note(self._cover_note(folder), mark)
        self._say(covers=self.now["covers"] + 1)

    # ---- sending -------------------------------------------------------------

    @property
    def sending(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def send(self, phone: str, chosen: list[str]) -> None:
        """Send what is missing of the chosen folders of the music folder, in the background."""
        if self._collection.music is None or not self._collection.music.is_dir():
            raise NoMusicFolder()
        self._take(phone, lambda folder: [shelf for shelf in self.missing(folder) if shelf["title"] in chosen])

    def send_one(self, phone: str, title: str, songs: list[tuple[Song, str]], playlist: str = "") -> None:
        """Send what is missing of one playlist, see one()."""
        self._take(phone, lambda folder: [shelf for shelf in [self.one(folder, title, songs, playlist)] if shelf])

    def _take(self, phone: str, find: Callable[[Path], list[dict]]) -> None:
        """Start a round, or add to the one that is under way."""
        with self._lock:
            folder = self.phones().get(phone)
            if folder is None:
                raise NoPhone()
            more = self.sending and self._open and folder == self._root
            if self.sending and not more:
                return  # another phone's turn, or it is just finishing
            if not more:
                self._asked = set()
            shelves = find(folder)
            files = [pair for kind in ("files", "lyrics") for shelf in shelves for pair in shelf[kind] if os.path.normcase(pair[1]) not in self._asked]
            names = [(folder / shelf["to"], folder / shelf["becomes"], bool(shelf["files"])) for shelf in shelves if shelf["becomes"]]
            ordered = [(folder / shelf["to"], shelf["title"]) for shelf in shelves if shelf["order"] or shelf["filed"] and (shelf["files"] or shelf["lyrics"] or shelf["cover"])]
            covers = [(folder / shelf["to"], shelf["picture"]) for shelf in shelves if shelf["cover"]]
            self._asked |= {os.path.normcase(new) for _song, new in files}
            if more:
                self._files = sorted(self._files + files, key=lambda pair: pair[0].place == WORDS)  # the songs first
                self._names += [name for name in names if name not in self._names]
                self._ordered += [one for one in ordered if one not in self._ordered]
                self._covers += [one for one in covers if one not in self._covers]
                self._say(more=files)
                return
            self._root, self._files, self._names, self._ordered, self._open = folder, files, names, ordered, True
            self._covers = covers
            self._stop.clear()
            self._say(state="sending", phone=phone, sent=0, total=0, title="", late=0, problem="", stayed=[],
                      renamed=[], kept=[], listed=0, covers=0, words=[0, 0], folders={}, more=files)
            self._thread = threading.Thread(target=self._send, name="to-phone", daemon=True)
            self._thread.start()

    def _folder_of(self, new: Path) -> str:
        return new.relative_to(self._root).parts[0]

    def stop(self) -> None:
        self._stop.set()

    def close(self) -> None:
        self.stop()
        if self._thread is not None:
            self._thread.join(3)

    def _say(self, more: list[tuple[Song, Path]] = (), arrived: tuple[Song, Path] | None = None, **news) -> None:
        """Note how it stands and tell the window. more: files that were added. arrived: one that is there now."""
        with self._saying:
            now = {**self.now, **news}
            folders = {name: [*counts] for name, counts in now["folders"].items()}
            songs = [new for song, new in more if song.place != WORDS]
            words = [now["words"][0], now["words"][1] + len(more) - len(songs)]
            for new in songs:
                folders.setdefault(self._folder_of(new), [0, 0])[1] += 1
            song_came = arrived is not None and arrived[0].place != WORDS
            if song_came:
                folders[self._folder_of(arrived[1])][0] += 1
            elif arrived is not None:
                words[0] += 1
            self.now = {**now, "folders": folders, "words": words, "total": now["total"] + len(songs), "sent": now["sent"] + song_came}
            self._tell({"type": "phone", **self.now})

    def _next(self) -> tuple[Song, Path] | None:
        with self._lock:
            return self._files.pop(0) if self._files else None

    def _finished(self) -> bool:
        """Nothing is left. From here on nothing can be added to this round."""
        with self._lock:
            self._open = bool(self._files)
            return not self._open

    def _send(self) -> None:
        on_the_way: list[tuple[Song, Path]] = []
        handed: list[Path] = []
        problem = ""
        try:
            while not self._stop.is_set():
                if not self._wait(on_the_way, AT_ONCE - 1):
                    problem = "away"
                    break
                pair = None if self._stop.is_set() else self._next()
                if pair is None:
                    if not self._wait(on_the_way, 0):
                        problem = "away"
                    if on_the_way or self._stop.is_set() or self._finished():
                        break
                    continue
                song, new = pair
                self._say(title=Path(song.path).stem)
                why = self._hand_over(song, new)
                if why == "away":
                    problem = why
                    break
                if why and song.place == WORDS:
                    continue  # the song plays without them
                if why:
                    self._say(stayed=[*self.now["stayed"], {"title": Path(song.path).stem, "why": why}])
                else:
                    on_the_way.append((song, new))
                    if song.place != WORDS:
                        handed.append(new)
            with self._lock:
                self._open = False
            if on_the_way and problem != "away" and not self._wait(on_the_way, 0) and not self._stop.is_set():
                problem = "away"
            if not on_the_way and not problem and not self._stop.is_set():
                order = self.orders() if self._ordered else None
                for where, title in self._ordered:
                    self._put_order(where, title, order)
                for where, cover in self._covers:
                    self._put_cover(where, cover)
                for was, now, waited in self._names:
                    if not waited or any(_is_in(path, was) for path in handed):  # nothing new in it, no new month
                        self._rename(was, now)
        finally:
            with self._lock:
                self._open, self._files = False, []
            self._say(state="done", title="", late=sum(song.place != WORDS for song, _new in on_the_way), problem=problem)
            self._tell({"type": "library"})

    def _rename(self, was: Path, now: Path) -> None:
        """Give a folder on the phone the month it has in the music folder. Its songs stay as they are."""
        try:
            os.rename(was, now)  # never onto another folder
        except OSError:
            self._refused.add(str(was))
            self._say(kept=[*self.now["kept"], was.name])
            return
        self._collection.moved([(song.path, str(now) + song.path[len(str(was)):]) for song in self._collection.songs("phone")
                                if _is_in(song.path, was)], "phone")
        self._say(renamed=[*self.now["renamed"], {"was": was.name, "is": now.name}])

    def _wait(self, on_the_way: list[tuple[Song, Path]], most: int) -> bool:
        """Wait until no more than this many songs are on the way. False when the phone does not answer."""
        since = time.monotonic()
        while True:
            for pair in on_the_way[:]:
                if self.arrived(pair[1]):
                    on_the_way.remove(pair)
                    if pair[0].place != WORDS:
                        self._collection.on_the_phone(*pair)
                    since = time.monotonic()
                    self._say(arrived=pair)
            if len(on_the_way) <= most:
                return True
            if time.monotonic() - since > PATIENCE:
                return False
            if self._stop.wait(_LOOK):
                # Stopped: what was handed over arrives by itself. A moment more, so that it is counted.
                if time.monotonic() - since > 3:
                    return True
                time.sleep(_LOOK)

    @staticmethod
    def _hand_over(song: Song, new: Path) -> str:
        """Put one song into the phone's folder. "" when it worked, "away" when the phone is not there, else
        why the song stayed."""
        try:
            if shutil.disk_usage(new.anchor).free < _ROOM:
                return "This PC has too little free space."
            data = Path(song.path).read_bytes()  # a file that is only in the cloud is fetched by this
            before = os.stat(song.path)
        except FileNotFoundError:
            return "It is not there any more."
        except OSError:
            return "It is only in the cloud and could not be fetched." if song.cloud else "It could not be read."
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            with open(new, "xb") as file:  # never onto a file that is there
                file.write(data)
            os.utime(new, ns=(before.st_atime_ns, before.st_mtime_ns))
        except FileExistsError:
            return "The phone already has a file with this name."
        except OSError:
            return "away"
        return ""


def _inside(folder: Path, songs, numbers: dict[str, str]) -> list[tuple[Song, str]]:
    return [(replace(song, isrc=numbers.get(os.path.normcase(song.path), "")), os.path.relpath(song.path, folder)) for song in songs]


# ---- asking Windows ----------------------------------------------------------

_PLACEHOLDER, _IN_SYNC = 0x1, 0x8


def _state(path: Path) -> int:
    """What Windows notes about a file or folder that belongs to another device: 0 when it does not."""
    if os.name != "nt":
        return 0
    from ctypes import wintypes

    class Found(ctypes.Structure):
        _fields_ = [("attributes", wintypes.DWORD), ("times", wintypes.DWORD * 6), ("size", wintypes.DWORD * 2),
                    ("tag", wintypes.DWORD), ("other", wintypes.DWORD), ("name", wintypes.WCHAR * 260), ("short", wintypes.WCHAR * 14)]

    try:
        kernel, cloud, nt = ctypes.WinDLL("kernel32"), ctypes.WinDLL("cldapi"), ctypes.WinDLL("ntdll")
        mode = nt.RtlSetThreadPlaceholderCompatibilityMode
        mode.argtypes, mode.restype = [ctypes.c_byte], ctypes.c_byte
        kernel.FindFirstFileW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
        kernel.FindFirstFileW.restype = wintypes.HANDLE
        kernel.FindClose.argtypes = [wintypes.HANDLE]
        state_of = cloud.CfGetPlaceholderStateFromAttributeTag
        state_of.argtypes, state_of.restype = [wintypes.DWORD, wintypes.DWORD], ctypes.c_uint
    except (OSError, AttributeError):  # a Windows without this
        return 0
    before = mode(2)  # Windows hides this state from programs that do not ask for it. Only for this thread.
    try:
        found = Found()
        handle = kernel.FindFirstFileW(str(path), ctypes.byref(found))
        if handle in (None, wintypes.HANDLE(-1).value):
            return 0
        kernel.FindClose(handle)
        state = state_of(found.attributes, found.tag)
        return 0 if state == 0xFFFFFFFF else state
    finally:
        if before >= 0:
            mode(before)


def is_connected(folder: Path) -> bool:
    return bool(_state(folder) & _PLACEHOLDER)


def has_arrived(path: Path) -> bool:
    return _state(path) & (_PLACEHOLDER | _IN_SYNC) == _PLACEHOLDER | _IN_SYNC
