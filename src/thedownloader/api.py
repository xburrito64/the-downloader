"""The local API the UI talks to.

It only translates between HTTP and the engine: no download logic lives here.
The server listens on 127.0.0.1 only, and every request must carry the session
token, so other programs and web pages on this PC cannot use it.

Built on Starlette directly. FastAPI was measured at 13 MB more memory and
half a second more startup for the same handful of routes.
"""

import asyncio
import base64
import hmac
import json
import os
import re
import subprocess
import threading
import webbrowser
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import asdict, fields, replace
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import APP_NAME, config, covers, naming, songlists, spotify_auth, startup, updater
from .collection import Collection, _is_in
from .hearing import Hearing
from .lyrics import Lyrics
from .mechanic import Trouble
from .providers import soundcloud
from .providers.base import ProviderError, Resolved
from .providers.youtube import LOGIN_SOURCES, test_login
from .player import CannotPlay
from .playlists import NoSuchList, NothingToPlay, Playlists
from .presents import PAPERS, CannotWrap, Presents
from .putaway import NoMusicFolder, PutAway
from .tophone import NoPhone, ToPhone
from .queue import DownloadQueue
from .store import ACTIVE, Store

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_MODES = {"audio", "video"}
_AUDIO_FORMATS = {"original", "mp3"}
_VIDEO_QUALITIES = {"best", "1080p", "720p"}
_MAX_REMEMBERED_LINKS = 20  # previews kept in memory so the UI can queue them by number
_HEARTBEAT_SECONDS = 20
_MAX_BODY_BYTES = 1_000_000
_MAX_LIST_BYTES = 16_000_000  # a song list, packed for the way
_SETTING_TYPES = {f.name: f.type for f in fields(config.Settings)}


_VERSION: dict | None = None


def _version() -> dict:
    """The installed version, read once: it cannot change while the app runs."""
    global _VERSION
    if _VERSION is None:
        try:
            _VERSION = updater.version()
        except updater.UpdateError:
            _VERSION = {"commit": "", "date": "", "git": False, "setup": False}
    return _VERSION


class ApiError(Exception):
    """Ends a request with a status code and a message written for the user."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class EventHub:
    """Passes engine events from the worker threads to every connected UI."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._clients: set[asyncio.Queue] = set()
        self._closed = False

    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, event: dict) -> None:
        """Called from any thread."""
        if self._loop is not None and self._clients:
            self._loop.call_soon_threadsafe(self._deliver, event)

    def _deliver(self, event: dict) -> None:
        for client in self._clients:
            if client.full():
                # A UI that cannot keep up loses progress ticks, never status changes.
                if event.get("type") == "progress":
                    continue
                try:
                    client.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            client.put_nowait(event)

    def subscribe(self) -> asyncio.Queue:
        client: asyncio.Queue = asyncio.Queue(maxsize=500)
        if self._closed:
            client.put_nowait(None)
        else:
            self._clients.add(client)
        return client

    def unsubscribe(self, client: asyncio.Queue) -> None:
        self._clients.discard(client)

    def close(self) -> None:
        """End every event stream. Called from any thread when the app shuts down.

        An open stream would otherwise keep the server waiting and stop it from
        shutting down cleanly.
        """
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._close)

    def _close(self) -> None:
        self._closed = True
        for client in self._clients:
            while not client.empty():
                client.get_nowait()
            client.put_nowait(None)  # None tells the stream to end
        self._clients.clear()


