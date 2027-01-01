"""Writes title, artist, album, track number, year and cover art into audio files."""

import base64
from pathlib import Path

from . import covers
from .providers.base import Item


_MP4_ISRC = "----:com.apple.iTunes:ISRC"  # m4a has no field of its own for it


class TaggingError(Exception):
    pass


def fetch_cover(url: str) -> bytes | None:
    """Download cover art. A missing cover is not an error; the file is tagged without it."""
    # The address may come from a song list somebody else wrote: only the known picture servers are asked.
    return covers.picture(url) if url else None


def _mime(image: bytes) -> str:
    return "image/png" if image.startswith(b"\x89PNG") else "image/jpeg"


def _image_size(image: bytes) -> tuple[int, int]:
    """(width, height) of a PNG or JPEG, or (0, 0) when it cannot be read."""
    if image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) >= 24:
        return int.from_bytes(image[16:20], "big"), int.from_bytes(image[20:24], "big")
    if image.startswith(b"\xff\xd8"):
        position = 2
        while position + 9 < len(image):
            if image[position] != 0xFF:
                position += 1
                continue
            marker = image[position + 1]
            # The "start of frame" markers carry the picture size.
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return int.from_bytes(image[position + 7 : position + 9], "big"), int.from_bytes(image[position + 5 : position + 7], "big")
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                position += 2
                continue
            position += 2 + int.from_bytes(image[position + 2 : position + 4], "big")
    return 0, 0


def _tag_opus(path: Path, item: Item, cover: bytes | None) -> None:
    from mutagen.flac import Picture
    from mutagen.oggopus import OggOpus

    audio = OggOpus(path)
    audio["title"] = item.title
    audio["artist"] = item.each_artist
    if item.album:
        audio["album"] = item.album
    if item.track_number:
        audio["tracknumber"] = str(item.track_number)
    if item.year:
        audio["date"] = item.year
    if item.isrc:
        audio["isrc"] = item.isrc
    if cover:
        picture = Picture()
        picture.type = 3  # front cover
        picture.mime = _mime(cover)
        picture.width, picture.height = _image_size(cover)
        picture.depth = 24
        picture.data = cover
        audio["metadata_block_picture"] = [base64.b64encode(picture.write()).decode("ascii")]
    audio.save()


def _tag_m4a(path: Path, item: Item, cover: bytes | None) -> None:
    from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm

    audio = MP4(path)
    audio["\xa9nam"] = item.title
    if item.artist:
        audio["\xa9ART"] = item.artist
    if item.album:
        audio["\xa9alb"] = item.album
    if item.track_number:
        audio["trkn"] = [(item.track_number, 0)]
    if item.year:
        audio["\xa9day"] = item.year
    if item.isrc:
        audio[_MP4_ISRC] = [MP4FreeForm(item.isrc.encode("utf-8"))]
    if cover:
        image_format = MP4Cover.FORMAT_PNG if _mime(cover) == "image/png" else MP4Cover.FORMAT_JPEG
        audio["covr"] = [MP4Cover(cover, imageformat=image_format)]
    audio.save()


def _tag_mp3(path: Path, item: Item, cover: bytes | None) -> None:
    from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TRCK, TSRC, ID3NoHeaderError

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.setall("TIT2", [TIT2(encoding=3, text=item.title)])
    if item.artist:
        tags.setall("TPE1", [TPE1(encoding=3, text=item.each_artist)])
    if item.album:
        tags.setall("TALB", [TALB(encoding=3, text=item.album)])
    if item.track_number:
        tags.setall("TRCK", [TRCK(encoding=3, text=str(item.track_number))])
    if item.year:
        tags.setall("TDRC", [TDRC(encoding=3, text=item.year)])
    if item.isrc:
        tags.setall("TSRC", [TSRC(encoding=3, text=item.isrc)])
    if cover:
        tags.setall("APIC", [APIC(encoding=3, mime=_mime(cover), type=3, desc="Cover", data=cover)])
    tags.save(path)


_WRITERS = {".opus": _tag_opus, ".ogg": _tag_opus, ".m4a": _tag_m4a, ".mp3": _tag_mp3}

# ---- the download date ------------------------------------------------------
# Kept inside the file, so it stays with the song when it is moved to another folder or player.
# Two places: a field of its own called DOWNLOADED (players that show custom fields, such as
# foobar2000 and MusicBee, can sort by it), and the comment, which almost every player shows.
# A comment that is already there is never overwritten.

DATE_FIELD = "DOWNLOADED"


def _comment(date: str) -> str:
    return f"Downloaded {date}"


def _date_opus(path: Path, date: str) -> None:
    from mutagen.oggopus import OggOpus
    from mutagen.oggvorbis import OggVorbis

    try:
        audio = OggOpus(path)
    except Exception:
        audio = OggVorbis(path)
    audio[DATE_FIELD.lower()] = date
    if not audio.get("comment"):
        audio["comment"] = _comment(date)
    audio.save()


def _date_mp4(path: Path, date: str) -> None:
    from mutagen.mp4 import MP4, MP4FreeForm

    audio = MP4(path)
    audio[f"----:com.apple.iTunes:{DATE_FIELD}"] = [MP4FreeForm(date.encode("utf-8"))]
    if not audio.get("\xa9cmt"):
        audio["\xa9cmt"] = _comment(date)
    audio.save()


