// What every screen shares: which screen is open, the engine's status, the settings and the list of downloads.
import { api, openEvents } from "./api.js";

export const ACTIVE = ["queued", "running", "paused"];

export const app = $state({
  screen: "home",
  status: null,        // result of the startup checks
  settings: null,
  jobs: [],            // waiting, running and paused downloads, plus the ones that finished since the app opened
  historyVersion: 0,   // goes up whenever a download finishes, so the Library knows to reload
  notice: null,        // { text, kind } shown in the status bar for a few seconds
  finished: 0,         // downloads finished since the app opened; each one plays the finish moment
  sprouts: [],         // mushrooms on the forest floor, one per finished download this session
  putAway: null,       // what waits in the download folder to be put away: { music, groups, count, undo }
  putAwayOpen: false,  // its window
  carrying: 0,         // goes up when songs were put away: the mushrooms carry them home
  phone: null,         // what the connected phone is missing: { phones, phone, shelves, count }
  phoneOpen: false,    // its window
  // How the sending goes. late: handed over, but not arrived yet.
  sending: { state: "", phone: "", sent: 0, total: 0, title: "", late: 0, problem: "", stayed: [], renamed: [], kept: [], listed: 0, covers: 0, words: [0, 0], folders: {} },
  phoneFor: {},        // playlists that were put on the phone since the app opened, by ID: { phone, to }
  // My playlists, as the lantern tree shows them, and how the last look for new songs went.
  lists: { lists: [], loaded: false, looking: false, problem: "", logged_in: true, may_liked: true, login_ends: 0, kept: null },
  presents: [],        // presents that still lie here, newest first: { folder, title, to, paper, on, songs }
  wrapping: { state: "", id: "", done: 0, total: 0, failed: [], problem: "" },   // the one that is being wrapped, or was last
  lyrics: null,        // how finding lyrics goes: { on, busy, done, total, have, songs, problem }
  hearing: null,       // { id, part }: the possible match that is being fetched to be heard
  walkTo: "",          // "spotify": the welcome goes straight to the green house
  libraryOnly: "",     // what the Library shows when it opens next: "" or "failed"
  matchFor: null,      // the Spotify download whose "Pick another match" window is open
  update: null,        // what the last look at GitHub found: { behind, changes, can_update, reason, ... }
  updateChecking: false,
  engineVersion: 0,    // goes up whenever the engine was exchanged, so Settings knows to look again
  // What the queue is waiting for ("" or one of HOLDS in format.js) and until when, whether it takes short
  // breaks between songs, and a guess of the seconds left for everything.
  pace: { hold: "", until: 0, easy: false, seconds_left: 0 },
  loadError: "",
});

// Download progress, by job number. Kept apart from the job list so a progress tick redraws one bar, not the list.
export const progress = $state({});

let noticeTimer = 0;
export function notify(text, kind = "info") {
  clearTimeout(noticeTimer);
  app.notice = { text, kind };
  noticeTimer = setTimeout(() => (app.notice = null), kind === "problem" ? 9000 : 4500);
}

/** Run something that talks to the engine; a failure becomes a message instead of a silent nothing. */
export async function attempt(action) {
  try {
    return await action();
  } catch (error) {
    notify(error.message, "problem");
    return undefined;
  }
}

export function activeCount() {
  let count = 0;
  for (const job of app.jobs) if (ACTIVE.includes(job.status)) count++;
  return count;
}

// When each download finished, by job number. Plain, not reactive: rows read it when their job changes.
export const finishedAt = new Map();
const MAX_SPROUTS = 40;

function celebrate(job) {
  finishedAt.set(job.id, Date.now());
  app.finished++;
  // Each one grows a mushroom somewhere on the floor. The oldest goes once there are too many.
  // Each one gets its own stretch of path to wander along: how far, and which way (back toward the middle).
  const left = 3 + Math.random() * 92;
  app.sprouts.push({
    id: job.id, left, lift: Math.floor(Math.random() * 6) * 3,
    range: Math.round((30 + Math.random() * 90) * (left > 50 ? -1 : 1)),
  });
  if (app.sprouts.length > MAX_SPROUTS) app.sprouts.shift();
}

