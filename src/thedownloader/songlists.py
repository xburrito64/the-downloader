"""Song lists: a playlist as a simple file, so it is not lost with the service it came from.

The app writes one file for each playlist (a table that Excel and other music services can read), and reads
them back. It also reads lists from elsewhere: tables of other tools, m3u files, and plain text with one
"Artist - Title" per line.

A song from a list is matched like a song from Spotify, by its names, length and recording code. That needs
nothing from Spotify. One that has a Spotify ID in the list keeps it, so the app knows it is the same song.
"""

import csv
import hashlib
import io
import os
import re
import unicodedata
from pathlib import Path

from . import covers
from .providers.base import Item, ProviderError, Resolved

FOLDER = "Song lists"
OWN = "song:"  # begins the ID of a song that has none of Spotify
MOST = 20_000  # songs in one list

_COLUMNS = ("Track name", "Artist name", "Album", "Length", "Added", "ISRC", "Spotify - id", "Track number", "Year", "Cover",
            "Playlist name", "Playlist id")
# What other tools call these columns, written without spaces and signs.
_NAMES = {
    "title": ("trackname", "title", "songname", "song", "track", "name", "titel", "songtitle", "tracktitle", "lied"),
    "artist": ("artistname", "artistnames", "artist", "artists", "interpret", "kunstler", "trackartist", "interpreten"),
    "album": ("album", "albumname", "albumtitle"),
    "length": ("length", "duration", "time", "durationms", "trackduration", "trackdurationms", "dauer", "lange", "durationseconds"),
    "added": ("added", "addedat", "dateadded"),
    "isrc": ("isrc", "trackisrc", "isrccode"),
    "id": ("spotifyid", "trackuri", "spotifyuri", "trackid", "uri", "spotifytrackid", "spotifyurl", "url", "trackurl"),
    "number": ("tracknumber", "trackno"),
    "year": ("year", "releaseyear", "albumreleasedate", "releasedate", "jahr"),
    "cover": ("cover", "albumimageurl", "coverurl", "imageurl"),
    "list": ("playlistname", "playlist"),
    "list_id": ("playlistid",),
}
_SPOTIFY_ID = re.compile(r"(?:^|[:/])([A-Za-z0-9]{22})(?:$|\?)")
_LIST_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
_ISRC = re.compile(r"^[A-Z]{2}[A-Z0-9]{8,12}$")
_DASH = re.compile(r"\s+[-\u2013\u2014]\s+|\t+")
# Where Excel could see a cell that begins like a sum. In many countries it splits at ";" and not at ",", so one can
# begin in the middle of a title too.
# Each run of such signs is looked at once, as a whole, so an endless one in somebody's file costs no time.
_SUM = re.compile(r"""(?<![\s;"'])[\s;"']*+(?=[=+\-@])""")
_NUMBERED = re.compile(r"^\s*\d{1,4}\s*[.)]\s+")


# ---- writing -------------------------------------------------------------------

def _marked(text: str, change) -> str:
    def one(found: re.Match) -> str:
        head = found[0].rstrip("'")
        marks = found[0][len(head):]
        begins = found.start() == 0 or any(sign in head for sign in ";\t\r\n")
        return head + (change(marks) if begins else marks)
    return _SUM.sub(one, text)


def _inert(cell) -> str:
    """A song called "=1+1" must not be a sum when the list is opened in Excel. The mark is taken away when it is read."""
    return _marked(str(cell), lambda marks: marks + "'")


def _told(cell: str) -> str:
    """The cell as it was before _inert: exactly one mark less."""
    return _marked(cell, lambda marks: marks[1:])


def write(path: Path, title: str, list_id: str, songs: list[dict]) -> bool:
    """Write a playlist's list. songs: [{"item": all about the song, "added": when it came in}]. False when the file
    says all of this already. A list with songs is never replaced by an empty one."""
    if not songs:
        return False
    page = io.StringIO(newline="")
    table = csv.writer(page)
    table.writerow(_COLUMNS)
    for song in songs:
        item = song["item"]
        seconds, own = item["duration_seconds"], item["source_id"].startswith(OWN)
        table.writerow(_inert(cell) for cell in (item["title"], item["artist"], item["album"], f"{seconds // 60}:{seconds % 60:02d}" if seconds else "",
                        song.get("added", ""), item["isrc"], "" if own else item["source_id"], item["track_number"] or "",
                        item["year"], item["cover_url"], title, list_id))
    data = page.getvalue().encode("utf-8-sig")  # with the mark that tells Excel how it is written
    try:
        if path.read_bytes() == data:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    half = path.with_name(path.name + ".part")
    half.write_bytes(data)
    os.replace(half, path)  # whole or not at all
    return True


# ---- reading -------------------------------------------------------------------

def _plain(text: str) -> str:
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", "", text.casefold())


def own_id(artist: str, title: str) -> str:
    """The ID of a song that has none: the same names give the same one, whichever list it is in."""
    return OWN + hashlib.sha1(f"{_plain(artist) or artist}|{_plain(title) or title}".encode()).hexdigest()[:20]


