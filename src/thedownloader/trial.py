"""Tries an engine out for real, in a process of its own, so a broken one cannot harm the app.

Run as:  python -m thedownloader.trial '{"part": "yt-dlp", "folder": "...", "deno": "..."}'
Prints one line: {"verdict": "ok" | "bad" | "unsure", "why": "..."}

"unsure" means YouTube did not answer the question (no internet, or it is blocking this connection),
so the trial says nothing about the engine.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

# Two videos that have been on YouTube for many years. One that works is enough.
_VIDEOS = ("jNQXAC9IVRw", "dQw4w9WgXcQ")
_TIMEOUT = 100  # seconds for a whole trial


def run(part: str, folder: Path | None, deno: str | None) -> tuple[str, str]:
    """Try one version. folder: where it is, None for the built-in one. Returns (verdict, why)."""
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")  # the windowless one cannot answer
    question = json.dumps({"part": part, "folder": str(folder) if folder else "", "deno": deno or ""})
    try:
        # -P and a fixed folder: Python must not pick up a file that happens to lie where the app was started.
        answer = subprocess.run([str(python), "-P", "-m", "thedownloader.trial", question], capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parents[2],
                                encoding="utf-8", errors="replace", timeout=_TIMEOUT, stdin=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = json.loads(answer.stdout.strip().splitlines()[-1])
        return result["verdict"], result["why"]
    except subprocess.TimeoutExpired:
        return "unsure", "the trial took too long"
    except (OSError, ValueError, IndexError, KeyError):
        return "bad", "it could not even be started"


def _judge(problem: str) -> tuple[str, str]:
    from .errors import CONNECTION, SIGN_IN, SLOW_DOWN, explain

    sentence = explain(problem)
    return ("unsure" if sentence in (CONNECTION, SIGN_IN, SLOW_DOWN) else "bad"), sentence


def _try_youtube(deno: str) -> tuple[str, str]:
    import yt_dlp

    from .providers.youtube import YouTubeProvider, _QuietLogger

    verdict = "bad", ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for video in _VIDEOS:
            logger = _QuietLogger()
            options = YouTubeProvider(deno_path=deno or None)._base_options(logger)
            # "test": the first 10 kB only. Enough to know that YouTube really hands out the sound.
            options.update(format="bestaudio/best", test=True, outtmpl=str(Path(folder) / "%(id)s.%(ext)s"))
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    ydl.extract_info(f"https://www.youtube.com/watch?v={video}", download=True)
                if any(entry.stat().st_size for entry in Path(folder).iterdir()):
                    return "ok", ""
                verdict = "bad", "nothing arrived"
            except Exception as exc:
                verdict = _judge(logger.last_error or str(exc))
                if verdict[0] == "unsure":
                    return verdict
    return verdict


def _try_music() -> tuple[str, str]:
    from .matching import Matcher, MIN_SCORE
    from .providers.base import Item

    songs = [Item("spotify", "", "", "Bohemian Rhapsody", "Queen", "A Night At The Opera", 354),
             Item("spotify", "", "", "Clocks", "Coldplay", "A Rush of Blood to the Head", 307)]
    verdict = "bad", ""
    for song in songs:
        try:
            found = Matcher().candidates(song)
            if found and found[0].score >= MIN_SCORE:
                return "ok", ""
            verdict = "bad", "it does not find well-known songs"
        except Exception as exc:
            verdict = _judge(str(exc))
            if verdict[0] == "unsure":
                return verdict
    return verdict


def main() -> None:
    question = json.loads(sys.argv[1])
    if question["folder"]:
        sys.path.insert(0, question["folder"])
    try:
        verdict, why = _try_youtube(question["deno"]) if question["part"] == "yt-dlp" else _try_music()
    except Exception as exc:  # it cannot be imported, for example
        verdict, why = "bad", f"{type(exc).__name__}: {exc}"[:200]
    print(json.dumps({"verdict": verdict, "why": why}))


if __name__ == "__main__":
    main()