// Downloads taken off the Queue with Clear all. The engine's "stopped" news for them can arrive a moment
// later and must not bring the rows back; only a fresh start (Try again from the Library) does.
const cleared = new Set();

/** kept: another recording was picked but didn't arrive, so the song is back as it was. Nothing to celebrate. */
export function putJob(job, kept = false) {
  if (cleared.has(job.id)) {
    if (job.status !== "queued") return;
    cleared.delete(job.id);
  }
  const index = app.jobs.findIndex((existing) => existing.id === job.id);
  const before = index >= 0 ? app.jobs[index].status : "";
  if (job.status === "done" && before !== "done" && !kept) celebrate(job);   // before the row sees its new state
  if (index >= 0) app.jobs[index] = job;
  else app.jobs.push(job);
  // A paused or waiting download keeps its bar but not its old speed.
  if (job.status !== "running" && progress[job.id]) progress[job.id] = { ...progress[job.id], speed: 0, stage: "waiting" };
  if (!ACTIVE.includes(job.status)) {
    delete progress[job.id];
    if (before && before !== job.status) {
      const list = app.lists.lists.find((card) => card.up && card.provider === job.provider && card.title === job.group);
      if (list) for (const tell of ended) tell(job, list.id);
      touchLists();
    }
    if (before !== job.status && (job.status === "done" || job.status === "failed")) app.historyVersion++;
  }
}

/** Add a job the UI has not heard of yet. Never replaces one: a live update may already have newer news. */
export function addJob(job) {
  if (!app.jobs.some((existing) => existing.id === job.id)) app.jobs.push(job);
}

/** Clears what went well. Downloads that failed stay, so they can still be tried again. */
export function clearFinished() {
  app.jobs = app.jobs.filter((job) => ACTIVE.includes(job.status) || job.status === "failed");
}

/** Empties the Queue completely: stops what is waiting, running or paused, and takes every row away.
    Finished files and the Library are not touched. */
export async function clearAll() {
  for (const job of app.jobs) cleared.add(job.id);
  const stopped = await attempt(api.cancelAll);
  if (stopped === undefined) {
    cleared.clear();
    return;
  }
  app.jobs = [];
  notify(stopped.cancelled ? `Queue cleared. ${stopped.cancelled} unfinished ${stopped.cancelled === 1 ? "download was" : "downloads were"} stopped.` : "Queue cleared.");
}

export function failedCount() {
  let count = 0;
  for (const job of app.jobs) if (job.status === "failed") count++;
  return count;
}

/** Ask GitHub whether there is a newer version. quiet: a failure is not shown (used for the check at start). */
export async function checkForUpdate(quiet = false) {
  if (app.updateChecking) return;
  app.updateChecking = true;
  try {
    app.update = await api.updateCheck();
  } catch (error) {
    if (!quiet) notify(error.message, "problem");
  } finally {
    app.updateChecking = false;
  }
}

export async function refreshStatus() {
  app.status = await api.status();
}

export async function saveSettings(changes) {
  app.settings = await api.saveSettings(changes);
  applyMotion();
  return app.settings;
}

/** Look how many songs wait to be put away. Quiet: it is only for the button. */
export async function countPutAway() {
  if (!app.settings?.music_dir) {
    app.putAway = null;
    return;
  }
  app.putAway = await api.putAwayWaiting().catch(() => app.putAway);
}

/** Look which phone is connected and how many songs it is missing. Quiet: it is only for the button. */
export async function countPhone() {
  if (!app.settings?.music_dir || app.sending.state === "sending") return;
  app.phone = await api.phoneMissing().catch(() => app.phone);
  if (app.phone?.now.state === "sending") app.sending = app.phone.now;   // the window was opened anew meanwhile
}

// ---- my playlists

/** Who wants to know when a download of a playlist ends: called with the download and the playlist's ID. */
export const ended = new Set();
/** What was typed for a present that is not wrapped yet, by playlist. */
export const giftDrafts = {};
/** What the tree remembers while another screen is open. */
export const treeMemory = { visited: false, scroll: 0, search: "" };