class AppState:
    """Everything the endpoints share."""

    def __init__(self, settings: config.Settings, store: Store, providers: list, token: str,
                 settings_file: Path | None = None, ffmpeg_path: str | None = None,
                 ui_dir: Path | None = None) -> None:
        self.settings = settings
        self.settings_file = settings_file
        self.ffmpeg_path = ffmpeg_path  # used to shrink cover pictures
        self.ui_dir = ui_dir  # the built UI files; None when only the API is wanted
        self.store = store
        self.providers = providers
        self.token = token
        self.hub = EventHub()
        self.queue = DownloadQueue(store, {p.name: p for p in providers}, settings, self._news)
        self.collection = Collection(store, settings, self._news)
        self.queue.collection = self.collection
        self.put_away = PutAway(store, settings, self.collection, self._news)
        self.to_phone = ToPhone(self.collection, self.hub.publish)
        self.playlists = Playlists(self)
        self.presents = Presents(self, self.hub.publish)
        self.lyrics = Lyrics(self, self.hub.publish)
        self.to_phone.lyrics = lambda: self.settings.lyrics
        self.to_phone.covers = lambda: self.settings.folder_covers and self.settings.phone_covers
        self.hearing = Hearing(lambda: self.provider("youtube"), self.hub.publish)
        self.mechanic = None  # keeps the engine new; missing in most tests
        self._resolved: OrderedDict[int, tuple[str, Resolved]] = OrderedDict()
        self._next_resolve_id = 1
        self._lock = threading.Lock()
        self.spotify_login_state = "idle"  # "idle", "waiting", "done" or an error message
        self.spotify_login_stop = threading.Event()
        self.spotify_login_thread: threading.Thread | None = None
        self.open_page = webbrowser.open

    def _news(self, event: dict) -> None:
        """Something happened in the engine: the window hears of it, and the playlist files may need another look."""
        self.hub.publish(event)
        if event["type"] == "library" or (event["type"] == "job" and event["job"]["status"] == "done"):
            self.playlists.write_soon()
            self.lyrics.soon()

    def use_mechanic(self, mechanic) -> None:
        self.mechanic = self.queue.mechanic = mechanic

    def remember(self, provider_name: str, resolved: Resolved) -> int:
        with self._lock:
            resolve_id = self._next_resolve_id
            self._next_resolve_id += 1
            self._resolved[resolve_id] = (provider_name, resolved)
            while len(self._resolved) > _MAX_REMEMBERED_LINKS:
                self._resolved.popitem(last=False)
            return resolve_id

    def recall(self, resolve_id: int) -> tuple[str, Resolved]:
        with self._lock:
            found = self._resolved.get(resolve_id)
        if found is None:
            raise ApiError(404, "This preview is no longer available. Paste the link again.")
        return found

    def folder_of(self, provider: str, resolved: Resolved) -> tuple[str, Path | None]:
        """The folder of a playlist or album: its name in the download folder, and its folder in the music
        folder if it has one. A playlist that got a new name on Spotify stays in the folder it has."""
        if resolved.kind not in ("playlist", "album"):
            return "", None
        known = self.store.playlist(provider, resolved.source_id) if resolved.source_id else None
        if known:
            folder = known["folder"]
        else:
            folder, number = naming.safe_name(resolved.title), 1
            other = self.store.playlist_in(provider, folder)
            while resolved.source_id and other and other["source_id"] != resolved.source_id:
                number += 1  # two playlists with the same name do not share a folder
                folder = f"{naming.safe_name(resolved.title)} ({number})"
                other = self.store.playlist_in(provider, folder)
        return folder, self.collection.home_for(resolved.title, resolved.items, known["home"] if known else "")

    def keep_playlist(self, provider: str, resolved: Resolved, folder: str) -> None:
        self.store.save_playlist(provider, resolved.source_id, resolved.kind, resolved.title, resolved.cover_url,
                                 folder, resolved.items, resolved.left_out)

    def enqueue(self, provider: str, resolved: Resolved, items: list, mode: str, audio_format: str, video_quality: str,
                force: bool | set[str] = False) -> list:
        """Queue songs of a link. Those of a playlist or album go into its folder."""
        group = resolved.title if resolved.kind in ("playlist", "album") else ""
        folder, home = self.folder_of(provider, resolved) if group else ("", None)
        if group and resolved.source_id:
            self.keep_playlist(provider, resolved, folder)
            if provider == "list":
                # From now on it hangs in the tree. What was not picked is not wanted, so it is not new there.
                picked = {item.source_id for item in items}
                self.playlists.load(resolved, [item.source_id for item in resolved.items if item.source_id not in picked])
        return self.queue.add(items, mode, audio_format, video_quality, group, force=force, folder=folder, home=home)

    def provider(self, name: str):
        return next(p for p in self.providers if p.name == name)


# ---- reading values out of a request --------------------------------------

def _is_link(text: str) -> bool:
    """An address, not words to search for: "open.spotify.com/x" is one, "mr. blue sky" or "AC/DC" is none."""
    return bool(re.match(r"(?:[a-z][a-z0-9+.-]*://|www\.|spotify:)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+/", text, re.IGNORECASE)) and " " not in text


def _is_match(value) -> bool:
    """A YouTube video ID, or a SoundCloud track address as the app stores it."""
    return isinstance(value, str) and (bool(_VIDEO_ID.match(value)) or soundcloud.is_track(value))


def _told(added: list) -> dict:
    """What came of queueing songs, for the window."""
    return {
        "queued": sum(1 for entry in added if entry.result == "queued"),
        "copied": sum(1 for entry in added if entry.job.copy_of),
        "skipped": sum(1 for entry in added if entry.result != "queued"),
        "jobs": [{**entry.job.summary(), "result": entry.result} for entry in added],
    }


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _choice(body: dict, key: str, allowed: set[str], default: str) -> str:
    value = body.get(key, default)
    if value not in allowed:
        raise ApiError(422, f"{key} must be one of: {', '.join(sorted(allowed))}.")
    return value


def _query_int(request: Request, key: str, default: int, low: int, high: int) -> int:
    raw = request.query_params.get(key)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(422, f"{key} must be a whole number.") from None
    if not low <= value <= high:
        raise ApiError(422, f"{key} must be between {low} and {high}.")
    return value


