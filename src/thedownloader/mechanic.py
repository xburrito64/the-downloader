"""Keeps the engine working: gets newer versions, tries them out, and goes back when one is bad.

Two occasions:

- Routine. Once a day, a version that has been out for a few days is fetched, tried and used.
  The few days let others find its mistakes.
- Repair. The queue suspects that the engine is broken. First that is checked, because usually it
  is just the one video. If it is true, these are tried in turn: the newest version that has been
  out for some days, the ones already on this PC, and only then one that is brand new, and last
  the makers' own test versions, which often have the repair a few days earlier.

Nothing is used that did not pass its trial. Versions come from PyPI, where the installed ones came
from too, and every file is checked against the checksum given there.
"""

import hashlib
import io
import os
import shutil
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import engine, trial

DAY = 24 * 3600.0
SETTLE = 3 * DAY  # routine: how long a version must have been out
AGAIN = DAY  # a version that failed its trial is not tried again before this
NAMES = {"yt-dlp": "YouTube engine", "ytmusicapi": "song search"}


class Trouble(Exception):
    """PyPI could not be reached or did not have what was needed."""


@dataclass
class Release:
    part: str
    version: str
    uploaded: float
    test: bool  # a test version between two real ones


class Shelf:
    """Where new versions come from."""

    _SITE = "https://pypi.org/pypi"

    def _get(self, address: str):
        import requests

        try:
            answer = requests.get(address, timeout=30)
            answer.raise_for_status()
            return answer
        except requests.RequestException as exc:
            raise Trouble(f"New versions could not be looked up: {exc}") from exc

    def releases(self, part: str) -> list[Release]:
        """All versions that can be used, newest first."""
        found = []
        for number, files in self._get(f"{self._SITE}/{part}/json").json()["releases"].items():
            wheel = _wheel(files)
            plain = number.split(".dev")[0]
            if wheel and all(piece.isdigit() for piece in plain.split(".")):
                uploaded = datetime.fromisoformat(wheel["upload_time_iso_8601"]).timestamp()
                found.append(Release(part, number, uploaded, plain != number))
        return sorted(found, key=lambda release: engine.order(release.version), reverse=True)

    def fetch(self, part: str, number: str) -> Path:
        """Put one version into the .engine folder. Returns its folder."""
        folder = engine.folder_of(part, number)
        if folder.is_dir():
            return folder
        about = self._get(f"{self._SITE}/{part}/{number}/json").json()
        wheels = [_wheel(about["urls"])]
        for needs in about["info"].get("requires_dist") or []:
            # yt-dlp works with exactly one version of its helper for YouTube's puzzles.
            if needs.startswith("yt-dlp-ejs==") and 'extra == "default"' in needs:
                helper = needs.split("==")[1].split(";")[0].strip()
                wheels.append(_wheel(self._get(f"{self._SITE}/yt-dlp-ejs/{helper}/json").json()["urls"]))
        half = engine.FOLDER / f"half-{part}-{number}"
        shutil.rmtree(half, ignore_errors=True)
        try:
            for wheel in wheels:
                if wheel is None:
                    raise Trouble(f"{part} {number} has no usable file.")
                content = self._get(wheel["url"]).content
                if hashlib.sha256(content).hexdigest() != wheel["digests"]["sha256"]:
                    raise Trouble(f"{part} {number} arrived damaged.")
                with zipfile.ZipFile(io.BytesIO(content)) as archive:
                    archive.extractall(half)
            for attempt in range(10):
                try:
                    os.replace(half, folder)  # complete or not there at all
                    break
                except PermissionError:  # a virus scanner is still looking at the new files
                    if attempt == 9:
                        raise
                    time.sleep(0.5)
        except (OSError, zipfile.BadZipFile) as exc:
            raise Trouble(f"{part} {number} could not be stored: {exc}") from exc
        finally:
            shutil.rmtree(half, ignore_errors=True)
        return folder


def _wheel(files: list[dict]) -> dict | None:
    return next((file for file in files if file["filename"].endswith("-py3-none-any.whl") and not file.get("yanked")), None)


