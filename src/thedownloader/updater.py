"""Checks GitHub for a newer version and installs it, without opening GitHub.

There are two kinds of copies:

From the setup (setup/, recognised by its installed.json). "Is there an update" means "is there
a release with a higher number". Installing one means: fetch the new setup, check it, start it and close.
The setup waits for the app to be gone, exchanges its files and opens it again. Nothing else is needed on the PC.

With git, as the README's second way describes. "Is there an update" means "does GitHub have commits
this copy does not". Installing one means: get them, bring the Python parts up to date (uv), and rebuild
the window's screens (npm). That cannot happen while the app runs, because Windows will not replace files
that are in use. So the app writes a small PowerShell script, starts it in a window of its own and closes.
The script waits for the app to be gone, updates, and opens the app again. If something fails, its window
stays open and says what went wrong.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import paths

BRANCH = "main"
SETUP_PAGE = "https://github.com/xburrito64/the-downloader/releases/latest"
SETUP_FILE = "THE-Downloader-Setup.exe"
_LATEST = "https://api.github.com/repos/xburrito64/the-downloader/releases/latest"
_FILES = "https://github.com/xburrito64/the-downloader/releases/download/"
_MOST = 300_000_000  # bytes; a setup is about 35 MB
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class UpdateError(Exception):
    pass


def project_dir() -> Path:
    return Path(__file__).resolve().parents[2]


def _git(*args: str, timeout: int = 30, folder: Path | None = None) -> str:
    git = shutil.which("git")
    if not git:
        raise UpdateError("Git is not installed, so the app cannot look for updates. Install it with: winget install Git.Git")
    try:
        result = subprocess.run([git, *args], cwd=folder or project_dir(), capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise UpdateError("GitHub did not answer in time. Check your internet, then try again.") from None
    if result.returncode != 0:
        raise UpdateError(result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "git failed.")
    return result.stdout.strip()


def _number(folder: Path) -> str:
    """The version number from pyproject.toml, for example "1.0.0"."""
    import tomllib

    try:
        return tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    except (OSError, KeyError, ValueError):
        return ""


def version(folder: Path | None = None) -> dict:
    """The installed version: its number, and the short commit name and date of this copy."""
    folder = folder or project_dir()
    number = _number(folder)
    if from_setup(folder):
        about = _about(folder)
        return {"number": number, "commit": about.get("commit", ""), "date": about.get("date", ""), "git": False, "setup": True}
    if not (folder / ".git").exists():
        return {"number": number, "commit": "", "date": "", "git": False, "setup": False}
    commit, date = _git("log", "-1", "--format=%h %cs", folder=folder).split(" ", 1)
    return {"number": number, "commit": commit, "date": date, "git": True, "setup": False}


# ---- a copy from the setup -----------------------------------------------------

def from_setup(folder: Path | None = None) -> bool:
    return ((folder or project_dir()) / "installed.json").is_file()


def _about(folder: Path) -> dict:
    try:
        about = json.loads((folder / "installed.json").read_text(encoding="utf-8"))
        return about if isinstance(about, dict) else {}
    except (OSError, ValueError):
        return {}


def _order(number: str) -> tuple[int, ...]:
    """"1.10.2" as (1, 10, 2), to compare versions. 1.2 and 1.2.0 are the same."""
    found = [int(part) for part in re.findall(r"\d{1,9}", number)[:4]]
    return tuple(found + [0] * (4 - len(found)))


def _ask(url: str, **more):
    import requests

    try:
        answer = requests.get(url, timeout=30, **more)
    except requests.RequestException:
        raise UpdateError("GitHub could not be reached. Check your internet, then try again.") from None
    if answer.status_code != 200:
        raise UpdateError(f"GitHub did not answer as expected ({answer.status_code}). Try again later.")
    return answer


def _latest() -> dict:
    """The newest release: {"number", "date", "changes", "url", "sha256"}. url is "" when it has no setup."""
    try:
        release = _ask(_LATEST, headers={"Accept": "application/vnd.github+json"}).json()
        file = next((file for file in release["assets"] if file["name"] == SETUP_FILE), None) or {}
        kind, _, digest = str(file.get("digest") or "").partition(":")
        url = str(file.get("browser_download_url", ""))
        good = url.startswith(_FILES) and kind == "sha256" and re.fullmatch(r"[0-9a-f]{64}", digest)
        return {"number": str(release["tag_name"]).lstrip("v"), "date": str(release.get("published_at") or "")[:10],
                "changes": _news(str(release.get("body") or "")), "url": url if good else "", "sha256": digest}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise UpdateError("GitHub's answer could not be read. Try again later.") from None


def _news(text: str) -> list[str]:
    """The points of a release's text, each as its headline."""
    points = []
    for line in text[:20_000].splitlines():
        if line.startswith(("- ", "* ")):
            line = line[2:].strip()
            if line.startswith("**") and "**" in line[2:]:
                line = line[2:].split("**")[0]
            points.append(line.replace("**", "").replace("`", "").strip().rstrip(".")[:160])
    return [point for point in points if point][:30]


