"""My playlists: which ones there are, what is new in each, and getting only that.

The list comes from Spotify (my own playlists and Liked Songs) and from YouTube playlists that were added
by their link or from a song list. It is looked at when the app opens and on request, never more. Reading costs Spotify little:
the list says which playlists changed since the last time, and only those are read again. Playlists that
are not on this PC are listed by name only, and read when they are opened.

When asked to once, a song list of every playlist is kept as a file (songlists.py), and brought up to date
with every look. Then all of them are read, also those that are not on this PC.

Two rules: nothing is ever deleted here, and nothing is downloaded without being asked for.
"""

import hashlib
import json
import os
import threading
import time
from dataclasses import asdict, replace
from pathlib import Path

from . import covers, naming, orderfiles, paths, songlists, spotify_auth
from .collection import Song, _Index, _key, is_folder_of
from .lyrics import beside
from .tophone import PICTURE
from .providers.base import Item, ProviderError, Resolved
from .providers.spotify import LIKED
from .putaway import without_month

LOOK_AGAIN_AFTER = 60  # seconds: a quiet look by itself comes no sooner than this after the last one
AFTER_TROUBLE = 10 * 60  # and when the last one did not work
_START_DELAY = 4.0  # the window opens first
_PAUSE = 0.12  # between two playlists, to be easy on Spotify
_PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
_CALM = 0.4  # the same while all of them are read


class NothingToPlay(Exception):
    def __init__(self) -> None:
        super().__init__("There are no songs of this playlist on this PC yet.")


class NoSuchList(Exception):
    """This playlist is not on the list (any more)."""


