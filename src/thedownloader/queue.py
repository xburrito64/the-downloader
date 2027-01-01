"""The download queue: a few worker threads that take jobs from the store.

Threads are used because yt-dlp and ffmpeg block while they work. The workers
sleep without using any CPU when the queue is empty.
"""

import glob
import os
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from . import naming, pacing, tagging
from .collection import UNFINISHED as _NEW
from .collection import _is_in, is_folder_of
from .config import Settings
from .errors import CONNECTION, LOGIN_UNREADABLE, NO_MATCH, REMOVED, SEARCH_FAILED, SIGN_IN, SLOW_DOWN, explain, suspicious
from .providers import soundcloud
from .providers.base import DownloadOptions, Item, Progress, ProviderError, Stopped
from .store import ACTIVE, Job, Store

Listener = Callable[[dict], None]

_BLOCKS = {SLOW_DOWN: "slow", SIGN_IN: "signin"}  # YouTube refuses this connection, whatever the video
# Asking again three seconds later cannot help with these; it would only be one more request.
_NO_SECOND_TRY = {*_BLOCKS, LOGIN_UNREADABLE, NO_MATCH}


class _Offline(ProviderError):
    """The connection dropped and YouTube cannot be reached at all."""


@dataclass
class Added:
    job: Job
    result: str  # "queued", "already downloaded" or "already in queue"