def _decoded(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _seconds(text: str, milliseconds: bool = False) -> int:
    parts = text.strip().split(":")
    try:
        total = 0.0
        for part in parts:
            total = total * 60 + float(part.replace(",", "."))
    except ValueError:
        return 0
    if len(parts) == 1 and (milliseconds or total > 10_000):
        total /= 1000
    return round(total) if 0 < total < 86_400 else 0


def _columns(header: list[str]) -> dict[str, int]:
    named = [_plain(re.sub(r"\((?:s|en)\)", "", name)) for name in header]
    found = {}
    for what, names in _NAMES.items():
        place = next((named.index(name) for name in names if name in named), None)
        if place is not None:
            found[what] = place
    return found


def _table(text: str) -> tuple[list[dict[str, str]], bool] | None:
    """The rows of a table by what they mean, and whether lengths are in milliseconds. None when it is no table."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    if first.lower().startswith("sep="):  # a hint for Excel
        text = text.split("\n", 1)[1] if "\n" in text else ""
        first = next((line for line in text.splitlines() if line.strip()), "")
    for sign in (",", ";", "\t"):
        header = next(csv.reader([first], delimiter=sign), [])
        columns = _columns(header)
        if "title" in columns and len(columns) > 1:
            rows = [row for row in csv.reader(io.StringIO(text.lstrip()), delimiter=sign) if any(cell.strip() for cell in row)][1:]
            tidy = [{what: _told(row[place][:2000].strip()) if place < len(row) else "" for what, place in columns.items()} for row in rows]
            return tidy, "length" in columns and "ms" in _plain(header[columns["length"]])
    return None


def _from_row(row: dict[str, str], milliseconds: bool) -> Item | None:
    title, artist = row.get("title", ""), ", ".join(part.strip() for part in row.get("artist", "").split(";") if part.strip())
    if not title:
        return None
    found = _SPOTIFY_ID.search(row.get("id", ""))
    isrc = row.get("isrc", "").upper().replace("-", "")
    cover = row.get("cover", "")
    year = re.match(r"\d{4}", row.get("year", ""))
    return Item(
        "spotify", found.group(1) if found else own_id(artist, title), f"https://open.spotify.com/track/{found.group(1)}" if found else "",
        title[:500], artist[:500], row.get("album", "")[:500], _seconds(row.get("length", ""), milliseconds),
        cover if covers.allowed(cover) else "", int(row["number"]) if row.get("number", "").isdecimal() else 0,
        year.group() if year else "", isrc if _ISRC.match(isrc) else "")


def _lines(text: str) -> tuple[list[Item], list[dict]]:
    """One song per line, "Artist - Title". Also m3u files, where a line before each song has its length."""
    items, left_out, note = [], [], ""
    lines = [line.strip() for line in text.splitlines()]
    noted = any(line.startswith("#EXTINF:") for line in lines)
    for line in lines:
        seconds = 0
        if line.startswith("#"):
            note = line[8:] if line.startswith("#EXTINF:") else note
            if not note:
                continue
            length, _, line = note.partition(",")
            seconds, note = _seconds(length.split(" ")[0]), ""
        elif noted:
            continue  # the path of the song that was just named
        elif re.search(r"\.(mp3|m4a|opus|ogg|flac|wav|wma|aac)$", line, re.IGNORECASE):
            line = re.split(r"[\\/]", line)[-1].rpartition(".")[0]
        if not line:
            continue
        if re.match(r"(https?://|spotify:)", line):
            left_out.append({"title": line[:100], "why": "only a link"})
            continue
        parts = _DASH.split(_NUMBERED.sub("", line), maxsplit=1)
        artist, title = (parts[0], parts[1]) if len(parts) == 2 else ("", parts[0])
        artist, title = artist.strip(" \"\u201c\u201d"), title.strip(" \"\u201c\u201d")
        if title:
            items.append(Item("spotify", own_id(artist, title), "", title[:500], artist[:500], duration_seconds=seconds))
    return items, left_out


def read(name: str, data: bytes) -> tuple[Resolved, bool]:
    """A list from a file or from the clipboard. The second value says whether it is sure which part is the artist."""
    text = _decoded(data).replace("\r\n", "\n").replace("\r", "\n")
    if "\0" in text[:2000]:
        raise ProviderError("This file is not a song list. A list is a text or a table (.csv, .txt or .m3u), not a document or a song.")
    title, source_id, left_out, added, sure = Path(name).stem.strip() or "Song list", "", [], {}, True
    table = _table(text)
    if table:
        rows, milliseconds = table
        items = []
        for row in rows:
            item = _from_row(row, milliseconds)
            if item is None:
                left_out.append({"title": row.get("artist", ""), "why": "no title"})
                continue
            items.append(item)
            added[item.source_id] = row.get("added", "")
        names, ids = {row.get("list", "") for row in rows}, {row.get("list_id", "") for row in rows}
        title = names.pop() if len(names) == 1 and "" not in names else title
        source_id = ids.pop() if len(ids) == 1 else ""
        if not _LIST_ID.fullmatch(source_id):  # somebody else may have written the file
            source_id = ""
    else:
        items, left_out = _lines(text)
        sure = "#EXTINF:" in text
    items = list({item.source_id: item for item in items}.values())
    if not items:
        raise ProviderError("There are no songs in this list. It needs one song per line, like \"Artist - Title\", or a table "
                            "with a title and an artist.")
    if len(items) > MOST:
        raise ProviderError(f"This list is too long. {MOST} songs are the most.")
    source_id = source_id or "file-" + hashlib.sha1(title.casefold().encode()).hexdigest()[:16]
    cover = next((item.cover_url for item in items if item.cover_url), "")
    return Resolved("playlist", title[:200], items, cover, source_id[:100], left_out, added), sure


def turned(resolved: Resolved) -> Resolved:
    """The same list, read as "Title - Artist"."""
    items = [Item("spotify", own_id(item.title, item.artist), "", item.artist, item.title, duration_seconds=item.duration_seconds)
             if item.artist else item for item in resolved.items]
    return Resolved(resolved.kind, resolved.title, items, "", resolved.source_id, resolved.left_out)