export async function loadLists() {
  const fresh = await api.playlists().catch(() => null);
  if (fresh) app.lists = { ...fresh, loaded: true };
}

export async function loadPresents() {
  const fresh = await api.presents().catch(() => null);
  if (!fresh) return;
  app.presents = fresh.presents;
  app.wrapping = fresh.now;
}

let listsTimer = 0;
/** Something changed that the playlists depend on. Asked again a moment later, once for many songs. */
export function touchLists() {
  clearTimeout(listsTimer);
  listsTimer = setTimeout(loadLists, 2000);
}

export function newSongs() {
  let count = 0;
  for (const card of app.lists.lists) if (card.up) count += card.new;
  return count;
}

/** Opens Spotify's own login page in the browser. */
export async function login() {
  if (!app.settings?.spotify_client_id) {
    app.screen = "settings";
    return;
  }
  if (await attempt(api.spotifyLogin)) {
    app.status.spotify_login_state = "waiting";
    notify("Your browser opened. Log in to Spotify there, then come back.");
  }
}

function applyMotion() {
  document.documentElement.classList.toggle("calm", Boolean(app.settings?.reduce_motion));
}

async function reloadQueue() {
  const [fresh, pace] = await Promise.all([api.queue(), api.pace()]);
  app.pace = pace;
  const finished = app.jobs.filter((job) => !ACTIVE.includes(job.status) && !fresh.some((f) => f.id === job.id));
  app.jobs = [...finished, ...fresh];
}

export async function start() {
  try {
    const [status, settings, jobs, pace] = await Promise.all([api.status(), api.settings(), api.queue(), api.pace()]);
    app.status = status;
    app.settings = settings;
    app.jobs = jobs;
    app.pace = pace;
    applyMotion();
    if (status.library_note) notify(status.library_note, "problem");
  } catch (error) {
    app.loadError = error.message;
    return;
  }
  openEvents({
    job: (event) => putJob(event.job, event.kept),
    pace: (event) => (app.pace = event),
    engine: () => {
      app.engineVersion++;
      attempt(refreshStatus);   // the status bar shows the version
    },
    phone: (event) => {
      const before = app.sending.state;
      app.sending = event;
      if (before !== "sending" || event.state !== "done" || app.phoneOpen) return;   // its window says it already
      if (event.problem) notify("The phone went quiet, not every song has arrived. Wake it up, then send the rest.", "problem");
      else if (event.sent) notify(`${event.sent === 1 ? "1 song has" : `${event.sent} songs have`} arrived on your phone.`, "good");
      else if (event.renamed.length) notify("The month is up to date on your phone.", "good");
    },
    playlists: (event) => {
      if (event.card) {
        const at = app.lists.lists.findIndex((card) => card.id === event.card.id);
        if (at >= 0) app.lists.lists[at] = event.card;
        app.lists.looking = event.looking;
      } else loadLists();
    },
    kept: (event) => (app.lists.kept = event),   // the song lists that are being written
    present: (event) => {
      const { state: before, done } = app.wrapping;
      app.wrapping = event;
      if (event.state === "wrapping" || (before === event.state && done === event.done)) return;
      loadPresents();
      if (app.screen === "playlists") return;   // the tree shows it
      if (event.state === "done") notify(`Your present${event.to ? ` for ${event.to}` : ""} is wrapped. It lies under your tree.`, "good");
      else if (event.problem) notify(event.problem, "problem");
    },
    lyrics: (event) => (app.lyrics = event),
    hearing: (event) => (app.hearing = event),
    library: () => (touchLists(), app.historyVersion++),   // songs were found, moved or put away
    progress: (event) => (progress[event.id] = event),
    notice: (event) => notify(event.text, event.kind || "info"),   // something the engine wants said, such as a paused queue
    spotify: (event) => {
      refreshStatus();
      loadLists();
      if (event.logged_in) notify("Logged in to Spotify.", "good");
      else if (event.state !== "idle" && event.state !== "waiting") notify(event.state, "problem");
    },
    reconnected: () => attempt(reloadQueue),
  });
  loadLists();
  // One quiet look for a new version, a little after start so it never slows the opening down.
  setTimeout(() => checkForUpdate(true), 8000);
}
