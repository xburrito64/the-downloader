# Spec: THE Downloader

A Spotify + YouTube downloader app. Version 2 of the spec, rewritten Nov 16, 2026 after a review of the first draft.

This file is the single source of truth for the project. It has two parts:

- **Sections 1–11** describe what is being built and why.
- **Section 12 (Development log)** records every step of development as it happens. It is updated at the end of each milestone, and whenever a decision changes.

## 1. Goal

One personal desktop app that downloads music from **Spotify links** (my own playlists, plus tracks and albums) and media from **YouTube links** (videos, playlists), in a single clean and good-looking interface. It runs locally on my Windows PC, in its own window. It is for my own use. If it turns out clean, I may put it on GitHub under MIT, but the app comes first and publishing is optional.

**Top priority besides working correctly: efficiency.** Low memory use, low CPU use, and a UI that always feels smooth.

## 2. Key decisions (and why)

| Decision | Why |
| --- | --- |
| **Engine in Python** | yt-dlp is Python and is the only tool that keeps up with YouTube's changes. Any other language would still have to launch it underneath. The heavy work (network, ffmpeg conversion) does not run in Python anyway, so a rewrite in a "faster" language would save little and add fragility. |
| **No spotDL** | It is a large dependency that brings its own web server and many extras, and since Spotify's 2026 API changes it runs in a reduced mode with frequent rate-limit blocks. A small Spotify module of my own is lighter and more reliable. This replaces the first draft's plan. |
| **Spotify through the official API, with my own login** | Since February 2026, Spotify developer apps require Premium on the owner's account (I have it), and the API only returns the tracks of playlists I own or collaborate on. That matches my use: my own playlists. |
| **Matching through YouTube Music search** | Spotify provides no audio. Each Spotify track is matched to a YouTube Music result and downloaded with yt-dlp. |
| **No re-encoding by default** | YouTube audio is already Opus or AAC. Keeping it as-is is near-instant and loses no quality. Converting (for example to mp3) costs CPU and lowers quality, so it is optional. |
| **Own window from the start** | The UI is a web front end shown in a native window through pywebview, which uses the WebView2 component already built into Windows 11. No bundled browser. |
| **UI separate from the engine** | The engine knows nothing about screens. The look can be redesigned without touching download logic. |
| **Front end in Svelte** | It compiles to a very small bundle with no heavy runtime, which suits the efficiency goal, and its component structure makes restyling easy. |
| **Use libraries, don't copy code** | yt-dlp and the other libraries are imported as dependencies. YoutubeDownloader is used only as feature inspiration (quality picker, queue, progress display). |
| **Update-friendly** | yt-dlp stays a normal dependency that updates in one command, and the app shows its version. |
| **Project lives in `C:\Dev`, not OneDrive** | The dependencies are tens of thousands of small files. OneDrive syncing them causes slowdowns and file-lock errors. |

## 3. Architecture

| Layer | Job | Tech |
| --- | --- | --- |
| Window | Native window that displays the UI | pywebview (WebView2) |
| UI | Screens, link box, queue view, library view, settings | Svelte, built with Vite into static files |
| API | Receives links, exposes queue, progress and settings to the UI | Starlette + uvicorn on 127.0.0.1 only, protected by a session token, server-sent events for live progress |
| Core | Detects link type, builds jobs, runs them in a worker queue, handles retries | Plain Python modules |
| Providers | One module per source, same interface: `resolve(link)` then `download(item)` | `spotify` (official Web API + YouTube Music matching), `youtube` (yt-dlp) |
| Tagging | Writes title, artist, album, cover art and track number into files | mutagen |
| Storage | Queue, history, settings | SQLite, plus one config file kept outside the repo |

The provider interface is the important part. Adding a third source later (for example SoundCloud through yt-dlp) should mean one new module and no change to the UI.

### How a Spotify download works

1. I log in to Spotify once from the Settings screen. The app keeps the login token locally.
2. The app reads the track list (title, artists, album, duration, cover, track number, and ISRC code when Spotify provides it).
3. For each track it searches YouTube Music and scores the candidates by title, artist and duration.
4. The preview shows the chosen match. If it looks wrong (live version, remix), I can pick another candidate.
5. yt-dlp downloads the audio, then mutagen writes the Spotify metadata and cover art into the file.

## 4. Efficiency rules

These apply to every milestone.

- Downloads stream straight to disk. Nothing large is held in memory.
- At most 2–3 downloads run at once (adjustable in Settings).
- Only one download at a time reads a video's details, because that step starts Deno, which takes up to 300 MB for a second or two. The downloading itself still runs in parallel.
- Audio is kept in its original format unless I ask for a conversion.
- yt-dlp and other heavy libraries are loaded only when first needed, so the app starts fast.
- Progress updates are sent to the UI a few times per second at most, not on every chunk.
- Long lists (big playlists, history) only render the rows that are visible.
- Cover art is cached on disk as small thumbnails. Full-size covers are only fetched for tagging.
- No background polling. When nothing is downloading, the app does nothing.
- Memory and startup time are measured at the end of milestones 4, 7 and 8 and written into the development log.

## 5. Features

**v1 (must have)**

- Paste one or more links into one box. The app detects the type: Spotify track, album or playlist, or YouTube video or playlist.
- Preview before downloading: title, artist, cover, duration, and number of tracks for playlists.
- For Spotify tracks, show the matched YouTube source and let me pick a different one.
- Choose format and quality. Audio: original (Opus or m4a, no conversion, the default), or converted to mp3. Video: best, 1080p, 720p. Remember my last choice.
- Download queue with live progress per item, plus pause, cancel and retry. Pause means stop and later resume from the partial file.
- Tag Spotify downloads with proper metadata and cover art.
- Choose the output folder and the naming template. Defaults: everything goes into `Downloads\THE Downloader`, with a `YouTube` folder (files named `{title}`) and a `Spotify` folder (files named `{artist} - {title}`). Templates can add subfolders, for example `{artist}/{album}/{track} - {title}`.
- History: what was downloaded, when, and where it was saved. Skip items that were already downloaded (recognised by Spotify track ID or YouTube video ID).
- Clear error messages when a track can't be found or a download fails. The rest of the queue keeps going.
- Startup check for ffmpeg, Deno and the Spotify login, with plain instructions when something is missing.

**Known limits of v1**

- Spotify playlists made by other people or by Spotify itself can't be read. Spotify's API no longer returns their tracks. The app says so clearly instead of failing silently.
- No FLAC. YouTube has no lossless audio, so a FLAC file would only be a bigger copy of the same quality.

**v2 (later, if wanted)**

