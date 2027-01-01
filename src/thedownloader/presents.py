"""A playlist as a present: a folder that can be given to somebody, and works on any computer without this app.

    Presents\\Moss for Mia\\
        Open me.html      the wrapped present. It opens, the lantern lights up, and the songs play.
        Song list.html    the same songs on paper, to print
        Cover.jpg
        Songs\\01 Artist - Title.mp3 ...

Everything in it is a copy. The songs here are only read. The folder lies in the download folder, where the
collection leaves it out (collection.py): the copies in it are not songs of the owner's that turned up twice.

A present is put together under a name that says it is not finished, and gets its own name at the end. When it is
stopped, exactly the files that were made for it are taken away again.
"""

import base64
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import covers, naming, tagging
from .collection import PRESENTS, Song
from .orderfiles import patiently
from .providers.base import Item
from .providers.spotify import LIKED

PAGE, SHEET, SONGS = "Open me.html", "Song list.html", "Songs"
PAPERS = ("toadstool", "night", "foxglove", "fern")
_UNFINISHED = " (not finished)"
_HOLE = '"the present"'  # stands in the page where the present's own words go
_ROOM = 500 * 1024 * 1024  # bytes that stay free on this PC
_MP3 = 192  # kbit per second, always the same: the oldest players show the right time then
_ART = 240  # pixels, for a song's picture in the lantern
_REMEMBERED = 12


class CannotWrap(Exception):
    pass


class _Stopped(Exception):
    pass