def _download_dir() -> Path:
    return paths.data_dir() / "update"


def _check_setup(folder: Path) -> dict:
    shutil.rmtree(_download_dir(), ignore_errors=True)  # the setup of the last update has done its work
    latest = _latest()
    newer = _order(latest["number"]) > _order(_number(folder))
    reason = "The new version has no setup file yet. Try again later." if newer and not latest["url"] else ""
    return {**version(folder), "latest_commit": latest["number"], "latest_date": latest["date"], "behind": int(newer),
            "changes": latest["changes"] if newer else [], "can_update": newer and not reason, "reason": reason}


def _fetch_setup(latest: dict) -> Path:
    import requests

    file = _download_dir() / SETUP_FILE
    shutil.rmtree(file.parent, ignore_errors=True)
    seen, size = hashlib.sha256(), 0
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        with _ask(latest["url"], stream=True) as answer, file.open("wb") as out:
            for piece in answer.iter_content(256 * 1024):
                size += len(piece)
                if size > _MOST:
                    raise UpdateError("The new setup is far bigger than it should be, so it was not used.")
                seen.update(piece)
                out.write(piece)
    except (requests.RequestException, OSError):
        raise UpdateError("The new version did not arrive. Check your internet, then try again.") from None
    if seen.hexdigest() != latest["sha256"]:
        file.unlink(missing_ok=True)
        raise UpdateError("The new version arrived damaged, so it was not used. Try again.")
    return file


def _start_setup(app_pid: int) -> None:
    latest = _latest()
    if _order(latest["number"]) <= _order(_number(project_dir())):
        raise UpdateError("You already have the newest version.")
    if not latest["url"]:
        raise UpdateError("The new version has no setup file yet. Try again later.")
    setup = _fetch_setup(latest)
    try:
        subprocess.Popen([str(setup), "/update", str(app_pid), "/folder", str(project_dir())], cwd=setup.parent)
    except OSError:
        raise UpdateError(f"Windows did not let the setup start. Get it from {SETUP_PAGE} and run it by hand.") from None


# ---- a copy with git -------------------------------------------------------------