- Reading public Spotify playlists from other people (would need a separate method that reads Spotify's public pages and can break).
- ~~Downloading my Spotify "Liked Songs".~~ Built, see "The lantern tree" below.
- ~~Sync a Spotify playlist: re-check it and only download new tracks.~~ Built, see "The lantern tree" below.
- ~~Lyrics embedding.~~ Built as a file beside each song, see "Lyrics and covers" below.
- Built-in player for downloaded files.
- Theme options and a more customised look.
- A button to update yt-dlp from inside the app.

## 6. Screens

1. **Home / Download**: big link box that also searches for a song by name, a button for song lists, detected-type chip, preview card(s), format and quality picker, Download button.
2. **Playlists** (added Dec 30, 2026): my own playlists as lanterns in a big tree, what is new in each, and getting only that. Below the roots, a chest keeps them as song lists.
3. **Queue**: active and waiting items with cover, progress bar, speed, and pause/cancel/retry buttons.
4. **Library / History**: grid or list of finished downloads with cover art, search, and an "open folder" button.
5. **Settings**: output folder, naming template, default format and quality, parallel downloads, Spotify login, ffmpeg and Deno check, yt-dlp version.

## 7. Look and feel

**Concept (decided Nov 16, 2026):** a slightly magical old computer program, but colourful and modern. Warm and playful, and it feels like a game.

- **Mood references:** the "program inside an old computer" feeling of Pony Island and Buddy Simulator 1984, without any horror and with nothing broken on purpose. These are references for mood only; the app gets its own original art and no assets or designs are taken from those games.
- **Motion:** juicy, game-like motion in the spirit of Balatro: things bounce, tilt, settle and react when touched.
- **Still true from before:** cover art is a main visual, and progress is shown with smooth animation.

Rules that keep this compatible with the efficiency goal:

- Animations only move and fade elements (the cheap kind for the graphics card), and stop completely when nothing is happening.
- Retro screen effects (scanlines, glow, grain) are static overlays, not constantly running animations.
- A "reduce motion" switch in Settings turns the game-like motion down.
- All colours, fonts, spacing and motion timings live in one theme file so the look is easy to change.

**When design work starts:** at milestone 6, not before. Milestones 1–5 have no visuals at all. Milestone 6 begins with a style concept (palette, fonts, one mocked-up screen, a motion sample) that I approve before any real screen is built. Collecting references and sketching ideas earlier is fine; building design earlier is not, because the screens depend on what the engine can actually report.

## 8. Requirements and dependencies

**Programs on my PC**

| Item | Purpose | Status on Nov 16, 2026 |
| --- | --- | --- |
| Python 3.13 | Runtime for the engine | Installed |
| uv | Creates the Python environment and installs dependencies | Installed |
| Node.js | Only needed to build the UI, not to run the app | Installed (v24) |
| git | Version history | Installed |
| ffmpeg | Merging video and audio, conversion | **Missing, must be installed** |
| Deno | JavaScript runtime that yt-dlp now needs for YouTube | **Missing, must be installed** |

ffmpeg and Deno are never bundled with the project.

**Python libraries**

| Library | Purpose |
| --- | --- |
| yt-dlp + yt-dlp-ejs | Downloading from YouTube. Kept updatable, never copied into the project. |
| ytmusicapi | Searching YouTube Music to match Spotify tracks |
| requests | Direct calls to the Spotify Web API for my playlists, tracks and albums, and downloading cover art. spotipy is not used (decided at milestone 3). |
| mutagen | Tagging |
| Starlette + uvicorn | Local API server. FastAPI was planned and dropped at milestone 5 after measuring it (13 MB more memory, half a second more startup). |
| pywebview | The app window |

**Spotify setup (one time, done by me)**

- Create one app in the Spotify developer dashboard at https://developer.spotify.com/dashboard (requires my Premium account).
  - Redirect URI: exactly `http://127.0.0.1:43117/callback`
  - API used: Web API
- Copy the app's client ID. The client secret is not needed and should not be given to anyone.
- Log in once: `uv run thedownloader spotify-login --client-id MY_CLIENT_ID` (later from the Settings screen). The login token is stored in `%APPDATA%\THE Downloader\spotify.token`, never in the repo.

## 9. Licensing and repo rules (only matters if I publish)

- My own code: MIT license.
- Add a `THIRD_PARTY.md` crediting every library used and the inspiration from YoutubeDownloader, with each project's license name and link.
- Before the first public release, check the license of every dependency in the lockfile.
- Don't include ffmpeg or Deno binaries, API keys, login tokens, or downloaded media in the repo.
- The README states that the tool is for personal use and that downloading may conflict with YouTube's and Spotify's terms of service.

## 10. Open questions for me to decide

None at the moment.

Decided on Nov 16, 2026: language and architecture, Spotify method, own window, project location, app name (THE Downloader), look concept (section 7), output folder layout (section 5).

## 11. Build order

Each milestone is checked before the next one starts, and each one ends with an entry in the development log.

1. **Skeleton**: project structure, Python environment, dependency list, config loading, startup check for ffmpeg, Deno and Spotify login.
2. **YouTube provider**: resolve a link, list playlist items, download audio or video with the chosen quality. Tested in the terminal, with no UI.
3. **Spotify provider**: login, read track, album and own-playlist links, match to YouTube Music, download, tag with cover art. Tested in the terminal.
4. **Core queue**: worker queue with progress events, pause, retry, cancel, SQLite history, duplicate skip.
5. **API**: endpoints and live progress for the UI.
6. **Design concept**: palette, fonts, one mocked-up screen and a motion sample, approved by me before any real screen is built. **This is where design work starts.**
7. **UI v1 in its window**: Home, Queue, Library, Settings, in that order. Built to work, in the approved base style only: the palette, the two fonts, the cards and the basic motion from the concept. No extra art, no elaborate effects. **Design stays simple here on purpose.**
8. **Polish, and the real design pass**: this is where the design is worked out properly, together: mascot, stamp, empty-screen pictures, extra animation and detail. Also error messages, empty states and the efficiency measurements. **This is where we go hard on design.**
9. **Repo hygiene** (only if publishing): README, `THIRD_PARTY.md`, license, screenshots.

### Working rules for Claude Code

- Read the current docs and source of yt-dlp, ytmusicapi and the Spotify Web API before writing code against them. They change often, so don't rely on memory.
- Do not copy code out of spotDL or YoutubeDownloader.
- Keep providers behind one shared interface, and keep the UI free of download logic.
- One failing track must never stop a whole playlist or queue.
- Explain each major decision briefly, so I can follow why it was done that way.
- After each milestone: tell me what works and how to try it, and add the log entry below.

## 12. Development log

Newest entry at the bottom. Each entry records: date, what was done, decisions made and why, what was tested and the result, how to try it, and anything left open.

### Milestone status

| # | Milestone | Status |
| --- | --- | --- |
| 0 | Spec review and planning | Done, Nov 16, 2026 |
| 1 | Skeleton | Done, Nov 16, 2026 |
| 2 | YouTube provider | Done, Nov 16, 2026 |
| 3 | Spotify provider | Done, Nov 16, 2026 |
| 4 | Core queue | Done, Nov 16, 2026 |
| 5 | API | Done, Nov 16, 2026 |
| 6 | Design concept | Direction approved Nov 16, 2026. Deep green `#063420` with the Foxglove pink accent |
| 7 | UI v1 in its window | Done, Nov 17, 2026. Tried by hand by me |
| 8 | Polish and the real design pass | Done, Nov 17, 2026 |
| 9 | Repo hygiene | Done, Nov 17, 2026. Public at https://github.com/xburrito64/the-downloader |

### Nov 16, 2026: Milestone 0, spec review and planning

**What was done**

- Reviewed the first draft of the spec against the current state of Spotify, yt-dlp and spotDL.
- Rewrote the spec as this version 2.
- Created the project folder at `C:\Dev\Youtube-Spotify-Downloader`. The original folder inside OneDrive was empty.
- Checked which required programs are installed (table in section 8).

**What the review found**

- Spotify changed its developer rules in February 2026: Premium is required, and playlist tracks are only returned for playlists the logged-in user owns or collaborates on. The first draft's "free client ID and secret" plan no longer works as written.
- spotDL now defaults to a reduced keyless mode, and users report 24-hour rate-limit blocks.
- yt-dlp needs an external JavaScript runtime (Deno recommended) and the `yt-dlp-ejs` package for YouTube since November 2025. The first draft only checked for ffmpeg.
- FLAC output would not be real lossless audio.
- yt-dlp has no true pause. It is implemented as stop and resume.
- Spotify-to-YouTube matching can pick the wrong version, so the preview needs a way to choose another match.

**Decisions made by me**

- I have Spotify Premium, and I mostly download my own playlists, so the official API is the Spotify method.
- The app opens in its own window from the start.
- The project moves out of OneDrive into `C:\Dev`.

**Decisions made by Claude Code**

- Python stays as the engine language; spotDL is dropped; Svelte for the UI; pywebview for the window; original audio format as the default. Reasons are in section 2.

**Not done yet**

- Nothing has been built. No code exists.
- ffmpeg and Deno are not installed.
- The three questions in section 10 are open.

**Sources checked**

- Spotify February 2026 migration guide: https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide
- Spotify July 2026 quota update: https://developer.spotify.com/blog/2026-07-23-web-api-quota-updates
- yt-dlp JavaScript runtime announcement: https://github.com/yt-dlp/yt-dlp/issues/15012
- spotDL v4.5.0 release notes: https://newreleases.io/project/github/spotDL/spotify-downloader/release/v4.5.0

### Nov 16, 2026: Milestone 1, skeleton

**Decisions made by me**

- App name: THE Downloader.
- Look concept: a slightly magical old computer program, colourful, modern, warm and game-like (section 7).
- Output: one downloads folder with a `YouTube` and a `Spotify` folder inside, files directly in them.

**What was done**

- Installed ffmpeg 9.0.2 and Deno 2.9.8 with winget.
- Created the Python project with uv (Python 3.13) and a git repository. Nothing is committed yet.
- Added the first dependency: yt-dlp 2026.10.26, which brings yt-dlp-ejs 0.8.0 with it. Other libraries are added in the milestone that first uses them, so each one is checked against its current docs at that point.
- Wrote the skeleton in `src/thedownloader/`:
  - `paths.py`: where settings, the Spotify token and the history database live (all outside the repo).
  - `config.py`: settings with built-in defaults, loaded from and saved to one JSON file.
  - `startup.py`: the startup check for ffmpeg, Deno, yt-dlp and Spotify.
  - `providers/base.py`: the shared interface both sources will implement (`resolve` and `download`).
  - `cli.py`: terminal commands used to test milestones before the UI exists.
- Added a design-concept milestone (now milestone 6) before the UI build, so the style is agreed before screens are built.

**Decisions made by Claude Code**

- **Settings are a JSON file in `%APPDATA%\THE Downloader`**, not in the project folder. The Settings screen will write it, so it needs no hand editing, and it can never end up in the repo.
- **Unknown or wrongly typed settings are ignored** and replaced by defaults, so an old settings file keeps working after updates.
- **The startup check reads the PATH stored in Windows**, not only the one the app was started with. Otherwise a tool installed while the app is open would be reported as missing until a restart.
- **Spotify is reported as "not set" rather than "missing"**, because YouTube downloads work without it.

**What was tested**

- `thedownloader check` reports ffmpeg, Deno and yt-dlp as OK and Spotify as not set. Passed.
- Settings: partial file, wrong value type, unknown key, save and reload. Passed.
- A settings file saved with a hidden byte-order marker (as Notepad and PowerShell do) failed to load at first. Fixed, then passed.
- A broken settings file gives a clear error message. Passed.

**How to try it**

In a terminal in the project folder:

- `uv run thedownloader check` shows the startup check.
- `uv run thedownloader init-config` creates the settings file with default values.

**Not done yet**

- No downloading exists. That starts with milestone 2.
- The Spotify app and login are set up in milestone 3.
- An old, dead PATH entry on this PC points to an old ffmpeg 7.1.1 folder in the user folder, a folder that no longer exists. It is harmless and was left alone.

### Nov 16, 2026: Milestone 2, YouTube provider

**What was done**

- Committed milestone 1 to the local git repository.
- Read the option documentation inside the installed yt-dlp 2026.10.26 before writing against it.
- Wrote `providers/youtube.py`:
  - `resolve` reads a video or playlist link and returns title, channel, duration, thumbnail and video ID for each item, without downloading.
  - `download` downloads one item as audio or video, reports progress, and can be stopped.
- Wrote `naming.py`, which turns a naming template and an item into a file path that is safe on Windows.
- Added two terminal commands: `resolve` and `download`.
- Added two error types to the shared provider interface: one for "this failed, here is why" and one for "stopped on request".

**Decisions made by Claude Code**

- **Audio "original" copies the audio stream out unchanged.** The result is usually an `.opus` file at about 128 kbps, which is the best YouTube offers. Nothing is re-encoded.
- **mp3 is converted at 192 kbps.** Higher would only make bigger files, because the source is about 128 kbps.
- **Video "best" takes the highest quality whatever the file type** (often `.mkv`). **"1080p" and "720p" prefer streams that fit a normal `.mp4`**, which plays everywhere. In both cases picture and sound are joined by copying, never re-encoded.
- **A video link that contains a playlist ID downloads only that video.** Only a real playlist link downloads the whole playlist. This avoids accidentally queuing 200 videos.
- **Channel pages and search pages are refused** with a clear message. yt-dlp would treat them as playlists with hundreds or thousands of videos.
- **Playlists are listed in one request** instead of one request per video, so a preview appears quickly. Deleted and private videos are left out of the list.
- **Progress is sent at most four times per second**, and for video (two files: picture and sound) it is calculated over both together, so the bar runs once from 0 to 100.
- **Stopping keeps the partial file**, and the next download of the same item continues from there. This is the basis for pause in milestone 4.
- **yt-dlp is loaded only when a link is first read**, so `thedownloader check` and the later app start do not pay for it.

**What was tested**

| Test | Result |
| --- | --- |
| Read a single video link | Passed |
| Read a playlist link (17 to 19 items, three different playlists) | Passed |
| Video link with a playlist ID in it gives the single video | Passed |
| Removed video, unsupported site, search page, channel page | Each gives a clear one-line error |
| Audio original (19-second video) | Passed, `.opus` |
| Audio mp3 | Passed, `.mp3` |
| Video 720p (10-minute video, 97.5 MB) | Passed, `.mp4` |
| Stop at 29%, then download again | Partial file kept; resumed from 29% and finished |
| Download an already finished file again | Skipped in 2.5 s, file not repeated |
| First 2 items of a playlist as audio | Both downloaded, Opus at about 127 kbps |
| File names with forbidden characters, `..`, reserved names such as `CON` | All made safe |

All test downloads were deleted afterwards.

**Problems found and fixed**

- Search-page links were first accepted and returned 433 "items" after 16 seconds. They are now refused.
- 720p video first came out as `.mkv`. It now prefers `.mp4`-compatible streams.
- The standard yt-dlp test video no longer exists on YouTube. That was the video, not the app; other videos work.
- An automated security review of the milestone 2 commit flagged that video titles were printed to the terminal unfiltered. A title containing terminal control codes could have moved the cursor or rewritten earlier output. All text from the internet now has control characters removed before it is printed, and file names have them removed too. Fixed in a follow-up commit.

**How to try it**

In a terminal in the project folder (replace LINK with a YouTube link in quotes):

- `uv run thedownloader resolve LINK` shows what the link contains.
- `uv run thedownloader download LINK` downloads audio in original quality.
- `uv run thedownloader download LINK --audio-format mp3` downloads mp3.
- `uv run thedownloader download LINK --video --quality 1080p` downloads video.
- `uv run thedownloader download LINK --limit 3` downloads only the first 3 items of a playlist.

Files land in `Downloads\THE Downloader\YouTube`.

**Not done yet**

- **The GitHub repository does not exist yet.** The GitHub login on this PC has expired. After `gh auth login` is run once, the repository can be created and both commits pushed.
- Downloads run one after another in the terminal. Parallel downloads, the queue, history and duplicate skip come in milestone 4.
- yt-dlp prints a harmless line "Unknown codec iamf.001.001.Opus" in the terminal for some videos. It comes from yt-dlp itself and will not be visible in the app window.
- Age-restricted and members-only videos were not tested. They need a logged-in YouTube account, which the spec does not include.

### Nov 16, 2026: Milestone 3, Spotify provider

**Question from me**

- A YouTube video downloaded as an `.opus` file. That is intended: the terminal command downloads audio only unless `--video` is added. The UI will have a visible audio/video switch so this is not a surprise.
- The "'list' is not recognized" lines came from Windows, not the app: a link containing `&` must be put in quotes in the terminal. The download itself was correct.

**What was done**

- Read the current Spotify documentation (login flow, redirect rules, the playlist endpoint renamed in February 2026) and the documentation inside the installed ytmusicapi 1.12.3 before writing against them.
- Added dependencies: ytmusicapi, requests and mutagen (the last two were already installed as parts of yt-dlp and are now listed explicitly).
- Wrote `spotify_auth.py`: browser login, storing the login, and renewing it automatically.
- Wrote `providers/spotify.py`: reads track, album and playlist links and turns them into items; downloads by matching, downloading through the YouTube provider, then tagging.
- Wrote `matching.py`: searches YouTube Music and scores each candidate.
- Wrote `tagging.py`: writes title, artists, album, track number, year, recording code and cover art into `.opus`, `.m4a` and `.mp3` files.
- Added terminal commands: `spotify-login`, `spotify-logout` and `match`.

**Decisions made by Claude Code**

- **Direct calls to Spotify instead of the spotipy library.** Spotify renamed fields and endpoints in February 2026, and the app only needs four requests. Writing them directly avoids depending on a library keeping up.
- **Login without a client secret** (the "PKCE" method Spotify recommends for desktop apps). Only the client ID is stored in settings. The app asks for the smallest permissions that work: reading my private and collaborative playlists.
- **The login listens on the fixed local port 43117.** The first version used a free port chosen at that moment, which Spotify's documentation says is allowed for `127.0.0.1`. The first real login was refused with "redirect_uri: Not matching configuration", so the port is now fixed and registered with the app exactly. If the port is ever in use, the app says so instead of failing silently.
- **How a match is scored:** 45% title, 30% artist, 25% length. Bracketed notes, "- Remastered 2011" endings and "feat." parts are ignored when comparing titles.
- **Other versions are pushed down.** If one title says live, remix, karaoke, cover, acoustic, sped up and similar and the other does not, the score drops by 0.25.
- **A different artist is never chosen automatically.** A candidate with the right title and length but the wrong artist is a cover. It stays in the list for manual picking but is capped below the automatic threshold.
- **Minimum score 0.60.** Below that, the track is reported as "not found" rather than downloading something doubtful.
- **Official audio is preferred over music videos**, which often have intros and outros. Plain videos are only searched when the song catalogue has no convincing result.
- **Podcast episodes and local files in a playlist are skipped**, because there is nothing to match.
- **A missing cover is not an error.** The file is tagged without it.
- **Spotify downloads are always audio**, whatever the video setting says.
- **If Spotify says "slow down"**, the app waits when the wait is 15 seconds or less and otherwise reports how long to wait. It never retries in a loop, which is what gets apps blocked for 24 hours.

**What was tested**

| Test | Result |
| --- | --- |
| Recognising track, album and playlist links, including `intl-de` links and `spotify:` codes | Passed |
| Refusing artist links and short `spotify.link` addresses with a clear message | Passed |
| Login link contains every part Spotify requires | Passed |
| Turning Spotify's answers into items, with canned data: paging, the new and the old field name, skipped episodes and local files | Passed |
| "Not your playlist" and "not logged in" give clear messages (canned data) | Passed |
| Real YouTube Music search for four songs | Correct recording first in all four, score 1.00 |
| A made-up song | Reported as not found |
| Full path with made-up Spotify data: match, download, tag, as `.opus` and as `.mp3` | Passed; tags and cover read back correctly, files still play |

**Problems found and fixed**

- A live version and a karaoke version first scored 0.60 and 0.59, right at the threshold. The penalty for a different version was raised; they now score 0.50 and 0.49.
- A cover band scored 0.99 because the original artist's name appeared in its title. Catalogue songs are now compared on the artist field only.
- A musical-cast recording by "Killer Queen" tied with Queen at 1.00, because "Queen" is contained in that name. Artists are now compared as whole names.
- Cover art seemed not to embed in the first test. The cause was the test image link, which refused the request; tagging itself was correct.
- An automated security review flagged that the Spotify login file was written with default file permissions. On Windows the file sits in my user-profile folder, which other accounts on the PC cannot read anyway, so this was not exploitable here. The file and its folder are now created as owner-only regardless, which covers any other system. The login is still stored as a plain file, not in the Windows credential store; any program running under my own account could read it, as with most desktop apps.

**How to try it**

- `uv run thedownloader match "Queen" "Bohemian Rhapsody" --duration 354` shows the matches for a song. This works without Spotify.
- After the Spotify setup in section 8: `uv run thedownloader resolve "SPOTIFY_LINK"` and `uv run thedownloader download "SPOTIFY_LINK"`.

**Not done yet**

- **Nothing has been tested against the real Spotify service**: the login, reading a real track, album or playlist, and Spotify's real error answers. This needs my Spotify developer app. Until it is tested, the milestone is built but not confirmed.
- `.m4a` tagging is written but was not exercised, because YouTube Music delivered Opus for every test song.
- Artists whose names are written in different scripts on Spotify and YouTube Music (for example Japanese and romanised) may be reported as not found. They can be picked by hand in the preview later.
- **The GitHub repository still does not exist.** `gh auth login` is waiting for an answer in the terminal.

### Nov 16, 2026: Milestone 3 confirmed against real Spotify, GitHub repository created

This entry closes the open points of the entry above.

**What was done**

- After I logged in to GitHub again, the repository was created as **private** at https://github.com/xburrito64/the-downloader and all commits were pushed. From now on each milestone is pushed when it is done.
- I created the Spotify developer app and gave the client ID. It is saved in the settings file outside the repo. The client secret is not used.
- The first login attempt showed "redirect_uri: Not matching configuration". The redirect URI in my Spotify app had been entered wrongly. At the same time the app was changed to use one fixed address, `http://127.0.0.1:43117/callback`, so it is not known whether the earlier any-port approach would have worked with a correct entry. The fixed address is kept because it is the one that is confirmed to work.
- The second login succeeded.

**What was tested against the real service**

| Test | Result |
| --- | --- |
| Browser login and stored login | Passed |
| Read a real track | Passed in 0.5 s: title, artist, album, length, track number, year, recording code and cover all present |
| Read the album that track is on (12 tracks) | Passed in 0.1 s, track numbers in order |
| Read one of my own playlists (51 entries, so more than one page) | Passed in 0.4 s: 51 tracks, all with title, artist, recording code and cover |
| A playlist made by Spotify | Refused with a clear message |
| A track ID that does not exist | Clear message |
| Download and tag the real track | Passed in 11.5 s: 6.0 MB `.opus`, length 354 s, exactly what Spotify lists; all tags and the cover present |
| Startup check | Now reports Spotify as logged in |

The account has 154 playlists that I own; only one was read for the test. The test download was deleted afterwards.

**Problems found and fixed**

- Spotify answers "not found", not "forbidden", for playlists made by Spotify or by other people. The app showed "could not find this link", which was misleading. It now says that only playlists I own or collaborate on can be read.
- The embedded cover was stored without its width and height. Some players use these. The size is now read from the image (640 x 640 for Spotify covers) and stored.
- A single track was listed as "1 items" in the terminal. Fixed.

**Facts learned about Spotify's current behaviour**

- Tracks inside an album answer come without the recording code (ISRC). Tracks read on their own or from a playlist have it. Matching does not depend on it.
- Spotify covers are 640 x 640 JPEG files of about 100 KB.

**Not done yet**

- `.m4a` tagging is still not exercised, because YouTube Music delivered Opus for every test song.
- Reading a very large playlist (hundreds of tracks) was not tested. The largest tested had 51 entries.
- Matching was checked on a handful of well-known songs only. How often it picks a wrong version across a whole real playlist will show in milestone 4, when full playlists are downloaded.

### Nov 16, 2026: Milestone 4, core queue

**What was done**

- Wrote `store.py`: one SQLite table that holds both the queue and the history. A job starts as "queued" and ends as "done", "failed", "cancelled" or "skipped"; finished jobs are the history.
- Wrote `queue.py`: worker threads that take jobs from the store, with pause, resume, cancel, retry, duplicate skip and live events for the UI.
- Changed the `download` command to run through the queue, so downloads now run in parallel and are recorded.
- Added terminal commands: `resume`, `queue`, `history`, and `download --force`.

**Decisions made by Claude Code**

- **Threads, not a separate program per download.** yt-dlp and ffmpeg block while they work, so each download gets a worker thread. Idle workers sleep and use no CPU.
- **Queue and history are the same table.** Nothing is copied when a download finishes, and an interrupted download is never lost.
- **Progress is never written to disk.** It changes several times per second and only matters while the app is open.
- **Duplicates are recognised by source and ID plus audio or video.** The same video as audio and as video are two different downloads. A download is only skipped while its file still exists; a deleted file can be downloaded again. `--force` downloads again regardless.
- **Two different items with the same name both get saved.** The second gets its ID added to the file name, for example `Intro [abc123].opus`.
- **Pause keeps the partial file; cancel deletes it.** Both work on running and on waiting downloads.
- **Closing the app mid-download loses nothing.** Running downloads go back to the queue and continue from the partial file at the next start. The same happens after a crash.
- **One automatic second attempt.** A failed download is tried once more after 3 seconds before it is marked failed. An unexpected crash inside a download is not retried.
- **Every kind of failure ends as a status on that one job.** Nothing can escape and stop a worker.
- **Only one Deno at a time** (see "Efficiency measurements" below).

**What was tested**

With a simulated provider (no network, every path exercised), 35 checks, all passed:

| Area | Checked |
| --- | --- |
| Parallel work | Never more than the set number at once, and really in parallel |
| Failures | A failing and a crashing download are marked failed; the other 8 finish |
| Second attempt | A download that fails once succeeds on the automatic retry |
| Duplicates | Already downloaded, already in queue, same item twice in one list, deleted file, audio and video as separate, force |
| Same name | Two different items named "Intro" both saved |
| Pause and resume | Partial file kept; continues from it, not from zero |
| Cancel and retry | Partial file deleted; cancelled and failed jobs can be retried |
| Waiting jobs | Can be paused or cancelled before they start; a paused one does not start by itself |
| Closing and crash | Interrupted job returns to the queue and finishes after a restart, from its partial file |
| History | Newest first; search by title, artist and playlist name; `%` and `_` treated as plain text |
| Idle | 0.000 s of CPU in 6 s with 3 idle workers |

With real downloads through the queue (3 at a time):

| Test | Result |
| --- | --- |
| First 6 items of a YouTube playlist as audio | 6 of 6 done in 18.4 s |
| First 5 tracks of a Spotify album | 5 of 5 matched, downloaded and tagged in 23.6 s, all with cover |
| Adding the same album again | All 5 skipped as already downloaded |
| Terminal: download 2, then download 3 of the same playlist | Second run skipped 2 and downloaded 1 |
| Terminal: `history`, `history wing`, `queue`, `resume` | All correct |

All test downloads and the test history were deleted afterwards. The real history starts empty.

**Efficiency measurements (first measurement point)**

| What | Measured |
| --- | --- |
| Time until the queue is ready | 0.26 s |
| App memory, idle, before any link is read | 30 MB |
| App memory after yt-dlp is loaded | 67 MB |
| App memory, peak, 3 downloads at once | 121 MB |
| App memory, idle again afterwards | 79 MB |
| Helper programs, peak (they exist only while working) | 291 MB |
| Helper programs still running when idle | none |
| Progress updates sent | about 1.4 per second across all downloads |
| History database | 4 KB for 16 entries |
| CPU when idle | none measurable |

These numbers are for the engine only. The window and UI (milestone 7) will add their own memory, which is measured then.

**Problems found and fixed**

- **Helper memory peaked at 769 MB.** The cause was Deno, the JavaScript runtime yt-dlp needs for YouTube: up to 293 MB per copy, and three downloads started three copies at once. Now only one download at a time does the step that needs Deno. The peak dropped to 291 MB. The cost is speed on short files: six short downloads took 18.4 s instead of 13.2 s. For long files the difference is small, because the downloading itself still runs in parallel.
- **One real download failed in one of three test runs**, and the reason was not captured. It did not happen again. The automatic second attempt was added because of it. Whether that attempt would have saved that particular download is not known.

**Observations**

- A Spotify track was matched to a recording 5 seconds longer than Spotify's in one run (176 s instead of 171 s) and to the exact one in two other runs. YouTube Music does not always return the same search results. A 5-second difference is inside what the matching accepts. Every other track matched to the exact length.
- The app does not give memory back fully after yt-dlp has been loaded (79 MB idle afterwards, 30 MB before). That is yt-dlp staying loaded, which keeps the next download fast.

**How to try it**

- `uv run thedownloader download "LINK"` now downloads in parallel and records the result.
- Run the same command again to see already downloaded items being skipped.
- `uv run thedownloader history` lists finished downloads; `uv run thedownloader history "text"` searches them.
- Press Ctrl+C during a download, then `uv run thedownloader resume` to continue it.
- `uv run thedownloader queue` shows what is waiting or paused.

**Not done yet**

- Pause and cancel on single downloads work in the engine and are tested, but the terminal only offers "stop everything" (Ctrl+C) and `resume`. Per-item buttons come with the UI.
- Stopping with Ctrl+C in the terminal was not tested by hand; closing mid-download was tested through the code path it uses.
- A whole large playlist (hundreds of items) has still not been run. The largest real run was 6 items.
- The number of parallel downloads comes from the settings file (default 2). There is no command to change it yet; the Settings screen will do that.

### Nov 16, 2026: Milestone 5, API

**What was done**

- Wrote `api.py`: the local web interface the UI will talk to. It only translates between web requests and the engine; no download logic lives in it.
- Wrote `server.py`: starts and stops the server. The terminal uses it now and the app window will use it in milestone 7.
- Added the terminal command `serve`.

**What the API offers**

| Address | What it does |
| --- | --- |
| `GET /api/status` | The startup check, and whether Spotify is logged in |
| `GET` and `PUT /api/settings` | Read and change settings |
| `POST /api/spotify/login`, `/logout` | Start the browser login, or delete the stored login |
| `POST /api/resolve` | Read a link and return the preview, marking items that are already downloaded or queued |
| `GET /api/resolve/{id}/items/{n}/candidates` | The YouTube Music matches for one Spotify track |
| `POST /api/queue` | Queue all or some items of a preview, with format, quality and hand-picked matches |
| `GET /api/queue` | Everything waiting, running or paused |
| `POST /api/queue/pause-all`, `/resume-all` | Pause or continue everything |
| `POST /api/jobs/{id}/pause`, `/resume`, `/cancel`, `/retry`, `/reveal` | Act on one download; `reveal` shows the file in Explorer |
| `GET /api/history` | Finished downloads, newest first, with search and paging |
| `DELETE /api/history/{id}` | Remove an entry from the history; the file is not touched |
| `GET /api/events` | Live stream of progress and status changes |

**Decisions made by Claude Code**

- **Starlette instead of FastAPI.** The spec named FastAPI. It was built that way first, then measured: FastAPI cost 13 MB more memory and half a second more startup than Starlette, the smaller library it is built on, for the same handful of addresses. The API was rewritten on Starlette, with the checking of incoming values written by hand. Seven packages left the project.
- **The UI queues items by number, not by sending their details back.** The server keeps the last 20 previews in memory. This keeps requests tiny for large playlists, and means the server only ever downloads addresses it found itself.
- **Live updates use server-sent events**, a one-way stream from server to UI. It is simpler and lighter than a two-way connection, and the UI never has to ask "anything new?".
- **A UI that cannot keep up loses progress ticks, never status changes.**
- **Slow work runs in worker threads**, so reading a long playlist never freezes other requests or the live stream.
- **The last format and quality choice is saved** when something is queued.
- **Invalid settings are refused as a whole.** Nothing is changed unless every value passes.
- **Shutting down ends the live streams first.** Otherwise an open stream keeps the server waiting.

**Security decisions**

- The server listens on `127.0.0.1` only, so nothing outside this PC can reach it.
- Every request must carry a random token created at each start. Other programs and web pages on this PC do not know it.
- Requests that name any host other than `127.0.0.1` or `localhost` are refused. This blocks a known trick where a web page reaches a local server through a made-up domain name.
- The built-in documentation pages are switched off.
- "Show in Explorer" takes the file path from the history, never from the request.
- Chosen matches must look like a YouTube video ID; folder names in settings cannot point outside the output folder.

**What was tested**

Against a real server on a real port, with a simulated provider: 43 checks, all passed. The same 43 passed again after the rewrite on Starlette.

| Area | Checked |
| --- | --- |
| Access | No token, wrong token and a made-up host are refused; all 13 addresses need the token; docs pages are off |
| Settings | Read, change, saved to the file; seven kinds of invalid value refused; a refused change leaves everything as it was |
| Reading links | Preview, unknown link, provider error passed on as a message, empty link |
| Queue | Select items, repeated number counted once, pause, cancel, resume, retry, unknown item, four kinds of invalid request |
| Live events | Stream connects; progress and every status change arrive |
| Duplicates | Preview marks what is already downloaded; "add all" queues only the new ones |
| History | Newest first, search, paging, limits enforced, remove an entry without touching the file |
| Memory guard | An old preview is forgotten after 20 newer ones and says so |
| Large playlist | A 2000-item preview takes 0.05 s and is 271 KB |
| Shutdown | With a live stream open: stops in 0.2 s, and unfinished downloads return to the queue |

With the real providers behind the real server:

| Test | Result |
| --- | --- |
| Preview and download a YouTube video | Passed |
| Preview a Spotify track, list its 20 matches, download with a hand-picked match | Passed |
| Live events during those downloads | 11 progress and 6 status updates, covering downloading, converting and tagging |
| Preview of the same track afterwards | Marked as already downloaded |
| The `serve` command | Prints address and token, answers 1.2 s after launch, refuses requests without the token, stops cleanly |
| `serve` on a port another program holds | Clear message, no crash |

All test downloads were deleted afterwards.

**Efficiency measurements**

| What | With FastAPI | With Starlette (now) |
| --- | --- | --- |
| Loading the API | 45 MB, 0.76 s | 32 MB, 0.28 s |
| Server answering after start | 1.48 s | 0.97 s |
| Memory, idle, server and queue running | 67 MB | 54 MB |
| Memory, idle, after two downloads | 104 MB | 92 MB |
| CPU in 8 idle seconds, live stream open | 0.000 s | 0.016 s |

For comparison, the engine alone idles at about 22 to 30 MB; the web server adds roughly 10 MB and Starlette about 3 MB.

**Problems found and fixed**

- **The server could not shut down while the UI was connected.** An open live stream kept it waiting, so unfinished downloads were never put back in the queue. Shutdown now ends the streams first, and a 3-second limit covers the case where it is stopped from outside.
- One of my own tests assumed port 1 could not be used; on this PC it can. The test was wrong, not the app. The port-in-use message was then tested properly and reworded in plain language.

**How to try it**

- `uv run thedownloader serve` starts the API and prints its address and token. It is meant for the UI, so there is nothing to look at in a browser yet. Press Ctrl+C to stop it.

**Not done yet**

- **Cover thumbnails are not cached on disk yet.** The spec's efficiency rules call for it. For now the preview and queue hand out the original image addresses from Spotify and YouTube. The cache is built with the UI in milestone 7, where its effect can be measured.
- The Spotify login through the API was not run end to end. It uses the same login function that was tested for real in milestone 3; only the address that starts it is new.
- "Show in Explorer" was not run, because it opens a window on my desktop. Its refusal paths were not tested either.
- Changing the number of parallel downloads takes effect at the next start, not immediately.
- Stopping `serve` with Ctrl+C was not tested by hand; the 3-second limit that covers it comes from the web server's own setting.

### Nov 16, 2026: Milestone 6, design concept (waiting for approval)

**What was done**

- Built `design/concept.html`: one self-contained page (96 KB, fonts included) that shows the proposed look on a mocked-up Home screen. It can be opened by double-clicking it. Nothing in it downloads anything.
- Saved the two font files in `design/fonts/`.
- The page has switches for three palettes, for "reduce motion", and a "start over" button.

**The proposed concept**

- **Idea:** the app is a small enchanted program on an old machine. A link goes into a slot; what comes back is dealt onto the screen as cover-art cards, and each card is stamped when it has been downloaded.
- **Where the boldness goes:** the cards and their motion. Everything around them stays quiet.
- **Old-computer feel** comes from a pixel typeface, hard-edged shadows without blur, chunky keys that sink when pressed, and a still scanline overlay. It does not come from anything broken or glitchy.

**Colour: three palettes to choose from**

| Role | Plum | Lagoon | Daybreak (light) |
| --- | --- | --- | --- |
| Screen | `#2b1a3f` | `#0f3239` | `#ffe4cf` |
| Panels | `#38245a` | `#164550` | `#fff3e6` |
| Cards and keys | `#4a3175` | `#1e5b68` | `#ffffff` |
| Hard shadows | `#1a0f29` | `#08212a` | `#e3b89a` |
| Text | `#ffebd0` | `#fdf1d6` | `#3b2452` |
| The one accent | `#ffb52e` | `#ff9e6d` | `#7a4dff` |
| Done | `#74e8b8` | `#8be8a6` | `#1faf7a` |
| Problems | `#ff7fa8` | `#ff8fb1` | `#e8457a` |
| Focus and links | `#6ccbff` | `#7fd8e8` | `#2b8fd6` |

More than one palette can ship as selectable themes, because every colour is a named token.

**Type**

- **Jersey 15** for headings, buttons and numbers: a tall pixel face that stays readable when large.
- **Nunito** for everything that is read: titles, artists, settings, messages. Rounded and warm, so the pixels stay an accent.
- Both are bundled with the app, so no font is fetched from the internet at runtime.

**Motion rules**

- Things answer when touched: cards lean toward the pointer, buttons sink, the slot gulps a link.
- One arrival: cards are dealt in once when a link is read.
- A finished download gets stamped, with a short burst of sparks, once.
- Nothing moves on its own. No pulsing, floating or flicker while idle.
- "Reduce motion" turns all of it into instant changes, and the system setting for reduced motion switches it on automatically.
- Only position, rotation, scale and opacity are animated, which is the cheap kind for the graphics card.

**Where my own art can go**

- The small wisp in the title bar is a placeholder mascot.
- The "Got it" stamp, empty-screen pictures and the mascot are the natural spots for my drawings.
- The covers and song names in the mock-up are invented and drawn with gradients. No real cover art, and nothing taken from the games used as mood references.

**What was checked**

| Check | Result |
| --- | --- |
| Both fonts load | Yes |
| Layout at 1280 x 800 | Six cards in one row, window 592 px tall, no sideways scrolling |
| Text contrast, all three palettes | Every pairing at least 4.8 to 1 (4.5 is the usual minimum for small text) |
| Picking and unpicking cards, by mouse and by keyboard | Count and button label follow |
| Pretend download | Two at a time, progress blocks fill, picked cards get stamped, unpicked ones do not |
| Cards locked while downloading | Yes |
| Reduce motion | All changes become instant, cards sit straight |
| Palette switch | All colours and the swatch list follow |
| Idle | No animation running; the stylesheet contains no repeating animation |

**Problems found and fixed**

- The "Spotify playlist" chip had pale text on mint and was unreadable. A broader style rule was overriding the chip's own colour.
- Six cards were 22 px too wide for the row, so the sixth wrapped onto its own line.
- Daybreak failed contrast in two places (2.8 and 2.9) and Lagoon was just under in one (4.4). Colours were adjusted.
- The status bar said "0 saved" after a pretend download, and the spark pieces were never removed from the page.

**What was not checked**

- **I could not properly look at the finished page.** The app window was minimised or hidden for most of the work, which stops the page from being drawn, so only two screenshots succeeded. Layout, colours and behaviour were verified by measuring the page instead. How the motion actually feels can only be judged by me, by trying it.
- In one screenshot the digit 6 on the Download button looked close to an 8. A closer look failed for the reason above. If numbers in Jersey 15 are hard to tell apart, the number font should change.
- The narrow, phone-width layout was written but not measured. The app is a desktop window, so it matters little.
- The font licences were not verified. Both are believed to be under the SIL Open Font License; this is part of the licence check before any public release.

**Decisions waiting for me**

1. Which palette, or which ones as themes.
2. Drawn title bar, or the normal Windows one.
3. More or less tilt and bounce.
4. Whether I want to draw the mascot, the stamp and the empty-screen pictures myself.
5. Anything about the direction that feels wrong.

Milestone 7 (building the real screens) does not start until I have approved the concept.

### Nov 16, 2026: Milestone 6, my answers

**Decisions made by me**

1. **Palette:** I want to try a green one, with deep and rich greens. Plum, Lagoon and Daybreak are not chosen.
2. **Title bar:** the drawn one.
3. **Motion:** the tilt and bounce are good for now.
4. **My own art:** not now. The mascot, stamp and pictures are reworked together later.
5. **How hard to go on design, and when:** keep it simple now, and go hard later, once the design has been worked out and I feel confident about it.

**What was done**

- Added two green palettes to `design/concept.html`. It now opens in Forest.

| Role | Forest | Emerald |
| --- | --- | --- |
| Screen | `#0f2a1c` | `#06301f` |
| Panels | `#173b27` | `#0a402a` |
| Cards and keys | `#225338` | `#0f5738` |
| Hard shadows | `#06140d` | `#01150d` |
| Text | `#f7ecd0` | `#f4f0dc` |
| The one accent | `#ffc247` (gold) | `#ffa3bd` (pink) |
| Done | `#a6f29b` | `#ffe08a` |
| Problems | `#ff8fa3` | `#ff7a66` |
| Focus and links | `#7fd3f0` | `#86d9ff` |

- **Forest** is a warm, mossy green with a gold accent. **Emerald** is a cooler jewel green with a pink accent, and uses gold for "done" so that it stands apart from the green screen.
- Text contrast was calculated for both: the lowest pairing is 5.4 to 1 in Forest and 5.2 to 1 in Emerald.

**Decision made by Claude Code**

- **The build order now says in words where design effort goes.** Milestone 7 builds working screens in the base style only. Milestone 8 is the real design pass. This costs nothing later, because every colour, font, size and timing is a named token in one theme file, and the screens are built from a small set of shared parts. Restyling means changing the theme and those parts, not the screens.

**Not checked**

- The two greens were checked by calculation only. I have not seen them on screen; whether they look deep and rich enough is for me to judge.

**Still open**

- Forest, Emerald, or a different green.

### Nov 16, 2026: Milestone 6, a deeper green and four accent options

**Feedback from me**

- Forest is the better of the two greens, but the green should be more vibrant, richer and deeper.
- I do not like the yellow accent.
- **Where the design is heading:** a forest theme, with a background that is a forest of giant trees in pixel art. The main colours will be shades of green and brown.
- Question: which accent colours fit that? Maybe brown for now.

**What was done**

- Replaced the palette buttons in `design/concept.html` with four options that share one deeper, more saturated green and differ in accent and in whether cards are green or brown. The earlier Forest is kept as "Forest before" for comparison. The page opens in Redwood.

Shared by all four:

| Role | Colour |
| --- | --- |
| Screen | `#063420` |
| Panels | `#0a4a2c` |
| Hard shadows | `#020f08` |
| Text | `#f8efd8` |
| Done | `#a6f29b` |
| Focus and links | `#8fdcf0` |

The four options:

| Option | Accent | Cards and keys | Idea |
| --- | --- | --- | --- |
| Redwood | `#ff8552` rust orange | `#743c27` bark brown | The colour of redwood bark, brightened. Orange is the opposite of green, so it stands out most naturally |
| Foxglove | `#ff7fb6` pink | `#0f6239` green | Forest flowers and berries. The most fairy-tale of the four |
| Sunbeam | `#ffe6c4` warm cream | `#6a4630` wood brown | Light falling through the canopy. Calm, and nothing competes with the cover art |
| Bark | `#c07a4a` brown | `#0f6239` green | Brown as the accent, as asked, to see it for real |

**Advice from Claude Code on the accent question**

- **Brown works better as a material than as an accent.** In a forest of trunks, brown is the second-most common colour on screen, so a brown button has nothing to stand out against. The measurements agree: the Bark button stands out least of the four, at 4.0 to 1 against the screen and 2.2 to 1 against cards. Sunbeam's is 11.4 and 6.9; Redwood's is 5.7 and 3.6.
- **Brown is still part of the plan.** In Redwood and Sunbeam the cards and keys are brown, like wood, which leaves the accent free to be something that stands out.
- **Accents that suit a green and brown forest** are the things that stand out in a real one: bark-red and orange, the pinks and reds of flowers, berries and mushrooms, and pale warm light. Cool mist blue works as a quiet second colour and is already used for focus and links.
- This is advice, not a rule. The choice is a matter of taste and is mine.

**What was checked**

- Text contrast was calculated for all four: the lowest pairing is 5.5 to 1 in Redwood, 5.2 in Foxglove, 5.1 in Sunbeam and 5.2 in Bark.
- Brown cards were first almost exactly as bright as the green screen (1.2 to 1), so they separated by colour alone, which is weak for people with red-green colour blindness. The browns were lightened; cards are now 1.6 to 1.7 against the screen. The hard shadow under each card also separates them.

**Not checked**

- All of this was checked by calculation only. I (Claude Code) have not seen these colours on screen. Whether the green is now vibrant, rich and deep enough can only be judged by looking.
- How the colours sit against a pixel-art forest background is unknown, because that background does not exist yet. The accent may need another look once it does.

**Still open**

- Which accent option, or a different direction. (Answered in the next entry: Foxglove for now.)
- Whether cards and keys should be green or brown.

### Nov 16, 2026: Milestone 6, Foxglove chosen and the green taken from a reference image

**Decisions by me**

- **Accent: Foxglove (pink) for now.** With it come green cards and keys.
- **The green was still not right.** I sent a small reference image of the green I mean, and want the app's green to go a lot more in that direction.

**What the reference image showed**

Claude Code measured the image instead of guessing by eye.

| | Colour | Hue | Lightness |
| --- | --- | --- | --- |
| The reference image, main colour | `#18501c` | 124 (pure leaf green) | 20% |
| The green from the round before | `#063420` | 154 (leaning towards teal) | 11% |

So "more vibrant" meant two things: **less blue in the green, and nearly twice as light.** The earlier green was very saturated but so dark and so blue-leaning that it read as a dark teal. The image also has a pattern of slightly brighter dots (`#286030`), which may be worth using as a texture in milestone 8.

**What was done**

- The screen colour in `design/concept.html` is now exactly the reference green, and the other greens were rebuilt around it at the same hue. The page opens in Foxglove.
- The other three accent options (Redwood, Sunbeam, Bark) were moved onto the same green. "Green before" shows Foxglove on the darker green from the last round, for comparison. "Forest before" was removed.

| Role | Colour |
| --- | --- |
| Behind the window | `#0a260d` |
| Screen | `#18501c` |
| Panels | `#1f6424` |
| Cards and keys | `#236d29` |
| Hard shadows | `#071c09` |
| Text | `#f8efd8` |
| Quieter text | `#d9f0d6` |
| Accent | `#ff8fc0` |
| Done | `#b4f7a6` |
| Problem | `#ffc2b8` |
| Focus and links | `#a5e4f5` |

- Because the green is lighter, the pink, the quieter text and the "done", "problem" and "focus" colours were all lightened a little so text stays readable.

**What was checked**

- Text contrast in Foxglove, by calculation: lowest pairing is 4.2 to 1 (the "problem" colour on a card); ordinary text is 5.3 to 1 or better everywhere, 8.3 on the screen.
- The pink button against the screen is 4.5 to 1, against a card 3.0 to 1.

**The cost of a lighter green**

- Cards are now only 1.5 to 1 against the screen (they were 1.6 to 1.7). Making cards lighter would hurt the text on them, so the hard shadow under each card does more of the separating.
- In Redwood and Sunbeam the brown cards are 1.2 to 1.3 against the new green, so they separate mostly by colour. Not a problem while Foxglove is the choice, but it would need work if brown cards come back.

**Not checked**

- Still calculation only; Claude Code has not seen the colours on screen.

**Still open**

- Whether this green is right now. (Answered in the next entry: no, the earlier deep green stays.)

### Nov 16, 2026: Milestone 7, UI v1 (first half)

**Decision by me**

- The earlier deep green (`#063420`) was better after all. It stays, with the Foxglove pink accent. The lighter leaf green is kept in `design/concept.html` only as "Leaf green (tried)".

**What was built**

- `ui/`: the window's screens, written in Svelte and built with Vite into `ui/dist` (`npm install`, then `npm run build`, inside `ui`). Home, Queue, Library and Settings, in the base style only. All colours, fonts and timings are in `ui/src/theme.css`.
- Long lists only build the rows that are on screen (`VirtualGrid`).
- `covers.py`: the on-disk cover thumbnail cache. Each cover is fetched once, shrunk to 256 pixels by ffmpeg and reused. Only picture servers of Spotify and YouTube are ever contacted.
- The engine now also serves the UI files and the covers. A new setting, `reduce_motion`.
- `window.py` and the command `uv run thedownloader app`: the app in its own window (pywebview), with a drawn title bar. A window without a frame cannot be resized by its edges on Windows, so there is a grip in the bottom-right corner.

**Decisions by Claude Code**

- No image library was added for thumbnails; ffmpeg is installed anyway.
- The "reduce motion" switch is stored by the engine, because the window forgets everything between starts.
- Choosing a different YouTube match for a Spotify song is not in the UI yet.

**What was tested (in a browser tab against the real engine)**

- All four screens show up without errors.
- A real YouTube video was read, downloaded and went from Home through the Queue into the Library, with live updates.
- A playlist of 208 videos: only 30 cards exist on screen at a time, covers load.

### Nov 17, 2026: Milestone 7 finished

**The real window, tested by a script that looks inside it**

- Opens and shows the UI 1.5 to 3.5 seconds after launch. Both fonts load.
- The window functions answer: minimise, maximise, close, resize, folder picker are all reachable from the UI.
- The corner grip's resize works (1000 by 700 gave exactly that) and stops at the minimum size of 900 by 620.
- Closing the window stops the engine cleanly.
- The login token is removed from the window's address right after start.

**Problems found and fixed**

- **Maximise covered the taskbar.** That is what Windows does with a window that has no frame. The window is now moved and sized to the free area of its screen instead (2560 by 1392 on my screen, taskbar left visible).
- **A download that started very fast kept showing "Waiting".** The answer to "add to queue" arrived after the live update "now running" and overwrote it. The UI now trusts live updates for every change and never lets an answer replace newer news. The same fix was made for the Pause, Resume, Cancel and Try again buttons.
- **A resumed download showed its old speed** for a few seconds. It now shows "Starting" until new progress arrives.
- **Cards could stay invisible** if a link was read while the window was minimised. Fixed.

**Tested through the UI, against the real engine**

- Pause, resume and cancel on a running download; "Try again" on a failed one (a real failure: YouTube dropped the connection on a 3-hour video, and the second try worked).
- Something already downloaded is marked "Have it" and starts unpicked.
- Library search, including a search with no results.
- Settings: Save is only active after a change; a changed value is stored; a bad folder gives a clear message; the motion switch works.
- A Spotify track link is read and its cover is shown. Video is not offered for Spotify.
- The 35 queue checks and the 43 API checks still pass after the engine changes.

**Measurements (Nov 17, 2026, app open and idle on Home)**

| What | Value |
| --- | --- |
| Engine (Python) | 114 MB. It was 54 MB before the window library was added. |
| Window (WebView2, 6 processes) | 336 MB |
| Total | 456 MB |
| CPU while idle, everything together | 0.125 s in 20 s, about 0.6% of one core |
| UI files | 71 kB script, 13 kB styles, 56 kB fonts |
| Covers on disk | about 19 kB each |

- **The memory number is higher than I wanted.** Most of it is the window's browser engine, which every WebView2 app pays. The way it was counted also adds shared memory once per process, so the real cost is lower than 456 MB, but I have not measured by how much.
- Reducing it is a job for milestone 8: measure it properly, try WebView2's memory-saving options, and check what the window library adds to the engine.

**How to try it**

- With a terminal: `uv run thedownloader app`
- Without a terminal: double-click `.venv\Scripts\thedownloader-app.exe`
- After changing anything in `ui/src`: `npm run build` inside the `ui` folder.

**Not tested**

- **Nobody has used the real window by hand yet.** Dragging it by the title bar, dragging the corner grip with the mouse, the folder picker and "Show file" were not tried by a person. My script can press buttons inside the window but cannot drag with a mouse.
- Spotify login from the Settings screen (I am already logged in), and downloading a Spotify song through the UI. Both work from the terminal.
- A screen with a scaling other than 100%.
- Memory while downloading.

**Known rough spots, for milestone 8**

- A failed download shows yt-dlp's raw error text.
- With some items unpicked, the button only says "Pick all"; picking none takes two presses.
- YouTube covers are cut to a square.
- The first status check after a restart of the PC can take more than a second.
- Choosing a different YouTube match for a Spotify song is not in the UI.
- Changing "downloads at the same time" needs a restart.

### Nov 17, 2026: Milestone 8, part 1: measurements and rough spots

**Decision by me**

- I tried the window by hand: it works.

**Memory, measured properly**

The 456 MB from milestone 7 was misleading. It added up each process's memory including code that Windows shares between processes (and with Edge itself, if it is open). Counting only the memory that belongs to the app alone:

| Part | Memory of its own |
| --- | --- |
| Engine (Python, with the window library) | 55 MB |
| Window: main process | 28 MB |
| Window: graphics | 26 MB |
| Window: the page itself | 17 MB |
| Window: network, storage, crash reporter | 13 MB |
| **Total** | **about 141 MB** |

Window options that were tried:

| Option | Result | Decision |
| --- | --- | --- |
| Turn off graphics-card drawing | Saves 18 MB, but all motion would be drawn by the processor and be less smooth | Not used: smooth motion matters more here |
| Graphics inside the main process | Saves 9 MB, one process fewer, but a graphics crash would take the window down | Not used: too little gain |
| Switching off a list of Edge features | The window did not start at all | Not used |

So the window stays on its default options. 141 MB of its own is the cost of a window built on the browser engine Windows ships; a hand-made native window would be smaller but could not do this design.

**Rough spots fixed**

- **Failed downloads now say what happened in plain words** (new file `errors.py`). Example: instead of `[download] Got error: ('Connection aborted.', ConnectionResetError(10054, ...` it says "The connection dropped. Check your internet, then try again." Covered: connection problems, robot check, age-restricted, private, members-only, removed, not available in the country, not started yet, quality not offered, too many requests, refused, disk full, file in use, output folder unreachable, ffmpeg missing. Anything unknown is passed on, shortened.
- **"Downloads at the same time" now takes effect at once**, without a restart. Raising it starts more right away; lowering it lets the running ones finish first.
- **Pick all and Pick none are two buttons now.**

**What was tested**

- 16 new checks: 14 for the error wording, 2 for changing the number of parallel downloads while running (1 to 3, and 3 to 1). All pass.
- The 35 queue checks and 43 API checks still pass. One API check was updated, because it relied on the old behaviour that the parallel setting waited for a restart.
- The real window still opens and answers (script test).

**Not done**

- Choosing a different YouTube match for a Spotify song in the UI.
- YouTube covers are still cut to a square. This is a design question.
- Memory while downloading has not been measured with the window open.

**Next: the design pass, together.** Open questions for me are in the chat: the forest background, the mascot, the finished-download moment, empty screens, and cover shape.

### Nov 17, 2026: Milestone 8, design pass round 1: the forest

My answers to the design questions:

| Question | Answer |
| --- | --- |
| Where the forest shows | Behind the whole window |
| What kind of forest | Not real mammoth trees. Tall pines, with the colours and mood of a cartoon mystery-town forest |
| Who draws it | Claude |
| Mascot | Claude proposes a few |
| Finished-download moment | Decide later, once the forest look is settled |
| Empty screens | Pictures are fine, as long as it looks nice |
| YouTube covers | Wide cards |

**The forest background**

- The picture is drawn by a script, `design/make_forest.py`, and saved to `ui/src/art/forest.png`. It is original pixel art: three rows of pines from pale and far to dark and near, three big red-brown trunks in front, a ground with a dirt path, pink foxgloves, mushrooms and a few pale sparks. Changing the forest means changing numbers in the script and running it again.
- Why a script and not a painted file: every tree can be moved, recoloured or redrawn later without an art program, and the result is always the same.
- The picture is 640 by 400 pixels, 28 colours, 21 kB. It is shown at 3 screen pixels per art pixel, pinned to the bottom, and repeats seamlessly sideways, so it fits any window size without stretching. Above it, a tall window shows the picture's top colour.
- Cost: under 1 MB of memory, no animation, no processor use.
- The title bar, side rail and status bar are now slightly see-through (90% solid), so the forest runs faintly behind them.
- Behind a screen with content lies a green veil (80% solid) so text stays readable. On an empty screen the veil thins out toward the bottom, and the forest itself is the picture.
- Empty-screen messages now sit on a wooden sign with two posts. This brings brown into the interface.
- New theme values in `theme.css`: `--canopy`, `--panel-glass`, `--veil`, `--veil-thin`, `--wood`, `--wood-lit`, `--wood-dark`.

**Wide cards for videos**

- YouTube items are shown with a 16:9 picture: on Home (cards 216 wide instead of 140), and in the Queue and Library rows. Spotify items stay square.
- The engine makes a second small copy in that shape (384 by 216) when asked with `shape=wide`. Cutting to 16:9 also removes the black bars YouTube adds to its older 4:3 pictures.

**Mascot proposals**

- `design/mascots.png`, drawn by `design/make_mascots.py`: wisp (the current placeholder, enlarged), squirrel with an acorn, fox, mushroom, owl. Each is 16 by 16 pixels, shown large and at title-bar size. Nothing is chosen yet; the title bar still shows the small wisp.

**What was tested**

- Looked at in the window at 1120 by 760: Home empty, Home with a 182-video playlist (wide cards), Queue empty, Library empty, Settings. Text is readable everywhere.
- Wide covers on disk are 384 by 216, about 11 kB each.
- The 35 queue checks, 43 API checks and 16 milestone 8 checks all pass.

**Not done**

- Not looked at in the real app window yet, only in the browser view of the same page.
- The finished-download moment (waiting on purpose).
- The mascot (waiting for my choice).
- Still open from part 1: choosing a different match for a Spotify song, and memory while downloading.

### Nov 17, 2026: Milestone 8, design pass round 2: my first notes on the forest

What I said after seeing round 1: I really like the background as a first version, and the big trees in front look massive. Four things to change:

| Note | What was done |
| --- | --- |
| I like the mushroom mascot most | The mushroom is the mascot. It sits in the title bar at 32 pixels (`ui/src/art/mascot.png`, written by `design/make_mascots.py`) |
| The sign hangs in mid-air | The sign now stands low on the screen, and its posts reach down into the grass |
| The brown parts of the floor cut off harshly | The path was mostly hidden under the status bar, so only patches showed. It is now a winding band higher up, with soft dotted edges on both sides, unbroken across the window |
| The trees in the back are a bit thin | The far row is about half again as wide, the middle row about 40% wider with thicker trunks |

Also: the front ferns were moved up a little so the status bar no longer hides them.

**What was tested:** looked at in the browser view at 1120 by 760 (Home, empty). Only the picture and styles changed, the engine is untouched.

**Not done:** the finished-download moment; I have not said yet what else I would change in the forest.

### Nov 17, 2026: Milestone 8, design pass round 3: fullscreen, thick trunks, the sign

My notes after round 2, and what was done:

| Note | What was done |
| --- | --- |
| In fullscreen the trees just stop | Mistake in round 1: the picture was 1200 screen pixels tall, and a maximised window is taller. It is now 2160 tall (640 by 720 art pixels), enough for a 4K screen. The big trunks run to the very top and thin out into the dark there, so they never end in a straight cut |
| The background trees are still too thin, I want very thick trunks | Six thick trunks now stand far off, between the pale far pines and the middle pines, in a muted bark colour so they read as distant. The pines themselves also got thicker trunks (middle row 4 to 7 pixels, near row 6 to 10) |
| The bottom of the big trees looks pasted in | The trunk now sweeps out into roots in a curve, its bottom edge is scalloped into root toes, the foot is darker, it casts shade on the grass to the right, and grass grows up in front of it |
| The sign on the floor is a good idea but does not look good yet, try more | The sign is redrawn in the forest's own pixel style: hard edges in 3-pixel steps, planks, thick posts, tufts of grass at the foot. Three shapes are built, pictures in `design/signs/`: two posts (the default for now), one post, and a board lying on the ground |

- The three sign shapes live side by side in `ui/src/app.css` until one is chosen; the other two are then removed.
- The picture is now 35 kB and costs under 2 MB of memory.

**What was tested:** looked at in the browser view at 1120 by 760 and at 2560 by 1392 (maximised size). Trunks reach the top at both sizes. Only the picture and styles changed.

**Not done:** the sign choice is mine to make; the finished-download moment.

### Nov 17, 2026: Milestone 8, design pass round 4: tree bases and the ground

My notes after round 3, and what was done:

| Note | What was done |
| --- | --- |
| Sign: I'll go with one post (not 100% sure) | The one-post sign is now the only one. The other two shapes are removed from `app.css`; they are still in git history and in the pictures in `design/signs/` if I change my mind |
| In fullscreen the left, right and far-right big trees still don't look good at the bottom | The dark grass fringe and the heavy shade made them look pasted on. Now each trunk ends just under the grass line along the ground's own curve, so it stands in the ground. Two roots run out on each side and thin out, the shade on the grass is lighter, and only a few short blades of grass stand in front of the foot |
| The background shading and the trees don't reach the bottom | The ground's curve dips lower than the background trunks and the mist reached, which left a light band. All background trunks and pine trunks now run down into the ground, and the mist keeps its strength down to the ground |

**What was tested:** looked at in the browser view at 1120 by 760 and at 2560 by 1392 (maximised). Only the picture and styles changed.

**Not done:** the finished-download moment.

### Nov 17, 2026: Milestone 8, ideas for the finished-download moment

I asked for proposals. Four ideas are built as a preview page, `design/finish.html`, each played on a small copy of the window with a Play again button:

| Idea | What happens | What it tells you |
| --- | --- | --- |
| 1. Spore puff | The mushroom in the title bar hops and puffs out pink spores; the row glows once | Something finished, seen from any screen |
| 2. Firefly to the Library | A firefly lifts off the finished song and flies to the Library tab, which lights up with +1 | Where the file went |
| 3. A mushroom grows | Each finished download grows a small mushroom on the forest floor; a long playlist fills the floor. Gone at the next start | How much has finished this session |
| 4. Carved stamp | A wooden "Got it" plank thumps onto the row, with a few pink sparks | This one is done |

Rules all four follow: under a second, drawn in the forest's 3-pixel steps, nothing runs while nothing finishes, and with motion set to Reduced they become a plain instant change. They can be combined.

Claude's recommendation: 1 and 3 together. The spore puff is seen on every screen, and the mushrooms turn a long playlist into a forest floor slowly filling up, which uses the forest itself. For a whole playlist finishing, one bigger moment could follow later.

**What was tested:** each idea plays in the browser view, checked from the page's own state (spores, firefly, Library +1, mushrooms, stamp and sparks all appear and clean up).

### Nov 17, 2026: Milestone 8, the finished-download moment, on trial

My choice: I really like the mushroom jumping in idea 1, and also ideas 3 and 4. It might be too much, but I want to try all of them at once. So all three are built into the app:

| Part | Where | What happens |
| --- | --- | --- |
| Hop and spores | Title bar | The mushroom hops and puffs out nine pink and cream spores. Seen on every screen |
| A mushroom grows | Forest floor, behind the screen's content | A small mushroom grows at a random spot on the grass. Up to 40 stay; then the oldest goes. Not saved: the floor is empty at each start |
| Carved stamp | Finished rows in the Queue | A wooden "Got it" plank thumps onto the row with four pink sparks, and the row dips. Later (scrolling back, switching screens) the plank just sits there without moving. The Library has no plank, since everything there is finished |

How it works:

- `state.svelte.js` notices the moment a download turns to done (`celebrate`): it counts it, notes the time, and adds a mushroom. A download already done when the app starts is not celebrated.
- To let mushrooms stand behind the cards but in front of the forest, the veil that keeps text readable moved from each screen into its own layer in `App.svelte`. Order from back to front: forest, veil, floor with mushrooms, screen.
- With motion set to Reduced, everything appears at once without moving.
- Cost: nothing runs between finishes. Each finish adds one small picture and a few short animations.

**What was tested:** a real download (a 19-second video) in the browser view. The hop, spores, mushroom, stamp and dip all started the moment it finished. The spores cleaned themselves up, the mushroom stands on the grass, and after switching screens the plank no longer replays. The real app window still opens and works (script test). The test download and its Library entry were deleted afterwards.

**Not done:** I have not tried it by hand yet, and whether it is too much is still open.

### Nov 17, 2026: Fix: garbled text in the Queue, and choppy mushrooms

I downloaded a Spotify playlist through the app, the first Spotify playlist through the window, and noticed two things.

**1. Long runs of strange symbols after the artist name in the Queue.** The cause was a mistake in how Claude edited files during the design pass. Windows PowerShell reads a file as Windows-1252 unless told otherwise, and the scripted edits saved it back as UTF-8. Every non-ASCII character got garbled, and garbled again at each later edit. That hit three files:

| File | Character | Where it shows |
| --- | --- | --- |
| `ui/src/lib/JobRow.svelte` | the "·" between artist and playlist name | Queue and Library rows |
| `ui/src/screens/Home.svelte` | a hidden space on cards without an artist | Home cards |
| `SPEC.md` | the dashes in ranges such as "1–4" | this file (already garbled before the design pass) |

All three are repaired by undoing the wrong reading step by step, and compared with the last clean versions. Every tracked text file was scanned afterwards; none is garbled. From now on, files are edited in a way that keeps UTF-8.

**2. The mushrooms grew in visible steps, like a low frame rate.** That was on purpose (pixel-style steps), but it looked choppy. The growing mushroom and the title-bar hop are now smooth. The spores and the stamp keep their short steps.

**What was tested:** the app is rebuilt and contains the clean "·". The scan of all tracked files finds no garbled text.

### Nov 17, 2026: Playlist folders, and songs by artists with two names

I downloaded a Spotify playlist through the window, the first time Spotify login and a Spotify playlist were used through the UI. Two requests came out of it.

**1. A playlist goes into a folder with its name.** Downloading the playlist "Jammies" now puts its songs into `Spotify\Jammies\`. The same goes for albums (`Spotify\<artist> - <album>\`) and YouTube playlists (`YouTube\<playlist>\`). Single songs and videos stay loose, as before.

- New setting `playlist_folders`, on by default. In Settings it is "Playlists and albums: Own folder / Loose".
- The folder name is cleaned like any file name (characters Windows does not allow become "_").
- Unchanged: a song that is already downloaded is still skipped, wherever it is. If it is in a second playlist, it does not get a second copy in that playlist's folder unless it is picked on Home ("Have it" cards start unpicked).
- The hint under the file names listed `{track_number}` and `{year}`, which never existed. It now lists what really works: `{title}`, `{artist}`, `{album}` and `{track}`.

**2. "No matching recording was found on YouTube Music" for "Coffee Breath" by Flicka Roe.** What it means: the app searches YouTube Music for each Spotify song, and nothing there was trusted to be the same recording. Here the song was there all along. The artist goes by "Flicka Roe" on Spotify, but YouTube Music lists this song under her other name, "Sofia Mills", on the very same channel. The matcher saw a different artist name and treated it as a cover by someone else, which it never picks on its own.

The fix: when nothing convincing is found by name, the matcher looks up the Spotify artist's channel on YouTube Music (one extra search) and counts results from that channel as the right artist. "Coffee Breath" by Flicka Roe now matches with full marks. A song of the same name by someone else (Lucy Gray) still matches only that artist. Restart the app, then press "Try again" on the failed row.

**What was tested:** 6 new checks (4 for folders, 2 live matching checks against YouTube Music), plus the 35 queue, 43 API and 16 milestone 8 checks. All pass. The new setting is shown and saved in the browser view.

### Nov 17, 2026: Milestone 8 finished

I asked to finish milestone 8. The finished-download moment stays as it is for now.

**Pick another match.** Spotify songs in the Queue and the Library that failed, were cancelled or finished now have an "Other match" button. It opens a window listing what YouTube Music has for that song, with each result's fit (how well title, artist and length agree with Spotify), a Listen button that opens it in the browser, and "Use this".

- Picking one stores it with the download and downloads the song again from that recording. For a finished song, the old file is deleted first, because it is the wrong recording and the new one goes to the same place.
- New engine routes: `GET /api/jobs/{id}/matches`, `POST /api/jobs/{id}/rematch` and `POST /api/listen`. Listen builds the address itself from a checked video ID; nothing from the request is opened as given.
- Tested with a real Spotify song: the list showed 20 results; picking the second replaced the 3:34 file with the 3:37 recording that was picked. The test song and its Library entry were deleted afterwards.

**Memory and processor while downloading,** with the real window open on the Queue screen, 12 songs from a YouTube playlist, 2 at a time:

| Moment | Memory of its own (all processes) |
| --- | --- |
| Idle on Home | 140 MB |
| While downloading | 205 to 222 MB, 223 MB on average |
| Short peak when Deno runs (about a second, once) | 432 MB |
| After the downloads, Queue still open | 212 MB |

Processor: 31% of one core on average while downloading, nothing while idle. All 12 finished, all 12 mushrooms grew, every row showed Saved.

A false alarm along the way: in a first run half the rows stayed on Waiting. The cause was the test setup, not the app. Another copy of the engine (my test server, and my own open app window) used the same download list and took half the jobs. With only one engine running, nothing was lost.

**Milestone 8 is done.** Everything it set out to do is built: mascot, stamp, empty-screen pictures, extra animation, error messages, empty states and the efficiency measurements. Small leftovers for later: whether the finish moment is too much, and more forest tweaks once I know what I would change.

### Nov 17, 2026: Milestone 9, getting ready to publish

I would like to publish the project on GitHub if there are no problems.

**New files**

- `README.md`: what the app does, two screenshots, a clear note on YouTube's and Spotify's terms, installation with winget, Spotify setup, and where files go.
- `LICENSE`: MIT, in the name of the GitHub account (xburrito64), not a real name.
- `THIRD_PARTY.md`: every library, font and outside program with its licence.
- `ui/src/fonts/OFL.txt`: the font licence. Both fonts are under the SIL Open Font License 1.1, checked against the Google Fonts repository: Jersey 15 (2023 The Soft Type Project Authors) and Nunito (2014 The Nunito Project Authors). The licence has to travel with the fonts, so it is now next to them.
- `docs/home.png` and `docs/queue.png`: screenshots of the real window. The thumbnails in them are "Me at the zoo" and "Big Buck Bunny" (CC BY), so no one else's album art is shown.
- `pyproject.toml` now says `license = "MIT"`.

**Licence check of every dependency**

| Licence | Packages |
| --- | --- |
| MIT, BSD, Apache, ISC, MPL-2.0, PSF, Unlicense | yt-dlp, ytmusicapi, pywebview, Starlette, Uvicorn, Requests, Svelte, Vite and everything they pull in |
| GPL-2.0-or-later | mutagen (tags) |

All of them allow publishing this code under MIT. mutagen being GPL only matters if someone hands out a packaged program that includes it; then that package falls under the GPL. This is written in `THIRD_PARTY.md`.

**Search of the whole history (all commits) for things that should not be public**

| What | Found? |
| --- | --- |
| Spotify client ID, login tokens, passwords, keys | No. Only the code's own variable names |
| Downloaded media, ffmpeg or Deno programs | No. The largest files are the lock file and the design pictures |
| My Windows user name | Once, in a path in this file. Replaced with a plain description |
| My first name | Yes, in this file (the log is written in my voice) and in three code comments |
| My email address | Yes, as the author of every commit |

**Not done yet, waiting for me:** the repository is still private. Making it public is my decision, after the two open points above (first name, email in the commit history) are settled.

**Settled, Nov 17, 2026.** My decisions: hide the email, and replace my first name.

- The whole history was rewritten while the repository was still private. Every commit now has GitHub's private no-reply address as author (`127124460+xburrito64@users.noreply.github.com`), and future commits in this folder use it too.
- In every commit, my first name was replaced by neutral wording ("Decisions made by me", "chosen by the owner"), and the one Windows user name in an old path was replaced too. A search of every commit finds neither the name, the email nor the user name.
- A full backup of the old history was kept on this PC before the rewrite. The rewritten history was pushed once with force; nothing else changed in the files.

### Nov 17, 2026: Milestone 9 finished: the project is public

My go-ahead (the owner): "Yes, make it public."

- The repository is public at https://github.com/xburrito64/the-downloader.
- Checked on GitHub afterwards: the page shows "Public", the README renders with both screenshots, and GitHub recognises the MIT licence.

All nine milestones are done.

### Nov 17, 2026: An app with its own icon

I (the owner) asked for an actual app I can open, with a fitting icon.

**The icon.** The mushroom mascot, with a dark outline so it stays readable on a light taskbar as well as a dark one. `design/make_icon.py` draws it at 16, 24, 32, 48, 64, 128 and 256 pixels, always as whole-number enlargements of the 16-pixel drawing, so it stays crisp. Result: `src/thedownloader/assets/icon.ico` (3 kB), with a preview in `design/icon-preview.png`.

**The window** now carries the icon, and tells Windows its app ID (`xburrito64.THEDownloader`). Windows uses that ID to put the open window and a pinned shortcut on one taskbar button.

**Shortcuts.** New command `uv run thedownloader shortcuts` puts "THE Downloader" into the Start menu and on the desktop (`--remove` takes them away). Each shortcut:

- starts the window without a terminal, through the project's own windowless Python (`pythonw -m thedownloader.window`);
- shows the mushroom icon;
- carries the same app ID as the window, so pinning it to the taskbar works as expected.

Why `pythonw` and not the `thedownloader-app.exe` that uv makes: uv replaces that file on every update and cannot while the app is open. During this step an update ran while the app was open, and that file was removed. `pythonw.exe` is never touched by an update, so the shortcut keeps working. (`thedownloader-app.exe` comes back at the next `uv sync` with the app closed.)

Writing a shortcut with an app ID needs a Windows interface that Python cannot reach on its own, so `shortcuts.py` hands a short piece of C# to PowerShell, which is built into Windows. All values are passed as environment variables, never pasted into the script.

**What was tested**

- Both shortcuts were created and read back: right target, right icon, right folder, and the app ID is set.
- Opening the Start menu shortcut started the app in 3.3 seconds, with no terminal. The window has its icon, and the taskbar button shows the mushroom.
- The window closed normally when asked to.
- The icon is included when the project is packaged.

### Nov 17, 2026: Updates from inside the app, smooth motion, living mushrooms, and a safer history

My notes (the owner): I want an update checker and a way to update without going to GitHub. The "Got it" stamp and the title-bar mushroom look laggy; I want them buttery smooth, not pixel-stepped. The mushrooms on the floor stand completely still and should move a little. And when the Queue or Library is full, the mushrooms are only awkwardly visible in the gaps between rows.

**1. Updates from inside the app**

- New `updater.py`. The app is a git copy of the GitHub repository, so checking means asking GitHub (`git fetch`) whether it has commits this copy does not.
- **Settings → Updates** shows the installed version (date and commit), a **Check for updates** button, and, when something is new, the list of changes and **Update and restart**. The app also checks quietly 8 seconds after it opens; the status bar then shows "New version ready", which leads to Settings.
- Updating cannot happen while the app runs, because Windows will not replace files in use. So the app writes a small PowerShell script, starts it in its own window and closes. The script waits for the app to be gone, runs `git pull --ff-only`, `uv sync`, `npm ci` and `npm run build`, then opens the app again. If a step fails, its window stays open and says which one; downloads, history and settings are never touched.
- It refuses to update a copy with its own local changes or commits, and says why.
- New engine routes: `GET /api/update` (check) and `POST /api/update` (start). `/api/status` now includes the version.
- **Tested:** a copy of the project set back three versions was found to be 3 changes behind, with the right list of changes. The update script then brought it to the newest version in 16 seconds, rebuilt the screens, and opened that copy's app again.

**2. Smooth motion**

- The cause of the jerky look was the pixel-art setting itself: a 16-pixel picture shown "pixelated" snaps to whole pixels in every frame while it moves. The mascot is now saved already enlarged 8 times (128 by 128, `design/make_mascots.py`) and shown at 32 pixels with normal smoothing. At rest it looks exactly as crisp; in motion it glides.
- The title-bar hop is new: a crouch, a stretch upward, a squashed landing and a settle, 640 ms. The spores drift out and sink as they fade.
- The "Got it" plank drops in large and tilted, overshoots a little and settles (460 ms), with soft sparks and a gentle dip of the row. No animation moves in steps any more.
- **Measured** in the real window on a 144 Hz screen while 10 downloads finished: every frame arrived on time (6.9 ms typical, none slower than 21 ms, none dropped).

**3. Living mushrooms**

- The mushrooms take turns: every 2 to 4 seconds one of them strolls a short way along the path with a little waddle, hops, or blinks. Each has its own stretch of path, which points toward the middle so none walks off the edge.
- Nothing moves while another window is in front, and with motion set to Reduced they stand still.
- A first version where all of them moved all the time looked fine, but a window that always moves never gets to rest. Taking turns keeps the app as light as before. **Measured:** with 10 mushrooms, 0.17 processor-seconds in 20 seconds, exactly the same as with no mushrooms at all. (A first measurement showed 14% of a core; that turned out to be the measuring loop itself, which made the window draw every frame.)

**4. A floor strip of their own**

- Every screen now keeps a 76-pixel strip at the bottom for the forest floor. No content goes there, the veil stops above it so the path shows plainly, and the mushrooms stand in it, in front of everything. Lists in the Queue, Library, Home and Settings fade out just above it instead of ending in a hard cut.
- This costs 62 pixels of list height. Other ideas, if this does not feel right: mushrooms only on empty screens; mushrooms walking along the top of the status bar; or a floor strip that only appears when the list is short enough.

**5. The download history was damaged, and the app now protects it**

- During this round's tests, the history database (`library.sqlite`) reported itself as damaged. A copy was saved first (`library-damaged-20261117-121519` in the data folder). The rows were intact; one search index had 119 entries for rows that no longer existed. `REINDEX` repaired it, and it passes SQLite's integrity check again.
- The history held only 1 entry by then. Old rows were still readable from unused parts of the file: 22 finished downloads from the "Softboy Vibes." playlist. They were not put back, because their files are no longer in the download folder (nor is "PET THE PEEPO.opus" from before). The app itself never deletes finished files, except "Other match" replacing one, so this is a question for me: were they moved or deleted by hand?
- The likely cause: several copies of the engine used the same history at the same time (my open app, the test scripts, and the test copy that the updater reopened). Each runs its own queue and they wrote over each other's work. Three protections were added to `store.py`:
  - **One engine at a time.** The engine holds a lock file while it runs. A second copy (a second window, a test script, the terminal `download` command) is refused with "THE Downloader is already open". Read-only terminal commands (`queue`, `history`) still work.
  - **Self-repair at start.** The history is checked every time the app opens. A damaged index is rebuilt; a history too damaged to repair is set aside (kept, never deleted) and a new one starts. The status bar says what happened.
  - **Daily backup.** `library.backup.sqlite` is a copy from at most a day ago.
- Writes that report back their result (`RETURNING`) are now read to the end, so each change is committed at once.
- **Tested:** 5 new checks (a second engine is refused, reading still works, the backup exists, the next engine may open after the first closes, a wrecked file is set aside and a fresh history starts). The 35 queue, 43 API and 16 + 6 milestone 8 checks still pass.

**Also**

- A slip during this round: the mushroom's inner part was first named `.body`, the same name as the window's main layout. The whole screen shrank to one narrow column. Caught in the screenshots and fixed before anything was committed.

### Nov 17, 2026: Download dates, and the first release (1.0.0)

My answers (the owner): yes, I moved or deleted the downloaded files myself, so nothing was lost. Two more wishes: the date should be saved when something goes into the Library, and a release on GitHub. Songs that are already downloaded should get today's date. They are in `OneDrive\Homework\Music`. The date should be both visible in the Library and stored in the file itself.

**The download date**

- The Library already recorded when each download finished; it now shows it: "Saved Nov 17, 2026".
- The date is also written into the song file, so it stays with the song when it moves to another folder or player. Two places: a field of its own, `DOWNLOADED` (YYYY-MM-DD), which players such as foobar2000 and MusicBee can show and sort by; and the comment, "Downloaded 2026-11-17", which almost every player shows. A comment that is already there is never overwritten. This works for Opus, MP3 and M4A/MP4 files; WebM videos cannot hold it and are left as they are.
- New in `tagging.py`: `stamp_date` and `read_date`. The queue stamps every finished download. A failed stamp never spoils a download.
- **The 143 songs already in `Music` (folders "Jammies" and "Special Songs") got today's date, 2026-11-17.** A full copy of the folder was made first (`%LOCALAPPDATA%\THE Downloader\music-backup-before-dates`). Each file was checked afterwards: the date reads back, and title and length are unchanged. Opus files keep the same size, because the tags fit into space the file already had.
- **Tested:** 7 new checks on copies of a real song (Opus, plus MP3 and M4A made from it): written, read back, other tags and the cover kept, an existing comment kept, WebM skipped. All earlier checks still pass.

**Release 1.0.0**

- The version is now 1.0.0 (in `pyproject.toml` and `ui/package.json`). Settings shows it: "This is version 1.0.0, from 2026-11-17".
- The release is tagged `v1.0.0` on GitHub, with notes on what the app does and how to install it. The app is installed from its source (as the README describes), so the release carries no separate program file; GitHub adds the source code as a download.

### Nov 17, 2026: Failed downloads stay findable, and YouTube's sign-in walls

My notes (the owner): it is hard to tell how many songs did not download, and "Clear finished" also removes the failed ones, so I cannot try them again. In a playlist, two songs failed as age-restricted, one with "Please sign in. This helps protect our community", and one with no match (fixed with Other match).

**Failed downloads**

- "Clear finished" now takes away only what went well. Failed downloads stay in the Queue.
- When something failed, a red bar above the list says "N didn't download", with **All / Only these** to show only the failed ones, and **Try all again**.
- The Queue tab shows the number still to go, or, when nothing is left, the number that failed, in red.
- The Queue's heading also says how many were saved.
- The Library has the same **All / Didn't download** switch, so failed ones can be found there later too (new engine option `only=failed` on `/api/history`).

**Why those songs failed**

- "Please sign in. This helps protect our community" is YouTube blocking this internet connection for every video for a while, after many downloads in a short time. Checked during this round: even "Me at the zoo" was refused at that moment. It passes on its own.
- Age-restricted videos are only given to signed-in accounts.

**What the app does about it now**

1. **Spotify songs fall back to the next recording.** If YouTube blocks the chosen recording for that one video (age-restricted, private, members only, not in this country, removed), the app tries the next trusted matches, up to three. A connection problem or the sign-in wall is not a reason to switch. A match picked by hand is never swapped.
2. **The queue pauses on the sign-in wall.** The first download that hits it fails; everything still waiting is paused instead of failing one after another, and the status bar says so ("YouTube is blocking downloads for now, so the 5 waiting were paused..."). **Resume all** continues later. (New engine event type `notice` for messages like this.)
3. **Optional YouTube login (Settings → YouTube login).** The app can borrow the login from a browser where you are signed in to YouTube (Firefox, Chrome, Edge, Opera, Opera GX, Brave), or from an exported cookies.txt file. It is only used as a second try for a video that needs it, never for the first try, and it stays on this PC. **Test the login** says whether a signed-in account was found. The Settings text recommends a second Google account, because YouTube may frown on accounts used for downloading, and says that Firefox or a cookies file are the reliable choices: Chrome-based browsers lock their cookies away on Windows since Chrome 127, so reading them often fails. Off by default; nothing was set up on my PC.
4. **Clearer messages.** The sign-in wall now reads "YouTube wants a signed-in account for this right now. Wait a while and try again, or add your YouTube login in Settings." Age-restricted says to add the login in Settings.

**Tested**

- 11 new checks: Spotify fallback with a stand-in for YouTube (the next recording is used; all three blocked fails with the last reason and never tries an untrusted match; a connection problem does not switch; a hand-picked match is never swapped), the new wording, the login choices, and the login test on a cookies file without an account.
- 2 new checks: the sign-in wall fails one download and pauses the other five, and the window is told why.
- A real run of the three songs from the screenshot showed the sign-in wall in action. Pixies first hit "age-restricted", then the fallback moved on to the next recording, which met the wall.
- In the window (a separate test engine with its own history): the red bar, Only these, Try all again, the paused rest with the status-bar message, the red number on the Queue tab, the Library's "Didn't download" switch, and the YouTube login section.
- All earlier checks pass. One wording check was updated, because the sign-in message changed on purpose.

Sources on the cookie situation: [yt-dlp issue 10927](https://github.com/yt-dlp/yt-dlp/issues/10927) (Chrome 127+ app-bound encryption), [yt-dlp issue 7271](https://github.com/yt-dlp/yt-dlp/issues/7271) (locked cookie database while a Chrome-based browser is open), [yt-dlp FAQ](https://github.com/yt-dlp/yt-dlp/wiki/FAQ).

### Nov 17, 2026: The Opera GX login could not be read

My question (the owner): after logging in to YouTube in Opera GX and choosing it in Settings, almost a whole playlist failed with "ERROR: Could not copy Chrome cookie database". Is that the login, or downloading too much? And I am logged in with my main Google account; can I switch?

**What happened.** Both. Each song first went without the login and hit YouTube's sign-in wall (this connection is still blocked after today's many downloads). The app then tried again with the login, but Opera GX keeps its cookie file locked while it is open, so yt-dlp could not read it. That error was passed on as it was, and because it was not the sign-in message, the queue did not pause: the songs failed one by one.

**Good news for the main account:** the login was never actually used. It could not be read, so no download went out with it. The one song that worked went through without a login.

**Fixed**

- yt-dlp's cookie errors are now explained: "The YouTube login from your browser could not be read: Chrome-based browsers such as Opera GX lock it while they are open. Close the browser completely, or switch Settings > YouTube login to Firefox or Off."
- When the login cannot be read, the queue pauses the rest, as it does for the sign-in wall, and the status bar says why.
- The Settings hint now says plainly that Chrome-based browsers have to be closed completely during downloads and often cannot be read at all, and that Firefox works even while open.
- **Tested:** 4 new checks, one of them a real run with yt-dlp (YouTube's sign-in wall, then a login that cannot be read gives the new message). All earlier checks pass.

**Switching to a second account (recommended):** set Settings > YouTube login to Off now. Then install Firefox, sign in on youtube.com there with a second Google account only, choose Firefox in Settings, and press Test the login. Opera GX keeps the main account for everyday use, untouched.

### Nov 17, 2026: Clear all

My wish (the owner): a button that clears my entire Queue, really everything at once.

- **Clear all** in the Queue heading empties it completely: failed rows, finished rows, and anything still waiting, running or paused, which is stopped. Saved files and the Library are not touched.
- When it would stop unfinished downloads, the first click turns the button red and asks "Also stop 6? Click again"; it goes back after 4 seconds. With nothing unfinished, one click clears.
- **Clear finished** stays as it was: it takes away only what went well.
- New engine route `POST /api/queue/cancel-all`. The window ignores the late "stopped" news for rows already cleared, so they do not come back (caught while testing: two rows reappeared at first).
- **Tested:** in the window with a separate test engine: 2 running and 4 waiting, Clear all asked once, then the Queue was empty and the engine had nothing left. In code: 5 jobs, one of them paused, were all stopped. The queue and API checks still pass.

### Nov 17, 2026: Release 1.1.0

My wish (the owner): record everything, push, and make a new small release.

- Everything since 1.0.0 was already recorded above and pushed.
- The version is now 1.1.0 (`pyproject.toml`, `ui/package.json` and both lock files), tagged `v1.1.0`, and published on GitHub as "THE Downloader 1.1" with notes on what changed: failed downloads that stay findable, Try all again, Clear all, Spotify songs falling back to another recording, the queue pausing when YouTube blocks downloads, and the optional YouTube login.

### Nov 17, 2026: The login is also used for reading a link (1.1.1)

The owner set the app up for their sister, signed in to YouTube in Firefox (Test the login found the account), but pressing **Read link** on a YouTube video still said "YouTube wants a signed-in account for this right now".

**Cause:** the login was only tried for downloads. Her connection hits YouTube's sign-in wall already when the link is read, and that step never tried the login.

**Fix:** reading a YouTube link now works like downloading: first without the login, and if YouTube asks for a signed-in account, once more with the login from Settings. A login that cannot be read gives the plain "could not be read" message.

**Tested:** 2 new checks with a stand-in for yt-dlp that refuses without a login and answers with one: with Firefox set up, the link is read on the second try with the login; without a login, the plain sign-in message. Her video read fine from this PC, which is not blocked at the moment. Earlier checks pass.

The version is now 1.1.1 and the fix is pushed, so her copy can get it through Settings > Updates > Update and restart. With my OK, it was published as the GitHub release "THE Downloader 1.1.1" (tag `v1.1.1`).

### Nov 17, 2026: Songs named after their series, and full-width brackets

My wish (the owner): "無職転生" by 藤澤慶昌 said "No matching recording was found on YouTube Music", and Other match did not list it either, although YouTube Music has the exact song. A few other songs with Japanese symbols had the same problem.

**Cause:** the song is called 無職転生, which is also the name of the whole series. A YouTube Music search for "藤澤慶昌 無職転生" returns the other tracks of the same soundtracks, which all mention the series in their album name, and the song itself is not among the first results. The symbols were not the problem here: the matcher already reads Japanese.

**Fixed**

- **The album is opened when the title search finds nothing convincing.** The app searches YouTube Music for the song's album (from Spotify), opens it when the name matches, and scores its track list. The song is then found at 96% fit (2:18 on YouTube Music, 2:17 on Spotify). This costs two more requests, and only for songs the normal search could not place; easy songs still cost one search, and the video search is skipped when the album had it.
- **Full-width brackets count as notes.** Japanese and Chinese titles write notes in （…） or 【…】, for example "旅人の唄（『無職転生』より）". These are now ignored like ordinary (…) and […] notes, so the title compares as "旅人の唄".
- **Tested:** 7 new checks against the real YouTube Music (this song found and trusted, no video search needed, the bracket rules, an easy song still one search). Coffee Breath, Frame of Mind, Bohemian Rhapsody and Blinding Lights still match at 100%. The fallback and login checks pass.

### Nov 17, 2026: No more guessing, and searching for a match by hand

My wish (the owner): after the fix above, the song was picked automatically, but from a wrong recording ("a random dude"; it was the a cappella cover video that had topped Other match with 68% fit). And when the right recording is not under Other match, there was no way to pick it myself. A more careful match plus a way to look the song up myself is better than a weird automatic pick.

**Why the wrong one came:** the window had been open since before the fix, so it still ran the old matching (the engine reads its code once at start). The old matching trusted anything at 60% fit or more, and a video counted as the right artist when the artist's name was anywhere in its title. The a cappella cover names the composer in its title.

**Stricter automatic choice.** A recording is only picked on its own when all of these hold; otherwise the song waits with "No sure match on YouTube Music. Use Other match to pick one or search for it yourself.":

- The main artist is the artist of the recording: the catalogue's artist, or the artist's own channel. A name that only appears in a video's title, or a name that is merely close ("Johann Debussy" against "Claude Debussy"), no longer counts.
- The title is nearly the same (80% or more alike). A soundtrack video named after the series is no longer taken for a song of the same name.
- The length is within 10 seconds.
- Nothing marks another performance: live, cover, karaoke, a cappella, piano, music box, backing track, and the Japanese words for them (歌ってみた, カバー, カラオケ, アカペラ, ピアノ, オルゴール). The same word in either language counts as one, so a karaoke song matches a karaoke recording.

Two improvements keep normal songs matching: YouTube Music writes Japanese songs as "うっせぇわ - Usseewa", and each part of such a title now counts. And inside the right album, the track at the same position with the same length is the same song even when the title is spelled differently.

Untrusted results are no longer cut to one number in Other match (every one said 55%); they are scaled below 60%, so their order still shows which is closest.

**Other match can search.** A search box at the top takes any words, which search YouTube Music's songs and videos, or a pasted YouTube or YouTube Music link, which shows exactly that recording. Results get a fit like the suggestions. Suggestions brings the app's own list back.

**Tested:**
- 14 checks against the real YouTube Music: the a cappella video and a series-named video are no longer trusted, "Artist - Song" videos are understood, a cover word in Japanese is caught, links are read, and a dead link gives nothing.
- 40 real Spotify songs (pop, rock, live, remixes, many Japanese titles). 38 got a trusted match, every one of them the right artist and within 2 seconds. Ado's "Usseewa" had gone to a drums backing track and Fujii Kaze's "Shinunoga E-Wa" to a re-upload with subtitles; both now go to the official songs. The 2 refused are a live album that YouTube Music cannot play and a "Clair de Lune" by an unknown pianist; both wait for a hand pick, with the closest listed first.
- In the window with a separate test engine: Other match lists 無職転生 at 100% first; a typed search and a pasted music.youtube.com link both work. The fallback, login and store checks pass.

### Nov 17, 2026: The maximise button shows the state, and release 1.1.2

My wish (the owner): the middle window button should look different when the window fills the screen; it was always one square. After that, push everything and make a new release.

- When the window fills the screen, the middle button now shows two overlapping squares and is named "Restore"; otherwise one square, "Maximise". Hovering shows the name. The app already knew which state it was in; only the picture never changed.
- **Tested** in the browser view with a stand-in for the window: the button switches to the two squares and back. Drawn at 5 times the size to check that the shape reads well.
- The version is now 1.1.2 (`pyproject.toml`, `ui/package.json` and both lock files), tagged `v1.1.2`, and published on GitHub as "THE Downloader 1.1.2": the careful matching, searching or pasting a link in Other match, and this button.

### Nov 17, 2026: A SoundCloud link as the match

My wish (the owner): a song is on Spotify but nowhere on YouTube. It is on SoundCloud. What can we do?

**Decision:** Other match also takes a SoundCloud link. The app never searches SoundCloud by itself: SoundCloud is full of re-uploads, sped-up copies and remixes under the same name, and a sure wrong pick is worse than waiting for a hand pick.

- Paste a track link (`soundcloud.com/<artist>/<track>`, a private `.../s-...` link, or a short `on.soundcloud.com/...` link from the SoundCloud app) into the search box of Other match. The track appears with its picture, length, a "SoundCloud" label and a fit against the Spotify song, like any other match. Listen opens it on soundcloud.com; Use this downloads it.
- The audio is downloaded with yt-dlp like a YouTube recording and tagged from Spotify (title, artist, album, number, year, cover). Often 160 kbps AAC, sometimes 128 kbps MP3; "original" keeps it as it is, "mp3" converts as usual.
- Some tracks only play a 30-second preview to people without SoundCloud Go+. The app refuses those right away ("SoundCloud only plays a 30-second preview of this track ...") and never downloads a preview stream.
- Album pages, sets, likes and artist pages are not a single track and are not accepted. The YouTube login is never sent to SoundCloud.
- A picked SoundCloud track is kept as its clean address (`https://soundcloud.com/<artist>/<track>`). The engine checks that exact shape wherever such a match arrives, so nothing else can be opened or downloaded through it. SoundCloud pictures (`sndcdn.com`) were added to the cover list.
- New file `providers/soundcloud.py`.

**Tested:**
- Link reading: normal, mobile, with tracking parts, private and short links are read; sets, likes, artist pages, other websites and plain words are not.
- A real track (Forss, "Flickermood") against a matching Spotify song: 100% fit. Against another song: 20%. A dead link gives a clear message.
- Downloaded and tagged for real in both formats: "original" gave a 160 kbps .m4a, "mp3" a 192 kbps .mp3, both 3:34 with all tags.
- In the window with a separate test engine: pasting the link shows "Reading the SoundCloud link", then the track with its picture and the SoundCloud label. The earlier matching checks still pass.
- Not tried: a preview-only track and a real short link (none at hand). The preview check uses the marks yt-dlp itself puts on preview streams.

### Nov 17, 2026: The "didn't download" notice in the Library too

My wish (the owner): after restarting the app, the songs that still need a match are only in the Library. The Queue's notice with how many didn't download, and the quick way to show only those, should be there too.

- The Library now shows the same notice at the top whenever any download in it didn't download: "7 didn't download", with **All** and **Only these**. It counts the whole Library, not only the part loaded so far, and updates when a download finishes or an entry is removed. With nothing failed, the notice is gone.
- The "All / Didn't download" switch at the top of the Library moved into this notice, so there is one switch instead of two. A search still works inside "Only these".
- The engine has a small new address for the count: `GET /api/history/failed`.
- **Tested** in the window with a separate test engine: the notice reads "1 didn't download" over the 無職転生 test row, and Only these shows just that row.

### Nov 17, 2026: Release 1.1.3

My wish (the owner): release it.

- The version is now 1.1.3 (`pyproject.toml`, `ui/package.json` and both lock files), tagged `v1.1.3`, and published on GitHub as "THE Downloader 1.1.3": a SoundCloud link as the match in Other match, and the "didn't download" notice in the Library.

### Dec 17, 2026: The app gets a Python of its own

What happened (the owner): after reinstalling Python, opening the app only showed "Python venv launcher is sorry to say ... did not find executable at ...\Python313\pythonw.exe".

**Why:** the app's own folder of Python packages (`.venv`) does not hold a full Python. It points at the Python installed on the computer, and that one was at `...\Programs\Python\Python313`. The reinstall removed it and put Python 3.15 somewhere else, so the pointer led nowhere. The message comes from Windows' small Python starter, before any of the app's own code runs, so the app could not explain or fix it itself.

**Fix:** the app now runs on a Python 3.13 that uv keeps for itself (`...\AppData\Roaming\uv\python\...`), not on the one installed by hand. `pyproject.toml` says so (`[tool.uv] python-preference = "only-managed"`). Installing, reinstalling or removing your own Python no longer touches the app.

- The folder was rebuilt with `uv sync`. Its place did not change, so the Start menu and desktop shortcuts work as before. Settings, the Library and downloads were not touched.
- Other copies (the sister's) switch over by themselves at their next **Update and restart**: the update already runs `uv sync`, which rebuilds the folder on uv's own Python and downloads that Python if needed. Tried on a small test project first: an existing folder on the computer's Python was moved over to uv's Python and kept its place.
- **Tested:** the app opens again from its shortcut target, and the startup check passes (ffmpeg, Deno, yt-dlp, Spotify logged in).

### Dec 22, 2026: The project folder moved

The project now lives in `C:\Dev\THE Downloader` (moved on Dec 21, 2026; before that `C:\Dev\Youtube-Spotify-Downloader`). Older entries in this log may still name the old place.

- Checked after the move: the desktop and Start menu shortcuts, the app's Python folder and git all point at the new place. The app opens from the desktop shortcut, the startup check passes, looking for updates works, and a real YouTube download works.
- Settings, the Library and the music are kept outside the project folder, so the move did not touch them. All 19 finished songs in the Library are where it says they are.

### Dec 26, 2026: The app's Python lives in the project folder

What happened (the owner): the same "Python venv launcher is sorry to say ..." message came back, now naming the Python that uv keeps (`...\AppData\Roaming\uv\python\...`).

**Why the fix of Dec 17 did not hold:** that Python was never really there for Windows. The Claude desktop app is a packaged app, and Windows quietly sends what such an app (and everything it starts) writes under `AppData` to a private place: `AppData\Local\Packages\Claude_...\LocalCache`. Claude installed Python there and saw it; the owner's double-click did not. For the same reason "it opens" was no proof when Claude tried it on Dec 17 and Dec 22.

**Fix:**
- Python 3.13 now sits in `.python` inside the project folder (67 MB, not in git), and the app's `.venv` points at it. Folders outside `AppData` are the same for everyone.
- **Update and restart** does the same for every copy: it installs Python into the project's `.python` and rebuilds `.venv` on it. The first update after this one still runs the old steps, so other copies switch at the update after that.
- `python-preference = "only-managed"` is out of `pyproject.toml` again: with it, a plain `uv sync` would have moved the app back onto the hidden Python. A plain `uv sync` now leaves a working `.venv` alone.
- After moving the project folder again, `.venv` must be rebuilt, because it names the folder.

**Side effect found:** a window opened by Claude also uses a private copy of the Library. On Dec 17 the owner used such a window to download 19 songs ("Rici 2"). The songs are in the normal music folder, but their 19 Library entries are only in the private copy. They are other songs than the 19 in "Rici", so nothing was downloaded twice. Settings are not affected. For testing, Claude should not open the app on the real data but with a separate `LOCALAPPDATA`, and only the owner's own double-click proves that it opens.

**Tested:** the running app loads nothing from `AppData`, neither Python nor its packages. The new update steps, run on a separate copy whose `.venv` was on uv's usual Python, moved it to its own `.python` and it starts.

### Dec 30, 2026: Keeping downloads alive

First stage of a bigger improvement plan. Built on a branch of its own and moved to `main` after the owner's yes: every copy of the app follows `main`, so unfinished work must not land there. The next stages work the same way.

**Engine:** yt-dlp 2026.10.26 to 2026.12.12 (with yt-dlp-ejs 0.9.0). The old one could no longer solve the challenges of YouTube's current player.

**Three faults fixed**
1. **YouTube's limit was read as a removed video.** YouTube words it as "Video unavailable. This content isn't available, try again later". The app said the video was gone, tried up to two other recordings (more requests while already being slowed down), and the rest of the list failed too. It is now recognised, also when the YouTube Music search meets it.
2. **Without internet the whole list failed,** song by song. The queue now waits and looks every 10 seconds whether YouTube can be reached.
3. **Other match deleted the old song before the new one had arrived.** The new recording is now downloaded beside it and takes its place in one step when complete. If it fails or is cancelled, the song is back as it was, with its old date and match. Picking a song again that is already there ("Have it") works the same way; before, yt-dlp saw the old file and downloaded nothing.

**How the queue waits now** (`pacing.py` decides, `queue.py` acts)
- **Going easy:** the first 100 downloads within an hour run at full speed. After that, downloads start about 18 seconds apart, which stays under the roughly 300 per hour that yt-dlp's wiki names for YouTube. Downloads from before a restart count. Settings > Downloading turns it off, because forced waiting annoys people.
- **A hold,** when YouTube blocks or the internet is gone: everything stays in the queue instead of being paused or failing. After a block it tries again by itself after 30 minutes, then every 60, with one download first; the others follow once that one gets through. After six blocks in a row (over five hours) the rest is paused, as before. **Try now** skips the wait, and so does setting up a YouTube login.
- **One video that alone wants a login** must not hold up the rest: a download that met a block goes to the back, and if it is refused again after others got through, it fails with its own message.
- No second try after three seconds where it cannot help (a block, no sure match).

**In the window:** the Queue says what it is waiting for and until about when, in blue, because waiting is not a problem. The heading has a rough time left. While the queue waits, the forest rests: dusk falls, the mushrooms and the mascot sleep, now and then one breathes out a "z", and everyone wakes with a hop when it carries on. Reduced motion keeps only the dusk and the closed eyes.

**Permanent checks:** 53 checks in `tests/`, run with `uv run python -m unittest` (about 8 seconds, no internet, never on real data). Earlier checks were written for one round and thrown away.

**Tested:** all 53 checks. A pretend playlist of 1,500 songs never passes 300 in any hour. In the window with a pretend YouTube: block, Try now, no internet, login wall, short breaks, time left, the Settings switch. For real: two videos read without warnings, up to 4K; four songs downloaded while the connection was cut for 12 seconds in the middle, all arrived and were tagged; Other match with a recording that does not exist kept the old song, and with a real one replaced it.

**Not tested:** a real block by YouTube, and several hundred real downloads in a row. Trying that could get the owner's connection blocked.

### Dec 30, 2026: The app repairs itself

Second stage of the improvement plan. Until now a copy of the app got a newer engine only when a new version of the app was pushed. When YouTube changes something, that is too late.

**How it works**
- `engine.py`: the libraries that break (yt-dlp with its helper, and ytmusicapi) can be used from the project's `.engine` folder instead of the installed ones. Nothing in the installation is touched, so **Update and restart** and `uv.lock` are not affected, and going back is only pointing at another folder. They are plain Python, so they are exchanged while the app is open, in a moment in which nobody uses them.
- `trial.py`: every version is tried for real before it is used, in a process of its own: it has to get the first bytes of a well-known video, or find a well-known song. "YouTube did not answer" is not a verdict.
- `mechanic.py`, **routine:** once a day, a version that has been out for at least three days is fetched, tried and used when nothing is downloading. The three days let others find its mistakes.
- `mechanic.py`, **repair:** when a download fails in a way that could be the engine (refused, an error nobody has a sentence for, or three "no longer available" in a row), the queue waits and the engine is tried. If it works, it was only that download, and it fails as before. If not, the first of these that passes its trial is used: the newest version that has been out for three days, the ones already on this PC, a brand new version, the makers' newest test version. Brand new code comes last on purpose. If nothing helps, the queue waits and looks again every hour.
- Versions come from PyPI, where the installed ones came from too, and are checked against the checksum given there. If the app itself brings something newer, the folder is dropped.

**In the window:** the Queue says "The app is checking itself", and the mushrooms and the mascot swing little hammers. Settings has an **Engine** section: the version in use, what happened to it and when, **Look for a newer one**, **Back to ...**, and a choice between "Renews itself" and "Only when I ask". A repair happens either way.

**Also fixed:** pressing pause or cancel at the very moment a blocked download went back in line could get lost (from the round before, found by running the checks many times at once).

The breaks after 100 downloads are now about 20 seconds instead of 18. With 18, very quick downloads could reach 302 within an hour, two more than the limit they are meant to stay under.

**Tested:** 79 checks, six runs at the same time, all green. For real, with YouTube and PyPI, each with two songs that arrived afterwards: a newer engine that is broken (went back to the one before in about 10 seconds), and an old engine that is broken (fetched 2026.12.12 and went on). The daily look for real: the song search went from 1.12.3 to 1.12.5 while the app kept running, and back. In the window with a pretend breakage: repair, no repair yet, Settings.

**Not tested:** a real change by YouTube. The breakages were made by hand.

### Dec 30, 2026: Never lose a song

Third stage of the improvement plan. The download folder turned out to be only a stop on the way: songs are moved to a music folder afterwards, and whole playlist folders are dragged onto a phone, where the same song has to be in every playlist's folder. The app looked for a song only where it had saved it, so after moving a playlist it would have downloaded all of it again.

**Knowing where songs are** (`collection.py`)
- New setting `music_dir`, the music folder. The app looks through the download folder, the music folder and the phone (the folder Windows shows for it, `CrossDevice\\<phone>\\storage\\Music`).
- A song is recognised by its ISRC, which the app writes into every Spotify song (now into m4a too), else by file name, and by length where that is known. The same name with another length is another recording.
- Files that are only in the cloud are never opened, because opening one downloads it. A moved, renamed or copied file is known by its size together with its name or exact time; where that fits two different songs, it is read instead of guessed.
- The phone is asked in the background. When it is out of reach, what was seen last still counts.

**Playlists**
- Each playlist and album is remembered with its ID, order, songs and folder (table `playlists`). A new name on Spotify no longer makes a second folder, and two playlists with the same name no longer share one. Its folder in the music folder is found by name, with or without something in brackets behind it, or by mostly holding the same songs.
- **A copy in each playlist's folder.** Decided because whole folders go to the phone. A song that is in another folder is copied, not downloaded. Copies do not count for YouTube's limit and do not wait when YouTube is blocking.
- **Left out is said.** Podcast episodes, own files, songs Spotify no longer has, deleted and private videos: Home counts them, and names them where the name is known.

**Put away** (`putaway.py`): a button in the Queue and the Library moves finished songs from the download folder into the music folder, after showing which folder goes where. It never replaces a file, moves nothing that is still in use, and can be taken back. Single songs go into a folder called Songs. The mushrooms carry the songs off, each with a record on its hat.

**Library:** says where a song is now, or that its file is gone, with **Get it again**. "Gone" is only said when it is in none of the three places, and not while the app is still looking or a drive is missing.

**Data:** two new tables and one new column (`jobs.copy_of`). Existing entries stay as they are, and the version before this one still opens the same file.

**Tested:** 113 checks, with real small audio files. On a copy of a real Library with 1851 finished songs, almost all moved since: every one found, none called gone, in 0.35 seconds. In a real music folder with 1830 songs (826 of them only in the cloud), read only: all found again, each in its own folder, 15 of 16 folders also without their name; a look takes 0.06 seconds, the first reading 13 seconds in the background, and no cloud file was fetched. With real downloads in a scratch folder: two songs known, two copied, one downloaded, put away and taken back.

**Not tested:** a real Spotify playlist with podcast episodes in it (the request now asks for them by name), and a phone going out of reach in the middle of a look.

**Confirmed by the owner:** a date in brackets, as in "Jammies [Nov 2026]", says when the folder was last updated. New songs of Jammies go into that same folder.

**Open:** when **Other match** replaces a song, copies of it in other playlists' folders stay as they were.

### Dec 30, 2026: Put away keeps the month up to date

A month in brackets at the end of a folder's name says when it was last updated, so **Put away** now changes it to the current one: "Jammies [Nov 2026]" becomes "Jammies [Jan 2027]". Wanted by the owner, who did it by hand before.

- Only when new songs really went into that folder. The month is written the way it was ("Nov" or "November"). Folders without a month, and new folders, get none.
- The window says it before ("Becomes [Jan 2027]") and after, and **Take them back** brings the old name back too.
- When the folder cannot be renamed right now, because a song in it is playing or a folder with the new name exists, the songs still go in and the name stays. The next time does it.
- The app's own notes (where songs are, which folder belongs to which playlist) move along, so nothing counts as gone and nothing is read again.

**Tested:** 119 checks; and with copies of 36 real songs in three folders: renamed, taken back, and exactly as before. Not tested: renaming a folder with files that are only in the cloud.

**Open:** a folder that was copied to the phone keeps its old month there. "To the phone" has to recognise it as the same one.

### Dec 30, 2026: To the phone

A button in the Library, and after **Put away**, that sends the songs the phone does not have yet. Until now whole folders were dragged there by hand, and a folder with new songs had to be dragged again.

**How Windows does it** (tried with one test file)
- The phone is a folder on the PC, `CrossDevice\<phone>\storage\Music`. A file written there is taken over at once and handed to the phone about two seconds later. Windows marks it when it has arrived (the "in sync" state of the Cloud Files API, which it hides from programs that do not ask for it). The test file was fetched back from the phone and was the same.
- **A program cannot delete anything there.** Windows refuses, and shows the owner a red warning that a background app tried. Only the Explorer may. The app respects that and never tries.
- Folders of phones that were connected earlier stay behind empty. Only a phone that is connected now is offered.

**What follows from that** (`tophone.py`)
- What was sent cannot be taken back, so the window shows first what goes where, and says so.
- Folders the phone already has are ticked. Folders it does not have are not, because they are most likely not wanted there.
- Only missing songs are sent, by file name or ISRC. No song on the phone is replaced, renamed or deleted.
- A folder with another month in its name is the same folder ("Jammies [Dec 2026]" goes into "Jammies [Nov 2026]"). Its name on the phone gets the new month, see below.
- A song is read completely before its file is made on the phone, so no half song is left there. Songs that are only in the cloud are fetched first.
- At most three songs are on the way at once. When none arrives for a minute, the rest is not sent, and the app says how many are still on the way. "Arrived" is only said of what Windows marked.

**The forest:** a small phone stands on the path while songs are sent. The mushrooms toss a record into it for each song that arrives, and its screen fills up. It cheers when everything is there, and falls asleep when the real phone goes quiet.

**Tested:** 129 checks with a pretend phone, also one that goes quiet half way. With a real phone, only by looking: the 8 folders it has are found complete, the 8 others are offered as new, in 0.6 seconds.

**First real use:** the owner sent 34 songs to the real phone from the app. All arrived, and a look afterwards found the folder complete (343 of 343).

**What that first use changed**
- **The window did not fit when it was small.** With many folders the box grew past the window: Send was out of reach and nothing scrolled. Now only the list gives way and scrolls. **Put away** and **Other match** had the same mistake and got the same fix.
- **A clear end.** When everything has arrived: a big check, "All done!", and one large Close button (Enter works too). A phone that went quiet, a stop, or songs that stayed never get the check.
- **The month on the phone is updated too.** The folder there takes over the month it has in the music folder, once its new songs have arrived. A folder where only the month is old is listed as well, so it can be caught up on. Not changed: a folder without a month on the phone, a newer month there, and a folder that songs are still on their way into. If the phone refuses, the app says so and does not try again until it is restarted.

**Tested:** 132 checks. All windows looked at in the smallest size (900 x 620), with a pretend phone.

**Changing a folder's name works on a real phone.** The owner updated the month of the folder with 343 songs from the app. Windows only refuses to delete there, not to rename.

**Not tested:** making a new folder on a real phone, and whether Windows really hands over later what was on the way when the phone went quiet.

### Dec 30, 2026: The lantern tree (Playlists)

A new page with my own playlists, so nothing has to be pasted any more. Each one says how much of it is here and how much is new, and one click gets only the new songs.

**How it was chosen.** Four versions to click through, with made-up playlists: a big tree, a mushroom village, firefly lanterns, and then the lantern tree. The owner liked the clarity of the lanterns and the tree as a place, but not its brown sign: everything was too brown. So the last one joins the two: evening, blue and green, and no sign.

**The place**
- A playlist that is on this PC is a lantern in the tree. Its light says how much of it is here, and each new song is a firefly around it (twelve at most, the number says the rest). A song that arrives flies into its lantern.
- A squirrel, an owl or a fox sits above every lantern with something new. The mushroom's basket climbs along the trunk and can be dragged. The mushrooms that grew for finished downloads stand in the grass.
- **Playlists that are not on this PC wait unlit between the roots.** The owner has over 100 playlists but only about 20 of them here, so the tree holds only those. Getting songs hangs a playlist up in the tree.
- **The search finds all of them,** wherever they are, also without accents (Ctrl+F, Enter opens the first). While searching, only what fits hangs in the tree.
- A click shows a lantern up close, with its new songs beside it. Each can be left out.

**What was decided**
- **Which playlists:** my own, those I work on with others, and Liked Songs. Not those of other people: Spotify does not give their songs to the app. A YouTube playlist moves in with its link.
- **When it looks:** once when the app opens (not again within half an hour), and on "Look again". It only shows the number. Nothing is downloaded without a click, and nothing is ever deleted.
- **"New" is what is missing in the playlist's folder,** in the download folder or the music folder. Songs that are on the phone count as here. A song that is only in another playlist's folder is copied.
- **What is not picked is left out:** it is not new again next time, but can still be picked in the lantern. A song that could not be downloaded is not new for ever either; the page points to the Library.
- **A song that left the playlist** keeps its file. The lantern only says so.
- **Off the tree:** a playlist can be taken down to the roots. Its songs stay where they are.

**How it works** (`playlists.py`, table `lists`)
- Spotify's list has a mark for each playlist that changes whenever the playlist does. Only playlists in the tree whose mark changed are read again. For those between the roots only the name and the number are known, until one is opened. Liked Songs has no such mark: their number and the newest song do the same job, and usually only the top is read.
- One playlist that cannot be read is skipped. Two in a row mean no internet or a break Spotify asks for: then it stops, says so, and keeps what is known.
- Everything is drawn in code (`lanternArt.js`), at three screen pixels per art pixel like the forest. At rest a few fireflies move together every few seconds and then nothing does, which makes the page as light as Home.

**The Spotify login**
- Liked Songs need one new login, because the old one only covers playlists. Until then their lantern says so and offers it. Everything else works with the old login.
- Spotify ends every login after six months, however much it is used. The app now notes when a login was made, shows its end in Settings, and says so two weeks before. For a login from before this version the end is not known.

**Tested:** 146 checks, 14 of them new, with a pretend Spotify that answers in pages like the real one. The page was clicked through in the real app with 154 made-up playlists, in 900 x 620, 1104 x 720 and 1920 x 1040, also with an old login, one that ends soon, and nothing set up. With 5,000 songs in 20 playlists it counts everything in half a second.

**First real use:** the owner tried it with the real Spotify (over 150 playlists) and likes it.

### Dec 31, 2026: A playlist goes on the phone from its lantern

Wanted by the owner after the first try: open a playlist, click **Put on my phone**, and it is there in a folder with the playlist's name.

- **The button** is under the lantern, next to a little phone. Below it stands what would happen: how many songs, and into which folder. One click sends them, without a second question. **Stop** is there while it runs.
- **The folder:** the one the phone already has for this playlist, also when only the month in its name differs. Otherwise a new one, called like the playlist's folder on this PC ("Jammies [Nov 2026]"), or like the playlist when its songs were not put away yet. When only the month is old, the button updates it.
- **Straight after downloading works too.** "To the phone" in the Library only knows the music folder. From the lantern, songs that are still in the download folder go along, so nothing has to be put away first. They are copied; put away later, they are recognised on the phone and not sent again.
- **Only what is missing is sent,** with the same care as before: nothing on the phone is replaced or deleted.
- **Several playlists one after the other:** clicked while another one is still going, a playlist joins the same round.
- **What can be seen:** each song that arrives is a firefly that flies from the lantern into the phone, and its screen fills up. It smiles when everything is there, and falls asleep when the real phone goes quiet or is not connected. In the tree, a small phone beside the number of songs says that all of a playlist is on the phone, or how far it is.
- Without a phone that Windows has ever shown on this PC, there is no button.

**Tested:** 148 checks, two of them new. Clicked through with a pretend phone: a new folder, only the missing songs, two playlists at once, stopping, a phone that goes quiet and wakes up, not connected, an old month, and songs from the download folder. With the real phone only by looking: it finds the two playlists that are there complete, and the others as new.

**First real use:** the owner tried it with the real phone, it works well. With that, the lantern tree is in the app.

### Dec 31, 2026: Working without Spotify (song lists and a search)

**Why now.** From January 7, 2027 Spotify's rules for small apps get stricter. Downloading itself never needed Spotify, only knowing which songs are meant. So the playlists are saved while they can still be read, and there are two new ways to name a song. All three rest on one new thing: a song that does not come from Spotify.

**What was built**

- **The chest between the roots** of the lantern tree keeps every playlist as a song list. One click saves all; a firefly takes each list from its lantern into the chest. It is started by hand once. From then on the lists are brought up to date whenever the app looks for new songs. Settings can turn it off.
- **Open a song list** on Home, by button, by dropping a file on the page, or by pasting several lines. Or from the "Room for one more" lantern, which hangs it in the tree straight away. Lists of other tools are read too: tables (`.csv`, `.tsv`), `.m3u`, and plain lines "Artist - Title".
- **Search on Home:** the same field takes a link or a song. Results start unpicked, because most of them are not meant.

**Decisions**

- **One file for each playlist,** in the folder "Song lists" in the music folder (the download folder when none is set). It is a table that Excel and other tools can open, not a format of its own.
- **A list is never replaced by an empty one,** and nothing is ever deleted there. If Spotify stops answering halfway, what was saved stays, the chest says how far it got, and "Go on" continues.
- **Saved lists carry Spotify's IDs,** so a song from one is recognised as the song that is already here. Songs from elsewhere get an ID from artist and title.
- **A song without an artist is never matched by itself.** There is too little to be sure; it waits for a choice in the Library.
- **"Title - Artist" or "Artist - Title"** is not guessed. Up to three songs of the list are looked up both ways round.
- **A picked search result is that recording.** It is not matched again.
- **YouTube playlists are not saved as lists.** Their link keeps working without a login.

**Found and fixed on the way**

- Artists with a comma in the name ("Tyler, The Creator", "Earth, Wind & Fire") were cut at the comma and often not found. This also helps ordinary Spotify songs.
- A song list may come from somebody else. Titles that a spreadsheet would run as a formula are made harmless when written, and covers are only fetched from the known picture servers, without following them elsewhere.

**What was tested.** 164 checks. A pretend Spotify with 142 playlists and 16,707 songs, including one that stops answering halfway. Three real songs from a plain list and from the search, downloaded without any Spotify login: right recording, album and cover. At rest the page is as light as before.

**First real use:** the owner saved 155 playlists with 9,929 songs. The chest said that one more could not be read. It was a playlist whose three songs were all removed from Spotify, names included, so there was nothing to save. That is no failure, and the chest now says it that way instead of offering to try again. With that, stage 5 is in the app.

### Dec 31, 2026: Listening in the right order

**The wish.** A folder of files has no order but the alphabet. The songs should play the way they are in the playlist.

**What was tried first, on the real PC.** The plan was only a playlist file in each folder. Windows' own Media Player reads such a file, names in any script included, and then refuses every song in it: it may only open files from Windows' own Music folder, and the music is somewhere else. So a playlist file alone would have been useless there. Songs that are handed to it directly play at once, and in the given order. That was tried with 150.

**What was built**

- **Play** on each lantern. It plays what is on this PC of the playlist, in its order, in the program that Windows opens songs with. Store apps get the songs themselves, ordinary programs such as VLC get a playlist file from the app's own folder (`player.py`). A few notes rise out of the lantern.
- **A playlist file in each playlist's folder** (`.m3u`), off until it is switched on in Settings. It is kept up to date whenever something changes: songs, their order, the playlist's name.
- **It goes along to the phone**, also into folders whose songs are all there already. Samsung Music can import it.

**Decisions**

- **The file names the songs next to it** and not where the folder is. So it survives the month in the folder's name, and is right on the phone too.
- **What else is in the folder comes at the end.** It was put there on purpose. Songs that left the playlist are not in the file; the songs themselves stay.
- **The app only changes files it wrote.** They carry a line with the playlist's ID. Somebody's own `.m3u` is left alone.
- **On the phone nothing is deleted for it.** What is in the file changes, and a new name is given to the same file.
- **No lyrics.** Spotify's rules name them as something not to combine with its data. (Changed later, see "Lyrics and covers".)

**What was tested.** 170 checks, six of them new. Media Player and VLC for real, with silent songs. The phone only as a pretend one.

**First real use:** the owner tried all of it, with the real phone too, and it works well. With that, it is in the app.

### Dec 31, 2026: Other match takes a link to any YouTube video

**The problem.** A pasted YouTube link was refused with "not a video YouTube Music can play", although the same video downloads fine from Home. Other match asked only YouTube Music about it, and that calls every video that is no music unavailable.

**Now** YouTube Music is asked first, because it answers faster, and YouTube itself when it says no. Links to `/live/` recordings are read too. A link that is no single video, a live stream that is still running, and a video that is gone each say so in plain words.

- Only the sound is saved, in the format chosen in Settings, with the title, album and cover the song has in the playlist.
- A pasted link shows "From your link" and no fit. A low number would look like a warning about something the owner picked on purpose.
- Listen opens such a video on YouTube, because YouTube Music would not play it.

**Found on the way:** OneDrive can be reading a playlist file or a song list in the moment the app replaces it. Windows then refuses. The app now tries again a moment later, and never leaves a half file behind.

**What was tested.** 172 checks, two of them new. Seven kinds of real links, and two real videos downloaded, as they are and as mp3.

### Dec 31, 2026: A present

**The wish.** A playlist as something to give away, with its cover and a pretty song list to print.

**What was built.** "Make a present" on a lantern: who it is for, who it is from, a few words, one of four papers. The lantern goes down into the box, and the ribbon goes around it as the songs are copied. What comes out is a folder that works on any computer without the app (`presents.py`):

- **`Open me.html`**, one file with everything in it. The box stands wrapped in the forest. A click opens it, the lantern rises out and sings, and from then on the page plays the songs, with each song's own cover in the lantern. It can be wrapped up again.
- **`Song list.html`**, the songs on white A4 paper with the forest at its edges, as many pages as it takes.
- **`Songs`**, numbered in the playlist's order. In any player the present is one album in the right order. And the cover.

Wrapped presents lie under the lantern tree until their folder is moved away.

**Decisions**

- **mp3 unless chosen otherwise.** A present has to play in an old car too. "Original" copies the files as they are.
- **Copies only.** The songs in the music folder are read and never changed. The copies lose the note of when they were downloaded.
- **It lies in the download folder, in `Presents`,** and the collection leaves that folder out. Otherwise every song would be there twice and wait to be put away.
- **A present is never replaced:** the second one for the same person gets a (2). One that is stopped takes away exactly the files it made.
- **The page talks to nobody.** Nothing is loaded from the internet, and nothing in it says anything about this PC. Titles come from strangers too, so they are only ever text there.
- **A folder and not a .zip,** because the page can't find its songs inside one. If that happens anyway, it says to unpack it.

### Dec 31, 2026: Is every song where it belongs?

**The wish.** To see on a playlist that its songs are in their folder and not still in the download folder. What was unclear: clearing the queue never loses songs, they wait in the download folder. But nothing on the playlist said so.

**Now** each lantern up close says "All 98 songs are where they belong", with the folder's name and a way to open it. Or it says how many are still in the download folder, which ones, and puts away exactly these, with a way back. In the tree such a lantern says "3 to put away", and the line at the top has all of them at once. Songs that are only on the phone are named too. Without a music folder there is no other place, so nothing is said.

**On the way, two fixes.** After putting away, the phone's button named the folder's old month until the page was opened again. And a playlist without a cover gives its present the first song's.

**What was tested.** The opening from a real folder in Chrome, with mp3 and original files, and names with %, # and Japanese letters. The sheet as a PDF, with 16 and 90 songs. Wrapping and putting away in the app with a pretend Spotify. Not tested: Firefox, Safari, a Mac, and a real printer.

### Dec 31, 2026: Hearing a match inside the app

**The wish.** "Listen" in "Other match" opened the browser each time. It should play right there.

**Now** it plays in the window, with a bar to jump along. Going back and forth between two matches keeps the place in each. Under the title the song's own length is named, because a match of another length is often the wrong one. While one plays, four mushrooms dance on its picture. "In the browser" is still there, for seeing the video.

**How.** `hearing.py` fetches the sound through the same code as a download, SoundCloud too. It goes into a folder of its own among Windows' temporary files, which is taken away when the window with the matches closes. It never shows up in the queue, the library or the music.

**How long it takes.** About 2 seconds. In the first version it took 8 to 10, and that was too long: YouTube hands out its best sound only some 5 seconds after it was asked, and reading the details took 3 more. For hearing, the app now asks for a version (128 kbit/s) that comes at once. When a video has none, it goes the usual way. It also begins to load when the mouse rests on "Listen", so part of the wait is over by the click. Real downloads always wait for the best sound, as before.

**Lyrics, looked at but not built.** The owner would like them. Nearly all the music is .opus, and people report that the phone's music app does not show words in those. Spotify's rules also name lyrics as something not to combine with its songs. Tried with made-up words: a .lrc file with the song's name beside the .opus file does work in Samsung Music, and the line being sung lights up. Built after that, see the next part.

### Dec 31, 2026: Lyrics and covers

**The wishes.** Words to the songs, on the phone. And the cover of a playlist saved with it.

**Lyrics** (`lyrics.py`) are a small `.lrc` file beside each song, with the same name. Players read it and light up the line being sung. They come from lrclib.net, a free collection without an account.

- **Off at first, and the switch says why.** Spotify's rules for apps don't allow lyrics together with its songs (developer policy, III.5). In the worst case it could shut the app out. The owner knows this and wants them.
- **A file beside the song, not words inside it.** That is what worked on the phone with .opus files. It also means that no song is ever changed.
- **A file that is there already stays.** Nothing found is remembered as well, for two months. So 2,000 songs are gone through once, in about 20 to 30 minutes in the background, and later only new ones.
- **Better none than wrong ones.** The title, artist and length have to fit. An instrumental gets none.
- **They go along** with Put away, back again, and to the phone, also for songs that are there already. The songs go first. Presents get none: they are given to others.
- **What the collection is told:** title, artist and length of a song. Nothing about whose it is.

**Covers.** With the second switch, each playlist's cover lies in its folder as `folder.jpg`. Windows shows it looking out of the folder. A new cover on Spotify replaces the one the app saved. A folder with a picture of the owner's own is left alone. They go to the phone too if the owner picks that, see the next part.

**What was tested.** Ten real songs with the real collection: eight have words that light up, one is an instrumental, one was made up. Everything else with pretend songs and a pretend phone, 2,011 of them. What Windows shows on a folder was asked from Windows itself. Not tested: words without times in them, and other letters than ours, on the real phone.

### Dec 31, 2026: Covers on the phone, and a number that was behind

**The lantern said 1, the playlist said "all there".** A song had been taken out of the playlist on Spotify. Opening the playlist read it anew, but the lantern was not told. Now it is, at once. The app also looks at Spotify again when the owner comes back to its window or opens the playlists, at most once a minute, and after trouble only every ten minutes. Before, it only looked when it was opened.

**Covers on the phone.** The switch has three places: on this PC, on the phone too, off. The cover goes along after the songs, as `folder.jpg`. A new cover is written over the old one, because nothing can be deleted there. A picture the app did not put there is left alone. Android should leave a picture with exactly this name out of the Gallery, and as far as the owner can see, the Samsung does too.

**For the owner's own music player,** which is being planned as a separate app, the format was agreed on:

- `folder.jpg`, `.lrc` with the song's name, and the `.m3u` with the playlist's ID and real name.
- The `.m3u` now also has lines that other players skip: `#THE-DOWNLOADER-MISSING:<seconds or -1>,<ISRC>,<Artist - Title>` where a song of the playlist has no file in that folder, `#THE-DOWNLOADER-ADDED:<day>` before a song's path, and `#THE-DOWNLOADER-END` as the last line, so a half file can be told from a whole one. Songs the owner left out on purpose are not named.
- For the phone only the order counts as a change. Otherwise every new song on Spotify would ask for the file to be sent again.

**What was tested.** With pretend songs and a pretend phone.

**First real use:** the owner sent a playlist to the real phone. The cover arrived, the words light up, and Samsung Music imports the playlist with the new lines just like before. With that, lyrics and covers are in the app.

### Dec 31, 2026: One file to double-click

**The wish.** Installing took four other programs and about eight typed commands. The owner thought there had been a setup file all along. Now there is one: `THE-Downloader-Setup.exe`, 34 MB.

**What it does.** It unpacks the app with its own Python, fetches ffmpeg and Deno from their makers, and makes the shortcuts. Git, uv and Node are not needed any more. Everything goes into `%LOCALAPPDATA%\Programs\THE Downloader`, about 400 MB, without an administrator.

**How it looks.** A clearing in the app's forest with a wooden sign. Each part is a small mushroom that grows while it is fetched, and the big one, the app, grows with all of them. When everything is there, they open their eyes and hop. When the app is removed they sink back into the ground, and one spore is left.

**Decisions.**

- **Our own setup window, not one of the usual makers of setups.** It can look like the app, and it is built with the C# compiler that every Windows has (`setup/build.py`), so no other tool is needed.
- **ffmpeg and Deno are fetched, not packed in.** They stay out of what we hand out, as decided before. Version, address and checksum are fixed in `setup/parts.txt`, so nobody can slip in another file. To move to a newer version, change that line. WebView2, which only some Windows 10 PCs lack, always comes in its newest version, so there Microsoft's signature is checked instead.
- **No paid signature.** Windows warns the first time ("More info", "Run anyway"). A signature costs money every year.
- **Updates are the same file.** A copy from the setup looks for a release with a higher number, fetches its setup, compares the checksum GitHub names, and starts it. It takes a few seconds, because ffmpeg and Deno are only fetched again when their version changed.
- **Copies with git stay as they are** and update as before, with every change on `main`. Copies from the setup only get releases.
- **If something goes wrong, the old app is still there.** The new one is laid out beside it first and exchanged in one go; if a file is locked, everything goes back.
- **Another copy's shortcut is kept,** and comes back when this one is removed.
- **Removing leaves settings and history,** unless the box is ticked. Music and videos are never touched.

**A release from now on:** raise the number in `pyproject.toml`, `uv lock`, `uv run python setup/build.py`, try it, then attach `dist/THE-Downloader-Setup.exe` to the release under exactly that name.

**What was tested.** Installing, updating while the app is open, and removing, in a scratch folder. The installed app without any helper program on the PC: everything is found, and YouTube really gives it sound. With a pretend internet: cut off twice, a damaged file, a missing file, a locked file, closed half way. Windows Defender finds nothing. Not tested: a PC without WebView2 (some Windows 10), another PC than the owner's, and the warning itself, which only comes for a downloaded file.


## The Settings page is a village (Jan 1, 2027)

**Why.** The page had grown with every feature until it was one long green list. The owner: everything is "just there". Three versions were built to compare (a village, a hollow tree with an animal in each room, a notebook written in sentences). The owner chose the village.

**What it is.** Five mushroom houses at night, one for each group: Songs, Comes along (lyrics, covers, order), Spotify, YouTube, The app. Under each name stands how things are. A house where nobody is logged in is dark, and "!" shows where something waits. A click: the house hops to the left, the others duck into the ground, and the settings open beside it. A signpost leads to the other houses.

**Decisions.**

- **Everything saves by itself.** There is no Save button; typed text is saved when its box is left.
- **One line per setting.** The long explanation opens with "?". What is needed once in a year is folded away.
- **The houses stand on the forest's own ground.** `settings/art.js` knows the ground line and the path from `design/make_forest.py` and puts each house on the height that is really there, whatever the window's width. Grass grows over its foot, it throws a shade, and its door lights the ground. Whoever changes the ground in `make_forest.py` has to change it there too.
- **Every window size.** In a bigger window the houses are drawn bigger, not stretched, so one dot stays as big as the forest's. In a very wide window they stay together in the middle; in a tall one the settings come down to the signpost.
- **With "Reduced" motion nothing repeats.** A movement shortened to 1 ms and repeated forever is a flicker; the owner saw it in the chimney's smoke. `app.css` now lets every movement run only once there, and the smoke stands still.
- **File names have to contain {title} (or {id}),** and only words the app knows. Before, a typing mistake could have given every song the same name.

**Where it is.** `ui/src/screens/Settings.svelte` is the village, `ui/src/settings/desk.svelte.js` holds what can be set and in which group, without any looks.

**What was tested.** Nine window sizes from 900 by 620 to 2560 by 1377, an odd width, a display at 125 percent, every step of the hop, no motion, not logged in, login ending soon, ffmpeg missing, a new version ready.

## The welcome at the first start (Jan 1, 2027)

**What it is.** Somebody new arrives in the village of the Settings page, and it is dark, because nobody has moved in yet. The mascot walks in and then from house to house. Each thing that is settled sends a firefly through the door, and the house lights up: first where the music goes, then Spotify, and the other three by themselves.

**Decisions.**

- **Two things only:** the folders and Spotify. Everything else has good defaults. Every step can be left out, and "Skip all this" is always there.
- **Spotify in four small pages** (open the page, fill in the form, paste the Client ID, say yes), because it is the one part nobody understands alone. Each line of the form has a Copy button. The ID is found in whatever is pasted and saved at once.
- **It says Spotify Premium is needed.** Spotify's own pages say so today. The Settings page called it "a free access" before; that was wrong and is corrected.
- **A login that got stuck can be started again at once.** Spotify shows mistakes only in the browser, so the app never hears of them and would wait five minutes. "It shows an error" names the two usual mistakes and stops the waiting.
- **Who sees it:** whoever has no settings file. Everybody from before counts as welcomed (`welcomed` in `config.py`). Closed half way, it comes again next time. Settings, The app, "Walk again" shows it once more.

**Where it is.** `ui/src/screens/Welcome.svelte`. The village's stage (ground, sizes, night) is shared with the Settings page in `ui/src/settings/stage.js`.

**What was tested.** The whole walk with a pretend Spotify: a wrong ID, an ID with words around it, a refused login, a stuck one, no Spotify, something missing, skipping, walking again, no motion; windows from 900 by 620 to 2560 by 1377. In the real window with empty data. Not tested: making a new app on Spotify's real page, so its wording could differ a little from ours.

## Two playlists with one name (Jan 1, 2027)

**What was wrong.** Spotify allows two playlists with the same name, a copy for example. Both found the same folder on the PC, so both hung in the tree and both said "I have all of it". The playlist file and the cover in the folder belonged to one of them, and when that one was deleted on Spotify they were never brought up to date again.

**Decisions.**

- **One folder, one lantern** (`tree.py`). Of such twins the one hangs that has the most songs of the folder. Equals: the one with more songs, then the one with a picture of its own, then Spotify's order.
- **Once settled it stays,** even when the other fits better later. A lantern does not change by itself.
- **By hand always wins.** The other one waits under the roots and can be hung up too. Taken off the tree, the first makes room for the other.
- **The folder's playlist file and cover go over** to the one that hangs, on the PC and on the phone, when the other one is hidden, renamed or gone from Spotify. Only files the app wrote for one of the owner's own playlists; those of anybody else stay as they are.
- The playlist's window says that there is a second one with this name, and how many songs it has. One that does not hang says how many of its songs are on this PC already.

**What was tested.** `tests/test_tree.py`: the better fit, equals, by hand, folders of their own, a picture, deleted, renamed, on the phone. In the pretend app with a small twin of a bigger playlist. Not tested with real twins: by then the owner had deleted one and renamed the other.

## The last look before 2.0 (Jan 1, 2027)

Every page and window at 900 by 620, 1120 by 760 and 1920 by 1017, all texts, and songs from the search to the phone. What was found and changed:

- **Giant covers in the Queue and the Library.** The Settings page's shared style sheet had the name "rows" in common with the lists. It has a name of its own now, and `tests/test_looks.py` watches that no shared sheet reaches another page.
- **An artist with a comma is one artist.** "Tyler, The Creator" was written into files as two. Spotify and YouTube Music send the names one by one, and now they are kept that way (`artists` in `providers/base.py`). Songs that were saved before keep what they have. A plain list that gives all names in one text is still cut at the commas.
- **Spotify can be set up with the mascot later too.** Settings, Spotify, "Show me how" goes straight to the green house of the welcome. Before, whoever skipped it only found dry instructions.
- "See them in the Library" shows only the songs that did not download. The mushrooms walk in front of the grass in the village. Dates are written the same everywhere. In a small window all buttons of the Queue fit in one line while it downloads.

**What was tested.** 265 checks. Three real songs from a song list and the search, downloaded with their tags. The setup in a scratch folder with its own data: installed as 1.1.3, then updated to a trial 1.2.0 while the app was open (11 seconds). The settings and the library had been written by the real 1.1.3 and were the same afterwards. Removed, and installed fresh: the welcome comes up. Not tested: fetching the update from GitHub itself, because there is no release with a setup file yet, and another PC.

## Release 2.0 (Jan 1, 2027)

It was planned as 1.2. The owner made it 2.0, because it feels worth it: the lantern tree, Put away, the phone, presents, lyrics, the village and the setup file are all new since 1.1.3.

- The version is now 2.0.0 (`pyproject.toml`, `ui/package.json` and both lock files), tagged `v2.0.0`, and published on GitHub as "THE Downloader 2.0". It is the first release with `THE-Downloader-Setup.exe` attached.
- A release is made as a draft first and published once the setup file is there, so no copy ever finds a release without its file.
- The app shows the bold headlines of the release text as "what is new", so they have to make sense alone.
- **Tested** with the published file: 265 checks, a fresh install, Windows Defender finds nothing. After publishing, an older test copy found 2.0.0 on GitHub, fetched it, compared the checksum, installed it and opened again. So fetching an update from GitHub works for real now.
