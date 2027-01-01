"""Spotify provider: reads tracks, albums and my own playlists through the
official Web API, then gets the audio from the matching YouTube Music recording.

Spotify itself provides no audio. This module only reads names, numbers and
cover art from Spotify.
"""

import re
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from .. import spotify_auth, tagging
from . import soundcloud
from ..errors import NO_MATCH, SEARCH_FAILED, VIDEO_BLOCKED, known
from ..matching import MIN_SCORE, Candidate, Matcher, score, video_id_in
from .base import DownloadOptions, Item, Progress, ProviderError, Resolved, Stopped
from .youtube import YouTubeProvider

_FALLBACKS = 3  # how many trusted recordings are tried when YouTube blocks the first ones

API = "https://api.spotify.com/v1"
LIKED = "liked"  # stands for Liked Songs, which is no playlist with an ID of its own
_LINK = re.compile(
    r"(?:https?://open\.spotify\.com/(?:intl-[a-z]{2,3}/)?(track|album|playlist)/|spotify:(track|album|playlist):)"
    r"([A-Za-z0-9]{22})"
)
_YOUTUBE = re.compile(r"(?:https?://)?(?:[\w-]+\.)*(?:youtube\.com|youtu\.be)/", re.IGNORECASE)
_MAX_WAIT = 15  # seconds the app is willing to wait when Spotify says "slow down"


def parse_link(link: str) -> tuple[str, str] | None:
    """("track" | "album" | "playlist", id) or None."""
    found = _LINK.search(link.strip())
    if not found:
        return None
    return (found.group(1) or found.group(2)), found.group(3)


def _why_not(entry: dict, track: dict | None) -> str:
    """Why an entry of a playlist cannot be downloaded, in the words the window uses. "" when it can."""
    if not track:
        return "no longer on Spotify"
    if track.get("is_local") or entry.get("is_local"):
        return "own file"
    if track.get("type") == "episode":
        return "podcast episode"
    return "" if track.get("type") == "track" and track.get("id") else "no longer on Spotify"


def _largest_image(images: list | None) -> str:
    images = [i for i in (images or []) if i and i.get("url")]
    if not images:
        return ""
    return max(images, key=lambda i: i.get("width") or 0)["url"]


def _to_item(track: dict, album: dict | None = None) -> Item:
    album = album or track.get("album") or {}
    return Item(
        provider="spotify",
        source_id=track["id"],
        url=f"https://open.spotify.com/track/{track['id']}",
        title=track.get("name") or "",
        artist=", ".join(a["name"] for a in track.get("artists") or [] if a.get("name")),
        album=album.get("name") or "",
        duration_seconds=round((track.get("duration_ms") or 0) / 1000),
        cover_url=_largest_image(album.get("images")),
        track_number=track.get("track_number") or 0,
        year=(album.get("release_date") or "")[:4],
        isrc=(track.get("external_ids") or {}).get("isrc") or "",
        artists=[a["name"] for a in track.get("artists") or [] if a.get("name")],
    )