def check(folder: Path | None = None) -> dict:
    """Ask GitHub whether there is something newer. Changes nothing in the app's files."""
    folder = folder or project_dir()
    if from_setup(folder):
        return _check_setup(folder)
    if not (folder / ".git").exists():
        raise UpdateError(f"This copy of the app cannot update itself. Get the setup from {SETUP_PAGE}")
    try:
        _git("fetch", "--quiet", "origin", BRANCH, timeout=60, folder=folder)
    except UpdateError as exc:
        if "resolve host" in str(exc).lower() or "unable to access" in str(exc).lower():
            raise UpdateError("GitHub could not be reached. Check your internet, then try again.") from None
        raise
    remote = f"origin/{BRANCH}"
    behind = int(_git("rev-list", "--count", f"HEAD..{remote}", folder=folder) or 0)
    ahead = int(_git("rev-list", "--count", f"{remote}..HEAD", folder=folder) or 0)
    changes = _git("log", "--format=%s", "--max-count=30", f"HEAD..{remote}", folder=folder)
    edited = [line[3:] for line in _git("status", "--porcelain", "--untracked-files=no", folder=folder).splitlines()]
    latest_commit, latest_date = _git("log", "-1", "--format=%h %cs", remote, folder=folder).split(" ", 1)

    reason = ""
    if behind and ahead:
        reason = "This copy has its own commits that GitHub does not have, so it cannot be updated automatically."
    elif behind and edited:
        reason = "Some of the app's files were changed on this PC (" + ", ".join(edited[:3]) + "). Undo those changes first."
    return {
        **version(folder),
        "latest_commit": latest_commit,
        "latest_date": latest_date,
        "behind": behind,
        "changes": [line for line in changes.splitlines() if line.strip()],
        "can_update": bool(behind) and not reason,
        "reason": reason,
    }


_SCRIPT = r"""
param([int]$AppPid, [string]$Project, [string]$Python)
$Host.UI.RawUI.WindowTitle = 'Updating THE Downloader'
$ErrorActionPreference = 'Stop'
function Step($text) { Write-Host ''; Write-Host "  $text" -ForegroundColor Green }
function Run($exe, [string[]]$arguments) {
  & $exe @arguments
  if ($LASTEXITCODE -ne 0) { throw "'$exe $($arguments -join ' ')' did not finish (exit code $LASTEXITCODE)." }
}
try {
  Write-Host ''
  Write-Host '  THE Downloader is updating. This window closes by itself when it is done.'
  Step 'Waiting for the app to close'
  try { Wait-Process -Id $AppPid -Timeout 60 -ErrorAction Stop } catch { }
  Start-Sleep -Seconds 2
  Set-Location -LiteralPath $Project
  Step 'Getting the new version from GitHub'
  Run 'git' @('pull', '--ff-only', 'origin', 'main')
  Step 'Updating the engine'
  # The app's Python lives inside the project folder. One installed by hand can be removed or
  # reinstalled elsewhere, and then the app could not even start to say what is wrong.
  $env:UV_PYTHON_INSTALL_DIR = Join-Path $Project '.python'
  Run 'uv' @('python', 'install', '--no-bin', '--no-registry')
  Run 'uv' @('sync', '--managed-python')
  Step 'Rebuilding the screens'
  Set-Location -LiteralPath (Join-Path $Project 'ui')
  Run 'npm' @('ci', '--no-audit', '--no-fund')
  Run 'npm' @('run', 'build')
  Step 'Done. Opening the app again.'
  Start-Process -FilePath $Python -ArgumentList '-m', 'thedownloader.window' -WorkingDirectory $Project
  Start-Sleep -Seconds 2
} catch {
  Write-Host ''
  Write-Host "  The update did not finish: $($_.Exception.Message)" -ForegroundColor Red
  Write-Host '  Your downloads and settings are untouched. Open the app as usual and try again later,'
  Write-Host '  or run "git pull", "uv sync", then "npm ci" and "npm run build" in the ui folder.'
  Read-Host '  Press Enter to close this window'
}
"""


def start_update(app_pid: int) -> None:
    """Start the update in its own window. The app must close right after this."""
    if from_setup():
        _start_setup(app_pid)
        return
    status = check()
    if not status["can_update"]:
        raise UpdateError(status["reason"] or "You already have the newest version.")
    missing = [name for name in ("git", "uv", "npm") if not shutil.which(name)]
    if missing:
        raise UpdateError(f"{' and '.join(missing)} cannot be found, so the update cannot run.")
    python = Path(sys.executable).with_name("pythonw.exe")
    script = paths.data_dir() / "update.ps1"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(_SCRIPT, encoding="utf-8-sig")
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
         "-AppPid", str(app_pid), "-Project", str(project_dir()), "-Python", str(python)],
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )
