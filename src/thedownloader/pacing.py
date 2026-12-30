"""Decides when the queue may start its next download.

Two reasons to wait:

- Going easy. YouTube allows one connection about 300 videos per hour (yt-dlp's wiki). The first
  hundred within an hour run at full speed; after that downloads start a little apart from each other.
- A hold. YouTube is blocking this connection, the internet is gone, or the engine is being repaired. Nothing is lost: everything
  stays in the queue, and the queue carries on by itself. After a block only one download goes first,
  to find out whether YouTube answers again.

This file only decides. It starts nothing and knows no threads; the queue asks it under its own lock.
"""

import random
import socket
from collections import deque

HOUR = 3600.0
FREE_PER_HOUR = 100  # downloads within an hour that never wait
GAP = 20.0  # seconds from one start to the next after that: 100 + 180 an hour, with room below YouTube's 300
_SPREAD = 4.0  # the gap varies by this much either way
BLOCK_WAITS = (30 * 60.0, 60 * 60.0)  # the first wait when YouTube blocks, then every further one
GIVE_UP_AFTER = 6  # blocked this many times in a row (over five hours): stop trying alone
NO_REPAIR_WAIT = 60 * 60.0  # the engine is broken and there is no repair yet: look again after this
OFFLINE_CHECK = 10.0  # seconds between looks whether the internet is back


def online() -> bool:
    """Can YouTube be reached at all right now?"""
    try:
        socket.create_connection(("www.youtube.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


class Pace:
    def __init__(self, settings) -> None:
        self._settings = settings
        self._starts: deque[float] = deque(maxlen=1000)
        self._took: deque[float] = deque(maxlen=20)  # how long the latest downloads took
        self._gap = GAP
        # "" = none, "slow", "signin" (both: YouTube is blocking), "offline", "repair" (the engine is being
        # looked at) or "broken" (it needs a repair that does not exist yet)
        self.hold = ""
        self.until = 0.0  # when a hold ends (offline: when to look again)
        self.probing = False  # after a block: one download at a time until one gets through
        self._streak = 0  # blocks in a row, with nothing getting through in between
        self._proofs = 0  # downloads that got through
        self._blamed: dict[int, int] = {}  # job that met a block -> how many had got through by then

    # ---- what the queue reports --------------------------------------------

    def seed(self, moments: list[float]) -> None:
        """Downloads of the last hour from before the app was opened. They count for YouTube too."""
        self._starts.extendleft(reversed(moments))

    def started(self, now: float) -> None:
        self._starts.append(now)
        self._gap = GAP + random.uniform(-_SPREAD, _SPREAD)

    def got_through(self) -> None:
        """YouTube is handing out a download, so it is not blocking."""
        if self.hold:
            return  # one that was already running when the block came proves nothing
        self._proofs += 1
        self._streak = 0
        self.probing = False

    def finished(self, job_id: int, seconds: float) -> None:
        self._took.append(seconds)
        self._blamed.pop(job_id, None)

    def blocked(self, job_id: int, kind: str, now: float) -> str:
        """YouTube refused a download. "wait": hold the queue. "own": it is this one download's problem,
        because others got through since it was last refused. "give up": hours have passed without success."""
        if job_id in self._blamed and self._proofs > self._blamed[job_id] and not self.hold:
            del self._blamed[job_id]
            return "own"
        self._blamed[job_id] = self._proofs
        if self.hold:
            return "wait"
        self._streak += 1
        if self._streak > GIVE_UP_AFTER:
            self.reset()
            return "give up"
        self.hold = kind
        self.until = now + BLOCK_WAITS[min(self._streak, len(BLOCK_WAITS)) - 1]
        self.probing = False
        return "wait"

    def offline(self, now: float) -> None:
        if not self.hold:
            self.hold, self.until = "offline", now + OFFLINE_CHECK

    def repair(self, now: float) -> None:
        if not self.hold:
            self.hold, self.until = "repair", now + 900  # ended by the queue; the time is only a safety net

    def repaired(self) -> None:
        if self.hold == "repair":
            self.hold, self.until = "", 0.0

    def broken(self, now: float) -> None:
        if self.hold == "repair":
            self.hold, self.until = "broken", now + NO_REPAIR_WAIT

    def back_online(self) -> None:
        if self.hold == "offline":
            self.hold, self.until = "", 0.0

    def try_now(self) -> None:
        """End a hold early because the user asked."""
        if self.hold in ("slow", "signin", "broken"):
            self.probing = True
        self.hold, self.until = "", 0.0

    def reset(self) -> None:
        """Nothing is waiting any more, so there is nothing to hold."""
        self.hold, self.until, self.probing, self._streak = "", 0.0, False, 0

    # ---- what the queue asks -----------------------------------------------

    @property
    def last(self) -> tuple[int, ...]:
        """Jobs that met a block. All others go first, so one bad video cannot hold up the list."""
        return tuple(self._blamed)

    def _used(self, now: float) -> int:
        return sum(1 for moment in self._starts if now - HOUR < moment)

    def easy(self, now: float) -> bool:
        return bool(self._settings.easy_on_youtube) and self._used(now) >= FREE_PER_HOUR

    def wait(self, now: float, running: int) -> float:
        """Seconds until the next download may start. 0 = now, -1 = first look whether the internet is back."""
        if self.hold == "offline":
            if now < self.until:
                return self.until - now
            self.until = now + OFFLINE_CHECK  # the other workers wait for the outcome of this one look
            return -1
        if self.hold:
            if now < self.until:
                return self.until - now
            self.try_now()
        if self.probing and running:
            return 5.0  # the queue is woken as soon as that one download got through or failed
        if self.easy(now) and self._starts:
            return max(0.0, self._starts[-1] + self._gap - now)
        return 0.0

    def seconds_left(self, waiting: int, running: int, workers: int, now: float) -> int:
        """A rough guess for the whole queue. 0 = no idea yet."""
        count = waiting + running
        if not count or len(self._took) < 3:
            return 0
        each = sum(self._took) / len(self._took) / max(1, min(workers, count))
        fast = min(waiting, max(0, FREE_PER_HOUR - self._used(now))) if self._settings.easy_on_youtube else waiting
        left = (fast + running) * each + (waiting - fast) * max(GAP, each)
        if self.hold in ("slow", "signin", "broken"):
            left += max(0.0, self.until - now)
        return max(1, round(left))
