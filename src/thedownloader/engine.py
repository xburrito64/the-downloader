"""The exchangeable engine: which copy of yt-dlp and ytmusicapi the app runs on.

YouTube changes often, and these two libraries are what breaks and what gets repaired. They come
installed with the app (the "built-in" copy, from uv.lock). A newer one can be put beside it in the
.engine folder of the project and used instead, without touching the installation. Going back is
only a matter of pointing at another folder.

Both are plain Python, so they can even be exchanged while the app is open: once nobody is using
them, the loaded modules are dropped, and the next import finds the other copy.

mechanic.py decides what is used; this file only does it.
"""

import functools
import importlib
import importlib.metadata
import json
import os
import re
import shutil
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

# In the project folder, not in AppData: see SPEC.md, Dec 26, 2026.
FOLDER = Path(__file__).resolve().parents[2] / ".engine"
# Each part, and the modules it brings along.
PARTS = {"yt-dlp": ("yt_dlp", "yt_dlp_ejs", "yt_dlp_plugins"), "ytmusicapi": ("ytmusicapi",)}

_users = 0
_exchanging = False
_free = threading.Condition()
generation = 0  # goes up with every exchange, so objects made with an older copy can be thrown away


# ---- versions ----------------------------------------------------------------

def order(version: str) -> tuple[int, ...]:
    """"2026.12.12" as (2026, 12, 12), to compare versions. Test versions ("….dev0") sort by their date."""
    return tuple(int(number) for number in re.findall(r"\d+", version.split(".dev")[0]))


def folder_of(part: str, version: str) -> Path:
    return FOLDER / f"{part}-{version}"


def built_in(part: str) -> str:
    """The version installed with the app."""
    places = [place for place in sys.path if place and not _is_ours(place)]
    for found in importlib.metadata.distributions(name=part, path=places):
        return found.version
    return ""


def _is_ours(place: str) -> bool:
    return os.path.normcase(os.path.abspath(place)).startswith(os.path.normcase(str(FOLDER)) + os.sep)


# ---- what is remembered --------------------------------------------------------

@dataclass
class State:
    active: dict[str, str] = field(default_factory=dict)  # part -> version in use; missing = the built-in one
    before: dict[str, str] = field(default_factory=dict)  # part -> version used before that, to go back to
    bad: dict[str, float] = field(default_factory=dict)  # "part version" -> when it failed its trial (0 = the user went back)
    log: list[dict] = field(default_factory=list)  # {"at": seconds, "text": sentence}, newest first
    looked: float = 0.0  # when the last look for newer versions was finished

    def note(self, text: str) -> None:
        self.log.insert(0, {"at": time.time(), "text": text})
        del self.log[20:]


def load() -> State:
    try:
        raw = json.loads((FOLDER / "state.json").read_text(encoding="utf-8"))
        state = State()
        for name, value in raw.items():
            if hasattr(state, name) and isinstance(value, (type(getattr(state, name)), int)):
                setattr(state, name, value)
        return state
    except (OSError, ValueError, AttributeError):
        return State()  # nothing remembered: the built-in engine


def save(state: State) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    fresh = FOLDER / "state.tmp"
    fresh.write_text(json.dumps(asdict(state), indent=1), encoding="utf-8")
    os.replace(fresh, FOLDER / "state.json")


# ---- using an engine -------------------------------------------------------------

def version(part: str) -> str:
    """The version in use right now."""
    for place in sys.path:
        if _is_ours(place) and Path(place).name.startswith(part + "-"):
            return Path(place).name[len(part) + 1:]
    return built_in(part)


def activate() -> None:
    """At start, before anything is imported: use the remembered copies.

    A copy that is missing or no longer newer than the built-in one (the app itself was updated)
    is forgotten. Folders nobody needs any more are deleted.
    """
    state = load()
    changed = False
    for part in PARTS:
        chosen = state.active.get(part, "")
        if chosen and (order(chosen) <= order(built_in(part)) or not folder_of(part, chosen).is_dir()):
            state.active.pop(part)
            state.before.pop(part, None)
            chosen, changed = "", True
        _point_at(part, chosen)
    if changed:
        try:
            save(state)
        except OSError:
            pass
    _tidy(state)


def _point_at(part: str, chosen: str) -> None:
    """Make the next import of a part find this version ("" = the built-in one)."""
    sys.path[:] = [place for place in sys.path if not (_is_ours(place) and Path(place).name.startswith(part + "-"))]
    if chosen:
        sys.path.insert(0, str(folder_of(part, chosen)))
    importlib.invalidate_caches()


def _tidy(state: State) -> None:
    if not FOLDER.is_dir():
        return
    keep = {f"{part}-{number}" for versions in (state.active, state.before) for part, number in versions.items()}
    for entry in FOLDER.iterdir():
        if entry.is_dir() and entry.name not in keep:
            shutil.rmtree(entry, ignore_errors=True)


def using(work):
    """For every function that runs engine code: the engine is not exchanged under its feet.
    Must not be nested."""
    @functools.wraps(work)
    def guarded(*args, **kwargs):
        global _users
        with _free:
            _free.wait_for(lambda: not _exchanging)
            _users += 1
        try:
            return work(*args, **kwargs)
        finally:
            with _free:
                _users -= 1
                _free.notify_all()
    return guarded


def exchange(part: str, number: str, patience: float, urgent: bool) -> bool:
    """Use another version from now on. Waits up to patience seconds until nobody is using the old one;
    urgent: nobody new may start meanwhile. False when that moment did not come."""
    global _exchanging, generation
    with _free:
        if urgent:
            _exchanging = True
        try:
            if not _free.wait_for(lambda: _users == 0, patience):
                return False
            _point_at(part, "" if number == built_in(part) else number)
            _forget_modules(part)
            generation += 1
            return True
        finally:
            _exchanging = False
            _free.notify_all()


def _forget_modules(part: str) -> None:
    names = PARTS[part]
    for name in [name for name in sys.modules if name.split(".")[0] in names]:
        del sys.modules[name]
    # yt-dlp also hooks a plugin finder into Python's import system, one per loaded copy.
    sys.meta_path[:] = [finder for finder in sys.meta_path if type(finder).__module__.split(".")[0] not in names]
