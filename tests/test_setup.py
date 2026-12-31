"""A copy from the setup: how it is recognised, how it looks for updates, and what it refuses."""

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from thedownloader import startup, updater

ROOT = Path(__file__).resolve().parents[1]
NEWS = "Some words.\n\n- **Lyrics.** A long story about them.\n- Covers in `folders`\n* **Two** things\nnot a point\n"


class Answer:
    status_code = 200

    def __init__(self, body=b"", data=None):
        self._body, self._data = body, data

    def json(self):
        return self._data

    def iter_content(self, _size):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class SetupCopy(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name) / "app"
        self.folder.mkdir()
        self.data = Path(place.name) / "data"
        (self.folder / "pyproject.toml").write_text('[project]\nversion = "1.9.0"\n', "utf-8")
        (self.folder / "installed.json").write_text(json.dumps({"version": "1.9.0", "commit": "abc1234", "date": "2026-12-31"}), "utf-8")
        self.body = b"the new setup"
        self.release = {"tag_name": "v1.10", "published_at": "2027-01-02T10:00:00Z", "body": NEWS, "assets": [
            {"name": "other.zip", "browser_download_url": "x", "digest": None},
            {"name": updater.SETUP_FILE, "browser_download_url": updater._FILES + "v1.10/" + updater.SETUP_FILE,
             "digest": "sha256:" + hashlib.sha256(self.body).hexdigest()}]}
        for patch in (mock.patch.object(updater, "project_dir", lambda: self.folder), mock.patch.object(updater.paths, "data_dir", lambda: self.data),
                      mock.patch.object(updater, "_ask", self.ask)):
            patch.start()
            self.addCleanup(patch.stop)

    def ask(self, url, **_more):
        return Answer(data=self.release) if url == updater._LATEST else Answer(self.body)

    def test_says_what_it_is(self):
        self.assertEqual(updater.version(), {"number": "1.9.0", "commit": "abc1234", "date": "2026-12-31", "git": False, "setup": True})

    def test_finds_a_newer_one(self):
        found = updater.check()
        self.assertTrue(found["can_update"])
        self.assertEqual(found["behind"], 1)
        self.assertEqual(found["changes"], ["Lyrics", "Covers in folders", "Two"])

    def test_same_or_older_is_no_update(self):
        for tag in ("v1.9", "v1.9.0", "v1.8.7", "v0.99"):
            self.release["tag_name"] = tag
            found = updater.check()
            self.assertEqual((found["behind"], found["can_update"], found["changes"]), (0, False, []), tag)

    def test_a_release_without_a_setup(self):
        self.release["assets"] = []
        found = updater.check()
        self.assertFalse(found["can_update"])
        self.assertIn("no setup file", found["reason"])

    def test_a_file_from_elsewhere_or_without_a_checksum_is_not_offered(self):
        file = self.release["assets"][1]
        for change in ({"browser_download_url": "https://github.com.evil.example/" + updater.SETUP_FILE}, {"digest": None}, {"digest": "sha256:12"}, {"digest": "md5:" + "0" * 64}):
            self.release["assets"][1] = {**file, **change}
            self.assertFalse(updater.check()["can_update"], change)

    def test_starts_the_new_setup(self):
        with mock.patch.object(updater.subprocess, "Popen") as started:
            updater.start_update(4321)
        command = started.call_args.args[0]
        self.assertEqual(command[1:], ["/update", "4321", "/folder", str(self.folder)])
        self.assertEqual(Path(command[0]).read_bytes(), self.body)
        updater.check()   # the next look tidies up
        self.assertFalse(Path(command[0]).exists())

    def test_a_damaged_setup_is_never_started(self):
        self.body = b"something else"
        with mock.patch.object(updater.subprocess, "Popen") as started, self.assertRaisesRegex(updater.UpdateError, "damaged"):
            updater.start_update(1)
        started.assert_not_called()
        self.assertEqual(list(self.data.rglob("*.exe")), [])

    def test_nonsense_from_github(self):
        for nonsense in ([], None, {"tag_name": "v2"}, {"tag_name": "v2", "assets": [None]}):
            self.release = nonsense
            with self.assertRaises(updater.UpdateError):
                updater.check()

    def test_own_tools_come_first(self):
        tools = self.folder / "tools"
        tools.mkdir()
        (tools / "ffmpeg.exe").write_bytes(b"")
        with mock.patch.object(startup, "TOOLS", tools):
            self.assertEqual(startup.find_program("ffmpeg"), str(tools / "ffmpeg.exe"))
            self.assertIn("run it again", startup.check_ffmpeg(mock.Mock(ffmpeg_path=str(tools / "gone.exe"))).fix)


class SetupFiles(unittest.TestCase):
    """The setup is written in another language, so what both sides have to agree on is compared here."""

    def test_the_same_names_on_both_sides(self):
        from thedownloader import APP_NAME
        from thedownloader.window import APP_ID

        work = (ROOT / "setup" / "Work.cs").read_text("utf-8")
        self.assertIn(f'Name = "{APP_NAME}"', work)
        self.assertIn(f'Id = "{APP_ID}"', work)
        self.assertIn(updater.SETUP_FILE, (ROOT / "setup" / "build.py").read_text("utf-8"))

    def test_what_is_fetched_is_pinned(self):
        lines = [line for line in (ROOT / "setup" / "parts.txt").read_text("utf-8").splitlines() if line and not line.startswith("#")]
        self.assertEqual([line.split("|")[0].strip() for line in lines], ["ffmpeg", "Deno"])
        for line in lines:
            _name, version, url, digest, size, files = (part.strip() for part in line.split("|"))
            self.assertTrue(url.startswith("https://github.com/") and version in url, url)
            self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", digest) and int(size) > 1_000_000 and files)


if __name__ == "__main__":
    unittest.main()
