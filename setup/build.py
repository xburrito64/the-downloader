"""Builds the one file people double-click: dist/THE-Downloader-Setup.exe.

Run:  uv run python setup/build.py            (needs uv, and node for the screens)

Inside are the app, its screens and its own Python with the libraries from uv.lock. ffmpeg and Deno are not:
the setup fetches them from their makers (parts.txt). The setup itself is Work.cs and Look.cs, compiled by the
C# compiler that every Windows has, so no other tool is needed.
"""

import compileall
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "build" / "setup"
APP = BUILD / "app"
OUT = ROOT / "dist"
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
# Parts of Python the app never uses.
NOT_NEEDED = ("include", "libs", "tcl", "Scripts", "BUILD", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/turtle.py", "Lib/ensurepip",
              "Lib/lib2to3", "Lib/venv", "Lib/site-packages", "Lib/pydoc_data", "DLLs/_tkinter.pyd", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "Lib/EXTERNALLY-MANAGED")


def run(*command, **more) -> str:
    result = subprocess.run([str(part) for part in command], capture_output=True, text=True, encoding="utf-8", errors="replace", **more)
    if result.returncode:
        sys.exit(f"{Path(str(command[0])).name} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def python() -> Path:
    """uv's own Python (python-build-standalone), a copy that can be carried around."""
    places = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(ROOT / "build" / "python")}
    run("uv", "python", "install", "--no-bin", "--no-registry", "3.13", env=places, cwd=ROOT)
    found = Path(run("uv", "python", "find", "--managed-python", "--no-project", "3.13", env=places, cwd=BUILD))
    home = found.resolve().parent
    if (ROOT / "build" / "python") not in home.parents:
        sys.exit(f"Not a Python that can be handed on: {home}")
    return home


def main() -> None:
    shutil.rmtree(BUILD, ignore_errors=True)
    APP.mkdir(parents=True)
    OUT.mkdir(exist_ok=True)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]

    print("screens")
    run("node", "node_modules/vite/bin/vite.js", "build", cwd=ROOT / "ui")
    shutil.copytree(ROOT / "ui" / "dist", APP / "ui" / "dist")

    print("python")
    shutil.copytree(python(), APP / "python")
    for name in NOT_NEEDED:
        path = APP / "python" / name
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    for path in (APP / "python").rglob("*.pdb"):
        path.unlink()

    print("libraries")
    libraries = APP / "python" / "Lib" / "site-packages"
    wanted = BUILD / "libraries.txt"
    wanted.write_text(run("uv", "export", "--frozen", "--no-dev", "--no-emit-project", cwd=ROOT), "utf-8")
    run("uv", "pip", "install", "--quiet", "--require-hashes", "--no-compile", "--link-mode=copy", "--python", APP / "python" / "python.exe",
        "--break-system-packages", "--target", libraries, "-r", wanted, cwd=BUILD)
    shutil.rmtree(libraries / "bin", ignore_errors=True)
    (libraries / ".lock").unlink(missing_ok=True)
    (libraries / "thedownloader.pth").write_text("../../../src\n", "utf-8")

    print("app")
    shutil.copytree(ROOT / "src", APP / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "pyproject.toml", APP)
    licences = APP / "licences"
    licences.mkdir()
    for name in ("LICENSE", "THIRD_PARTY.md", "ui/src/fonts/OFL.txt", "setup/GPL-3.txt"):
        shutil.copy(ROOT / name, licences)
    shutil.copy(APP / "python" / "LICENSE.txt", licences / "Python.txt")
    commit = run("git", "log", "-1", "--format=%h", cwd=ROOT)
    (APP / "installed.json").write_text(json.dumps({"version": version, "commit": commit, "date": date.today().isoformat()}), "utf-8")

    # Ready to run, so the first start is as quick as the second. Not tied to the files' times, which a zip rounds.
    for folder in (APP / "python" / "Lib", APP / "src"):
        compileall.compile_dir(folder, quiet=2, workers=0, invalidation_mode=compileall.py_compile.PycInvalidationMode.UNCHECKED_HASH) \
            if sys.version_info[:2] == (3, 13) else sys.exit("Run this with Python 3.13, the version that is packed.")

    print("setup")
    (BUILD / "version.txt").write_text(version, "utf-8")
    number = ".".join((version.split(".") + ["0"] * 4)[:4])
    (BUILD / "About.cs").write_text(
        "using System.Reflection;\n[assembly: AssemblyTitle(\"THE Downloader Setup\")]\n[assembly: AssemblyProduct(\"THE Downloader\")]\n"
        f"[assembly: AssemblyVersion(\"{number}\")]\n[assembly: AssemblyFileVersion(\"{number}\")]\n", "utf-8")
    compile_setup(APP / "Uninstall.exe", None)
    packed = BUILD / "app.zip"
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(APP.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(APP).as_posix())
    result = OUT / "THE-Downloader-Setup.exe"
    compile_setup(result, packed)
    size = sum(path.stat().st_size for path in APP.rglob("*") if path.is_file())
    print(f"{result}\n{result.stat().st_size / 1e6:.1f} MB, unpacked {size / 1e6:.0f} MB, version {version}\nSHA-256 {hashlib.sha256(result.read_bytes()).hexdigest()}")


def compile_setup(result: Path, packed: Path | None, parts: Path = HERE / "parts.txt") -> None:
    carried = {"version.txt": BUILD / "version.txt", "parts.txt": parts, "forest.png": ROOT / "ui/src/art/forest.png",
               **{name: HERE / "art" / name for name in ("jersey15.ttf", "nunito600.ttf", "nunito800.ttf")}}
    if packed:
        carried["app.zip"] = packed
    run(CSC, "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001", f"/out:{result}",
        f"/win32icon:{ROOT / 'src/thedownloader/assets/icon.ico'}", f"/win32manifest:{HERE / 'setup.manifest'}",
        *(f"/r:{name}.dll" for name in ("System.Core", "System.Drawing", "System.Windows.Forms", "System.IO.Compression", "System.IO.Compression.FileSystem")),
        *(f"/resource:{path},{name}" for name, path in carried.items()), HERE / "Work.cs", HERE / "Look.cs", BUILD / "About.cs")


if __name__ == "__main__":
    main()
