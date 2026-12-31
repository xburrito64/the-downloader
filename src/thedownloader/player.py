"""Plays songs in the program that Windows opens songs with, in the order they are given.

There are two kinds of programs, and they need to be asked differently:

- Windows' own Media Player, and other apps from the Store, may only open files they are handed. In a playlist
  file they are refused every song outside of Windows' Music folder. So they get the songs themselves.
- Ordinary programs, such as VLC, get a playlist file. A command line has no room for hundreds of songs.
"""

import ctypes
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path

_PROGID, _APP_ID = 20, 21  # what Windows can be asked about a kind of file


class CannotPlay(Exception):
    pass


def _asked(what: int, of: str) -> str:
    size = wintypes.DWORD(1024)
    text = ctypes.create_unicode_buffer(size.value)
    failed = ctypes.windll.shlwapi.AssocQueryStringW(0, what, of, None, text, ctypes.byref(size))
    return "" if failed else text.value


def _store_app(kind: str) -> str:
    """The app from the Store that opens this kind of file, "" when it is an ordinary program."""
    program = _asked(_PROGID, kind)
    if not program.startswith("AppX"):
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{program}\Application") as key:
            return winreg.QueryValueEx(key, "AppUserModelID")[0]
    except OSError:
        return ""


def play(songs: list[Path], playlist: Path) -> None:
    """playlist: a file with the same songs, for programs that take one."""
    app = _store_app(songs[0].suffix)
    if app:
        _hand_over(app, songs)
        return
    program = _asked(_PROGID, songs[0].suffix)
    if not program:
        raise CannotPlay("Windows doesn't know a program for these songs yet. Open one of them in the Explorer first, and pick one.")
    _open_with(program, playlist)


class _Execute(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("mask", wintypes.ULONG), ("window", wintypes.HWND), ("verb", wintypes.LPCWSTR),
                ("file", wintypes.LPCWSTR), ("parameters", wintypes.LPCWSTR), ("folder", wintypes.LPCWSTR), ("show", ctypes.c_int),
                ("instance", wintypes.HINSTANCE), ("list", ctypes.c_void_p), ("class_name", wintypes.LPCWSTR),
                ("class_key", wintypes.HKEY), ("hot_key", wintypes.DWORD), ("icon", wintypes.HANDLE), ("process", wintypes.HANDLE)]


def _open_with(program: str, file: Path) -> None:
    """Open a file with the program that songs are opened with, whatever its own kind is opened with."""
    ask = _Execute(size=ctypes.sizeof(_Execute), mask=0x1 | 0x400, file=str(file), show=1, class_name=program)  # by class, no message
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(ask)):
        raise CannotPlay("The player could not be opened.")


def _guid(text: str):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _method(thing: ctypes.c_void_p, number: int, *kinds):
    """One of the functions of a Windows object, by its place in its table."""
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *kinds)(table[number])


def _hand_over(app: str, songs: list[Path]) -> None:
    ole, shell = ctypes.WinDLL("ole32"), ctypes.WinDLL("shell32")
    shell.ILCreateFromPathW.argtypes, shell.ILCreateFromPathW.restype = [wintypes.LPCWSTR], ctypes.c_void_p
    shell.ILFree.argtypes = [ctypes.c_void_p]
    begun = ole.CoInitializeEx(None, 2)
    places = [place for place in (shell.ILCreateFromPathW(str(song)) for song in songs) if place]
    manager, files = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if not places:
            raise CannotPlay("These songs are not there any more.")
        # IApplicationActivationManager, and an IShellItemArray with the songs
        failed = ole.CoCreateInstance(_guid("45BA127D-10A8-46EA-8AB7-56EA9078943C"), None, 4,
                                      _guid("2e941141-7f97-4756-ba1d-9decde894a3d"), ctypes.byref(manager)) \
            or shell.SHCreateShellItemArrayFromIDLists(len(places), (ctypes.c_void_p * len(places))(*places), ctypes.byref(files))
        if failed:
            raise CannotPlay("The player could not be opened.")
        ole.CoAllowSetForegroundWindow(manager, None)
        process = wintypes.DWORD()
        try:
            _method(manager, 4, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD))(
                manager, app, files, "open", ctypes.byref(process))
        except OSError as exc:
            raise CannotPlay(f"The player could not be opened ({exc.strerror or exc}).") from exc
    finally:
        for thing in (manager, files):
            if thing:
                _method(thing, 2)(thing)  # Release
        for place in places:
            shell.ILFree(place)
        if begun >= 0:
            ole.CoUninitialize()
