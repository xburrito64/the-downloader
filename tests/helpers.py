import tempfile
import threading
import time
import unittest
from pathlib import Path

from thedownloader import pacing
from thedownloader.config import Settings
from thedownloader.providers.base import Item, Progress, ProviderError, Stopped
from thedownloader.queue import DownloadQueue
from thedownloader.store import Store


def song(number: int, provider: str = "youtube", **more) -> Item:
    return Item(provider=provider, source_id=f"id{number:09d}", url="", title=f"Song {number}", artist="Someone", **more)


class FakeProvider:
    """Stands in for YouTube. answer(item) returns None for a normal download, or an error text."""

    def __init__(self, name: str = "youtube", answer=None, seconds: float = 0.0, content=None) -> None:
        self.name = name
        self.answer = answer or (lambda item: None)
        self.seconds = seconds
        self.content = content or (lambda item: f"audio of {item.title} {item.match_id}")
        self.suffix = ".opus"
        self.asked: list[str] = []
        self.most_at_once = 0
        self._now = 0
        self._lock = threading.Lock()

    def download(self, item, options, on_progress, should_stop) -> Path:
        with self._lock:
            self.asked.append(item.title)
            self._now += 1
            self.most_at_once = max(self.most_at_once, self._now)
        try:
            problem = self.answer(item)
            if problem:
                raise ProviderError(problem)
            on_progress(Progress(0.5, 1000.0, "downloading"))
            end = time.monotonic() + self.seconds
            while time.monotonic() < end:
                if should_stop():
                    raise Stopped()
                time.sleep(0.005)
            path = Path(str(options.target) + self.suffix)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.content(item), encoding="utf-8")
            return path
        finally:
            with self._lock:
                self._now -= 1


class QueueCase(unittest.TestCase):
    """A queue of its own in a temporary folder, with short waits."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.settings = Settings(output_dir=str(self.folder / "music"))
        self.store = Store(self.folder / "library.sqlite")
        self.addCleanup(self.store.close)
        self.events: list[dict] = []
        for name, value in (("BLOCK_WAITS", (0.3, 0.3)), ("OFFLINE_CHECK", 0.1), ("GAP", 0.2), ("_SPREAD", 0.0)):
            self.addCleanup(setattr, pacing, name, getattr(pacing, name))
            setattr(pacing, name, value)

    def queue(self, *providers: FakeProvider) -> DownloadQueue:
        queue = DownloadQueue(self.store, {p.name: p for p in providers}, self.settings, self.events.append)
        queue.retry_delay = 0.0
        queue.online = lambda: True
        self.addCleanup(queue.close)
        return queue

    def add(self, queue, items, **more):
        return [added.job.id for added in queue.add(items, "audio", "original", "best", **more)]

    def statuses(self, ids) -> list[str]:
        return [self.store.get(number).status for number in ids]

    def until(self, condition, seconds: float = 5.0) -> None:
        end = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > end:
                self.fail("This did not happen in time.")
            time.sleep(0.01)

    def holds(self) -> list[str]:
        """What the queue held for, in order, without repeats."""
        seen: list[str] = []
        for event in list(self.events):
            if event["type"] == "pace" and (not seen or seen[-1] != event["hold"]):
                seen.append(event["hold"])
        return [hold for hold in seen if hold]
