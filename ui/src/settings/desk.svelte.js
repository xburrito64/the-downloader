// What can be set, sorted into five groups, without any looks. The houses of the village (screens/Settings.svelte) show it.
import { api, windowApi } from "../lib/api.js";
import { day } from "../lib/format.js";
import { app, attempt, loadLists, notify, refreshStatus, saveSettings } from "../lib/state.svelte.js";

export const set = (key, value) => attempt(() => saveSettings({ [key]: value }));
const pick = (key) => ({ now: () => app.settings[key], choose: (value) => set(key, value) });

async function keepLists(on) {
  if (on === app.settings.keep_song_lists) return;
  if (!on) await set("keep_song_lists", false);
  else if (await attempt(api.listsKeep)) app.settings.keep_song_lists = true;
  loadLists();
}

// title: what it is. line: the one thing worth knowing. more: the rest, for whoever asks.
// options: [value, name, what it means]
export const CHOICES = {
  mode: { title: "Links are saved as", ...pick("mode"), line: "You can still change it for each link.",
    options: [["audio", "Audio", "Just the sound"], ["video", "Video", "Picture and sound"]] },
  audio_format: { title: "Sound", ...pick("audio_format"), line: "Original is the best there is. mp3 also plays on very old players.",
    options: [["original", "Original quality", "Exactly as YouTube has it"], ["mp3", "mp3", "For very old players"]] },
  video_quality: { title: "Picture", ...pick("video_quality"), line: "Smaller pictures need less room.",
    options: [["best", "Best", "As sharp as it gets"], ["1080p", "1080p", "Sharp on most screens"], ["720p", "720p", "Small files"]] },
  playlist_folders: { title: "Playlists and albums", ...pick("playlist_folders"), line: "Single songs and videos always stay loose.",
    options: [[true, "Own folder", "Each one gets a folder with its name"], [false, "Loose", "All songs in one place"]] },

  lyrics: { title: "Lyrics", ...pick("lyrics"), line: "Your music player lights up the line being sung.",
    more: ["A small .lrc file beside each song. It moves along with Put away and to the phone. In Samsung Music, tap the bottom left corner of the cover to see it.",
      "They come from lrclib.net, a free collection. It is told the title, artist and length of each song, nothing about you.",
      "Spotify's rules for apps don't allow lyrics together with its songs, so in the worst case Spotify could shut the app out. Your songs would stay."],
    options: [[true, "Beside each song", "A small file that players read"], [false, "Off", "Only the songs"]] },
  covers: { title: "Playlist covers", line: "The cover looks out of the playlist's folder.",
    more: ["It changes when it changes on Spotify. A folder with a picture of your own in it is left alone. On the phone, music apps can show the covers."],
    now: () => (!app.settings.folder_covers ? "off" : app.settings.phone_covers ? "phone" : "pc"),
    choose: (value) => attempt(() => saveSettings({ folder_covers: value !== "off", phone_covers: value === "phone" })),
    options: [["pc", "On this PC", "In the playlist's folder"], ["phone", "On the phone too", "Goes along with the songs"], ["off", "Off", "No covers"]] },
  playlist_files: { title: "Playlist order", ...pick("playlist_files"), line: "Tells other players the order from Spotify.",
    more: ["A small .m3u file in each playlist's folder. It also goes along to the phone. There, Samsung Music takes it over with Settings, Manage playlists, Import playlists."],
    options: [[true, "In each folder", "A small file with the order"], [false, "Off", "Players sort by themselves"]] },

  keep_song_lists: { title: "Lists of all my playlists", now: () => app.settings.keep_song_lists, choose: keepLists, line: "If Spotify ever shuts the app out, you still have them.",
    more: ["One small file for each playlist, brought up to date by itself. The chest under the tree keeps them."],
    options: [[true, "Kept on this PC", "One small file for each playlist"], [false, "Off", "Only on Spotify"]] },

  max_parallel_downloads: { title: "At the same time", ...pick("max_parallel_downloads"), line: "More is not always faster.",
    more: ["YouTube slows down a PC that asks for too much at once."],
    options: [[1, "1", "One after the other"], [2, "2", "Two at a time"], [3, "3", "Three at a time"], [4, "4", "Four at a time"]] },
  easy_on_youtube: { title: "After 100 songs in an hour", ...pick("easy_on_youtube"), line: "Breaks keep YouTube from blocking you.",
    more: ["With short breaks, a song starts about every 20 seconds. Full speed risks a block."],
    options: [[true, "Short breaks", "A song about every 20 seconds"], [false, "Full speed", "YouTube may block you"]] },

  reduce_motion: { title: "Motion", ...pick("reduce_motion"), line: "Reduced changes things at once, without hopping.",
    options: [[false, "Playful", "Everything hops and sways"], [true, "Reduced", "Things change at once"]] },
  renew_engine: { title: "New engines", ...pick("renew_engine"), line: "The engine is the part that talks to YouTube.",
    more: ["It is called yt-dlp. YouTube changes often, so it has to keep up. Every newer version is tested first. If downloads stop working because of it, the app repairs it either way."],
    options: [[true, "By itself", "Tested first, then used"], [false, "Only when I ask", "Except when something is broken"]] },
};