def _apply_settings(settings: config.Settings, body: dict) -> None:
    changes = {}
    for key, value in body.items():
        expected = _SETTING_TYPES.get(key)
        if expected is None or value is None:
            continue  # unknown keys are ignored, like in the settings file
        if isinstance(value, bool) != (expected is bool) or not isinstance(value, expected):
            raise ApiError(422, f"{key} has the wrong kind of value.")
        changes[key] = value.strip() if isinstance(value, str) else value

    for key in ("youtube_subdir", "spotify_subdir", "youtube_template", "spotify_template"):
        if key in changes and not changes[key]:
            raise ApiError(422, "A name is needed here.")
    for key in ("youtube_template", "spotify_template"):
        words = set(re.findall(r"\{(\w+)\}", changes.get(key, "{title}")))
        if words - naming.WORDS:
            raise ApiError(422, f"{{{min(words - naming.WORDS)}}} is not a word that can be filled in.")
        if not words & {"title", "id"}:
            raise ApiError(422, "{title} has to be in there, or all songs would get the same name.")
    if "output_dir" in changes and not Path(changes["output_dir"]).is_absolute():
        raise ApiError(422, "The output folder must be a full path, for example C:\\Music.")
    for key in ("youtube_subdir", "spotify_subdir"):
        if key in changes and (Path(changes[key]).is_absolute() or ".." in Path(changes[key]).parts):
            raise ApiError(422, "This has to be the name of a folder, not a place somewhere else.")
    if changes.get("music_dir") or (settings.music_dir and "output_dir" in changes):
        music = Path(changes.get("music_dir", settings.music_dir))
        downloads = Path(changes.get("output_dir", settings.output_dir))
        if not music.is_absolute() or not music.is_dir():
            if "music_dir" in changes:
                raise ApiError(422, "The music folder could not be found.")
        elif music.parent == music:
            raise ApiError(422, "Choose a folder for the music, not a whole drive.")
        elif os.path.normcase(music) == os.path.normcase(downloads) or _is_in(music, downloads):
            raise ApiError(422, "The music folder has to be outside the output folder. Songs that are put away move from "
                                "one to the other.")
    if "mode" in changes and changes["mode"] not in _MODES:
        raise ApiError(422, "mode must be audio or video.")
    if "audio_format" in changes and changes["audio_format"] not in _AUDIO_FORMATS:
        raise ApiError(422, "audio_format must be original or mp3.")
    if "video_quality" in changes and changes["video_quality"] not in _VIDEO_QUALITIES:
        raise ApiError(422, "video_quality must be best, 1080p or 720p.")
    if "max_parallel_downloads" in changes and not 1 <= changes["max_parallel_downloads"] <= 8:
        raise ApiError(422, "max_parallel_downloads must be between 1 and 8.")
    for key in ("ffmpeg_path", "deno_path"):
        if changes.get(key) and not Path(changes[key]).is_file():
            raise ApiError(422, f"{key}: no such file.")
    if "youtube_login" in changes and changes["youtube_login"] not in ("", "file", *LOGIN_SOURCES):
        raise ApiError(422, "youtube_login is not a known choice.")
    if changes.get("youtube_cookies_file") and not Path(changes["youtube_cookies_file"]).is_file():
        raise ApiError(422, "The cookies file could not be found.")
    # Nothing is changed until everything has passed.
    for key, value in changes.items():
        setattr(settings, key, value)