class Playlists:
    def __init__(self, state) -> None:
        self._state = state
        self._store = state.store
        self._lock = threading.Lock()
        self._closing = threading.Event()
        self._looker: threading.Thread | None = None
        self._looked = float("-inf")  # when the last look began
        self.problem = ""  # why the last look did not work, written for the user
        self.start_delay, self.pause, self.calm = _START_DELAY, _PAUSE, _CALM
        self.player = None  # opens songs in the player; set by the app, so that no check ever makes a sound
        self.write_delay = 1.5  # many songs can arrive in one moment
        self._writer: threading.Thread | None = None
        self._unwritten = False
        self._no_cover: set[str] = set()  # addresses that gave no picture
        state.to_phone.orders = self.orders
        # How keeping the song lists goes. busy: at it now, "done" of "total" playlists. missed: could not be read.
        # hollow: names of those that were read, but every song in them is gone from Spotify.
        self.keeping = {"busy": False, "done": 0, "total": 0, "songs": 0, "missed": 0, "hollow": [], "problem": "", "last": ""}

    # ---- looking -----------------------------------------------------------

    def start(self) -> None:
        """One quiet look after the app opened."""
        if self._ready() and time.time() - self._store.lists_seen_at() > LOOK_AGAIN_AFTER:
            self.look(self.start_delay)

    def close(self) -> None:
        self._closing.set()
        if self._looker is not None and self._looker.is_alive():
            self._looker.join(3)
        if self._writer is not None:
            self._writer.join(3)

    @property
    def looking(self) -> bool:
        return self._looker is not None and self._looker.is_alive() and not self.keeping["busy"]

    def _ready(self) -> bool:
        return bool(spotify_auth.is_logged_in() or any(row["provider"] == "youtube" for row in self._store.lists()))

    def freshen(self) -> bool:
        """A quiet look, because the owner came back to the app: something may have changed on Spotify meanwhile."""
        since = time.monotonic() - self._looked
        if not self._ready() or since < (AFTER_TROUBLE if self.problem else LOOK_AGAIN_AFTER):
            return False
        return self.look(keep=False)

    def look(self, delay: float = 0.0, keep: bool = True) -> bool:
        """Look for new songs in the background. False when it is doing that already.
        keep: also bring the kept song lists up to date, when they are wanted."""
        with self._lock:
            if (self._looker is not None and self._looker.is_alive()) or self._closing.is_set():
                return False
            self._looker = threading.Thread(target=self._look, args=(delay, keep), name="playlists", daemon=True)
            self._looked = time.monotonic() + delay
            self._looker.start()
            return True

    def _look(self, delay: float, keep: bool) -> None:
        if self._closing.wait(delay):
            return
        self._tell(looking=True)
        self.problem = ""
        try:
            self._state.collection.refresh()
            if spotify_auth.is_logged_in():
                mine = self._state.provider("spotify").my_lists()
                self._store.save_lists("spotify", mine)
                self._tell(looking=True)
            on_tree, failed = self._on_tree(), 0
            for row in self._store.lists():
                if not on_tree(row) or (row["read_as"] == row["snapshot"] and row["provider"] == "spotify") or row["provider"] == "list":
                    continue
                if self._closing.wait(self.pause):
                    return
                try:
                    self._read(row)
                    failed = 0
                except ProviderError:
                    failed += 1
                    if failed > 1:
                        raise  # two in a row: no internet, or Spotify asks for a break
                    continue
                self._tell(looking=True, card=self.card(self._store.list_of(row["provider"], row["source_id"])))
        except ProviderError as exc:
            self.problem = str(exc)
        finally:
            if keep and self._state.settings.keep_song_lists and not self._closing.is_set():
                self.keeping = {**self.keeping, "busy": True}
                self._tell(looking=False)
                try:
                    self._keep()
                finally:
                    self.keeping = {**self.keeping, "busy": False, "last": ""}
                    self._tell_keeping()
            if not self._closing.is_set():
                self.write_soon()
                self._looker = None  # from here on it is over, also for whoever asks because of this event
                self._tell(looking=False)

    # ---- song lists --------------------------------------------------------

    @property
    def lists_folder(self) -> Path:
        """Where the song lists are: with the music, which is where things stay. Else with the downloads."""
        music = self._state.collection.music
        return Path(music if music and music.is_dir() else self._state.settings.output_dir) / songlists.FOLDER

    def keep(self) -> None:
        """Keep a song list of every playlist from now on, and begin at once."""
        self.look()  # when it is looking right now, the lists are written at the end of that

    def kept(self) -> dict:
        try:
            files = sum(entry.name.endswith(".csv") for entry in os.scandir(self.lists_folder))
        except OSError:
            files = 0
        return {**self.keeping, "on": self._state.settings.keep_song_lists, "files": files, "folder": str(self.lists_folder)}

    def _tell_keeping(self) -> None:
        self._state.hub.publish({"type": "kept", **self.kept()})

    def _keep(self) -> None:
        """Read what is not known yet or changed, and write each playlist's list. When Spotify does not answer (any
        more), what is known is written all the same."""
        rows = [row for row in self._store.lists() if row["provider"] == "spotify" and row["total"]]
        named: dict[str, int] = {}
        self.keeping = {"busy": True, "done": 0, "total": len(rows), "songs": 0, "missed": 0, "hollow": [], "problem": self.problem, "last": ""}
        self._tell_keeping()
        failed = 0
        for row in sorted(rows, key=lambda row: row["source_id"]):  # so that of two with one name each keeps its file
            name = naming.safe_name(row["title"])
            named[name.casefold()] = number = named.get(name.casefold(), 0) + 1
            file = self.lists_folder / f"{name}{f' ({number})' if number > 1 else ''}.csv"
            if (not row["read_at"] or row["read_as"] != row["snapshot"]) and not self.keeping["problem"]:
                if self._closing.wait(self.calm if self.pause else 0):
                    return
                try:
                    self._read(row)
                    failed = 0
                except ProviderError as exc:
                    failed += 1
                    if failed > 1:
                        self.keeping["problem"] = str(exc)  # no internet, or Spotify asks for a break: the next look goes on
                row = self._store.list_of(row["provider"], row["source_id"])
            try:
                if row["items"]:
                    songlists.write(file, row["title"], row["source_id"], row["items"])
            except OSError as exc:
                self.keeping |= {"problem": f"The lists could not be written ({exc.strerror or exc})."}
                return
            self.keeping = {**self.keeping, "done": self.keeping["done"] + 1, "songs": self.keeping["songs"] + len(row["items"]),
                            "missed": self.keeping["missed"] + (not row["items"] and not row["read_at"]),
                            "hollow": self.keeping["hollow"] + ([row["title"]] if row["read_at"] and not row["items"] else []), "last": f"spotify:{row['source_id']}"}
            self._tell_keeping()

    def load(self, resolved: Resolved, unwanted: list[str] | None = None) -> dict:
        """A song list moves into the tree. One of a playlist that is there already changes nothing."""
        there = self._store.list_of("spotify", resolved.source_id)
        if there and there["place"] >= 0 and there["read_at"]:
            self._store.set_list("spotify", resolved.source_id, shown=1)
            return {**self.card(self._row(f"spotify:{resolved.source_id}")), "already": True}
        self._store.add_list("list", resolved.source_id, resolved.title, resolved.cover_url, len(resolved.items), "audio")
        self._store.save_list_songs("list", resolved.source_id, "", _packed(resolved), resolved.left_out, [], len(resolved.items))
        if unwanted is not None:
            self._store.set_list("list", resolved.source_id, skipped=json.dumps(sorted(unwanted)))
        return self.card(self._row(f"list:{resolved.source_id}"))

    # ---- reading -----------------------------------------------------------

    def _tell(self, **more) -> None:
        self._state.hub.publish({"type": "playlists", **more})

    def _read(self, row: dict) -> None:
        """Read the songs of one playlist and remember them."""
        provider = self._state.provider(row["provider"])
        before = _items(row)
        if row["provider"] == "youtube":
            resolved = provider.resolve(f"https://www.youtube.com/playlist?list={row['source_id']}")
        elif row["source_id"] == LIKED:
            resolved = provider.liked(before, row["items"], len(row["left_out"]))
        else:
            resolved = provider.resolve(f"spotify:playlist:{row['source_id']}")
        now = {item.source_id for item in resolved.items}
        # A song that left the playlist: its file stays, the page only says so.
        gone = {song["id"]: song for song in row["gone"] if song["id"] not in now}
        gone |= {item.source_id: {"id": item.source_id, "title": item.title, "artist": item.artist}
                 for item in before if item.source_id not in now}
        self._store.save_list_songs(row["provider"], row["source_id"], row["snapshot"], _packed(resolved), resolved.left_out,
                                    list(gone.values()), len(resolved.items) + len(resolved.left_out))
        if self._store.playlist(row["provider"], row["source_id"]):
            resolved.title, resolved.cover_url, resolved.source_id = row["title"], row["cover_url"], row["source_id"]
            self._state.keep_playlist(row["provider"], resolved, self._state.folder_of(row["provider"], resolved)[0])

    # ---- what is where -----------------------------------------------------

    def _on_tree(self):
        """Says for each playlist whether it hangs in the tree: because it has a folder on this PC, or by hand."""
        collection, settings = self._state.collection, self._state.settings
        folders = {*(collection.folders("music", collection.music) if collection.music else ()),
                   *collection.folders("downloads", settings.output_path("spotify")),
                   *collection.folders("downloads", settings.output_path("youtube"))}
        titles = {name.casefold() for name in folders}

        def on_tree(row: dict) -> bool:
            if row["shown"] is not None:
                return bool(row["shown"])
            known = self._store.playlist(row["provider"], row["source_id"])
            if known and (known["folder"].casefold() in titles or (known["home"] and os.path.isdir(known["home"]))):
                return True
            return any(is_folder_of(name, row["title"]) for name in folders)

        return on_tree

    def _resolved(self, row: dict) -> Resolved:
        return Resolved("playlist", row["title"], _items(row), row["cover_url"], row["source_id"], row["left_out"])

    def _sorted(self, row: dict) -> tuple[Resolved, dict[str, list[Item]]]:
        """The songs of a playlist by how things stand: have, coming, new, aside (not wanted) and failed."""
        state = self._state
        resolved = self._resolved(row)
        folder, home = state.folder_of(row["provider"], resolved)
        homes = state.queue.homes(row["provider"], folder, home)
        groups: dict[str, list[Item]] = {name: [] for name in ("have", "coming", "new", "aside", "failed")}
        skipped = set(row["skipped"])
        for item in {item.source_id: item for item in resolved.items}.values():  # a song can be in a playlist twice
            already, _path = state.queue.look_up(item, row["mode"], homes)
            if already == "downloaded":
                name = "have"
            elif already == "in queue":
                name = "coming"
            elif not already and row["mode"] == "audio" and state.collection.on_phone(item):
                name = "have"
            elif item.source_id in skipped:
                name = "aside"
            elif self._store.find(item.provider, item.source_id, row["mode"], ("failed",)):
                name = "failed"
            else:
                name = "new"
            groups[name].append(item)
        return resolved, groups

    def card(self, row: dict, up: bool = True) -> dict:
        """What a lantern shows. A playlist that was never read is only a name and a number."""
        card = {"id": f"{row['provider']}:{row['source_id']}", "provider": row["provider"], "liked": row["source_id"] == LIKED,
                "title": row["title"], "cover_url": row["cover_url"], "total": row["total"], "up": up,
                "read": bool(row["read_at"]), "have": 0, "new": 0, "coming": 0, "failed": 0, "phone": False, "waiting": 0}
        if up and row["read_at"]:
            _resolved, groups = self._sorted(row)
            card |= {name: len(groups[name]) for name in ("have", "new", "coming", "failed")}
            files = self._files(row) if card["have"] else ("", [])
            card["phone"] = self._all_there(row, *files)
            if self._has_home():
                card["waiting"] = sum(song.place == "downloads" for song, _way in files[1])
        return card

    def overview(self) -> dict:
        self._state.collection.refresh()
        on_tree, rows = self._on_tree(), self._store.lists()
        live = {row["source_id"] for row in rows if row["provider"] == "spotify"}
        rows = [row for row in rows if row["provider"] != "list" or row["source_id"] not in live]  # Spotify has it again
        return {"lists": [self.card(row, on_tree(row)) for row in rows], "kept": self.kept(), "looking": self.looking,
                "looked_at": self._store.lists_seen_at(), "problem": self.problem, "logged_in": spotify_auth.is_logged_in(),
                "may_liked": spotify_auth.may("user-library-read"), "login_ends": spotify_auth.ends_at()}

    def _row(self, list_id: str) -> dict:
        provider, _, source_id = list_id.partition(":")
        row = self._store.list_of(provider, source_id)
        if row is None:
            raise NoSuchList()
        return row

    def details(self, list_id: str) -> dict:
        """One playlist with its songs. Reads it first when that was never done, or when it changed since."""
        row = self._row(list_id)
        locked = row["source_id"] == LIKED and not spotify_auth.may("user-library-read")
        if not locked and (not row["read_at"] or (row["provider"] == "spotify" and row["read_as"] != row["snapshot"])):
            try:
                self._read(row)
            except ProviderError:
                if not row["read_at"]:
                    raise
                # Spotify does not answer. What was read last time is good enough to look at and to download.
            row = self._row(list_id)
            self._tell(looking=self.looking, card=self.card(row, self._on_tree()(row)))  # its lantern has to say the same
        self._state.collection.refresh()
        resolved, groups = self._sorted(row)
        added = {song["item"]["source_id"]: song.get("added", "") for song in row["items"]}
        latest = lambda items: sorted(items, key=lambda item: added.get(item.source_id, ""), reverse=True)
        view = lambda item: {"id": item.source_id, "title": item.title, "artist": item.artist, "seconds": item.duration_seconds}
        here = lambda song: bool(self._state.queue.where(Item("youtube" if row["provider"] == "youtube" else "spotify", song["id"], "", song["title"], song["artist"]), row["mode"]))
        dates = [added[item.source_id] for item in groups["new"] if added.get(item.source_id)]
        up = self._on_tree()(row)
        return {**self.card(row, up), **{name: len(groups[name]) for name in ("have", "coming", "failed")}, "new": len(groups["new"]),
                "playable": up and bool(self._files(row)[1]), "locked": locked, "since": min(dates)[:10] if dates else "",
                "place": self._place(row, groups["have"]) if up else None,
                "songs": [view(item) for item in latest(groups["new"])], "aside": [view(item) for item in latest(groups["aside"])],
                "last": [view(item) for item in latest(groups["have"])[:5]], "next": [view(item) for item in groups["coming"][:6]],
                "gone": sum(1 for song in row["gone"] if here(song)), "left_out": resolved.left_out}

    # ---- are they where they belong ------------------------------------------

    def _has_home(self) -> bool:
        """Whether songs have a place of their own at all: a music folder, with a folder for each playlist."""
        music = self._state.collection.music
        return bool(music and music.is_dir() and self._state.settings.playlist_folders)

    def _place(self, row: dict, have: list[Item]) -> dict | None:
        """Where a playlist's songs are. home: how many are in its folder in the music folder. waiting: how many are
        still in the download folder; of these, ready can be put away and stuck cannot. phone: only there."""
        if not have or not self._has_home():
            return None
        state, (_name, songs) = self._state, self._files(row)
        folder, home = state.folder_of(row["provider"], self._resolved(row))
        homes = state.queue.homes(row["provider"], folder, home)
        waiting = [Path(song.path).stem for song, _way in songs if song.place == "downloads"]
        shelf = next((group for group in state.put_away.waiting(look=False) if group["playlist"] == (row["provider"], row["source_id"])
                      or group["id"].casefold() == f"{'youtube' if row['provider'] == 'youtube' else 'spotify'}/{folder}".casefold()), None) if waiting else None
        return {"folder": shelf["to"] if shelf else home.name if home else folder, "new": bool(shelf and shelf["new"]), "home": sum(song.place == "music" for song, _way in songs),
                "waiting": len(waiting), "lyrics": sum(beside(song.path).is_file() for song, _way in songs) if state.settings.lyrics else None, "songs": sorted(waiting, key=str.casefold)[:200], "shelf": shelf["id"] if shelf else "",
                "ready": shelf["count"] if shelf else 0, "stuck": shelf["stuck"] if shelf else 0,
                "phone": sum(state.queue.look_up(item, row["mode"], homes)[1] is None for item in have)}

    def folder(self, list_id: str) -> Path | None:
        """A playlist's folder on this PC: in the music folder, else in the download folder."""
        row = self._row(list_id)
        name, home = self._state.folder_of(row["provider"], self._resolved(row))
        places = [home, *(self._state.queue.homes(row["provider"], name, home) or [])]
        return next((place for place in places if place and place.is_dir()), None)

    # ---- the order of the songs ---------------------------------------------

    def _in_order(self, row: dict, songs: list[tuple[Song, str]], missing: list | None = None,
                  added: dict[str, str] | None = None) -> list[tuple[Song, str]]:
        """Songs of a playlist's folder in the order of the playlist. Behind them what else is in the folder, because
        it was put there on purpose; but not the songs that left the playlist.
        missing, added: are filled for orderfiles.make(). A song the owner does not want is not missing."""
        inside = {song.path: way for song, way in songs}
        index, names = _Index(song for song, _way in songs), self._state.collection._names
        used, taken, result = set(), set(), []
        days = {song["item"]["source_id"]: song.get("added", "") for song in row["items"]}

        def find(item: Item) -> Song | None:
            return next((song for song in index.find(item, names(item)) if song.path not in used), None)

        def take(song: Song) -> None:
            used.add(song.path)
            taken.add(_key(os.path.splitext(inside[song.path])[0]))
            result.append((song, inside[song.path]))

        for item in {item.source_id: item for item in _items(row)}.values():
            song = find(item)
            if song:
                take(song)
                if added is not None and days.get(item.source_id):
                    added[inside[song.path]] = days[item.source_id][:10]
            elif missing is not None and item.source_id not in row["skipped"]:
                missing.append((len(result), item.duration_seconds, item.isrc, f"{item.artist} - {item.title}"))
        kind = "youtube" if row["provider"] == "youtube" else "spotify"
        for entry in row["gone"]:
            song = find(Item(kind, entry["id"], "", entry["title"], entry["artist"]))
            if song:
                used.add(song.path)
        for song, way in sorted(songs, key=lambda pair: pair[1].casefold()):
            if song.path not in used and _key(os.path.splitext(way)[0]) not in taken:  # not the same one from the other folder
                take(song)
        return result

    @staticmethod
    def _file(row: dict, songs: list[tuple[Song, str]], missing: list = (), added: dict | None = None) -> tuple[str, bytes, str]:
        """A playlist's file: its name, what is in it, and the playlist's ID."""
        list_id = f"{row['provider']}:{row['source_id']}"
        entries = [(way, song.seconds, os.path.splitext(os.path.basename(way))[0]) for song, way in songs]
        return naming.safe_name(row["title"]) + orderfiles.ENDING, orderfiles.make(row["title"], list_id, entries, missing, added), list_id

    def _listed(self) -> list[dict]:
        """The playlists whose songs are known. A loaded list only counts while Spotify does not have it itself."""
        rows = [row for row in self._store.lists() if row["read_at"] and row["items"]]
        live = {row["source_id"] for row in rows if row["provider"] == "spotify"}
        return [row for row in rows if row["provider"] != "list" or row["source_id"] not in live]

    def play(self, list_id: str) -> int:
        """Play what is on this PC of a playlist, in its order. How many songs that are."""
        row, here = self.to_give(list_id)
        songs = [(song, song.path) for song in here]
        if not songs or self.player is None:
            raise NothingToPlay()
        name, data, _id = self._file(row, songs)
        playlist = paths.data_dir() / "playing" / name
        playlist.parent.mkdir(parents=True, exist_ok=True)
        playlist.write_bytes(data)
        self.player([Path(path) for _song, path in songs], playlist)
        return len(songs)

    def to_give(self, list_id: str) -> tuple[dict, list[Song]]:
        """A playlist and its songs on this PC, in its order: what goes into a present."""
        row = self._row(list_id)
        self._state.collection.refresh()
        return row, [song for song, _way in self._in_order(row, self._files(row)[1]) if os.path.isfile(song.path)]

    @property
    def _writes(self) -> bool:
        return self._state.settings.playlist_files or self._state.settings.folder_covers

    def write_soon(self) -> None:
        """Bring the playlist files and the covers up to date in a moment, in the background."""
        if not self._writes or self._closing.is_set():
            return
        with self._lock:
            self._unwritten = True
            if self._writer is None or not self._writer.is_alive():
                self._writer = threading.Thread(target=self._write, name="playlist-files", daemon=True)
                self._writer.start()

    def _write(self) -> None:
        while not self._closing.wait(self.write_delay):
            with self._lock:
                if not self._unwritten:
                    self._writer = None
                    return
                self._unwritten = False
            self.write_files()

    def write_files(self) -> int:
        """Write the playlist file and the cover, whichever is wanted, of each playlist that has a folder on this PC: in the music folder, or in the
        download folder when there is no music folder. How many were written."""
        state, collection = self._state, self._state.collection
        on_tree, written = self._on_tree(), 0
        for row in self._listed():
            if not self._writes or self._closing.is_set():
                break
            if not on_tree(row):
                continue
            folder, place = state.folder_of(row["provider"], self._resolved(row))
            where = "music"
            if place is None and collection.music is None and state.settings.playlist_folders:
                place, where = state.settings.output_path(row["provider"]) / folder, "downloads"
            if place is None:
                continue
            songs = [(song, song.path[len(str(place)) + 1:]) for name, inside in collection.folders(where, place.parent).items()
                     if name.casefold() == place.name.casefold() for song in inside]
            if not songs:
                continue
            try:
                if state.settings.folder_covers:
                    written += self._put_cover(row, place)
                if state.settings.playlist_files:
                    missing, added = [], {}
                    name, data, list_id = self._file(row, self._in_order(row, songs, missing, added), missing, added)
                    written += orderfiles.save(place / name, data, list_id)
            except OSError:
                continue  # a player has it open, or the folder was renamed right now: the next time does it
        return written

    def _put_cover(self, row: dict, place: Path) -> bool:
        """Put a playlist's cover into its folder. Windows shows it on the folder then. True when it is new there.
        A folder with a picture that is not from the app is left alone."""
        url, file = row["cover_url"], place / PICTURE
        note = f"cover of {row['provider']}:{row['source_id']}"
        noted, _, mark = self._store.note(note).partition(" ")
        there = file.exists()
        if not url or url in self._no_cover or (there and noted == url):
            return False
        if there and hashlib.sha1(file.read_bytes()).hexdigest() != mark:
            return False
        if any(other.suffix.lower() in _PICTURES and other.name.lower() != PICTURE for other in place.iterdir()):
            return False
        data = covers.picture(url)
        if data and (row["provider"] == "youtube" or covers.kind(data) != "jpeg_pipe"):  # wide, or no .jpg
            data = covers.shrunk(data, self._state.ffmpeg_path, 640)
        if not data:
            self._no_cover.add(url)  # not again before the app is opened anew
            return False
        orderfiles.put(file, data)
        self._store.set_note(note, f"{url} {hashlib.sha1(data).hexdigest()}")
        return True

    def orders(self):
        """For the phone: a function that makes the playlist file for one folder with these songs, or None."""
        rows = self._listed() if self._state.settings.playlist_files else []
        homes = {}
        for row in rows:
            known = self._store.playlist(row["provider"], row["source_id"])
            if known:
                homes.setdefault(_key(without_month(os.path.basename(known["home"]) if known["home"] else known["folder"])), row)

        def order(folder: str, songs: list[tuple[Song, str]]) -> tuple[str, bytes, str] | None:
            row = homes.get(_key(without_month(folder))) or next((row for row in rows if is_folder_of(folder, row["title"])), None)
            missing, added = [], {}
            ordered = self._in_order(row, songs, missing, added) if row else []
            # Without the lengths: they are not always known there, and a file that differs only in them is not old.
            return self._file(row, [(replace(song, seconds=0), way) for song, way in ordered], missing, added) if ordered else None

        return order

    # ---- on the phone ------------------------------------------------------

    def _files(self, row: dict) -> tuple[str, list[tuple[Song, str]]]:
        """The songs of a playlist that are on this PC, each with its path inside the playlist's folder, and that
        folder's name. They may be in the music folder, still in the download folder, or some here and some there."""
        state, resolved = self._state, self._resolved(row)
        folder, home = state.folder_of(row["provider"], resolved)
        places = state.queue.homes(row["provider"], folder, home)
        busy = {os.path.normcase(path) for path in self._store.busy_files()}
        songs: list[tuple[Song, str]] = []
        if places is None:  # playlists get no folders of their own here: then the songs one by one
            for item in {item.source_id: item for item in resolved.items}.values():
                songs += [(song, os.path.basename(song.path)) for song in state.collection.find(item)[:1]]
        for place in reversed(places or []):  # the music folder first
            for where in ("music", "downloads"):
                for name, inside in state.collection.folders(where, place.parent).items():
                    if name.casefold() == place.name.casefold():
                        songs += [(song, song.path[len(str(place)) + 1:]) for song in inside]
        name = home.name if home else folder
        return name, [pair for pair in songs if os.path.normcase(pair[0].path) not in busy
                      and os.path.normcase(os.path.splitext(pair[0].path)[0]) not in busy]

    def on_phone(self, list_id: str) -> dict:
        """What of a playlist is on each connected phone, and what could be put there."""
        row, sender = self._row(list_id), self._state.to_phone
        self._state.collection.refresh(force=True)
        name, songs = self._files(row)
        found = []
        for phone, folder in (sender.phones() if songs else {}).items():
            shelf = sender.one(folder, name, songs, row["title"])
            if shelf:
                found.append({"phone": phone, **{key: shelf[key] for key in ("to", "new", "count", "there", "cloud", "late", "becomes", "words", "cover")}, "order": bool(shelf["order"])})
        return {"known": bool(self._state.collection.phones()), "songs": len(songs), "phones": found}

    def to_phone(self, list_id: str, phone: str) -> None:
        """Send what the phone does not have of a playlist, into its folder there."""
        row = self._row(list_id)
        self._state.collection.refresh(force=True)
        name, songs = self._files(row)
        self._state.to_phone.send_one(phone, name, songs, row["title"])

    def _all_there(self, row: dict, name: str, songs: list[tuple[Song, str]]) -> bool:
        """Whether the phone has the whole playlist, as far as is known without asking it."""
        collection = self._state.collection
        if not songs:
            return False
        for root in collection.phones():
            folders = collection.folders("phone", root)
            same = [folder for folder in folders if _key(without_month(folder)) == _key(without_month(name)) or is_folder_of(folder, row["title"])]
            there = [song for folder in same for song in folders[folder]]
            names = {_key(os.path.splitext(os.path.basename(song.path))[0]) for song in there}
            isrcs = {song.isrc for song in there} - {""}
            if there and all(_key(os.path.splitext(inside)[0].rpartition(os.sep)[2]) in names or song.isrc in isrcs for song, inside in songs):
                return True
        return False

    # ---- asking for songs --------------------------------------------------

    def get(self, list_id: str, songs: list[str] | None = None) -> list:
        """Queue what is new in a playlist, or only the songs named. New ones that are not named are not wanted:
        they are put aside, so they are not new again next time, but can still be picked."""
        row = self._row(list_id)
        if not row["read_at"]:
            self._read(row)
            row = self._row(list_id)
        resolved, groups = self._sorted(row)
        new = {item.source_id: item for item in groups["new"]}
        if songs is None:
            chosen = list(new.values())
        else:
            wanted = set(songs)
            chosen = [item for item in groups["new"] + groups["aside"] if item.source_id in wanted]
            left = set(row["skipped"]) | set(new)
            self._store.set_list(row["provider"], row["source_id"], skipped=json.dumps(sorted(left - wanted)))
        if not chosen:
            return []
        self._store.set_list(row["provider"], row["source_id"], shown=1)
        settings = self._state.settings
        return self._state.enqueue(row["provider"], resolved, chosen, row["mode"], settings.audio_format, settings.video_quality)

    def hang(self, list_id: str, up: bool) -> None:
        """Up into the tree, or down to the others. Only where it is shown changes; the files stay as they are."""
        row = self._row(list_id)
        self._store.set_list(row["provider"], row["source_id"], shown=int(up))
        if up and not row["read_at"]:
            self._read(row)

    def add(self, link: str, mode: str) -> dict:
        """A YouTube playlist moves in with its link."""
        youtube = self._state.provider("youtube")
        if self._state.provider("spotify").handles(link):
            raise ProviderError("Your own Spotify playlists are here by themselves. This is for YouTube playlists.")
        if not youtube.handles(link):
            raise ProviderError("This is not a link to a YouTube playlist.")
        resolved = youtube.resolve(link)
        if resolved.kind != "playlist" or not resolved.source_id:
            raise ProviderError("This link is a single video. Open the playlist on YouTube and copy the link there.")
        self._store.add_list("youtube", resolved.source_id, resolved.title, resolved.cover_url, len(resolved.items), mode)
        self._store.save_list_songs("youtube", resolved.source_id, "", _packed(resolved), resolved.left_out, [], len(resolved.items))
        return self.card(self._row(f"youtube:{resolved.source_id}"))


def _items(row: dict) -> list[Item]:
    return [Item(**song["item"]) for song in row["items"]]


def _packed(resolved: Resolved) -> list[dict]:
    return [{"item": asdict(item), "added": resolved.added.get(item.source_id, "")} for item in resolved.items]