class Presents:
    def __init__(self, state, tell: Callable[[dict], None]) -> None:
        self._state = state
        self._store = state.store
        self._tell = tell
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.opener: Callable[[Path], None] = _open
        # state: "", "wrapping", "done" or "stopped". failed: songs that could not be copied.
        self.now = {"state": "", "id": "", "title": "", "to": "", "paper": "", "done": 0, "total": 0, "folder": "",
                    "name": "", "size": 0, "failed": [], "problem": ""}

    # ---- looking -------------------------------------------------------------

    def look(self, list_id: str) -> dict:
        """What would be in it."""
        row, songs = self._state.playlists.to_give(list_id)
        seconds = sum(song.seconds for song in songs)
        return {"songs": len(songs), "all": len(row["items"]), "seconds": seconds, "size": sum(song.size for song in songs),
                "size_mp3": sum(self._size(song) for song in songs), "cloud": sum(song.cloud for song in songs),
                "from": self._store.note("present from"), "wrapping": self.wrapping}

    @staticmethod
    def _size(song: Song) -> int:
        """How big it is as an mp3, about."""
        return song.size if song.path.lower().endswith(".mp3") or not song.seconds else song.seconds * _MP3 * 125

    def given(self) -> list[dict]:
        """The presents that still lie here, newest first. One that was moved away was given."""
        return [present for present in self._noted() if (Path(present["folder"]) / PAGE).is_file()]

    def _noted(self) -> list[dict]:
        try:
            return json.loads(self._store.note("presents") or "[]")
        except ValueError:
            return []

    def open(self, folder: str, what: str) -> None:
        """Show a present: its "folder", the "page" or the "list" to print. Only one the app made itself."""
        if folder not in {present["folder"] for present in self.given()}:
            raise CannotWrap("This present is not here any more.")
        self.opener(Path(folder) / {"page": PAGE, "list": SHEET}.get(what, ""))

    # ---- wrapping ------------------------------------------------------------

    @property
    def wrapping(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wrap(self, list_id: str, to: str, sender: str, message: str, paper: str, mp3: bool) -> dict:
        with self._lock:
            if self.wrapping:
                raise CannotWrap("One present at a time. The other one is still being wrapped.")
            row, songs = self._state.playlists.to_give(list_id)
            if not songs:
                raise CannotWrap("There are no songs of this playlist on this PC yet.")
            page = self._page()
            ffmpeg = self._state.ffmpeg_path
            if mp3 and not ffmpeg and any(not song.path.lower().endswith(".mp3") for song in songs):
                raise CannotWrap("ffmpeg is missing, so the songs cannot be made into mp3. Choose their original quality.")
            place = Path(self._state.settings.output_dir) / PRESENTS
            place.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(place).free < sum(self._size(song) if mp3 else song.size for song in songs) + _ROOM:
                raise CannotWrap("There is too little free space on this PC for it.")
            self._store.set_note("present from", sender)
            card = {"title": row["title"], "to": to, "from": sender, "message": message, "paper": paper,
                    "on": time.strftime("%Y-%m-%d"), "liked": row["source_id"] == LIKED}
            self._stop.clear()
            self._say(state="wrapping", id=list_id, title=row["title"], to=to, paper=paper, done=0, total=len(songs), folder="",
                      name="", size=0, failed=[], problem="")
            self._thread = threading.Thread(target=self._wrap, args=(place, card, row["cover_url"], songs, page, mp3), name="present", daemon=True)
            self._thread.start()
            return self.now

    def stop(self) -> None:
        self._stop.set()

    def close(self) -> None:
        self.stop()
        if self._thread is not None:
            self._thread.join(8)

    def _say(self, **news) -> None:
        self.now = {**self.now, **news}
        self._tell({"type": "present", **self.now})

    def _page(self) -> str:
        try:
            page = (self._state.ui_dir / "present.html").read_text("utf-8")
        except (OSError, TypeError):
            page = ""
        if page.count(_HOLE) != 1:
            raise CannotWrap("The wrapping paper is missing. Update the app once more, then it is there.")
        return page

    def _wrap(self, place: Path, card: dict, cover_url: str, songs: list[Song], page: str, mp3: bool) -> None:
        made: list[Path] = []  # everything that was created, in that order
        try:
            name = naming.safe_name(f"{card['title'][:60]}{' for ' + card['to'] if card['to'] else ''}")[:90].rstrip(" .")
            folder = _free(place, name)
            work = _free(place, folder.name + _UNFINISHED)
            for new in (work, work / SONGS):
                new.mkdir()
                made.append(new)
            packed, art, first = self._pack(songs, work / SONGS, card["title"], mp3, made)
            if not packed:
                raise CannotWrap("None of the songs could be read.")
            cover = self._cover(cover_url) or (None if card["liked"] else first)
            if cover:
                file = work / ("Cover.png" if covers.kind(cover) == "png_pipe" else "Cover.jpg")
                made.append(file)
                file.write_bytes(cover)
            small = covers.shrunk(cover, self._state.ffmpeg_path, 480) if cover else None
            card |= {"songs": packed, "art": art, "cover": _embedded(small or cover)}
            for file, sheet in ((work / PAGE, False), (work / SHEET, True)):
                made.append(file)
                # The sheet needs no pictures of the songs.
                file.write_text(fill(page, card | {"sheet": sheet} | ({"art": []} if sheet else {})), "utf-8")
            if self._stop.is_set():
                raise _Stopped()
            patiently(lambda: os.rename(work, folder))
            size = sum(file.stat().st_size for file in folder.rglob("*") if file.is_file())
            present = {"folder": str(folder), "title": card["title"], "to": card["to"], "paper": card["paper"], "on": card["on"], "songs": len(packed)}
            self._store.set_note("presents", json.dumps([present, *self.given()][:_REMEMBERED]))
            self._say(state="done", folder=str(folder), name=folder.name, size=size)
        except _Stopped:
            _undo(made)
            self._say(state="stopped")
        except (OSError, CannotWrap) as exc:
            _undo(made)
            full = getattr(exc, "winerror", 0) in (39, 112)
            self._say(state="stopped", problem="This PC has no free space left." if full else str(exc) if isinstance(exc, CannotWrap)
                      else f"It could not be wrapped: {exc.strerror or exc}")

    def _cover(self, url: str) -> bytes | None:
        if not url:
            return None
        picture = covers.picture(url)
        if picture:
            return picture
        small = covers.thumbnail(url, self._state.ffmpeg_path)  # no internet right now: the one the window shows
        return small.read_bytes() if small else None

    def _pack(self, songs: list[Song], folder: Path, title: str, mp3: bool, made: list[Path]) -> tuple[list[dict], list[str], bytes | None]:
        """Copy the songs, in their order. What the page needs to know about each, their pictures small, and the first one big."""
        digits = max(2, len(str(len(songs))))
        results: dict[int, dict] = {}
        pictures: dict[str, bytes] = {}
        failed = []

        def one(number: int, song: Song) -> None:
            if self._stop.is_set():
                raise _Stopped()
            source = Path(song.path)
            words = tagging.read(source)
            words["title"] = words["title"] or source.stem
            who = f"{words['artist']} - " if words["artist"] else ""
            convert = mp3 and source.suffix.lower() != ".mp3"
            file = folder / (naming.safe_name(f"{number:0{digits}d} {who}{words['title']}")[:100].rstrip(" .") + (".mp3" if convert else source.suffix.lower()))
            made.append(file)
            if convert:
                _convert(self._state.ffmpeg_path, source, file, self._stop)
            else:
                with open(source, "rb") as old, open(file, "xb") as new:
                    shutil.copyfileobj(old, new, 1024 * 1024)
            # In any player the present is one album, in its own order.
            tagging.retag(file, Item("", "", "", words["title"], words["artist"], title, track_number=number, year=words["year"], artists=words["artists"]), words["cover"])
            key = hashlib.sha1(words["cover"]).hexdigest() if words["cover"] else ""
            if key:
                pictures.setdefault(key, words["cover"])
            results[number] = {"title": words["title"], "artist": words["artist"], "seconds": words["seconds"] or song.seconds, "file": file, "art": key}

        with ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2)), "present") as workers:
            waiting = {workers.submit(one, number, song): song for number, song in enumerate(songs, 1)}
            for finished in as_completed(waiting):
                try:
                    finished.result()
                except _Stopped:
                    continue
                except (OSError, CannotWrap, tagging.TaggingError) as exc:
                    if getattr(exc, "winerror", 0) in (39, 112):
                        self._stop.set()
                        raise
                    song = waiting[finished]
                    failed.append({"title": Path(song.path).stem, "why": "It is only in the cloud and could not be fetched." if song.cloud else "It could not be read."})
                self._say(done=self.now["done"] + 1, failed=list(failed))
        if self._stop.is_set():
            raise _Stopped()
        kept = {result["file"] for result in results.values()}
        for file in [file for file in made if file.parent == folder and file not in kept]:
            file.unlink(missing_ok=True)  # half of a song that could not be read
            made.remove(file)
        packed = []
        for place, number in enumerate(sorted(results), 1):
            entry = results[number]
            if place != number:  # one before it is missing: no gap in the numbers
                new = entry["file"].with_name(f"{place:0{digits}d}{entry['file'].name[digits:]}")
                patiently(lambda old=entry["file"], new=new: os.rename(old, new))
                made[made.index(entry["file"])] = new
                entry["file"] = new
            packed.append(entry)
        order = list(dict.fromkeys(entry["art"] for entry in packed if entry["art"]))
        with ThreadPoolExecutor(4) as workers:
            small = dict(zip(order, workers.map(lambda key: covers.shrunk(pictures[key], self._state.ffmpeg_path, _ART), order)))
        order = [key for key in order if small[key]]
        for entry in packed:
            entry["art"] = order.index(entry["art"]) if entry["art"] in order else -1
            entry["file"] = f"{SONGS}/{entry['file'].name}"
        return packed, [_embedded(small[key]) for key in order], pictures[order[0]] if order else None