// "a:" is a choice from above, everything else is a part of Detail.svelte.
export const GROUPS = [
  { id: "songs", name: "Songs", about: "What is saved, and where", tone: "#ffc65c",
    rows: ["a:mode", "a:audio_format", "a:video_quality", "places", "a:playlist_folders", "names"] },
  { id: "along", name: "Comes along", about: "What else the songs bring", tone: "#c9a4ff",
    rows: ["a:lyrics", "sung", "a:covers", "a:playlist_files"] },
  { id: "spotify", name: "Spotify", about: "Your login and your lists", tone: "#7fe3a1",
    rows: ["spotify", "a:keep_song_lists"] },
  { id: "youtube", name: "YouTube", about: "How fast, and as whom", tone: "#ff8a75",
    rows: ["a:max_parallel_downloads", "a:easy_on_youtube", "youtube"] },
  { id: "app", name: "The app", about: "Updates, and how it feels", tone: "#ff7fb6",
    rows: ["updates", "a:reduce_motion", "a:renew_engine", "engine", "checks", "welcome"] },
];

const named = (id) => { const choice = CHOICES[id]; return choice.options.find(([value]) => value === choice.now())?.[1] ?? ""; };
const missing = () => (app.status?.checks ?? []).filter((check) => check.required && !check.ok);

/** How a group is doing, in a few words. loud: something waits for the user. */
export function doing(id) {
  const s = app.settings, status = app.status;
  if (id === "songs") return { text: s.mode === "video" ? `Video, ${s.video_quality === "best" ? "best picture" : s.video_quality}` : `Audio, ${s.audio_format === "mp3" ? "mp3" : "original quality"}` };
  if (id === "along") {
    const all = [s.lyrics && "lyrics", s.folder_covers && "covers", s.playlist_files && "order"].filter(Boolean).join(", ");
    return { text: all ? all[0].toUpperCase() + all.slice(1) : "Only the songs" };
  }
  if (id === "spotify") {
    if (!status) return { text: "" };
    if (!status.spotify_logged_in) return { text: "Not connected", dark: true };
    const soon = status.spotify_login_ends && status.spotify_login_ends * 1000 - Date.now() < 14 * 86400_000;
    return { text: status.spotify_login_ends ? `Until ${day(status.spotify_login_ends)}` : "Connected", loud: soon };
  }
  if (id === "youtube") return { text: `${s.max_parallel_downloads} at a time` };
  if (missing().length) return { text: `${missing()[0].name} is missing`, loud: true };
  if (app.update?.can_update) return { text: "New version ready", loud: true };
  return { text: status?.version?.number ? `Version ${status.version.number}` : "All well" };
}

export const nameOf = named;

/** Text that is typed: saved when the box is left or Enter is pressed. A wrong one goes back to what it was. */
export async function type(key, input) {
  const value = input.value.trim();
  if (value === app.settings[key]) return;
  const saved = await attempt(() => saveSettings({ [key]: value }));
  input.value = app.settings[key];
  if (saved) {
    notify("Saved.", "good");
    attempt(refreshStatus);
  }
}

export async function choosePlace(key) {
  const folder = await windowApi()?.choose_folder();
  if (!folder || !(await attempt(() => saveSettings({ [key]: folder })))) return;
  notify(key === "music_dir" ? "Looking through your music folder." : "Saved.", "good");
}

export async function login() {
  if (await attempt(api.spotifyLogin)) {
    app.status.spotify_login_state = "waiting";
    notify("Your browser opened. Log in to Spotify there, then come back.");
  }
}

export async function logout() {
  await attempt(api.spotifyLogout);
  await attempt(refreshStatus);
}