class DownloadQueue:
    trust_engine = 600.0  # seconds after a check in which further failures are ordinary ones
    retry_delay = 3.0  # seconds to wait before the one automatic second attempt

    def __init__(self, store: Store, providers: dict, settings: Settings, listener: Listener | None = None) -> None:
        self._store = store
        self._providers = providers
        self._settings = settings
        self._listener = listener
        self._wake = threading.Condition()
        self._closing = False
        self._threads: list[threading.Thread] = []
        self._workers: dict[int, threading.Thread] = {}  # worker number -> its thread
        self._limit = 1
        self._started = False
        # For each running job: why it should stop ("" = keep going).
        self._stop_reason: dict[int, str] = {}
        self._running = 0
        self._pace = pacing.Pace(settings)
        self._last_pace: dict = {}
        self._before: dict[int, tuple[str, float]] = {}  # song getting another match -> its old match and date
        self.online = pacing.online  # replaced in the tests
        self.collection = None  # set by the app: knows songs that were moved elsewhere (collection.py)
        self.mechanic = None  # set by the app: checks and repairs the engine (mechanic.py)
        self._cleared: set[int] = set()  # jobs whose failure was looked into: the engine was fine
        self._engine_fine = 0.0  # when the engine was last found to be fine
        self._gone_in_a_row = 0  # "no longer available", with nothing getting through in between

    # ---- events ----------------------------------------------------------

    def _emit(self, event: dict) -> None:
        if self._listener is None:
            return
        try:
            self._listener(event)
        except Exception:
            pass  # a problem in the UI must never stop a download

    def _emit_job(self, job: Job | None) -> None:
        if job is not None:
            self._emit({"type": "job", "job": job.summary()})

    def pace(self) -> dict:
        """Whether the queue is waiting for something, and roughly how long everything will take."""
        now = time.time()
        with self._wake:
            waiting, running = self._store.count_downloads(), self._running
            if not waiting and not running:
                return {"type": "pace", "hold": "", "until": 0, "easy": False, "seconds_left": 0}
            hold = self._pace.hold if waiting else ""
            return {
                "type": "pace",
                "hold": hold,
                "until": self._pace.until if hold in ("slow", "signin", "broken") else 0,
                "easy": bool(waiting) and self._pace.easy(now),
                "seconds_left": self._pace.seconds_left(waiting, running, self._limit, now),
            }

    def _tell_pace(self) -> None:
        state = self.pace()
        if state != self._last_pace:
            self._last_pace = state
            self._emit(state)

    # ---- adding ----------------------------------------------------------

    def _target_for(self, item: Item, group_folder: str = "") -> str:
        template = self._settings.spotify_template if item.provider == "spotify" else self._settings.youtube_template
        folder = self._settings.output_path(item.provider)
        if group_folder:
            folder = folder / group_folder  # a playlist or album gets a folder of its own
        target = folder / naming.render(template, item)
        # Two different items can produce the same name (two videos both called "Intro").
        # The second one gets its ID added so it cannot be mistaken for the first.
        if self._store.target_used_by_other(str(target), item.provider, item.source_id):
            target = target.with_name(f"{target.name} [{naming.safe_name(item.source_id)}]")
        return str(target)

    def where(self, item: Item, mode: str) -> list[Path]:
        """Every file of this song on this PC, wherever it was moved to."""
        paths = [path for path in self._store.saved_files(item.provider, item.source_id, mode) if os.path.isfile(path)]
        if self.collection is not None and mode == "audio":
            paths += [song.path for song in self.collection.find(item)]
        return [Path(path) for path in {os.path.normcase(path): path for path in reversed(paths)}.values()][::-1]

    def file_of(self, job: Job) -> Path | None:
        """Where a finished job's file is now, also after it was moved. A song can be in several playlists'
        folders: then the one of the playlist this job belongs to."""
        if job.file_path and os.path.isfile(job.file_path):
            return Path(job.file_path)
        paths = self.where(job.item, job.mode)
        own = [path for path in paths if job.group_title and is_folder_of(path.parent.name, job.group_title)]
        return next(iter(own or paths), None)

    def look_up(self, item: Item, mode: str, homes: list[Path] | None) -> tuple[str, Path | None]:
        """What is known about a song: "in queue", "downloaded", "elsewhere" or "", and its file.

        homes: the folders of the playlist it belongs to. Whole folders get copied to other places, so
        each playlist's folder is to be complete: a song that is only in another one is "elsewhere".
        None: it belongs to no playlist, and having it anywhere is enough. So it is for videos, which are large."""
        if mode != "audio":
            homes = None
        for job in self._store.active_for(item.provider, item.source_id, mode):
            if homes is None or any(_is_in(job.target, home) for home in homes):
                return "in queue", None
        paths = self.where(item, mode)
        here = paths if homes is None else [path for path in paths if any(_is_in(path, home) for home in homes)]
        if here:
            return "downloaded", here[0]
        return ("elsewhere", paths[0]) if paths else ("", None)

    def homes(self, provider: str, folder: str, home: Path | None = None) -> list[Path] | None:
        """The folders that count as a playlist's own: in the download folder and in the music folder."""
        if not folder or not self._settings.playlist_folders:
            return None
        return [self._settings.output_path(provider) / folder, *([home] if home else [])]

    def add(self, items: list[Item], mode: str, audio_format: str, video_quality: str, group_title: str = "",
            force: bool | set[str] = False, folder: str = "", home: Path | None = None) -> list[Added]:
        """Queue items. Anything already downloaded or already waiting is skipped unless force is set (for
        all, or for the source IDs in it). A song that is there in another playlist's folder is copied.
        folder: the playlist's folder, when it is not simply its name. home: its folder in the music folder."""
        results: list[Added] = []
        folder = (folder or naming.safe_name(group_title)) if group_title and self._settings.playlist_folders else ""
        for item in items:
            # Spotify is audio only, so the video setting must not create a second copy.
            item_mode = "audio" if item.provider == "spotify" else mode
            again = force if isinstance(force, bool) else item.source_id in force
            target, copy_of = "", ""
            if not again:
                # Only files that are really still there count. A deleted one can be downloaded again.
                state, path = self.look_up(item, item_mode, self.homes(item.provider, folder, home))
                if state == "in queue":
                    results.append(Added(self._store.find(item.provider, item.source_id, item_mode, ACTIVE), "already in queue"))
                    continue
                if state == "downloaded":
                    job = self._store.add(item, item_mode, audio_format, video_quality, os.path.splitext(path)[0], group_title,
                                          status="skipped", file_path=str(path))
                    results.append(Added(job, "already downloaded"))
                    self._emit_job(job)
                    continue
                target = self._target_for(item, folder)
                if state == "elsewhere" and not item.match_id:
                    copy_of = next((str(path) for path in self.where(item, item_mode)
                                    if (path.suffix.lower() == ".mp3") == (audio_format == "mp3")), "")
                    if copy_of and os.path.exists(target + Path(copy_of).suffix):  # something else has this name
                        target = f"{target} [{naming.safe_name(item.source_id)}]"
            # "Get it again": the file that is there stays until the new one is complete (see _run).
            there = self._store.find(item.provider, item.source_id, item_mode, ("done",)) if again else None
            old_file = there.file_path if there and there.file_path and Path(there.file_path).is_file() else ""
            job = self._store.add(item, item_mode, audio_format, video_quality, target or self._target_for(item, folder),
                                  group_title, file_path=old_file, copy_of=copy_of)
            results.append(Added(job, "queued"))
            self._emit_job(job)
        with self._wake:
            self._wake.notify_all()
        self._tell_pace()
        return results

    # ---- controls --------------------------------------------------------

    def try_now(self) -> None:
        """Stop waiting for YouTube or the internet and try again at once."""
        with self._wake:
            self._pace.try_now()
            self._wake.notify_all()
        self._tell_pace()

    def pause(self, job_id: int) -> None:
        """Stop a download but keep the partial file, so it can continue later."""
        self._pause(job_id)
        self._settle()

    def _settle(self) -> None:
        """After something was taken out of the queue: with nothing left to wait for, a hold ends."""
        with self._wake:
            if self._running == 0 and self._store.count(("queued",)) == 0:
                if self._pace.hold != "repair":  # that ends by itself
                    self._pace.reset()
        self._tell_pace()

    def _pause(self, job_id: int) -> None:
        with self._wake:
            if job_id in self._stop_reason:
                self._stop_reason[job_id] = "paused"
                return
        self._emit_job(self._store.set_status(job_id, "paused", only_if=("queued",)))

    def resume(self, job_id: int) -> None:
        self._requeue(job_id, ("paused",))
        self._tell_pace()

    def retry(self, job_id: int) -> None:
        self._requeue(job_id, ("failed", "cancelled"))
        self._tell_pace()

    REMATCHABLE = ("failed", "cancelled", "done")

    def rematch(self, job_id: int, video_id: str) -> bool:
        """Download a Spotify song again from a YouTube Music recording picked by hand.

        A finished song's file is the wrong recording, but it stays until the new one is
        complete. If the new one does not arrive, the song is still there (see _run).
        """
        job = self._store.get(job_id)
        if job is None or job.item.provider != "spotify" or job.status not in self.REMATCHABLE:
            return False
        if job.status == "done":
            if not os.path.isfile(job.file_path):
                # Moved by hand since. The wrong recording is replaced where it is now, not where it was.
                moved = self.file_of(job)
                if moved:
                    self._store.move_files([(job.file_path, str(moved))])
            self._before[job_id] = (job.item.match_id, job.finished_at)
        self._store.set_item(job_id, replace(job.item, match_id=video_id))
        self._requeue(job_id, self.REMATCHABLE)
        self._tell_pace()
        return True

    def again(self, job_id: int) -> bool:
        """Get a song once more whose file is gone, from the same recording."""
        job = self._store.get(job_id)
        if job is None or job.status != "done" or self.where(job.item, job.mode):
            return False
        self._store.set_copy(job_id, "")
        self._store.set_status(job_id, "queued", file_path="", only_if=("done",))
        self._emit_job(self._store.get(job_id))
        with self._wake:
            self._wake.notify_all()
        self._tell_pace()
        return True

    def _requeue(self, job_id: int, only_if: tuple[str, ...]) -> None:
        job = self._store.set_status(job_id, "queued", only_if=only_if)
        self._emit_job(job)
        if job is not None:
            with self._wake:
                self._wake.notify_all()

    def cancel(self, job_id: int) -> None:
        """Stop a download and delete its partial file."""
        self._cancel(job_id)
        self._settle()

    def _cancel(self, job_id: int) -> None:
        with self._wake:
            if job_id in self._stop_reason:
                self._stop_reason[job_id] = "cancelled"
                return
        job = self._store.set_status(job_id, "cancelled", only_if=("queued", "paused"))
        if job is not None:
            self._end_cancelled(job)

    def cancel_all(self) -> int:
        """Stop everything that is waiting, running or paused. Finished downloads are not touched."""
        jobs = self._store.list(ACTIVE, limit=100_000)
        for job in jobs:
            self._cancel(job.id)
        self._settle()
        return len(jobs)

    def pause_all(self) -> int:
        jobs = self._store.list(("queued", "running"), limit=100_000)
        for job in jobs:
            self._pause(job.id)
        self._settle()
        return len(jobs)

    def resume_all(self) -> None:
        for job in self._store.list(("paused",), limit=100_000):
            self._requeue(job.id, ("paused",))
        self._tell_pace()

    # ---- running ---------------------------------------------------------

    def start(self) -> None:
        if self._threads:
            return
        self._closing = False
        self._started = True
        self._store.requeue_interrupted()
        self._pace.seed(self._store.finished_since(time.time() - pacing.HOUR))
        self.set_parallel(self._settings.max_parallel_downloads)

    def set_parallel(self, count: int) -> None:
        """Change how many downloads run at the same time. Works while the queue is running.

        More: extra workers start at once. Fewer: the extra workers finish what they
        are downloading and then stop; nothing is interrupted.
        """
        with self._wake:
            self._limit = max(1, min(8, count))
            if not self._started or self._closing:
                return
            for number in range(self._limit):
                if number not in self._workers:
                    thread = threading.Thread(target=self._work, args=(number,), name=f"download-{number + 1}", daemon=True)
                    self._workers[number] = thread
                    thread.start()
            self._threads = list(self._workers.values())
            self._wake.notify_all()

    def close(self) -> None:
        """Stop the workers. Running downloads go back to the queue and continue next time."""
        with self._wake:
            self._closing = True
            for job_id in self._stop_reason:
                self._stop_reason[job_id] = self._stop_reason[job_id] or "closing"
            threads = list(self._workers.values())
            self._wake.notify_all()
        for thread in threads:
            thread.join(timeout=30)
        self._threads.clear()
        self._started = False

    def wait_until_idle(self, timeout: float | None = None) -> bool:
        """Block until nothing is queued or running. Used by the terminal commands and tests."""
        with self._wake:
            return self._wake.wait_for(
                lambda: self._running == 0 and self._store.count(("queued", "running")) == 0, timeout
            )

    def _work(self, number: int) -> None:
        while True:
            look = False
            with self._wake:
                if self._closing or number >= self._limit:
                    self._workers.pop(number, None)
                    return
                if self._store.count(("queued",)) == 0:
                    self._wake.wait(timeout=5)  # sleeps; woken at once when something is added
                    continue
                now = time.time()
                holding = self._pace.hold
                job = self._store.claim_copy()
                pause = 0.0 if job is not None else self._pace.wait(now, self._running)
                if job is not None:
                    self._stop_reason[job.id] = ""
                    self._running += 1
                elif pause < 0:
                    look = True
                elif pause == 0:
                    job = self._store.claim_next(self._pace.last)
                    if job is None:
                        continue
                    self._pace.started(now)
                    self._stop_reason[job.id] = ""
                    self._running += 1
                elif holding == self._pace.hold:
                    # At most a minute at once, so a PC that slept or changed its clock is noticed.
                    self._wake.wait(timeout=min(pause, 60))
                    continue
            if look:
                if self.online():
                    with self._wake:
                        self._pace.back_online()
                        self._wake.notify_all()
                    self._tell_pace()
                continue
            if holding != self._pace.hold or pause:
                self._tell_pace()
            if pause:
                continue
            try:
                self._run(job)
            finally:
                with self._wake:
                    self._stop_reason.pop(job.id, None)
                    self._running -= 1
                    self._wake.notify_all()
                self._settle()

    def _fetch(self, job: Job, target: Path) -> Path:
        """Download one job to target. Raises ProviderError or Stopped."""
        through = False

        def on_progress(progress: Progress) -> None:
            nonlocal through
            if not through and progress.stage == "downloading":
                through = True
                self._got_through()
            self._emit({
                "type": "progress",
                "id": job.id,
                "fraction": progress.fraction,
                "speed": progress.speed_bytes_per_second,
                "stage": progress.stage,
            })

        def should_stop() -> bool:
            return bool(self._stop_reason.get(job.id))

        def attempt() -> Path:
            try:
                return provider.download(job.item, options, on_progress, should_stop)
            except ProviderError as exc:
                if str(exc) == CONNECTION and not self.online():
                    raise _Offline(CONNECTION) from exc
                raise

        options = DownloadOptions(job.mode, job.audio_format, job.video_quality, target)
        provider = self._providers[job.provider]
        try:
            path = attempt()
        except ProviderError as exc:
            if isinstance(exc, _Offline) or str(exc) in _NO_SECOND_TRY:
                raise
            # Some failures are passing network or YouTube hiccups. Try once more after
            # a short wait before calling it failed. A second failure is final.
            waited = 0.0
            while waited < self.retry_delay:
                if should_stop():
                    raise Stopped() from None
                time.sleep(0.1)
                waited += 0.1
            path = attempt()
        if not through:
            self._got_through()
        return Path(path)

    def _got_through(self) -> None:
        with self._wake:
            probing = self._pace.probing
            self._pace.got_through()
            self._gone_in_a_row = 0
            if probing:
                self._wake.notify_all()  # the others need not wait any longer

    def _finish(self, job: Job, path: Path) -> None:
        if self.collection is not None and job.mode == "audio":
            self.collection.added(path, job.item)
        done = self._store.set_status(job.id, "done", file_path=str(path))
        if done is not None and job.mode == "audio":
            self._store.offer_copy(done)
        self._emit_job(done)

    def _copy(self, job: Job) -> None:
        """The song is already on this PC, in another playlist's folder: copy it into this one's."""
        source = Path(job.copy_of)
        final, half = Path(job.target + source.suffix), Path(job.target + _NEW + source.suffix)
        self._emit({"type": "progress", "id": job.id, "fraction": 0.0, "speed": 0.0, "stage": "copying"})
        try:
            final.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, half)
            if self._stop_reason.get(job.id):
                half.unlink()
                self._end_stopped(job)
                return
            os.rename(half, final)  # never replaces a file
        except OSError:
            # It was moved or deleted since, or the cloud did not hand it out. Then it is downloaded after all.
            _delete_new(job.target)
            self._store.set_copy(job.id, "")
            self._back_in_line(job)
            return
        self._finish(job, final)

    def _run(self, job: Job) -> None:
        self._emit_job(job)
        if job.copy_of:
            self._copy(job)
            return
        began, known = time.monotonic(), replace(job.item)
        # A song that is already there (another match was picked, or "get it again") is downloaded
        # beside the old file and takes its place only when it is complete.
        old = Path(job.file_path) if job.file_path and Path(job.file_path).is_file() else None
        target = Path(job.target + _NEW) if old else Path(job.target)

        # Every kind of failure ends here as a status on this one job. Nothing can escape
        # and stop the worker, so one bad track never stops the rest of the queue.
        try:
            path = self._fetch(job, target)
            # The download date goes into the file itself, so it travels with the song. A file
            # format that cannot hold it (webm) or a failed write never spoils the download.
            try:
                tagging.stamp_date(path, time.strftime("%Y-%m-%d"))
            except (tagging.TaggingError, OSError):
                pass
            if old:
                path = self._swap_in(job, old, path)
            if job.item != known:  # its album or picture was found along the way
                self._store.set_item(job.id, job.item)
        except Stopped:
            self._end_stopped(job)
        except ProviderError as exc:
            self._end_refused(job, exc)
        except OSError as exc:
            self._end_failed(job, explain(str(exc)))
        except Exception as exc:
            self._end_refused(job, ProviderError(explain(f"Unexpected error: {exc}")))
        else:
            self._before.pop(job.id, None)
            with self._wake:
                self._pace.finished(job.id, time.monotonic() - began)
            self._finish(job, path)

    # ---- how a job ends --------------------------------------------------

    def _is_only_copy(self, job: Job) -> bool:
        """True when the file belongs to this entry: another match was picked for it. False for
        "get it again", which has an entry of its own beside the finished one."""
        return job.id in self._before or not self._store.file_used_by_other(job.file_path, job.id)

    def _swap_in(self, job: Job, old: Path, new: Path) -> Path:
        """Put a complete new download in the old one's place."""
        final = Path(job.target + new.suffix)
        os.replace(new, final)  # one step: there is never a moment without a file
        if self._is_only_copy(job) and os.path.normcase(final) != os.path.normcase(old):
            try:
                old.unlink(missing_ok=True)  # the wrong recording, in another file format
            except OSError:
                pass  # open in a player; it can be deleted by hand
        return final

    def _keep_old(self, job: Job, reason: str = "") -> bool:
        """After another match did not arrive: back to the song as it was. False when there is none."""
        _delete_new(job.target)
        if not job.file_path or not Path(job.file_path).is_file():
            return False
        if not self._is_only_copy(job):
            return False
        match_id, saved = self._before.pop(job.id, ("", Path(job.file_path).stat().st_mtime))
        self._store.set_item(job.id, replace(job.item, match_id=match_id))
        back = self._store.set_status(job.id, "done", file_path=job.file_path, finished_at=saved)
        self._emit({"type": "job", "job": back.summary(), "kept": True})
        if reason:
            self._emit({"type": "notice", "kind": "problem",
                        "text": f"The other recording of \"{job.title}\" didn't download, so you still have the old one. {reason}"})
        return True

    def _end_cancelled(self, job: Job) -> None:
        _delete_partial_files(job.target)
        if not self._keep_old(job):
            self._emit_job(self._store.set_status(job.id, "cancelled"))

    def _end_failed(self, job: Job, reason: str) -> None:
        if not self._keep_old(job, reason):
            self._emit_job(self._store.set_status(job.id, "failed", error=reason, file_path=""))

    def _end_stopped(self, job: Job) -> None:
        reason = self._stop_reason.get(job.id) or "paused"
        if reason == "cancelled":
            self._end_cancelled(job)
        elif reason == "closing":
            self._store.set_status(job.id, "queued")
        else:
            self._emit_job(self._store.set_status(job.id, "paused"))

    def _end_refused(self, job: Job, exc: ProviderError) -> None:
        reason = str(exc)
        if isinstance(exc, _Offline):
            with self._wake:
                self._pace.offline(time.time())
            self._back_in_line(job)
        elif reason in _BLOCKS:
            with self._wake:
                verdict = self._pace.blocked(job.id, _BLOCKS[reason], time.time())
            if verdict == "own":
                self._end_failed(job, reason)
                return
            self._back_in_line(job)
            if verdict == "give up":
                self._pause_rest("YouTube has been blocking downloads for hours")
        elif self._ask_mechanic(job, reason):
            self._back_in_line(job)
        else:
            self._end_failed(job, reason)
            if reason == LOGIN_UNREADABLE:
                # The login chosen in Settings cannot be read, and waiting does not change that. Going on
                # would only make the rest of the list fail one by one.
                self._pause_rest("The YouTube login could not be read (close the browser, or change the login under Settings > YouTube)")

    # ---- a broken engine -------------------------------------------------

    def _ask_mechanic(self, job: Job, reason: str) -> bool:
        """When a failure looks like a broken engine: hold the queue and have it checked. True when this
        download goes back in line for that. False: an ordinary failure."""
        if self.mechanic is None or soundcloud.is_track(job.item.match_id):
            return False
        with self._wake:
            if reason == REMOVED:
                # One removed video is nothing. Three in a row, with nothing getting through, are a pattern.
                self._gone_in_a_row += 1
                if self._gone_in_a_row < 3:
                    return False
            elif not suspicious(reason):
                return False
            if self._pace.hold == "repair":
                return True
            if self._pace.hold or job.id in self._cleared or time.time() - self._engine_fine < self.trust_engine:
                return False
            self._gone_in_a_row = 0
            self._pace.repair(time.time())
        part = "ytmusicapi" if reason.startswith(SEARCH_FAILED) else "yt-dlp"
        threading.Thread(target=self._examine, args=(job.id, part), name="examine", daemon=True).start()
        self._tell_pace()
        return True

    def _examine(self, job_id: int, part: str) -> None:
        try:
            verdict = self.mechanic.examine(part)
        except Exception:
            verdict = "fine"  # it could not be found out; then the download fails like any other
        with self._wake:
            if verdict == "broken":
                self._pace.broken(time.time())
            else:
                self._pace.repaired()
            if verdict == "fine":
                self._cleared.add(job_id)
                self._engine_fine = time.time()
            self._wake.notify_all()
        if verdict == "repaired":
            self._emit({"type": "notice", "kind": "good",
                        "text": "YouTube changed something, and the app repaired itself. The queue carries on."})
        self._settle()

    def _back_in_line(self, job: Job) -> None:
        """Not this download's fault: it stays in the queue, unless it was paused or cancelled meanwhile."""
        with self._wake:
            stopped = bool(self._stop_reason.get(job.id))
            if not stopped:
                # Both in one step: a pause or cancel pressed right now finds a waiting download, not a
                # running one that is about to forget about it.
                self._stop_reason.pop(job.id, None)
                back = self._store.set_status(job.id, "queued")
        if stopped:
            self._end_stopped(job)
        else:
            self._emit_job(back)

    def _pause_rest(self, why: str) -> None:
        paused = self.pause_all()
        if paused:
            self._emit({"type": "notice", "kind": "problem",
                        "text": f"{why}, so the {paused} waiting were paused. Resume them when it is sorted."})


def _delete_new(target: str) -> None:
    """Remove what was downloaded so far of a file that was to replace another."""
    for found in glob.glob(glob.escape(target + _NEW) + ".*"):
        try:
            Path(found).unlink()
        except OSError:
            pass


def _delete_partial_files(target: str) -> None:
    """Remove the unfinished pieces yt-dlp leaves behind for a cancelled download."""
    base = Path(target)
    for found in glob.glob(glob.escape(str(base)) + ".*"):
        path = Path(found)
        if path.suffix in (".part", ".ytdl") or ".part-Frag" in path.name:
            try:
                path.unlink()
            except OSError:
                pass