def _date_mp3(path: Path, date: str) -> None:
    from mutagen.id3 import COMM, ID3, TXXX, ID3NoHeaderError

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.setall(f"TXXX:{DATE_FIELD}", [TXXX(encoding=3, desc=DATE_FIELD, text=date)])
    if not tags.getall("COMM"):
        tags.add(COMM(encoding=3, lang="eng", desc="", text=_comment(date)))
    tags.save(path)


_DATE_WRITERS = {".opus": _date_opus, ".ogg": _date_opus, ".m4a": _date_mp4, ".mp4": _date_mp4, ".mp3": _date_mp3}


def stamp_date(path: Path, date: str) -> bool:
    """Write the download date (YYYY-MM-DD) into the file. False for formats that cannot hold it (webm, mkv)."""
    writer = _DATE_WRITERS.get(path.suffix.lower())
    if writer is None:
        return False
    try:
        writer(path, date)
    except Exception as exc:  # mutagen raises many unrelated error types
        raise TaggingError(f"Could not write the date: {exc}") from exc
    return True


def read_date(path: Path) -> str:
    """The download date written into a file, or "" if it has none."""
    import mutagen

    try:
        audio = mutagen.File(path)
    except Exception:
        return ""
    if audio is None or audio.tags is None:
        return ""
    tags = audio.tags
    for key in (DATE_FIELD.lower(), f"----:com.apple.iTunes:{DATE_FIELD}", f"TXXX:{DATE_FIELD}"):
        try:
            value = tags[key]
        except (KeyError, ValueError, TypeError):
            continue
        value = value[0] if isinstance(value, list) else value
        value = getattr(value, "text", [value])[0] if hasattr(value, "text") else value
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)
    return ""


def read_identity(path: Path) -> tuple[str, int]:
    """(ISRC, length in seconds) of a song file, "" and 0 for what it does not say."""
    import mutagen

    try:
        audio = mutagen.File(path)
    except Exception:  # mutagen raises many unrelated error types
        return "", 0
    if audio is None:
        return "", 0
    isrc = ""
    for key in ("isrc", "TSRC", _MP4_ISRC):
        try:
            value = audio.tags[key]
        except (KeyError, ValueError, TypeError):
            continue
        value = value[0] if isinstance(value, list) else str(value)
        isrc = (value.decode("utf-8", "ignore") if isinstance(value, bytes) else str(value)).strip()
        break
    return isrc, round(getattr(audio.info, "length", 0) or 0)


def tag(path: Path, item: Item, cover: bytes | None) -> None:
    writer = _WRITERS.get(path.suffix.lower())
    if writer is None:
        raise TaggingError(f"Tagging {path.suffix} files is not supported.")
    try:
        writer(path, item, cover)
    except Exception as exc:  # mutagen raises many unrelated error types
        raise TaggingError(f"Could not write tags: {exc}") from exc


# ---- presents ---------------------------------------------------------------

def read(path: Path) -> dict:
    """What a song says about itself: {"title", "artist", "artists", "year", "seconds", "cover"}. Empty where it says nothing."""
    from mutagen import File
    from mutagen.flac import Picture

    words = {"title": "", "artist": "", "artists": [], "year": "", "seconds": 0, "cover": None}
    try:
        easy, full = File(path, easy=True), File(path)
        if easy is None or full is None:
            return words
        words["seconds"] = round(getattr(full.info, "length", 0) or 0)
        for name, key in (("title", "title"), ("artist", "artist"), ("year", "date")):
            words[name] = ", ".join(str(value) for value in (easy.get(key) or []))
        if path.suffix.lower() != ".m4a":  # there, all of them are one text
            words["artists"] = [str(value) for value in easy.get("artist") or []]
        if getattr(full, "pictures", None):  # flac
            words["cover"] = full.pictures[0].data
        elif full.tags is not None and hasattr(full.tags, "getall"):  # mp3
            words["cover"] = next((picture.data for picture in full.tags.getall("APIC")), None)
        elif full.get("covr"):
            words["cover"] = bytes(full["covr"][0])
        elif full.get("metadata_block_picture"):
            words["cover"] = Picture(base64.b64decode(full["metadata_block_picture"][0])).data
    except Exception:  # mutagen raises many unrelated error types. The song still plays.
        pass
    return words


def retag(path: Path, item: Item, cover: bytes | None) -> bool:
    """Name a copy anew, and take out when the original was downloaded. False when the file cannot hold it."""
    writer = _WRITERS.get(path.suffix.lower())
    if writer is None:
        return False
    try:
        writer(path, item, cover)
        _undate(path)
    except Exception:  # as above
        return False
    return True


def _undate(path: Path) -> None:
    from mutagen import File

    audio, own = File(path), "Downloaded "
    if path.suffix.lower() == ".mp3":
        audio.tags.delall(f"TXXX:{DATE_FIELD}")
        for comment in audio.tags.getall("COMM"):
            if str(comment).startswith(own):
                audio.tags.delall(comment.HashKey)
    else:
        date, comment = (f"----:com.apple.iTunes:{DATE_FIELD}", "\xa9cmt") if path.suffix.lower() == ".m4a" else (DATE_FIELD.lower(), "comment")
        if date in audio:
            del audio[date]
        if str((audio.get(comment) or [""])[0]).startswith(own):
            del audio[comment]
    audio.save()
