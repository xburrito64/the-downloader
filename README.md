# THE Downloader

A small Windows app that downloads music and videos from **YouTube** and songs from your own **Spotify** playlists, in one window, in a pixel-art forest.

![The Home screen: a link box, a wooden sign saying "Paste a link to begin", and a pixel-art pine forest](docs/home.png)

- **YouTube:** single videos and whole playlists, as audio or video (Best, 1080p or 720p).
- **Spotify:** tracks, albums, and playlists you own or collaborate on. Spotify gives no audio, so each song is matched to the same recording on YouTube Music, then tagged with Spotify's title, artist, album and cover.
- **Original quality by default.** Audio is kept as YouTube sends it (usually Opus), without converting it again. mp3 is one click away.
- **A queue that survives a restart.** Pause, resume, cancel, try again, and a Library of everything you downloaded.
- **It waits instead of failing.** When YouTube slows you down or the internet is gone, the queue keeps everything and carries on by itself.
- **It repairs itself.** When YouTube changes something, the app gets a newer yt-dlp on its own, tests it first, and goes back if it is bad.
- **Your own Spotify playlists are there by themselves,** as lanterns in a big tree. Each says how many songs are new, and one click gets only those. Liked Songs too.
- **It works without Spotify too:** type a song on Home and pick it, or open a song list (`.csv`, `.txt`, `.m3u`) from another app.
- **Your playlists can be kept as song lists,** one small file each, brought up to date by themselves. If Spotify ever shuts the app out, you still have them.
- **Play a playlist** from its lantern, in Spotify's order, in the player you already use. If you want, each folder also gets a playlist file (`.m3u`) for other players and the phone.
- **Make a present of a playlist**: a wrapped box in a folder that opens and plays on any computer, with the songs, the cover and a song list to print.
- **See whether every song is home**: each lantern says which of its songs are still in the download folder, and puts them away.
- **Playlists get their own folder,** for example `Spotify\Jammies\`. A song that is in two playlists is copied into both, not downloaded twice.
- **It knows your music folder.** Move songs wherever you keep your music, by hand or with **Put away**: choose that folder in Settings, and nothing in it is downloaded again.
- **To the phone.** When Windows shows your Android phone in the Explorer, the app sends it the songs it does not have yet, without a cable. It never deletes anything there.
- **Lyrics**, if you want them: a small `.lrc` file beside each song, which music players light up line by line. Off at first, because Spotify's rules for apps don't allow them together with its songs.
- **Playlist covers** in their folders, if you want, so the Explorer shows them.
- **Pick another match** when a Spotify song was matched to the wrong recording, and hear each one first, right in the app.
- **Light on your PC:** about 140 MB of memory when idle and about 210 MB while downloading. It uses no processor time while waiting.

![The Playlists screen: a big tree at night with playlists as glowing lanterns, and fireflies for new songs](docs/playlists.png)

![The Queue screen: finished downloads with wooden "Got it" stamps, and small mushrooms on the forest floor](docs/queue.png)

![The Settings screen: a village of five mushroom houses, each for one group of settings](docs/settings.png)

## Before you use it

This is a personal project, shared as it is.

- **YouTube's Terms of Service do not allow downloading** except where YouTube itself offers a download button. Only download what you have the right to keep, such as your own uploads, freely licensed videos, or content whose owner allows it. You are responsible for how you use this app.
- **No audio is ever taken from Spotify.** The app only reads track details through Spotify's official Web API, with your own login, and only from playlists you own or collaborate on.
- THE Downloader is not affiliated with YouTube, Google or Spotify.

## Install (Windows 10 or 11)

1. Download **THE-Downloader-Setup.exe** from the [newest release](https://github.com/xburrito64/the-downloader/releases/latest) and double-click it.
2. Windows may say that it protected your PC, because the file has no paid signature. Click **More info**, then **Run anyway**.
3. Click **Install**. The setup fetches ffmpeg and Deno from their makers (about 160 MB), puts everything into one folder of yours and needs no administrator. After that, **THE Downloader** is on the desktop and in the Start menu.

To take it away again: Windows Settings, Apps, THE Downloader, Uninstall. Your music and videos always stay.

### From the source instead

For people who want to change the code. Not needed for using the app.

1. Install the tools it needs. In a terminal:

   ```
   winget install astral-sh.uv
   winget install Gyan.FFmpeg
   winget install DenoLand.Deno
   winget install OpenJS.NodeJS.LTS
   ```

   uv runs the Python side, ffmpeg converts audio and video, Deno lets yt-dlp read YouTube, and Node.js builds the window's screens once. Close and reopen the terminal afterwards.

2. Get the code and build it:

   ```
   git clone https://github.com/xburrito64/the-downloader.git
   cd the-downloader
   uv sync
   cd ui
   npm install
   npm run build
   cd ..
   ```

3. Add it to the Start menu and the desktop:

   ```
   uv run thedownloader shortcuts
   ```

   From then on, open **THE Downloader** like any other app, with its mushroom icon. To keep it on the taskbar, right-click it in the Start menu and pick "Pin to taskbar". `uv run thedownloader shortcuts --remove` takes the shortcuts away again.

   Without shortcuts, `uv run thedownloader app` opens it from a terminal.

If something is missing, the app says so in **Settings**, under "What the app needs".

## Spotify setup (only for your Spotify playlists and links)

The welcome at the first start goes through this with you, step by step. Spotify asks for a Premium account.

1. Go to the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), log in, and create an app. If it asks for an API, tick **Web API**.
2. Add this Redirect URI: `http://127.0.0.1:43117/callback`
3. Copy the app's **Client ID** into THE Downloader's Settings, then press **Log in to Spotify**.

No client secret is needed. The login is stored on your PC only, in `%LOCALAPPDATA%\THE Downloader`.

## Updates

The app looks for a new version a few seconds after it opens, and **Settings → The app** has a **Look for a new one** button. When a new version is ready, the status bar says so. **Update and restart** closes the app, updates it in a small window of its own, and opens it again. A copy from the setup fetches the new setup for that and checks it first; a copy from the source uses git, uv and npm. Your downloads, history and settings stay as they are.

The engine that talks to YouTube (yt-dlp, with ytmusicapi for finding songs) renews itself in between, from PyPI. See **Settings → The app**.

## Where things go

- Downloads: `Downloads\THE Downloader\YouTube` and `...\Spotify` by default. Folder and file names can be changed in Settings.
- Settings, history and the login: `%LOCALAPPDATA%\THE Downloader`.

## From the terminal

Everything also works without the window. `uv run thedownloader --help` lists the commands, for example:

```
uv run thedownloader download "https://www.youtube.com/watch?v=..."
uv run thedownloader match "Artist" "Song title"
uv run thedownloader check
```

The checks that every change has to pass: `uv run python -m unittest`. The setup file is built with `uv run python setup/build.py`.

## Licence

MIT, see [LICENSE](LICENSE). The libraries, fonts and programs it builds on, and their licences, are listed in [THIRD_PARTY.md](THIRD_PARTY.md). The full development log is in [SPEC.md](SPEC.md).