class Mechanic:
    def __init__(self, settings, deno: str | None = None, tell: Callable[[dict], None] | None = None,
                 shelf: Shelf | None = None, try_out=trial.run) -> None:
        self._settings = settings
        self._deno = deno
        self._tell = tell or (lambda event: None)
        self._shelf = shelf or Shelf()
        self._try_out = try_out
        self._one_at_a_time = threading.Lock()
        self._stop = threading.Event()
        self._passed: set[tuple[str, str]] = set()  # tried and good, waiting for a quiet moment
        self.first_look = 20.0  # seconds after the start, so opening the app stays fast

    # ---- helpers -------------------------------------------------------------

    def _trial(self, part: str, number: str) -> tuple[str, str]:
        folder = None if number == engine.built_in(part) else engine.folder_of(part, number)
        return self._try_out(part, folder, self._deno)

    def _is_bad(self, state: engine.State, release: Release, patient: bool = True) -> bool:
        since = state.bad.get(f"{release.part} {release.version}")
        return since is not None and (since == 0 or (patient and time.time() - since < AGAIN))

    def _use(self, part: str, number: str, text: str, patience: float, urgent: bool) -> bool:
        """Exchange the engine and remember it."""
        old = engine.version(part)
        if not engine.exchange(part, number, patience, urgent):
            return False
        state = engine.load()
        if number == engine.built_in(part):
            state.active.pop(part, None)
        else:
            state.active[part] = number
        state.before[part] = old
        state.note(text)
        engine.save(state)
        self._tell({"type": "engine"})
        return True

    def _pass_trial(self, release: Release) -> str:
        """Fetch and try a version. "ok", "bad" or "unsure"."""
        self._shelf.fetch(release.part, release.version)
        verdict, _why = self._trial(release.part, release.version)
        if verdict == "bad":
            state = engine.load()
            state.bad[f"{release.part} {release.version}"] = time.time()
            engine.save(state)
        return verdict

    # ---- routine ---------------------------------------------------------------

    def start(self) -> None:
        threading.Thread(target=self._watch, name="mechanic", daemon=True).start()

    def close(self) -> None:
        self._stop.set()

    def _watch(self) -> None:
        wait = self.first_look
        while not self._stop.wait(wait):
            wait = 3600.0
            if self._settings.renew_engine and time.time() - engine.load().looked >= DAY:
                try:
                    self.look()
                    if self._passed:
                        wait = 300.0  # downloads were running: soon again
                except Exception:
                    pass  # no internet, a full disk: the engine in use keeps working, and it looks again in an hour

    def look(self, asked: bool = False) -> str:
        """Look for newer versions and use them once they passed their trial. Returns what happened, in a sentence.
        asked: the user pressed the button, so a version need not have been out for some days."""
        with self._one_at_a_time:
            done, unsure, failed, waiting = [], False, [], False
            for part, name in NAMES.items():
                state = engine.load()
                now = engine.version(part)
                newer = [release for release in self._shelf.releases(part)
                         if not release.test and engine.order(release.version) > engine.order(now)]
                young = [release for release in newer if not asked and time.time() - release.uploaded < SETTLE]
                choice = next((release for release in newer
                               if release not in young and not self._is_bad(state, release, patient=not asked)), None)
                if choice is None:
                    continue
                key = (part, choice.version)
                verdict = "ok" if key in self._passed else self._pass_trial(choice)
                if verdict == "ok":
                    self._passed.add(key)
                    # No hurry: only in a moment in which nothing is being downloaded or read.
                    if self._use(part, choice.version, f"The {name} was renewed, from {now} to {choice.version}.",
                                 5.0, urgent=False):
                        self._passed.discard(key)
                        done.append(f"the {name} ({choice.version})")
                    else:
                        waiting = True
                elif verdict == "unsure":
                    unsure = True
                else:
                    failed.append(f"{choice.version} of the {name}")
            if not unsure and not waiting:
                state = engine.load()
                state.looked = time.time()
                engine.save(state)
        if done:
            return f"Renewed: {' and '.join(done)}."
        if failed:
            return f"There is a newer version ({' and '.join(failed)}), but it didn't pass its test, so the app keeps what works."
        if waiting:
            return "A newer version is ready, but downloads are running. Look again when they are done."
        if unsure:
            return "There is a newer version, but YouTube doesn't answer right now, so it could not be tested. The app tries again later."
        return "You have the newest version."

    # ---- repair ------------------------------------------------------------------

    def examine(self, part: str) -> str:
        """The queue suspects that a part is broken. "fine": it is not, or nobody can tell right now.
        "repaired": it was, and another version is in use now. "broken": it is, and nothing helps yet."""
        with self._one_at_a_time:
            now = engine.version(part)
            verdict, _why = self._trial(part, now)
            if verdict != "bad":
                return "fine"
            state = engine.load()
            name = NAMES[part]
            try:
                releases = [release for release in self._shelf.releases(part)
                            if engine.order(release.version) > engine.order(now) and not self._is_bad(state, release)]
            except Trouble:
                releases = []
            newest = [release for release in releases if not release.test][:2]
            # Only test versions made after the newest real one can hold a repair that it does not have.
            tests = [release for release in releases if release.test][:1]
            if tests and newest and engine.order(tests[0].version) < engine.order(newest[0].version):
                tests = []
            earlier = [number for number in dict.fromkeys((state.before.get(part, ""), engine.built_in(part)))
                       if number and number != now and (number == engine.built_in(part) or engine.folder_of(part, number).is_dir())]
            # Code that nobody else has used for a while comes last, when nothing older helps.
            settled = [release for release in newest if time.time() - release.uploaded >= SETTLE]
            fresh = [release for release in newest if release not in settled]
            steps = [*settled, *(Release(part, number, 0, False) for number in earlier), *fresh, *tests]
            for release in steps:
                try:
                    verdict = self._pass_trial(release)
                except Trouble:
                    continue
                if verdict == "unsure":
                    return "fine"  # YouTube stopped answering; the queue has its own way of waiting for that
                if verdict == "ok":
                    back = engine.order(release.version) < engine.order(now)
                    text = (f"The {name} {now} stopped working, so the app went back to {release.version}." if back else
                            f"YouTube changed something, and the {name} was repaired with version {release.version}.")
                    if back:
                        state = engine.load()
                        state.bad[f"{part} {now}"] = time.time()
                        engine.save(state)
                    return "repaired" if self._use(part, release.version, text, 120.0, urgent=True) else "fine"
            return "broken"

    # ---- for the Settings screen ---------------------------------------------------

    def back(self) -> str:
        """The user wants the version from before. The one in use is not taken again by itself."""
        with self._one_at_a_time:
            state = engine.load()
            part, number = self._way_back(state)
            if not part:
                raise Trouble("There is no earlier version to go back to.")
            now = engine.version(part)
            if not self._use(part, number, f"You went back from {now} to {number} ({NAMES[part]}).", 5.0, urgent=False):
                raise Trouble("Downloads are running. Go back when they are done.")
            state = engine.load()
            state.bad[f"{part} {now}"] = 0
            state.before.pop(part, None)
            engine.save(state)
            return f"Back to version {number}."

    def _way_back(self, state: engine.State) -> tuple[str, str]:
        """(part, version) of what the button goes back to: the engine itself first."""
        for part in NAMES:
            number = state.before.get(part, "")
            if number and number != engine.version(part) and engine.order(number) < engine.order(engine.version(part)) \
                    and (number == engine.built_in(part) or engine.folder_of(part, number).is_dir()):
                return part, number
        return "", ""

    def report(self) -> dict:
        state = engine.load()
        part, number = self._way_back(state)
        return {
            "version": engine.version("yt-dlp"),
            "search_version": engine.version("ytmusicapi"),
            "looked": state.looked,
            "log": state.log[:5],
            "back_to": f"{number} ({NAMES[part]})" if part else "",
        }
