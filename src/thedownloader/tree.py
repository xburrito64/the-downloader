"""Which playlists hang in the tree: those that have a folder on this PC, and those that were hung up by hand.

Spotify allows two playlists with one name, a copy for example. Both would find the same folder. But a folder is
the home of one playlist, so only one of such twins hangs by itself: the one that fits the folder best. Once that
is settled it stays, even when the other fits better later. Otherwise a lantern would change under the owner's hands.
"""

import os

from . import naming
from .collection import _key, is_folder_of
from .providers.base import Item

_MOSAIC = "mosaic."  # Spotify's own picture of a playlist without one: four covers


class Tree:
    def __init__(self, state) -> None:
        self._store, self._collection, settings = state.store, state.collection, state.settings
        music = self._collection.music
        self._music = self._collection.folders("music", music) if music else {}
        self._loose = [self._collection.folders("downloads", settings.output_path(name)) for name in ("spotify", "youtube")]
        self._names = {_key(name) for folders in (self._music, *self._loose) for name in folders}
        self._rows = self._store.list_names()
        self._places: dict[tuple, str] = {}
        self._kept: dict[str, str] = {}

    def __call__(self, row: dict) -> bool:
        """Whether it hangs in the tree."""
        if row["shown"] is not None:
            return bool(row["shown"])
        place, twins = self._place(row), self._twins(row)
        return bool(place) and (len(twins) < 2 or self._keeper(place, twins) == _id(row))

    def undecided(self, row: dict) -> bool:
        """One of twins that were never compared: its songs have to be known for that."""
        twins = self._twins(row)
        return len(twins) > 1 and not row["read_at"] and not self._noted(self._place(row), twins) and row["shown"] is None

    def former(self, list_id: str) -> set[str]:
        """My other playlists that have no claim on the folder of this one: they do not hang, have another name by now, or
        are gone from Spotify. What the app once wrote into the folder for them, as its twins, is this one's now."""
        row = next((row for row in self._rows if _id(row) == list_id), None)
        if row is None or row["provider"] == "youtube":
            return set()
        return {_id(other) for other in self._rows if _id(other) != list_id and other["provider"] != "youtube"
                and (other["place"] < 0 or self._place(other) != self._place(row) or not self(other))}

    def _place(self, row: dict) -> str:
        """The folder a playlist finds for itself, "" when there is none."""
        key = (row["provider"], row["source_id"])
        if key not in self._places:
            self._places[key] = _key(self._find(row))
        return self._places[key]

    def _find(self, row: dict) -> str:
        known = self._store.playlist(row["provider"], row["source_id"])
        if known and known["home"] and os.path.isdir(known["home"]):
            return os.path.basename(known["home"])
        if known and _key(known["folder"]) in self._names and not is_folder_of(known["folder"], row["title"]):
            return known["folder"]
        named = [name for name in self._music if is_folder_of(name, row["title"])]
        if named:
            return max(named, key=lambda name: max(song.mtime for song in self._music[name]))  # as in collection.home_for
        return min((name for folders in self._loose for name in folders if is_folder_of(name, row["title"])), default="")

    def _twins(self, row: dict) -> list[dict]:
        """All that have its name and find the same folder, itself included. Empty when it is not among them."""
        place = self._place(row)
        if not place or row["provider"] == "youtube":
            return []
        live = {other["source_id"] for other in self._rows if other["provider"] == "spotify" and other["place"] >= 0}
        found = [other for other in self._rows if other["place"] >= 0 and other["shown"] != 0 and _same_name(row, other)
                 and not (other["provider"] == "list" and other["source_id"] in live) and self._place(other) == place]
        return found if any(_id(other) == _id(row) for other in found) else []

    def _noted(self, place: str, twins: list[dict]) -> str:
        noted = self._store.note(f"hangs for {place}")
        return noted if any(_id(twin) == noted for twin in twins) else ""

    def _keeper(self, place: str, twins: list[dict]) -> str:
        """The one of the twins that hangs by itself, "" when one was hung up by hand instead."""
        if place not in self._kept:
            kept = self._noted(place, twins)
            if not kept and not any(twin["shown"] for twin in twins):
                kept = _id(max(twins, key=lambda twin: self._fits(place, twin)))  # of equals the first
                if all(twin["read_at"] for twin in twins):
                    self._store.set_note(f"hangs for {place}", kept)
            self._kept[place] = kept
        return self._kept[place]

    def _fits(self, place: str, twin: dict) -> tuple:
        """How many songs of the folder are in it, then how many it has at all, then whether it has a picture of its own."""
        inside = {song.path for folders in (self._music, *self._loose) for name, songs in folders.items() if _key(name) == place for song in songs}
        items = {song["item"]["source_id"]: Item(**song["item"]) for song in self._store.list_of(twin["provider"], twin["source_id"])["items"]}
        there = sum(any(song.path in inside for song in self._collection.find(item)) for item in items.values())
        return there, twin["total"], bool(twin["cover_url"]) and _MOSAIC not in twin["cover_url"]


def _id(row: dict) -> str:
    return f"{row['provider']}:{row['source_id']}"


def _same_name(one: dict, other: dict) -> bool:
    return "youtube" not in (one["provider"], other["provider"]) and _key(naming.safe_name(one["title"])) == _key(naming.safe_name(other["title"]))