def create_app(state: AppState) -> Starlette:
    def check_access(request: Request) -> None:
        # The Host check stops a web page from reaching this server through a made-up domain name.
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            raise ApiError(403, "Forbidden")
        given = request.headers.get("x-token") or request.query_params.get("token") or ""
        if not hmac.compare_digest(given.encode(), state.token.encode()):
            raise ApiError(401, "Missing or wrong token")

    def route(path: str, method: str, handler, with_body: bool = False, most: int = _MAX_BODY_BYTES) -> Route:
        """Wrap a plain function as a guarded route.

        The handler runs in a worker thread, so slow work (reading a link,
        searching for matches) never blocks other requests or the event stream.
        """
        async def endpoint(request: Request):
            try:
                check_access(request)
                body: dict = {}
                if with_body:
                    raw = await request.body()
                    if len(raw) > most:
                        raise ApiError(413, "The request is too large.")
                    try:
                        body = json.loads(raw or b"{}")
                    except ValueError:
                        raise ApiError(422, "The request is not valid JSON.") from None
                    if not isinstance(body, dict):
                        raise ApiError(422, "The request must be a JSON object.")
                result = await run_in_threadpool(handler, request, body)
            except ApiError as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status)
            except ProviderError as exc:
                return JSONResponse({"detail": str(exc)}, status_code=422)
            except NoSuchList:
                return JSONResponse({"detail": "This playlist is no longer there."}, status_code=404)
            return JSONResponse(result)

        return Route(path, endpoint, methods=[method])

    # ---- status and settings ---------------------------------------------

    def status(_request: Request, _body: dict):
        checks = startup.run_checks(state.settings)
        return {
            "app": APP_NAME,
            "checks": [asdict(check) for check in checks],
            "ready": all(check.ok for check in checks if check.required),
            "spotify_logged_in": spotify_auth.is_logged_in(),
            "spotify_login_state": state.spotify_login_state,
            "spotify_login_ends": spotify_auth.ends_at(),
            "spotify_redirect_uri": spotify_auth.REDIRECT_URI,
            "version": _version(),
            "library_note": state.store.health,
        }

    def get_settings(_request: Request, _body: dict):
        return asdict(state.settings)

    def put_settings(_request: Request, body: dict):
        _apply_settings(state.settings, body)
        config.save(state.settings, state.settings_file)
        state.queue.set_parallel(state.settings.max_parallel_downloads)  # takes effect at once
        if "music_dir" in body or "output_dir" in body:
            state.collection.refresh(force=True)
        if "playlist_files" in body or "folder_covers" in body or "music_dir" in body:
            state.playlists.write_soon()
        if "lyrics" in body or "music_dir" in body:
            state.lyrics.soon()
        if "youtube_login" in body or "youtube_cookies_file" in body:
            state.queue.try_now()  # a login may be just what the queue is waiting for
        return asdict(state.settings)

    # ---- Spotify login ---------------------------------------------------

    def spotify_login(_request: Request, _body: dict):
        if not state.settings.spotify_client_id:
            raise ApiError(422, "Add your Spotify client ID in Settings first.")
        if state.spotify_login_state == "waiting":
            return {"state": "waiting"}
        state.spotify_login_state = "waiting"
        stop = state.spotify_login_stop = threading.Event()

        def run() -> None:
            try:
                spotify_auth.login(state.settings.spotify_client_id, state.open_page, stop)
                state.spotify_login_state = "done"
                state.playlists.look()
            except spotify_auth.Stopped:
                state.spotify_login_state = "idle"
            except spotify_auth.SpotifyAuthError as exc:
                state.spotify_login_state = str(exc)
            state.hub.publish({"type": "spotify", "state": state.spotify_login_state,
                               "logged_in": spotify_auth.is_logged_in()})

        state.spotify_login_thread = threading.Thread(target=run, name="spotify-login", daemon=True)
        state.spotify_login_thread.start()
        return {"state": "waiting"}

    def spotify_login_stop(_request: Request, _body: dict):
        """Stop waiting for the browser, so the login can be started again at once."""
        state.spotify_login_stop.set()
        if state.spotify_login_thread:
            state.spotify_login_thread.join(4)   # its little listener has to be gone before the next one
        return {"state": state.spotify_login_state}

    def spotify_dashboard(_request: Request, _body: dict):
        """Open the page where everybody makes the access of their own."""
        if not state.open_page(spotify_auth.DASHBOARD):
            raise ApiError(500, f"The browser did not open. Type {spotify_auth.DASHBOARD} into it yourself.")
        return {"opened": True}

    def spotify_logout(_request: Request, _body: dict):
        spotify_auth.logout()
        state.spotify_login_state = "idle"
        return {"logged_in": False}

    # ---- reading links ---------------------------------------------------

    def resolve(_request: Request, body: dict):
        link = body.get("link")
        if not isinstance(link, str) or not link.strip() or len(link) > 2000:
            raise ApiError(422, "Paste a link first.")
        link = link.strip()
        provider = next((p for p in state.providers if p.handles(link)), None)
        if provider is None:
            if _is_link(link):
                raise ApiError(422, "This link is not recognised. Supported: YouTube videos and playlists, "
                                    "Spotify tracks, albums and playlists.")
            return preview("search", state.provider("spotify").search(link[:300]))
        return preview(provider.name, provider.resolve(link))

    def the_list(body: dict) -> Resolved:
        """The song list in a request: a file as it is on disk, or text from the clipboard."""
        name, data, text = body.get("name", ""), body.get("data"), body.get("text")
        if not isinstance(name, str) or not isinstance(data if data is not None else text, str):
            raise ApiError(422, "Choose a song list first.")
        try:
            raw = base64.b64decode(data, validate=True) if data is not None else text.encode()
        except ValueError:
            raise ApiError(422, "This file could not be read.") from None
        resolved, sure = songlists.read(name, raw)
        if not sure:
            # "Artist - Title" or the other way round? The first songs that YouTube Music knows tell.
            other, fits = songlists.turned(resolved), [0.0, 0.0]
            for pair in [pair for pair in zip(resolved.items, other.items) if pair[0].artist][:3]:
                try:
                    found = [state.provider("spotify").candidates(item)[:1] for item in pair]
                except ProviderError:
                    break  # no internet: the usual way it is
                fits = [fit + (best[0].score if best else 0.0) for fit, best in zip(fits, found)]
                if abs(fits[0] - fits[1]) > 0.3:
                    break
            resolved = other if fits[1] > fits[0] else resolved
        return resolved

    def read_list(_request: Request, body: dict):
        return preview("list", the_list(body))

    def load_list(_request: Request, body: dict):
        return state.playlists.load(the_list(body))

    def keep_lists(_request: Request, _body: dict):
        if not state.settings.keep_song_lists:
            state.settings.keep_song_lists = True
            config.save(state.settings, state.settings_file)
        state.playlists.keep()
        return state.playlists.kept()

    def show_lists(_request: Request, _body: dict):
        folder = state.playlists.lists_folder  # never from the request
        if not folder.is_dir():
            raise ApiError(404, "There are no song lists yet.")
        subprocess.Popen(["explorer", str(folder)])
        return {"ok": True}

    def preview(source: str, resolved: Resolved) -> dict:
        resolve_id = state.remember(source, resolved)
        mode = state.settings.mode if source == "youtube" else "audio"
        state.collection.refresh()
        folder, home = state.folder_of(source, resolved)
        if folder and resolved.source_id and state.store.playlist(source, resolved.source_id):
            state.keep_playlist(source, resolved, folder)  # its new name, order and songs
        homes = state.queue.homes(source, folder, home)
        items = []
        for index, item in enumerate(resolved.items):
            already, path = state.queue.look_up(item, mode, homes)
            if not already and mode == "audio" and state.collection.on_phone(item):
                already = "on phone"
            items.append({
                "index": index,
                "title": item.title,
                "artist": item.artist,
                "album": item.album,
                "duration_seconds": item.duration_seconds,
                "cover_url": item.cover_url,
                "already": already,
                "where": path.parent.name if path else "",
            })
        return {
            "resolve_id": resolve_id,
            "provider": source,
            "kind": resolved.kind,
            "title": resolved.title,
            "cover_url": resolved.cover_url,
            "count": len(items),
            "items": items,
            "left_out": resolved.left_out,
            "folder": folder if homes else "",
            "home": home.name if home and homes else "",
        }

    def candidates(request: Request, _body: dict):
        provider_name, resolved = state.recall(request.path_params["resolve_id"])
        index = request.path_params["index"]
        if provider_name == "youtube":
            raise ApiError(422, "Only songs that are looked for by name have matches to choose from.")
        if not 0 <= index < len(resolved.items):
            raise ApiError(404, "No such item.")
        found = state.provider("spotify").candidates(resolved.items[index])
        return [asdict(candidate) for candidate in found]

    # ---- queue -----------------------------------------------------------

    def add_to_queue(_request: Request, body: dict):
        resolve_id = body.get("resolve_id")
        if not _is_int(resolve_id):
            raise ApiError(422, "resolve_id is missing.")
        mode = _choice(body, "mode", _MODES, "audio")
        audio_format = _choice(body, "audio_format", _AUDIO_FORMATS, "original")
        video_quality = _choice(body, "video_quality", _VIDEO_QUALITIES, "best")
        force = body.get("force", False)
        if not isinstance(force, bool) and not (isinstance(force, list) and all(_is_int(i) for i in force)):
            raise ApiError(422, "force must be true, false or a list of items.")

        provider_name, resolved = state.recall(resolve_id)
        total = len(resolved.items)
        indexes = body.get("indexes")  # missing means every item of the link
        if indexes is None:
            indexes = list(range(total))
        elif not isinstance(indexes, list) or any(not _is_int(i) or not 0 <= i < total for i in indexes):
            raise ApiError(422, "The selection contains an item that does not exist.")

        raw_matches = body.get("matches", {})  # item number -> chosen YouTube video ID
        if not isinstance(raw_matches, dict):
            raise ApiError(422, "A chosen match is not valid.")
        matches: dict[int, str] = {}
        for key, video_id in raw_matches.items():
            if not str(key).isdigit() or not 0 <= int(key) < total or not _is_match(video_id):
                raise ApiError(422, "A chosen match is not valid.")
            matches[int(key)] = video_id

        items = [replace(resolved.items[i], match_id=matches.get(i, resolved.items[i].match_id)) for i in dict.fromkeys(indexes)]
        if isinstance(force, list):  # these again, although they are there; the others only if they are missing
            force = {resolved.items[i].source_id for i in force if 0 <= i < total}
        added = state.enqueue(provider_name, resolved, items, mode, audio_format, video_quality, force)

        # Remember the last choice for next time.
        if (state.settings.mode, state.settings.audio_format, state.settings.video_quality) != (mode, audio_format, video_quality):
            state.settings.mode, state.settings.audio_format, state.settings.video_quality = mode, audio_format, video_quality
            config.save(state.settings, state.settings_file)
        return _told(added)

    # ---- my playlists ----------------------------------------------------

    def my_playlists(_request: Request, _body: dict):
        return state.playlists.overview()

    def playlist_details(request: Request, _body: dict):
        return state.playlists.details(request.query_params.get("id", ""))

    def playlists_look(_request: Request, body: dict):
        """quiet: nobody asked for it, so only when the last look is a while ago."""
        return {"started": state.playlists.freshen() if body.get("quiet") else state.playlists.look()}

    def playlists_get(_request: Request, body: dict):
        """Queue what is new in some playlists. "songs" names some of one playlist's songs."""
        chosen, songs = body.get("ids"), body.get("songs")
        if not isinstance(chosen, list) or not all(isinstance(entry, str) for entry in chosen) or len(chosen) > 1000:
            raise ApiError(422, "Choose a playlist.")
        if songs is not None and (len(chosen) != 1 or not isinstance(songs, list) or not all(isinstance(song, str) for song in songs)):
            raise ApiError(422, "The selection is not valid.")
        return _told([entry for list_id in chosen for entry in state.playlists.get(list_id, songs)])

    def playlists_hang(_request: Request, body: dict):
        if not isinstance(body.get("id"), str) or not isinstance(body.get("up"), bool):
            raise ApiError(422, "Choose a playlist.")
        state.playlists.hang(body["id"], body["up"])
        return {"ok": True}

    def playlist_play(_request: Request, body: dict):
        if not isinstance(body.get("id"), str):
            raise ApiError(422, "Choose a playlist.")
        try:
            return {"songs": state.playlists.play(body["id"])}
        except (NothingToPlay, CannotPlay) as exc:
            raise ApiError(422, str(exc)) from None

    def playlist_show(_request: Request, body: dict):
        folder = state.playlists.folder(str(body.get("id", "")))  # found by the playlist, never taken from the request
        if folder is None:
            raise ApiError(404, "This playlist has no folder on this PC yet.")
        subprocess.Popen(["explorer", str(folder)])
        return {"ok": True}

    def present_look(request: Request, _body: dict):
        return state.presents.look(request.query_params.get("id", ""))

    def presents_given(_request: Request, _body: dict):
        return {"presents": state.presents.given(), "now": state.presents.now}

    def present_wrap(_request: Request, body: dict):
        words = [body.get(name, "") for name in ("to", "from", "message")]
        if not isinstance(body.get("id"), str) or not all(isinstance(word, str) for word in words):
            raise ApiError(422, "Choose a playlist.")
        to, sender, message = (" ".join(words[0].split()), " ".join(words[1].split()), words[2].strip())
        if len(to) > 40 or len(sender) > 40 or len(message) > 1000:
            raise ApiError(422, "That is too long for the card.")
        paper, kind = _choice(body, "paper", set(PAPERS), PAPERS[0]), _choice(body, "format", {"mp3", "original"}, "mp3")
        try:
            return state.presents.wrap(body["id"], to, sender, message, paper, kind == "mp3")
        except CannotWrap as exc:
            raise ApiError(422, str(exc)) from None

    def present_stop(_request: Request, _body: dict):
        state.presents.stop()
        return {"ok": True}

    def present_open(_request: Request, body: dict):
        what = _choice(body, "what", {"folder", "page", "list"}, "folder")
        try:
            state.presents.open(str(body.get("folder", "")), what)
        except CannotWrap as exc:
            raise ApiError(404, str(exc)) from None
        except OSError:
            raise ApiError(422, "Windows could not open it.") from None
        return {"ok": True}

    def playlist_on_phone(request: Request, _body: dict):
        return state.playlists.on_phone(request.query_params.get("id", ""))

    def playlist_to_phone(_request: Request, body: dict):
        if not isinstance(body.get("id"), str) or not isinstance(body.get("phone"), str):
            raise ApiError(422, "Choose what to send.")
        try:
            state.playlists.to_phone(body["id"], body["phone"])
        except NoPhone as exc:
            raise ApiError(422, str(exc)) from None
        return state.to_phone.now

    def playlists_add(_request: Request, body: dict):
        link = body.get("link")
        if not isinstance(link, str) or not link.strip() or len(link) > 2000:
            raise ApiError(422, "Paste a link first.")
        return state.playlists.add(link.strip(), _choice(body, "mode", _MODES, "audio"))

    def get_lyrics(_request: Request, _body: dict):
        return state.lyrics.count()

    def get_queue(_request: Request, _body: dict):
        return [job.summary() for job in state.store.list(ACTIVE, limit=5000)]

    def get_pace(_request: Request, _body: dict):
        return state.queue.pace()

    def try_now(_request: Request, _body: dict):
        state.queue.try_now()
        return state.queue.pace()

    def pause_all(_request: Request, _body: dict):
        state.queue.pause_all()
        return {"ok": True}

    def cancel_all(_request: Request, _body: dict):
        return {"cancelled": state.queue.cancel_all()}

    def resume_all(_request: Request, _body: dict):
        state.queue.resume_all()
        return {"ok": True}

    def job_action(request: Request, _body: dict):
        job_id = request.path_params["job_id"]
        action = request.path_params["action"]
        job = state.store.get(job_id)
        if job is None:
            raise ApiError(404, "No such download.")
        if action == "reveal":
            # The path comes from the history or the music folder, never from the request.
            path = state.queue.file_of(job)
            if path is None:
                raise ApiError(404, "The file is no longer there.")
            subprocess.Popen(["explorer", "/select,", str(path)])
            return {"ok": True}
        if action == "again":
            if not state.queue.again(job_id):
                raise ApiError(422, "This song is still there.")
            return state.store.get(job_id).summary()
        actions = {"pause": state.queue.pause, "resume": state.queue.resume,
                   "cancel": state.queue.cancel, "retry": state.queue.retry}
        if action not in actions:
            raise ApiError(404, "Unknown action.")
        actions[action](job_id)
        return state.store.get(job_id).summary()

    def _with_place(job) -> dict:
        """A Library entry, with where its file is now: "" where it was saved, "moved", "phone", "gone",
        or "away" when that cannot be said because its drive is not there."""
        entry = {**job.summary(), "where": "", "where_name": ""}
        if job.status != "done" or (job.file_path and Path(job.file_path).is_file()):
            return entry
        path = state.queue.file_of(job)
        if path is not None:
            return {**entry, "where": "moved", "where_name": path.parent.name}
        phone = state.collection.on_phone(job.item) if job.mode == "audio" else None
        if phone is not None:
            return {**entry, "where": "phone"}
        if state.collection.reading:
            return entry  # too early to say; the window asks again when everything is read
        drives = [Path(job.file_path).anchor, *([state.settings.music_dir] if state.settings.music_dir else [])]
        return {**entry, "where": "gone" if all(Path(drive).is_dir() for drive in drives) else "away"}

    def _gone() -> list[dict]:
        state.collection.refresh()
        jobs = state.store.list(("done",), limit=100_000, newest_first=True)
        return [entry for entry in map(_with_place, jobs) if entry["where"] == "gone"]

    # ---- putting away ----------------------------------------------------

    def put_away_waiting(_request: Request, _body: dict):
        groups = [{key: group[key] for key in ("id", "title", "to", "new", "count", "stuck", "becomes")} for group in state.put_away.waiting()]
        return {"music": state.settings.music_dir, "groups": groups, "count": sum(group["count"] for group in groups),
                "undo": state.put_away.can_undo}

    def put_away_go(_request: Request, body: dict):
        chosen = body.get("folders")
        if not isinstance(chosen, list) or not all(isinstance(folder, str) for folder in chosen):
            raise ApiError(422, "Choose what to put away.")
        try:
            return state.put_away.go(chosen)  # only folders it lists itself; anything else is ignored
        except NoMusicFolder as exc:
            raise ApiError(422, str(exc)) from None

    def put_away_undo(_request: Request, _body: dict):
        return state.put_away.undo()

    # ---- to the phone ----------------------------------------------------

    def phone_missing(request: Request, _body: dict):
        phones = state.to_phone.phones() if state.settings.music_dir else {}
        wanted = request.query_params.get("phone", "")
        name = wanted if wanted in phones else next(iter(phones), "")
        shelves = state.to_phone.missing(phones[name]) if name else []
        return {"phones": list(phones), "phone": name, "now": state.to_phone.now,
                "shelves": [{key: shelf[key] for key in ("title", "to", "new", "count", "there", "cloud", "late", "becomes", "order", "words", "cover")} for shelf in shelves],
                # Folders the phone does not have are most likely not wanted there, so they do not count as waiting.
                "count": sum(shelf["count"] for shelf in shelves if not shelf["new"]),
                "late": sum(shelf["late"] for shelf in shelves)}

    def phone_send(_request: Request, body: dict):
        chosen, phone = body.get("folders"), body.get("phone")
        if not isinstance(phone, str) or not isinstance(chosen, list) or not all(isinstance(folder, str) for folder in chosen):
            raise ApiError(422, "Choose what to send.")
        try:
            state.to_phone.send(phone, chosen)  # only folders it lists itself; anything else is ignored
        except (NoPhone, NoMusicFolder) as exc:
            raise ApiError(422, str(exc)) from None
        return state.to_phone.now

    def phone_stop(_request: Request, _body: dict):
        state.to_phone.stop()
        return state.to_phone.now

    def job_matches(request: Request, _body: dict):
        """Other YouTube Music recordings for a Spotify song in the queue or the history."""
        job = state.store.get(request.path_params["job_id"])
        if job is None:
            raise ApiError(404, "No such download.")
        if job.item.provider != "spotify":
            raise ApiError(422, "Only Spotify songs have matches to choose from.")
        query = request.query_params.get("q", "").strip()[:300]  # typed by hand in Other match
        spotify = state.provider("spotify")
        found = spotify.search_matches(job.item, query) if query else spotify.candidates(job.item)
        return [{**asdict(c), "chosen": c.video_id == job.item.match_id} for c in found]

    def job_rematch(request: Request, body: dict):
        video_id = body.get("video_id")
        if not _is_match(video_id):
            raise ApiError(422, "A chosen match is not valid.")
        if not state.queue.rematch(request.path_params["job_id"], video_id):
            raise ApiError(422, "Only a finished or failed Spotify song can get another match.")
        return state.store.get(request.path_params["job_id"]).summary()

    def hear(_request: Request, body: dict):
        """Fetch a possible match, to hear it in the window before picking it."""
        video_id = body.get("video_id")
        if not _is_match(video_id):
            raise ApiError(422, "Not a valid video.")
        url = video_id if soundcloud.is_track(video_id) else f"https://music.youtube.com/watch?v={video_id}"
        return {"ready": state.hearing.get(video_id, url)}

    def hear_no_more(_request: Request, _body: dict):
        state.hearing.close()
        return {"ok": True}

    async def sound(request: Request):
        try:
            check_access(request)
        except ApiError as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status)
        found = state.hearing.file(request.query_params.get("id", ""))  # only what was fetched to be heard
        if found is None:
            return Response(status_code=404)
        return FileResponse(found[0], media_type=found[1], headers={"Cache-Control": "no-store"})

    def listen(_request: Request, body: dict):
        """Open a YouTube Music recording or a SoundCloud track in the browser, to see it too."""
        video_id = body.get("video_id")
        if not _is_match(video_id):
            raise ApiError(422, "Not a valid video.")
        # A YouTube address is built here from a checked ID. A SoundCloud address passed the strict
        # soundcloud.com/<artist>/<track> check, so it cannot lead anywhere else.
        place = "www" if body.get("kind") == "youtube" else "music"  # YouTube Music does not play what is no music
        webbrowser.open(video_id if soundcloud.is_track(video_id) else f"https://{place}.youtube.com/watch?v={video_id}")
        return {"ok": True}

    # ---- the engine --------------------------------------------------------

    def get_engine(_request: Request, _body: dict):
        if state.mechanic is None:
            raise ApiError(404, "This copy does not renew its engine.")
        return state.mechanic.report()

    def engine_action(request: Request, _body: dict):
        """"look" for a newer engine now, or go "back" to the one before. Answers with a sentence."""
        if state.mechanic is None:
            raise ApiError(404, "This copy does not renew its engine.")
        action = request.path_params["action"]
        if action not in ("look", "back"):
            raise ApiError(404, "Unknown action.")
        try:
            said = state.mechanic.look(asked=True) if action == "look" else state.mechanic.back()
        except Trouble as exc:
            raise ApiError(422, str(exc)) from None
        return {"said": said, **state.mechanic.report()}

    def update_check(_request: Request, _body: dict):
        try:
            return updater.check()
        except updater.UpdateError as exc:
            raise ApiError(422, str(exc)) from None

    def update_start(_request: Request, _body: dict):
        """Starts the updater in its own window. The UI closes the app right after this answer."""
        try:
            updater.start_update(os.getpid())
        except updater.UpdateError as exc:
            raise ApiError(422, str(exc)) from None
        return {"ok": True}

    def youtube_login_test(_request: Request, _body: dict):
        ok, message = test_login(state.provider("youtube"))
        return {"ok": ok, "message": message}

    # ---- history ---------------------------------------------------------

    def history(request: Request, _body: dict):
        search = request.query_params.get("search", "").strip()
        if len(search) > 200:
            raise ApiError(422, "The search text is too long.")
        limit = _query_int(request, "limit", 60, 1, 500)
        offset = _query_int(request, "offset", 0, 0, 10_000_000)
        only = request.query_params.get("only")
        if only == "gone":
            words = search.casefold()
            return [entry for entry in _gone() if words in f"{entry['title']}\n{entry['artist']}\n{entry['group']}".casefold()
                    ][offset:offset + limit]
        state.collection.refresh()
        statuses = ("failed",) if only == "failed" else ("done", "failed")
        jobs = state.store.list(statuses, search=search, limit=limit, offset=offset, newest_first=True)
        return [_with_place(job) for job in jobs]

    def failed_count(_request: Request, _body: dict):
        """How many downloads in the Library didn't download, and how many files are gone, for the notices at its top."""
        return {"count": state.store.count(("failed",)), "gone": len(_gone())}

    def forget(request: Request, _body: dict):
        """Remove an entry from the history. The downloaded file is not touched."""
        job = state.store.get(request.path_params["job_id"])
        if job is None:
            raise ApiError(404, "No such entry.")
        if job.status in ACTIVE:
            raise ApiError(422, "Cancel the download first.")
        state.store.delete(job.id)
        return {"ok": True}

    # ---- live events -----------------------------------------------------

    async def events(request: Request):
        try:
            check_access(request)
        except ApiError as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status)
        client = state.hub.subscribe()

        async def stream():
            try:
                yield ": connected\n\n"
                while True:
                    try:
                        event = await asyncio.wait_for(client.get(), timeout=_HEARTBEAT_SECONDS)
                    except TimeoutError:
                        # A comment line keeps the connection open; it costs nothing and the UI ignores it.
                        if await request.is_disconnected():
                            return
                        yield ": ping\n\n"
                        continue
                    if event is None:  # the app is shutting down
                        return
                    yield f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
            finally:
                state.hub.unsubscribe(client)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ---- cover pictures and the UI's own files ---------------------------

    async def cover(request: Request):
        try:
            check_access(request)
        except ApiError as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status)
        path = await run_in_threadpool(covers.thumbnail, request.query_params.get("u", ""), state.ffmpeg_path,
                                         request.query_params.get("shape") == "wide")
        if path is None:
            return Response(status_code=404)
        # A cover never changes, so the window may keep it and never ask again.
        return FileResponse(path, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=31536000, immutable"})

    async def index(_request: Request):
        # The page itself holds no secrets: the token arrives separately, in the window's address.
        # The policy line forbids the page from loading or contacting anything outside this app.
        policy = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                  "font-src 'self'; media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
        return FileResponse(state.ui_dir / "index.html", media_type="text/html",
                            headers={"Cache-Control": "no-cache", "Content-Security-Policy": policy,
                                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        state.hub.attach(asyncio.get_running_loop())
        state.queue.start()
        state.collection.start()
        state.playlists.start()
        state.lyrics.soon()
        if state.mechanic is not None:
            state.mechanic.start()
        yield
        if state.mechanic is not None:
            state.mechanic.close()
        state.hearing.close()
        state.lyrics.close()
        state.presents.close()
        state.playlists.close()
        state.to_phone.close()
        state.collection.close()
        # Running downloads go back to the queue and continue at the next start.
        await run_in_threadpool(state.queue.close)

    routes = [
        route("/api/status", "GET", status),
        route("/api/settings", "GET", get_settings),
        route("/api/settings", "PUT", put_settings, with_body=True),
        route("/api/spotify/login", "POST", spotify_login),
        route("/api/spotify/logout", "POST", spotify_logout),
        route("/api/spotify/stop", "POST", spotify_login_stop),
        route("/api/spotify/dashboard", "POST", spotify_dashboard),
        route("/api/resolve", "POST", resolve, with_body=True),
        route("/api/resolve/{resolve_id:int}/items/{index:int}/candidates", "GET", candidates),
        route("/api/queue", "POST", add_to_queue, with_body=True),
        route("/api/queue", "GET", get_queue),
        route("/api/lyrics", "GET", get_lyrics),
        route("/api/queue/pace", "GET", get_pace),
        route("/api/queue/try-now", "POST", try_now),
        route("/api/queue/pause-all", "POST", pause_all),
        route("/api/queue/resume-all", "POST", resume_all),
        route("/api/queue/cancel-all", "POST", cancel_all),
        route("/api/jobs/{job_id:int}/matches", "GET", job_matches),
        route("/api/jobs/{job_id:int}/rematch", "POST", job_rematch, with_body=True),  # before the general one below
        route("/api/jobs/{job_id:int}/{action}", "POST", job_action),
        route("/api/listen", "POST", listen, with_body=True),
        route("/api/hear", "POST", hear, with_body=True),
        route("/api/hear/stop", "POST", hear_no_more),
        Route("/api/hear/sound", sound, methods=["GET"]),
        route("/api/playlists", "GET", my_playlists),
        route("/api/playlists/one", "GET", playlist_details),
        route("/api/playlists/phone", "GET", playlist_on_phone),
        route("/api/playlists/play", "POST", playlist_play, with_body=True),
        route("/api/playlists/show", "POST", playlist_show, with_body=True),
        route("/api/present", "GET", present_look),
        route("/api/present", "POST", present_wrap, with_body=True),
        route("/api/present/stop", "POST", present_stop),
        route("/api/present/open", "POST", present_open, with_body=True),
        route("/api/presents", "GET", presents_given),
        route("/api/playlists/phone", "POST", playlist_to_phone, with_body=True),
        route("/api/playlists/look", "POST", playlists_look, with_body=True),
        route("/api/playlists/get", "POST", playlists_get, with_body=True),
        route("/api/playlists/hang", "POST", playlists_hang, with_body=True),
        route("/api/song-lists/read", "POST", read_list, with_body=True, most=_MAX_LIST_BYTES),
        route("/api/song-lists/load", "POST", load_list, with_body=True, most=_MAX_LIST_BYTES),
        route("/api/song-lists/keep", "POST", keep_lists),
        route("/api/song-lists/show", "POST", show_lists),
        route("/api/playlists/add", "POST", playlists_add, with_body=True),
        route("/api/put-away", "GET", put_away_waiting),
        route("/api/put-away", "POST", put_away_go, with_body=True),
        route("/api/put-away/undo", "POST", put_away_undo),
        route("/api/to-phone", "GET", phone_missing),
        route("/api/to-phone", "POST", phone_send, with_body=True),
        route("/api/to-phone/stop", "POST", phone_stop),
        route("/api/engine", "GET", get_engine),
        route("/api/engine/{action}", "POST", engine_action),
        route("/api/update", "GET", update_check),
        route("/api/youtube-login/test", "POST", youtube_login_test),
        route("/api/update", "POST", update_start),
        route("/api/history", "GET", history),
        route("/api/history/failed", "GET", failed_count),
        route("/api/history/{job_id:int}", "DELETE", forget),
        Route("/api/events", events, methods=["GET"]),
        Route("/api/cover", cover, methods=["GET"]),
    ]
    if state.ui_dir is not None and (state.ui_dir / "index.html").is_file():
        routes.append(Route("/", index, methods=["GET"]))
        routes.append(Mount("/assets", StaticFiles(directory=state.ui_dir / "assets")))
    return Starlette(routes=routes, lifespan=lifespan)