def fill(page: str, card: dict) -> str:
    """The page with a present's own words in it. They come from song lists and videos of strangers too, so they can
    never end the place they stand in."""
    words = json.dumps(card, ensure_ascii=False)
    for letter in "<>&\u2028\u2029":
        words = words.replace(letter, f"\\u{ord(letter):04x}")
    title = html.escape(f"A present for {card['to']}" if card["to"] else "A present")
    return re.sub("<title>.*?</title>", lambda _found: f"<title>{title}</title>", page, count=1).replace(_HOLE, words)


def _embedded(picture: bytes | None) -> str:
    return f"data:{tagging._mime(picture)};base64,{base64.b64encode(picture).decode('ascii')}" if picture else ""


def _free(place: Path, name: str) -> Path:
    """A name that nothing has yet."""
    folder, number = place / name, 1
    while folder.exists():
        number += 1
        folder = place / f"{name} ({number})"
    return folder


def _undo(made: list[Path]) -> None:
    for path in reversed(made):
        try:
            path.rmdir() if path.is_dir() else path.unlink(missing_ok=True)
        except OSError:
            pass  # somebody has it open, or put something of their own in there


def _convert(ffmpeg: str, source: Path, file: Path, stop: threading.Event) -> None:
    quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    work = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-n", "-i", str(source), "-map", "0:a:0", "-vn", "-map_metadata", "-1",
                             "-c:a", "libmp3lame", "-b:a", f"{_MP3}k", str(file)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=quiet)
    while work.poll() is None:
        if stop.wait(0.1):
            work.kill()
            work.wait()
            raise _Stopped()
    if work.returncode or not file.is_file() or not file.stat().st_size:
        raise CannotWrap("It could not be read.")


def _open(path: Path) -> None:
    if path.is_dir():
        subprocess.Popen(["explorer", str(path)])
    else:
        os.startfile(path)
