"""Playlist files: a small .m3u in a playlist's folder, so that players know the order the songs have on Spotify.

It names the songs next to it, without the folder's own name. So it stays right when the folder is renamed, moved
or copied, and is the same on the PC and on the phone.

The app only ever changes files it wrote itself: they carry a line with the playlist's ID.
"""

import os
import time
from collections.abc import Callable, Collection
from pathlib import Path

ENDING = ".m3u"
_MARK = "#THE-DOWNLOADER:"  # players skip every line that begins with #
# For a player that knows them: a song of the playlist without a file here, at its place in the order; when the song
# on the next lines was added to the playlist; and that the file is whole.
_MISSING, _ADDED, _END = "#THE-DOWNLOADER-MISSING:", "#THE-DOWNLOADER-ADDED:", "#THE-DOWNLOADER-END"


def _line(text: str) -> str:
    return " ".join(text.split())


def make(title: str, list_id: str, songs: list[tuple[str, int, str]], missing: list[tuple[int, int, str, str]] = (),
         added: dict[str, str] | None = None) -> bytes:
    """songs: for each its path inside the folder (or a whole one), its length in seconds, and what it is called.
    missing: before which of them a song is missing, its length, its ISRC, and what it is called.
    added: the day each path was added to the playlist, as far as it is known."""
    gaps: dict[int, list[str]] = {}
    for at, seconds, isrc, name in missing:
        gaps.setdefault(at, []).append(f"{_MISSING}{seconds or -1},{_line(isrc).replace(',', '')},{_line(name)}")
    lines = ["#EXTM3U", f"{_MARK}{_line(list_id)}", f"#PLAYLIST:{_line(title)}"]
    for number, (path, seconds, name) in enumerate(songs):
        lines += gaps.pop(number, [])
        if "\n" in path or "\r" in path:
            continue  # no file is called that; it would be two lines
        if (added or {}).get(path):
            lines.append(_ADDED + _line(added[path]))
        path = path if os.path.isabs(path) else path.replace("\\", "/")
        lines += [f"#EXTINF:{seconds or -1},{_line(name)}", f"./{path}" if path.startswith("#") else path]
    lines += [line for group in gaps.values() for line in group] + [_END]
    return ("\n".join(lines) + "\n").encode("utf-8", "replace")


def order_of(data: bytes) -> bytes:
    """A playlist file without the lines about missing songs and days: what every player reads."""
    extra = tuple(mark.encode() for mark in (_MISSING, _ADDED, _END))
    return b"".join(line for line in data.splitlines(keepends=True) if not line.startswith(extra))


def whose(data: bytes) -> str:
    """The ID of the playlist a file was written for, "" when the app did not write it."""
    for line in data[:4000].decode("utf-8", "replace").splitlines()[:5]:
        if line.startswith(_MARK):
            return line[len(_MARK):].strip()
    return ""


def patiently(action: Callable[[], None]) -> None:
    """Replace or rename something. Another program, such as OneDrive, can be reading it in this very moment.
    Then Windows refuses, and a moment later it works."""
    for again in (0.05, 0.2, 0.5, 1.0, 0):
        try:
            return action()
        except PermissionError:
            if not again:
                raise
            time.sleep(again)


def put(path: Path, data: bytes) -> None:
    """Write a file whole or not at all."""
    half = path.with_name(path.name + ".part")
    half.write_bytes(data)
    try:
        patiently(lambda: os.replace(half, path))
    except PermissionError:
        half.unlink(missing_ok=True)  # nothing half is left behind
        raise


def save(path: Path, data: bytes, list_id: str, former: Collection[str] = ()) -> bool:
    """Write a playlist's file in its folder on this PC. False when nothing had to be done, or when a file of
    somebody else has that name. One the app wrote under the playlist's earlier name takes the new one.
    former: playlists whose file this one takes over."""
    if not path.exists():
        for other in path.parent.glob(f"*{ENDING}"):
            if whose(other.read_bytes()) == list_id:
                os.rename(other, path)
                break
    if path.exists():
        there = path.read_bytes()
        if there == data or whose(there) not in (list_id, *former):
            return False
    put(path, data)
    return True


def save_on_phone(path: Path, data: bytes, list_id: str, before: str = "", former: Collection[str] = ()) -> bool:
    """The same on the phone, where nothing can be deleted, and so nothing can be replaced by another file either:
    what is in the file changes instead. before: the name it had there the last time."""
    if before and before != path.name and not path.exists() and path.with_name(before).exists():
        os.rename(path.with_name(before), path)
    if not path.exists():
        with open(path, "xb") as file:
            file.write(data)
        return True
    with open(path, "r+b") as file:
        there = file.read()
        if whose(there) not in (list_id, *former):
            return False
        if there != data:
            file.seek(0)
            file.write(data)
            file.truncate()
    return True