class SpotifyProvider:
    name = "spotify"

    def __init__(self, client_id: str, youtube: YouTubeProvider, matcher: Matcher | None = None) -> None:
        self._client_id = client_id
        self._youtube = youtube
        self._matcher = matcher or Matcher()
        self._session = None

    def handles(self, link: str) -> bool:
        link = link.strip()
        return link.startswith("spotify:") or "spotify.com/" in link or "spotify.link/" in link

    # ---- Spotify Web API -------------------------------------------------

    def _get(self, url: str, params: dict | None = None) -> dict:
        import requests

        if self._session is None:
            self._session = requests.Session()
        if not self._client_id:
            raise ProviderError("Spotify is not set up yet. Add your Spotify client ID and log in first.")

        refreshed = False
        waited = False
        while True:
            try:
                token = spotify_auth.access_token(self._client_id, force_refresh=refreshed)
            except spotify_auth.SpotifyAuthError as exc:
                raise ProviderError(str(exc)) from exc
            try:
                response = self._session.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=20)
            except requests.RequestException as exc:
                raise ProviderError(f"Could not reach Spotify: {exc}") from exc

            if response.status_code == 200:
                return response.json()
            if response.status_code == 401 and not refreshed:
                refreshed = True  # the token expired early; get a new one and try once more
                continue
            if response.status_code == 429:
                try:
                    wait = int(response.headers.get("Retry-After", "1"))
                except ValueError:
                    wait = 1
                if wait <= _MAX_WAIT and not waited:
                    waited = True
                    time.sleep(wait)
                    continue
                minutes = max(1, round(wait / 60))
                raise ProviderError(f"Spotify asked the app to slow down. Try again in about {minutes} minute(s).")
            if response.status_code == 401:
                raise ProviderError("The Spotify login is no longer valid. Please log in again.")
            if response.status_code == 403:
                raise _Forbidden()
            if response.status_code == 404:
                raise _NotFound()
            raise ProviderError(f"Spotify answered with an error ({response.status_code}).")

    def _pages(self, first_url: str, params: dict) -> list[dict]:
        entries: list[dict] = []
        page = self._get(first_url, params)
        while True:
            entries.extend(e for e in page.get("items") or [] if e)
            if not page.get("next"):
                return entries
            page = self._get(page["next"])  # "next" is a complete URL with its own parameters

    # ---- reading links ---------------------------------------------------

    def resolve(self, link: str) -> Resolved:
        parsed = parse_link(link)
        if parsed is None:
            if "spotify.link/" in link:
                raise ProviderError("Short spotify.link addresses are not supported. Use Share > Copy link in Spotify.")
            raise ProviderError("This Spotify link is not a track, album or playlist.")
        kind, spotify_id = parsed
        try:
            if kind == "track":
                return self._resolve_track(spotify_id)
            if kind == "album":
                return self._resolve_album(spotify_id)
            return self._resolve_playlist(spotify_id)
        except _Forbidden:
            if kind == "playlist":
                raise ProviderError(
                    "Spotify does not let the app read this playlist. Only playlists you own or collaborate on can be read."
                ) from None
            raise ProviderError("Spotify refused this request. Check that your Spotify Premium is active.") from None
        except _NotFound:
            if kind == "playlist":
                # Spotify answers "not found" for playlists made by Spotify or by other people.
                raise ProviderError(
                    "Spotify does not show this playlist to the app. Only playlists you own or collaborate on "
                    "can be read. If it is yours, check that the link is complete."
                ) from None
            raise ProviderError(f"Spotify could not find this {kind}. Check that the link is complete.") from None

    def _resolve_track(self, track_id: str) -> Resolved:
        item = _to_item(self._get(f"{API}/tracks/{track_id}"))
        return Resolved(kind="track", title=f"{item.artist} - {item.title}", items=[item], cover_url=item.cover_url)

    def _resolve_album(self, album_id: str) -> Resolved:
        album = self._get(f"{API}/albums/{album_id}")
        tracks = list((album.get("tracks") or {}).get("items") or [])
        next_url = (album.get("tracks") or {}).get("next")
        while next_url:
            page = self._get(next_url)
            tracks.extend(page.get("items") or [])
            next_url = page.get("next")
        items = [_to_item(t, album) for t in tracks if t and t.get("id")]
        artist = ", ".join(a["name"] for a in album.get("artists") or [] if a.get("name"))
        return Resolved(
            kind="album",
            title=f"{artist} - {album.get('name', '')}".strip(" -"),
            items=items,
            cover_url=_largest_image(album.get("images")),
            source_id=album_id,
        )

    def _resolve_playlist(self, playlist_id: str) -> Resolved:
        info = self._get(f"{API}/playlists/{playlist_id}", {"fields": "name,images"})
        entries = self._pages(f"{API}/playlists/{playlist_id}/items", {"limit": 50, "additional_types": "track,episode"})
        return self._from_entries(entries, info.get("name") or "Playlist", _largest_image(info.get("images")), playlist_id)

    def _from_entries(self, entries: list[dict], title: str, cover_url: str, source_id: str) -> Resolved:
        items, left_out, added = [], [], {}
        for entry in entries:
            # "item" is the current field name; "track" is the old one, kept as a fallback.
            track = entry.get("item") or entry.get("track")
            why = _why_not(entry, track)
            if why:
                artists = ", ".join(a["name"] for a in (track or {}).get("artists") or [] if a.get("name"))
                left_out.append({"title": " - ".join(filter(None, (artists, (track or {}).get("name")))), "why": why})
            else:
                items.append(_to_item(track))
                added[track["id"]] = entry.get("added_at") or ""
        return Resolved("playlist", title, items, cover_url, source_id, left_out, added)

    # ---- my playlists ----------------------------------------------------

    def my_lists(self) -> list[dict]:
        """Liked Songs and every playlist I own or work on with others, in Spotify's order. "snapshot" changes
        whenever the playlist does, so an unchanged one need not be read again."""
        try:
            me = self._get(f"{API}/me").get("id")
            found = [self._liked_overview()]
            for entry in self._pages(f"{API}/me/playlists", {"limit": 50}):
                if entry.get("id") and ((entry.get("owner") or {}).get("id") == me or entry.get("collaborative")):
                    # "items" is the current field name; "tracks" is the old one.
                    count = (entry.get("items") or entry.get("tracks") or {}).get("total") or 0
                    found.append({"source_id": entry["id"], "title": entry.get("name") or "Playlist", "total": count,
                                  "cover_url": _largest_image(entry.get("images")), "snapshot": entry.get("snapshot_id") or ""})
        except (_Forbidden, _NotFound):
            raise ProviderError("Spotify does not show your playlists to the app. Please log in again.") from None
        return list({entry["source_id"]: entry for entry in found}.values())

    def _liked_overview(self) -> dict:
        """Liked Songs has no snapshot. How many there are and which came last does the same job."""
        liked = {"source_id": LIKED, "title": "Liked Songs", "cover_url": "", "total": 0, "snapshot": ""}
        if spotify_auth.may("user-library-read"):
            try:
                page = self._get(f"{API}/me/tracks", {"limit": 1})
            except (_Forbidden, _NotFound):
                return liked
            first = next(iter(page.get("items") or []), {})
            liked |= {"total": page.get("total") or 0,
                      "snapshot": f"{page.get('total')} {first.get('added_at')} {(first.get('track') or {}).get('id')}"}
        return liked

    def liked(self, known: list[Item], packed: list[dict], left_out: int = 0) -> Resolved:
        """Liked Songs, the newest first. known: what was read last time (packed: with when it was added). Often
        only a few came on top, and then the rest need not be read again."""
        old = {item.source_id for item in known}
        fresh: list[dict] = []
        try:
            page = self._get(f"{API}/me/tracks", {"limit": 50})
            total = page.get("total") or 0
            while True:
                entries = [entry for entry in page.get("items") or [] if entry]
                for number, entry in enumerate(entries):
                    if (entry.get("track") or {}).get("id") in old:
                        if not left_out and total == len(fresh) + number + len(known):
                            resolved = self._from_entries(fresh + entries[:number], "Liked Songs", "", LIKED)
                            resolved.items += known
                            resolved.added |= {song["item"]["source_id"]: song.get("added", "") for song in packed}
                            return resolved
                        old = set()  # something was taken out as well: read all of it
                        break
                fresh += entries
                if not page.get("next"):
                    return self._from_entries(fresh, "Liked Songs", "", LIKED)
                page = self._get(page["next"])
        except (_Forbidden, _NotFound):
            raise ProviderError("Spotify does not show your Liked Songs to the app. Please log in again.") from None

    # ---- matching and downloading ----------------------------------------

    def candidates(self, item: Item) -> list[Candidate]:
        """Possible YouTube Music sources for a track, best first (for the preview)."""
        try:
            return self._matcher.candidates(item)
        except Exception as exc:  # ytmusicapi raises plain exceptions for network and parsing problems
            raise ProviderError(_search_problem(exc)) from exc

    def search_matches(self, item: Item, query: str) -> list[Candidate]:
        """Recordings for a search typed by hand, or the one recording of a pasted link."""
        link = soundcloud.link_in(query)
        if link:
            return [soundcloud.candidate(item, link)]
        video_id = video_id_in(query)
        if not video_id and _YOUTUBE.match(query.strip()):
            raise ProviderError("This link is not a single video. Open the video itself and copy the link there.")
        try:
            found = self._matcher.search(item, query)
        except Exception as exc:
            if not video_id:
                raise ProviderError(_search_problem(exc)) from exc
            found = []
        # YouTube Music only knows music. Any other video is still there on YouTube itself.
        return found or ([self._video(item, video_id)] if video_id else [])

    def _video(self, item: Item, video_id: str) -> Candidate:
        """Any video on YouTube, as a match. Says why when it cannot be had."""
        video = self._youtube.resolve(f"https://www.youtube.com/watch?v={video_id}").items[0]
        if not video.duration_seconds:
            raise ProviderError("This is a live stream. Only a video that is finished can be downloaded.")
        return Candidate(video_id, video.title, video.artist, "", video.duration_seconds, "youtube",
                         score(item, video.title, [video.artist], video.duration_seconds, "video"))

    def search(self, words: str) -> Resolved:
        """Songs for some words typed on Home. Nothing of this comes from Spotify."""
        try:
            found = self._matcher.songs(words)
        except Exception as exc:
            raise ProviderError(_search_problem(exc)) from exc
        return Resolved("search", words, found)

    def download(
        self,
        item: Item,
        options: DownloadOptions,
        on_progress: Callable[[Progress], None],
        should_stop: Callable[[], bool],
    ) -> Path:
        if item.match_id:
            choices = [item.match_id]  # picked by hand: only that one
        else:
            found = self.candidates(item)
            if not found or found[0].score < MIN_SCORE:
                raise ProviderError(NO_MATCH)
            # The best few that are trusted. If YouTube blocks one (age-restricted, removed,
            # not in this country), the same song is often there again as another recording.
            choices = [c.video_id for c in found if c.score >= MIN_SCORE][:_FALLBACKS]
            _complete(item, found[0])

        path = None
        for number, video_id in enumerate(choices):
            if should_stop():
                raise Stopped()
            # A pasted SoundCloud track is kept as its address; everything else is a YouTube video ID.
            url = video_id if soundcloud.is_track(video_id) else f"https://music.youtube.com/watch?v={video_id}"
            source = Item(provider="youtube", source_id=video_id, url=url, title=item.title)
            try:
                # Spotify downloads are always audio.
                path = self._youtube.download(source, replace(options, mode="audio"), on_progress, should_stop)
                break
            except ProviderError as exc:
                if str(exc) not in VIDEO_BLOCKED or number == len(choices) - 1:
                    raise
                on_progress(Progress(0.0, 0.0, "waiting"))  # the next recording starts from the beginning

        on_progress(Progress(1.0, 0.0, "tagging"))
        try:
            tagging.tag(path, item, tagging.fetch_cover(item.cover_url))
        except tagging.TaggingError as exc:
            # The audio is fine; a tagging problem should not throw the download away.
            raise ProviderError(f"Downloaded, but tagging failed: {exc}") from exc
        return path


def _complete(item: Item, found: Candidate) -> None:
    """A song from a plain list is only names. Its album, length and picture come from the recording."""
    item.album = item.album or found.album
    item.duration_seconds = item.duration_seconds or found.duration_seconds
    item.cover_url = item.cover_url or found.art


def _search_problem(exc: Exception) -> str:
    # A dropped connection or YouTube's limit is said the same way as for a download, so the queue
    # recognises it and waits.
    return known(str(exc)) or f"{SEARCH_FAILED}{exc}"


class _Forbidden(Exception):
    """Spotify answered 403; the caller knows which message fits."""


class _NotFound(Exception):
    """Spotify answered 404; the caller knows which message fits."""
