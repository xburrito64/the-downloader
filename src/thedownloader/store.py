"""SQLite storage: one table holds both the queue and the history.

A job starts as "queued" and ends as "done", "failed", "cancelled" or "skipped".
Finished jobs are the history. Progress is never written here; it changes many
times per second and only matters while the app is open.
"""

import json
import os
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from . import paths
from .config import ConfigError
from .providers.base import Item

ACTIVE = ("queued", "running", "paused")
FINISHED = ("done", "failed", "cancelled", "skipped")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    provider      TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    mode          TEXT NOT NULL,
    audio_format  TEXT NOT NULL,
    video_quality TEXT NOT NULL,
    title         TEXT NOT NULL,
    artist        TEXT NOT NULL,
    group_title   TEXT NOT NULL,
    item_json     TEXT NOT NULL,
    target        TEXT NOT NULL,
    status        TEXT NOT NULL,
    error         TEXT NOT NULL DEFAULT '',
    file_path     TEXT NOT NULL DEFAULT '',
    created_at    REAL NOT NULL,
    finished_at   REAL NOT NULL DEFAULT 0
);
-- Where songs are (collection.py). Only a memory of what was seen: it can be lost without harm.
CREATE TABLE IF NOT EXISTS files (
    path    TEXT PRIMARY KEY COLLATE NOCASE,
    place   TEXT NOT NULL,
    size    INTEGER NOT NULL,
    mtime   REAL NOT NULL,
    read    INTEGER NOT NULL DEFAULT 0,
    isrc    TEXT NOT NULL DEFAULT '',
    seconds INTEGER NOT NULL DEFAULT 0,
    source  TEXT NOT NULL DEFAULT ''
);
-- Playlists and albums that were downloaded, known by their ID, so a new name changes nothing.
CREATE TABLE IF NOT EXISTS notes (name TEXT PRIMARY KEY, value TEXT NOT NULL);  -- small things to remember
-- Words of songs (lyrics.py), "" when there are none. Only a memory of what was asked.
CREATE TABLE IF NOT EXISTS words (song TEXT PRIMARY KEY, text TEXT NOT NULL, asked_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS playlists (
    provider  TEXT NOT NULL,
    source_id TEXT NOT NULL,
    kind      TEXT NOT NULL,
    title     TEXT NOT NULL,
    cover_url TEXT NOT NULL,
    folder    TEXT NOT NULL,             -- its folder in the download folder
    home      TEXT NOT NULL DEFAULT '',  -- its folder in the music folder, once something was put away
    items     TEXT NOT NULL,             -- its songs in order: [{"id", "isrc", "title", "artist", "seconds"}]
    left_out  TEXT NOT NULL,             -- what cannot be downloaded: [{"title", "why"}]
    seen_at   REAL NOT NULL,
    PRIMARY KEY (provider, source_id)
);
-- My playlists, as they are on Spotify or YouTube (playlists.py). What was downloaded is not noted here.
CREATE TABLE IF NOT EXISTS lists (
    provider  TEXT NOT NULL,
    source_id TEXT NOT NULL,
    title     TEXT NOT NULL,
    cover_url TEXT NOT NULL,
    total     INTEGER NOT NULL,
    place     INTEGER NOT NULL,             -- its place in the list; -1 when it is no longer there
    snapshot  TEXT NOT NULL DEFAULT '',     -- changes whenever the playlist does
    read_as   TEXT NOT NULL DEFAULT '',     -- the snapshot its songs were read at
    read_at   REAL NOT NULL DEFAULT 0,
    items     TEXT NOT NULL DEFAULT '[]',   -- [{"item": all about the song, "added": when it came in}]
    left_out  TEXT NOT NULL DEFAULT '[]',
    gone      TEXT NOT NULL DEFAULT '[]',   -- songs that left it: [{"id", "title", "artist"}]
    skipped   TEXT NOT NULL DEFAULT '[]',   -- IDs of songs that are not wanted
    shown     INTEGER,                      -- 1 in the tree, 0 not, NULL: in the tree when it has a folder
    mode      TEXT NOT NULL DEFAULT 'audio',
    seen_at   REAL NOT NULL,
    PRIMARY KEY (provider, source_id)
);
CREATE INDEX IF NOT EXISTS jobs_by_source ON jobs (provider, source_id, mode);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs (status);
"""


@dataclass
class Job:
    id: int
    provider: str
    source_id: str
    mode: str
    audio_format: str
    video_quality: str
    title: str
    artist: str
    group_title: str
    item: Item
    target: str  # full path without file extension
    status: str
    error: str
    file_path: str
    created_at: float
    finished_at: float
    copy_of: str = ""  # a file of the same song: this job copies it instead of downloading

    def summary(self) -> dict:
        """What the UI needs to show a row."""
        return {
            "id": self.id,
            "provider": self.provider,
            "title": self.title,
            "artist": self.artist,
            "group": self.group_title,
            "cover_url": self.item.cover_url,
            "duration_seconds": self.item.duration_seconds,
            "mode": self.mode,
            "status": self.status,
            "error": self.error,
            "file_path": self.file_path,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


def _to_job(row: sqlite3.Row) -> Job:
    return Job(
        id=row["id"],
        provider=row["provider"],
        source_id=row["source_id"],
        mode=row["mode"],
        audio_format=row["audio_format"],
        video_quality=row["video_quality"],
        title=row["title"],
        artist=row["artist"],
        group_title=row["group_title"],
        item=Item(**json.loads(row["item_json"])),
        target=row["target"],
        status=row["status"],
        error=row["error"],
        file_path=row["file_path"],
        created_at=row["created_at"],
        finished_at=row["finished_at"],
        copy_of=row["copy_of"],
    )


def _to_list(row: sqlite3.Row) -> dict:
    return {**dict(row), **{name: json.loads(row[name]) for name in ("items", "left_out", "gone", "skipped")}}


class AlreadyOpen(ConfigError):
    """Another copy of the engine is using the same history."""


def _take_lock(path: Path):
    """Hold a lock file for as long as this store is open. Returns the open file, or raises AlreadyOpen.

    Two engines on one history each run their own queue: they take each other's
    downloads, and their writes can cross. One at a time keeps the history sound.
    """
    handle = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyOpen("THE Downloader is already open. Use the window that is open, or close it first.") from None
    return handle


class Store:
    BACKUP_EVERY = 24 * 3600  # seconds

    def __init__(self, file: Path | None = None, exclusive: bool = True) -> None:
        """exclusive: this store runs downloads, so no other engine may use the same history meanwhile.
        Read-only uses (listing the queue or history in the terminal) pass False."""
        file = file or (paths.data_dir() / "library.sqlite")
        file.parent.mkdir(parents=True, exist_ok=True)
        self._file = file
        self._lock_file = _take_lock(file.with_name(file.name + ".lock")) if exclusive else None
        self.health = ""  # "" when fine; otherwise a sentence about what was repaired at start
        # One connection shared by all threads, guarded by a lock. The queue writes a
        # few rows per download, so this is simpler and lighter than a connection per thread.
        self._lock = threading.Lock()
        try:
            self._open()
        except sqlite3.DatabaseError:
            if not exclusive:
                raise
            self._set_aside()  # so damaged it cannot even be opened
        if exclusive:
            self._heal()
            self._backup()

    def _open(self) -> None:
        self._db = sqlite3.connect(self._file, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")  # readers never block the writer
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(_SCHEMA)
            if "copy_of" not in [row["name"] for row in self._db.execute("PRAGMA table_info(jobs)")]:
                # Added on Dec 30, 2026. Older versions of the app do not mind the extra column.
                self._db.execute("ALTER TABLE jobs ADD COLUMN copy_of TEXT NOT NULL DEFAULT ''")

    def _check(self) -> bool:
        try:
            return [tuple(row) for row in self._db.execute("PRAGMA quick_check").fetchall()] == [("ok",)]
        except sqlite3.DatabaseError:
            return False

    def _heal(self) -> None:
        """Check the history at every start. A damaged index is rebuilt from the rows themselves;
        if the rows are damaged too, the file is set aside (never deleted) and a fresh history starts."""
        if self._check():
            return
        try:
            with self._lock:
                self._db.execute("REINDEX")
        except sqlite3.DatabaseError:
            pass
        if self._check():
            self.health = "The download history had a damaged index. It was repaired; nothing was lost."
            return
        self._db.close()
        self._set_aside()

    def _set_aside(self) -> None:
        """Move a damaged history out of the way (it is kept, never deleted) and start a fresh one."""
        try:
            self._db.close()  # Windows cannot move a file that is still open
        except (AttributeError, sqlite3.Error):
            pass
        aside = self._file.with_name(f"{self._file.stem}-damaged-{time.strftime('%Y%m%d-%H%M%S')}{self._file.suffix}")
        for suffix in ("", "-wal", "-shm"):
            source = Path(str(self._file) + suffix)
            if source.exists():
                os.replace(source, Path(str(aside) + suffix))
        self._open()
        self.health = (f"The download history was damaged and could not be repaired, so a new one was started. "
                       f"The old file was kept as {aside.name}. Your downloaded files are not affected.")

    def _backup(self) -> None:
        """Keep a copy of the history from up to a day ago, next to it."""
        target = self._file.with_name(f"{self._file.stem}.backup{self._file.suffix}")
        try:
            if target.exists() and time.time() - target.stat().st_mtime < self.BACKUP_EVERY:
                return
            copy = sqlite3.connect(target)
            with self._lock:
                self._db.backup(copy)
            copy.close()
        except (OSError, sqlite3.Error):
            pass  # a missing backup must never stop the app

    def close(self) -> None:
        with self._lock:
            self._db.close()
        if self._lock_file is not None:
            self._lock_file.close()
            self._lock_file = None

    # ---- writing ---------------------------------------------------------

    def add(self, item: Item, mode: str, audio_format: str, video_quality: str, target: str,
            group_title: str = "", status: str = "queued", file_path: str = "", copy_of: str = "") -> Job:
        now = time.time()
        with self._lock:
            cursor = self._db.execute(
                "INSERT INTO jobs (provider, source_id, mode, audio_format, video_quality, title, artist, group_title,"
                " item_json, target, status, file_path, created_at, finished_at, copy_of) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (item.provider, item.source_id, mode, audio_format, video_quality, item.title, item.artist, group_title,
                 json.dumps(asdict(item)), target, status, file_path, now, now if status in FINISHED else 0,
                 copy_of),
            )
            row = self._db.execute("SELECT * FROM jobs WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return _to_job(row)

    def claim_next(self, last: tuple[int, ...] = ()) -> Job | None:
        """Take the oldest queued job and mark it running, as one step. Jobs named in last wait for all others."""
        marks = ",".join("?" * len(last))
        with self._lock:
            row = self._db.execute(
                "UPDATE jobs SET status = 'running', error = '' WHERE id = "
                f"(SELECT id FROM jobs WHERE status = 'queued' ORDER BY id IN ({marks}), id LIMIT 1) RETURNING *", last
            ).fetchall()  # read to the end, so the statement finishes and the change is committed at once
        return _to_job(row[0]) if row else None

    def claim_copy(self) -> Job | None:
        """Take the oldest queued job that only copies a file. These need no YouTube, so they never wait."""
        with self._lock:
            row = self._db.execute("UPDATE jobs SET status = 'running', error = '' WHERE id = (SELECT id FROM jobs WHERE"
                                   " status = 'queued' AND copy_of <> '' ORDER BY id LIMIT 1) RETURNING *").fetchall()
        return _to_job(row[0]) if row else None

    def set_copy(self, job_id: int, path: str) -> None:
        with self._lock:
            self._db.execute("UPDATE jobs SET copy_of = ? WHERE id = ?", (path, job_id))

    def offer_copy(self, done: Job) -> None:
        """A song arrived: the same song waiting for another playlist is copied instead of downloaded again.
        Not where a different recording was picked by hand, or the song is to be fetched anew."""
        with self._lock:
            self._db.execute(
                "UPDATE jobs SET copy_of = ? WHERE provider = ? AND source_id = ? AND mode = 'audio' AND audio_format = ?"
                " AND status IN ('queued','paused') AND file_path = '' AND copy_of = '' AND target <> ?"
                " AND json_extract(item_json, '$.match_id') IN ('', ?)",
                (done.file_path, done.provider, done.source_id, done.audio_format, done.target, done.item.match_id))

    def move_files(self, moves: list[tuple[str, str]]) -> None:
        """Files got a new place: every entry that names one follows, and so do copies still to be made."""
        with self._lock:
            self._db.execute("BEGIN")
            for old, new in moves:
                self._db.execute("UPDATE jobs SET file_path = ?, target = CASE WHEN status = 'done' THEN ? ELSE target END"
                                 " WHERE file_path = ? COLLATE NOCASE", (new, os.path.splitext(new)[0], old))
                self._db.execute("UPDATE jobs SET copy_of = ? WHERE copy_of = ? COLLATE NOCASE", (new, old))
            self._db.execute("COMMIT")

    def change_files(self, gone: list[str], news: list[tuple]) -> None:
        with self._lock:
            self._db.execute("BEGIN")
            self._db.executemany("DELETE FROM files WHERE path = ?", [(path,) for path in gone])
            self._db.executemany("INSERT OR REPLACE INTO files (path, place, size, mtime, read, isrc, seconds, source)"
                                 " VALUES (?,?,?,?,?,?,?,?)", news)
            self._db.execute("COMMIT")

    def save_playlist(self, provider: str, source_id: str, kind: str, title: str, cover_url: str, folder: str,
                      items: list[Item], left_out: list[dict]) -> None:
        songs = [{"id": item.source_id, "isrc": item.isrc, "title": item.title, "artist": item.artist,
                  "seconds": item.duration_seconds} for item in items]
        with self._lock:
            self._db.execute(
                "INSERT INTO playlists (provider, source_id, kind, title, cover_url, folder, items, left_out, seen_at)"
                " VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (provider, source_id) DO UPDATE SET kind = excluded.kind,"
                " title = excluded.title, cover_url = excluded.cover_url, folder = excluded.folder, items = excluded.items,"
                " left_out = excluded.left_out, seen_at = excluded.seen_at",
                (provider, source_id, kind, title, cover_url, folder, json.dumps(songs), json.dumps(left_out), time.time()))

    def set_home(self, provider: str, source_id: str, home: str) -> None:
        with self._lock:
            self._db.execute("UPDATE playlists SET home = ? WHERE provider = ? AND source_id = ?", (home, provider, source_id))

    def move_home(self, was: str, now: str) -> None:
        with self._lock:
            self._db.execute("UPDATE playlists SET home = ? WHERE home = ? COLLATE NOCASE", (now, was))

    # ---- my playlists

    def save_lists(self, provider: str, found: list[dict]) -> None:
        """Take over the list of playlists. One that is no longer there keeps its row, in case it comes back."""
        now = time.time()
        with self._lock:
            self._db.execute("BEGIN")
            self._db.execute("UPDATE lists SET place = -1 WHERE provider = ?", (provider,))
            for place, entry in enumerate(found):
                self._db.execute(
                    "INSERT INTO lists (provider, source_id, title, cover_url, total, place, snapshot, seen_at) VALUES (?,?,?,?,?,?,?,?)"
                    " ON CONFLICT (provider, source_id) DO UPDATE SET title = excluded.title, cover_url = excluded.cover_url,"
                    " total = excluded.total, place = excluded.place, snapshot = excluded.snapshot, seen_at = excluded.seen_at",
                    (provider, entry["source_id"], entry["title"], entry["cover_url"], entry["total"], place, entry["snapshot"], now))
            self._db.execute("COMMIT")

    def add_list(self, provider: str, source_id: str, title: str, cover_url: str, total: int, mode: str) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO lists (provider, source_id, title, cover_url, total, place, shown, mode, seen_at)"
                " VALUES (?,?,?,?,?,(SELECT COALESCE(MAX(place), 0) + 1 FROM lists),1,?,?) ON CONFLICT (provider, source_id)"
                " DO UPDATE SET title = excluded.title, shown = 1, mode = excluded.mode",
                (provider, source_id, title, cover_url, total, mode, 0))

    def save_list_songs(self, provider: str, source_id: str, read_as: str, items: list[dict], left_out: list[dict],
                        gone: list[dict], total: int) -> None:
        with self._lock:
            self._db.execute("UPDATE lists SET read_as = ?, read_at = ?, items = ?, left_out = ?, gone = ?, total = ?"
                             " WHERE provider = ? AND source_id = ?",
                             (read_as, time.time(), json.dumps(items), json.dumps(left_out), json.dumps(gone), total, provider, source_id))

    def set_list(self, provider: str, source_id: str, shown: int | None = None, skipped: str | None = None) -> None:
        with self._lock:
            self._db.execute("UPDATE lists SET shown = COALESCE(?, shown), skipped = COALESCE(?, skipped)"
                             " WHERE provider = ? AND source_id = ?", (shown, skipped, provider, source_id))

    def set_status(self, job_id: int, status: str, error: str = "", file_path: str | None = None,
                   only_if: tuple[str, ...] | None = None, finished_at: float | None = None) -> Job | None:
        """Change a job's status. With only_if, nothing happens unless the job is in one of those states."""
        if finished_at is None:
            finished_at = time.time() if status in FINISHED else 0
        query = "UPDATE jobs SET status = ?, error = ?, finished_at = ?"
        values: list = [status, error, finished_at]
        if file_path is not None:
            query += ", file_path = ?"
            values.append(file_path)
        query += " WHERE id = ?"
        values.append(job_id)
        if only_if:
            query += f" AND status IN ({','.join('?' * len(only_if))})"
            values.extend(only_if)
        with self._lock:
            row = self._db.execute(query + " RETURNING *", values).fetchall()
        return _to_job(row[0]) if row else None

    def set_item(self, job_id: int, item: Item) -> None:
        """Store a changed item, for example one with a match chosen by hand."""
        with self._lock:
            self._db.execute("UPDATE jobs SET item_json = ? WHERE id = ?", (json.dumps(asdict(item)), job_id))

    def requeue_interrupted(self) -> int:
        """Jobs left "running" by a crash or a closed app go back to the queue."""
        with self._lock:
            return self._db.execute("UPDATE jobs SET status = 'queued' WHERE status = 'running'").rowcount

    def delete(self, job_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    # ---- reading ---------------------------------------------------------

    def get(self, job_id: int) -> Job | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _to_job(row) if row else None

    def find(self, provider: str, source_id: str, mode: str, statuses: tuple[str, ...]) -> Job | None:
        """The newest job for the same thing (same source and same audio/video choice)."""
        marks = ",".join("?" * len(statuses))
        with self._lock:
            row = self._db.execute(
                f"SELECT * FROM jobs WHERE provider = ? AND source_id = ? AND mode = ? AND status IN ({marks})"
                " ORDER BY id DESC LIMIT 1",
                (provider, source_id, mode, *statuses),
            ).fetchone()
        return _to_job(row) if row else None

    def saved_files(self, provider: str, source_id: str, mode: str) -> list[str]:
        """Every place a thing was saved to, the newest first. The files may be gone since."""
        with self._lock:
            rows = self._db.execute("SELECT file_path FROM jobs WHERE provider = ? AND source_id = ? AND mode = ?"
                                    " AND status = 'done' AND file_path <> '' ORDER BY id DESC",
                                    (provider, source_id, mode)).fetchall()
        return list(dict.fromkeys(row[0] for row in rows))

    def active_for(self, provider: str, source_id: str, mode: str) -> list[Job]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM jobs WHERE provider = ? AND source_id = ? AND mode = ?"
                                    " AND status IN ('queued','running','paused') ORDER BY id DESC",
                                    (provider, source_id, mode)).fetchall()
        return [_to_job(row) for row in rows]

    def busy_files(self) -> list[str]:
        """Files (and names without ending) that downloads in the queue are using or about to write."""
        with self._lock:
            rows = self._db.execute("SELECT file_path, target, copy_of FROM jobs"
                                    " WHERE status IN ('queued','running','paused')").fetchall()
        return [path for row in rows for path in row if path]

    def files(self) -> list[tuple]:
        with self._lock:
            return [tuple(row) for row in self._db.execute(
                "SELECT path, place, size, mtime, read, isrc, seconds, source FROM files")]

    def _playlist(self, where: str, values: tuple) -> dict | None:
        with self._lock:
            row = self._db.execute(f"SELECT * FROM playlists WHERE {where}", values).fetchone()
        return {**dict(row), "items": json.loads(row["items"]), "left_out": json.loads(row["left_out"])} if row else None

    def playlist(self, provider: str, source_id: str) -> dict | None:
        return self._playlist("provider = ? AND source_id = ?", (provider, source_id))

    def playlist_in(self, provider: str, folder: str) -> dict | None:
        """The playlist that has this folder in the download folder."""
        return self._playlist("provider = ? AND folder = ? COLLATE NOCASE ORDER BY seen_at DESC LIMIT 1", (provider, folder))

    def note(self, name: str) -> str:
        with self._lock:
            row = self._db.execute("SELECT value FROM notes WHERE name = ?", (name,)).fetchone()
        return row["value"] if row else ""

    def set_note(self, name: str, value: str) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO notes (name, value) VALUES (?, ?)", (name, value))

    def words(self, song: str) -> tuple[str, float] | None:
        """The words of a song and when they were asked for. None when they never were."""
        with self._lock:
            row = self._db.execute("SELECT text, asked_at FROM words WHERE song = ?", (song,)).fetchone()
        return (row["text"], row["asked_at"]) if row else None

    def set_words(self, song: str, text: str) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO words (song, text, asked_at) VALUES (?, ?, ?)", (song, text, time.time()))

    def lists(self) -> list[dict]:
        """My playlists that are there now, in their order."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM lists WHERE place >= 0 ORDER BY place, provider").fetchall()
        return [_to_list(row) for row in rows]

    def list_names(self) -> list[dict]:
        """All that ever were my playlists, without their songs. place is -1 for those that are gone."""
        with self._lock:
            rows = self._db.execute("SELECT provider, source_id, title, cover_url, total, place, shown, read_at FROM lists ORDER BY place, provider").fetchall()
        return [dict(row) for row in rows]

    def list_of(self, provider: str, source_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM lists WHERE provider = ? AND source_id = ?", (provider, source_id)).fetchone()
        return _to_list(row) if row else None

    def lists_seen_at(self) -> float:
        with self._lock:
            return self._db.execute("SELECT COALESCE(MAX(seen_at), 0) FROM lists").fetchone()[0]

    def target_used_by_other(self, target: str, provider: str, source_id: str) -> bool:
        """True when a different item already uses this file name."""
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM jobs WHERE target = ? COLLATE NOCASE AND NOT (provider = ? AND source_id = ?)"
                " AND status IN ('queued','running','paused','done') LIMIT 1",
                (target, provider, source_id),
            ).fetchone()
        return row is not None

    def file_used_by_other(self, file_path: str, job_id: int) -> bool:
        """True when another finished entry of the history points at the same file."""
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM jobs WHERE file_path = ? COLLATE NOCASE AND id <> ? AND status = 'done' LIMIT 1",
                (file_path, job_id),
            ).fetchone()
        return row is not None

    def finished_since(self, moment: float) -> list[float]:
        """When downloads ended, for all that did after a moment, oldest first."""
        with self._lock:
            rows = self._db.execute("SELECT finished_at FROM jobs WHERE status IN ('done','failed') AND copy_of = '' AND finished_at > ?"
                                    " ORDER BY finished_at", (moment,)).fetchall()
        return [row[0] for row in rows]

    def count_downloads(self) -> int:
        """Queued jobs that need YouTube, without those that only copy a file."""
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM jobs WHERE status = 'queued' AND copy_of = ''").fetchone()[0]

    def count(self, statuses: tuple[str, ...]) -> int:
        marks = ",".join("?" * len(statuses))
        with self._lock:
            return self._db.execute(f"SELECT COUNT(*) FROM jobs WHERE status IN ({marks})", statuses).fetchone()[0]

    def list(self, statuses: tuple[str, ...], search: str = "", limit: int = 200, offset: int = 0,
             newest_first: bool = False) -> list[Job]:
        marks = ",".join("?" * len(statuses))
        query = f"SELECT * FROM jobs WHERE status IN ({marks})"
        values: list = list(statuses)
        if search:
            like = f"%{search.replace('%', r'\%').replace('_', r'\_')}%"
            query += r" AND (title LIKE ? ESCAPE '\' OR artist LIKE ? ESCAPE '\' OR group_title LIKE ? ESCAPE '\')"
            values += [like, like, like]
        query += f" ORDER BY {'finished_at DESC, id DESC' if newest_first else 'id'} LIMIT ? OFFSET ?"
        values += [limit, offset]
        with self._lock:
            rows = self._db.execute(query, values).fetchall()
        return [_to_job(row) for row in rows]
